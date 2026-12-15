import re
import pytest
from app import create_app
from app import services as svc


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("MONGO_URI", raising=False)
    monkeypatch.setenv("ADMIN_EMAIL", "admin@x.com")
    app = create_app({"LOCAL_DB_PATH": str(tmp_path / "db.json"), "TESTING": True})
    return app.test_client(), app


def token(c, path="/login"):
    html = c.get(path).get_data(as_text=True)
    return re.search(r'name="_csrf" value="([^"]+)"', html).group(1)


def post(c, path, data=None, tok=None):
    data = dict(data or {})
    data["_csrf"] = tok or token(c)
    return c.post(path, data=data, follow_redirects=True)


def signup_start(c, email="u@x.com", pw="password1"):
    """Fill the sign-up form; returns (response, emailed OTP or None)."""
    import app.reset as rs
    sent, orig = [], rs.send_mail
    rs.send_mail = lambda to, subj, body, html=None: sent.append(body)
    try:
        r = post(c, "/register", {"name": "Test", "email": email, "password": pw}, token(c, "/register"))
    finally:
        rs.send_mail = orig
    m = re.search(r"OTP is: (\d{6})", sent[0]) if sent else None
    return r, (m.group(1) if m else None)


def signup(c, email="u@x.com"):
    _, otp = signup_start(c, email)
    return post(c, "/verify", {"otp": otp}, token(c, "/verify"))


def test_seed_counts(client):
    c, app = client
    assert app.db["job_roles"].count_documents({}) == 20
    assert app.db["job_roles"].count_documents({"ready": True}) == 20
    assert app.db["topics"].count_documents({}) == 20 * 18
    assert app.db["mock_questions"].count_documents({}) == 84


def test_csrf_blocks(client):
    c, _ = client
    assert c.post("/login", data={"email": "a", "password": "b"}).status_code == 400


def test_unlock_rules():
    ts = [{"id": "a", "order": 1, "unlocks": ["c"]}, {"id": "b", "order": 2, "unlocks": []}, {"id": "c", "order": 3, "unlocks": []}]
    assert svc.topic_states(ts, set()) == {"a": "open", "b": "locked", "c": "locked"}
    assert svc.topic_states(ts, {"a"}) == {"a": "done", "b": "open", "c": "open"}
    assert svc.topic_states(ts, {"a", "c"})["c"] == "done"


def test_full_flow(client):
    c, app = client
    signup(c)
    assert "Choose your job role" in c.get("/roles").get_data(as_text=True)
    r = post(c, "/roles/frontend-developer/select")
    assert "Frontend Developer roadmap" in r.get_data(as_text=True)
    # locked topic cannot be opened
    r = c.get("/topic/css-basics", follow_redirects=True)
    assert "Finish the earlier topic" in r.get_data(as_text=True)
    # complete first topic -> XP and next unlock
    assert c.get("/topic/html-basics").status_code == 200
    r = post(c, "/topic/html-basics/complete")
    assert "+10 XP" in r.get_data(as_text=True)
    assert c.get("/topic/html-semantic").status_code == 200
    u = app.db["users"].find_one({"email": "u@x.com"})
    assert u["xp"] == 10 and u["streak"] == 1
    # quick test: correct answers never exposed before submit, then graded
    post(c, "/tests/start", {"kind": "quick"})
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    html = c.get(f"/tests/{a['_id']}").get_data(as_text=True)
    assert "correct_id" not in html and a["status"] == "started"
    answers = {f"q_{i['qid']}": i["correct_id"] for i in a["items"][:3]}
    post(c, f"/tests/{a['_id']}/submit", answers)
    a = app.db["test_attempts"].find_one({"_id": a["_id"]})
    assert a["status"] == "done" and a["correct"] == 3
    assert "Frontend Developer" in c.get("/dashboard").get_data(as_text=True)
    # another user cannot read this attempt
    c2 = app.test_client()
    signup(c2, "o@x.com")
    post(c2, "/roles/frontend-developer/select")
    assert c2.get(f"/tests/{a['_id']}").status_code == 404


def test_shuffle_changes_order(client):
    _, app = client
    orders = {tuple(i["qid"] for i in svc.build_test(app.db, "frontend-developer", "quick")) for _ in range(15)}
    assert len(orders) > 1


def test_admin_only_and_csv(client):
    c, app = client
    signup(c)
    assert c.get("/admin").status_code == 403
    assert c.get("/admin/users").status_code == 403
    c2 = app.test_client()
    signup(c2, "admin@x.com")
    for path in ["/admin", "/admin/users", "/admin/content?role=frontend-developer", "/admin/questions",
                 "/admin/questions?flag=hard", "/admin/questions?flag=reported", "/admin/questions/new",
                 "/admin/reports", "/admin/reports?status=all", "/admin/backup", "/admin/questions/sample.csv"]:
        assert c2.get(path).status_code == 200, path
    post(c2, "/admin/content", {"action": "video", "role": "frontend-developer", "topic_id": "html-basics",
                                "title": "Intro", "url": "https://www.youtube.com/watch?v=abc123XYZ_-"})
    t = app.db["topics"].find_one({"role": "frontend-developer", "id": "html-basics"})
    assert svc.youtube_id(t["videos"][0]["url"]) == "abc123XYZ_-"
    post(c2, "/admin/content", {"action": "remove_video", "role": "frontend-developer", "topic_id": "html-basics", "index": "0"})
    assert app.db["topics"].find_one({"role": "frontend-developer", "id": "html-basics"})["videos"] == []
    bad = "role,topic_id,question,option_a,option_b,option_c,option_d,correct,explanation\nfrontend-developer,nope,Q?,a,b,c,d,A,\n"
    n, errs = svc.import_questions(app.db, bad)
    assert n == 0 and "not in" in errs[0]
    good = bad.replace("nope", "html-basics")
    n, errs = svc.import_questions(app.db, good)
    assert n == 1 and not errs
    assert svc.import_questions(app.db, good)[0] == 0   # duplicate rejected


def test_admin_topic_edit_survives_reseed(client):
    c, app = client
    signup(c, "admin@x.com")
    post(c, "/admin/content", {"action": "edit_topic", "role": "frontend-developer", "topic_id": "html-basics",
                               "title": "My HTML", "description": "mine"})
    svc.seed(app.db)
    t = app.db["topics"].find_one({"role": "frontend-developer", "id": "html-basics"})
    assert t["title"] == "My HTML" and t["description"] == "mine"


def test_admin_question_crud(client):
    c, app = client
    signup(c, "admin@x.com")
    form = {"topic": "frontend-developer|html-basics", "question": "What is HTML for?", "opt1": "Structure", "opt2": "Style",
            "opt3": "Database", "opt4": "Email", "correct": "1", "explanation": "x"}
    post(c, "/admin/questions/new", form)
    q = app.db["mock_questions"].find_one({"question": "What is HTML for?"})
    assert q and q["correct_id"] == "o1"
    assert "Options must be different" in post(c, "/admin/questions/new", dict(form, question="Other?", opt2="Structure")).get_data(as_text=True)
    post(c, f"/admin/questions/{q['_id']}/edit", dict(form, correct="3"))
    assert app.db["mock_questions"].find_one({"_id": q["_id"]})["correct_id"] == "o3"
    post(c, f"/admin/questions/{q['_id']}/delete")
    assert app.db["mock_questions"].find_one({"_id": q["_id"]}) is None


def test_users_block_reset_and_reports(client):
    c, app = client
    signup(c)                      # normal user
    post(c, "/roles/frontend-developer/select")
    post(c, "/tests/start", {"kind": "quick"})
    u = app.db["users"].find_one({"email": "u@x.com"})
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    post(c, f"/tests/{a['_id']}/submit", {})
    qid = a["items"][0]["qid"]
    r = post(c, "/report", {"aid": a["_id"], "qid": qid, "reason": "Spelling or typo"})
    assert "Report sent" in r.get_data(as_text=True)
    assert "already reported" in post(c, "/report", {"aid": a["_id"], "qid": qid}).get_data(as_text=True)
    post(c, "/feedback", {"kind": "bug", "text": "Something is off"})
    assert app.db["reports"].count_documents({"status": "open"}) == 2
    adm = app.test_client()
    signup(adm, "admin@x.com")
    assert "Something is off" in adm.get("/admin/reports").get_data(as_text=True)
    rid = app.db["reports"].find_one({"kind": "bug"})["_id"]
    post(adm, f"/admin/reports/{rid}/resolve")
    assert app.db["reports"].find_one({"_id": rid})["status"] == "resolved"
    # reset password -> temp password works; block -> cannot log in
    r = post(adm, f"/admin/users/{u['_id']}/reset")
    import re as _re
    temp = _re.search(r"u@x.com: (\S+)", r.get_data(as_text=True)).group(1)
    c3 = app.test_client()
    assert "Welcome back, Test" in post(c3, "/login", {"email": "u@x.com", "password": temp}, token(c3)).get_data(as_text=True)
    post(adm, f"/admin/users/{u['_id']}/block")
    c4 = app.test_client()
    assert "blocked" in post(c4, "/login", {"email": "u@x.com", "password": temp}, token(c4)).get_data(as_text=True)
    assert "blocked" in c.get("/dashboard", follow_redirects=True).get_data(as_text=True)
    # cannot block yourself
    me = app.db["users"].find_one({"email": "admin@x.com"})
    assert "own account" in post(adm, f"/admin/users/{me['_id']}/block").get_data(as_text=True)
    data = adm.get("/admin/backup.json").get_json()
    assert "password_hash" not in str(data["collections"]["users"]) and data["collections"]["reports"]


def test_pending_role_not_selectable(client):
    c, app = client
    signup(c)
    app.db["job_roles"].update_one({"slug": "data-analyst"}, {"$set": {"ready": False}})
    r = post(c, "/roles/data-analyst/select")
    assert "coming soon" in r.get_data(as_text=True)


def test_every_topic_reachable_in_every_role(client):
    _, app = client
    for r in app.db["job_roles"].find({"ready": True}):
        topics = app.db["topics"].find({"role": r["slug"]})
        done = set()
        for _ in range(len(topics)):
            states = svc.topic_states(topics, done)
            open_ = [i for i, s in states.items() if s == "open"]
            assert open_, f"{r['slug']} stuck after {len(done)} topics"
            done.add(open_[0])
        assert len(done) == len(topics)


def test_prompt_engineering_unlocks_after_llms(client):
    _, app = client
    topics = app.db["topics"].find({"role": "ai-engineer"})
    states = svc.topic_states(topics, {"ml-llms"})
    assert states["ai-prompt-engineering"] == "open"


def test_profile_page_and_updates(client):
    c, app = client
    signup(c)
    html = c.get("/profile").get_data(as_text=True)
    assert "Level 1" in html and "u@x.com" in html
    post(c, "/profile/name", {"name": "New Name"})
    assert app.db["users"].find_one({"email": "u@x.com"})["name"] == "New Name"
    r = post(c, "/profile/password", {"old": "wrong", "new": "newpassword1"})
    assert "Current password is wrong" in r.get_data(as_text=True)
    r = post(c, "/profile/password", {"old": "password1", "new": "newpassword1"})
    assert "Password changed" in r.get_data(as_text=True)
    c.post("/logout", data={"_csrf": token(c, "/profile")})
    r = post(c, "/login", {"email": "u@x.com", "password": "newpassword1"})
    assert "Which job are you preparing for" in r.get_data(as_text=True)


def test_host_vs_admin_powers(client):
    _, app = client
    host, adm, user = app.test_client(), app.test_client(), app.test_client()
    signup(host, "admin@x.com")
    signup(adm, "a2@x.com")
    signup(user, "plain@x.com")
    ids = {u["email"]: u["_id"] for u in app.db["users"].find()}
    assert adm.get("/admin").status_code == 403            # not admin yet
    post(host, f"/admin/users/{ids['a2@x.com']}/make_admin")
    assert adm.get("/admin/users").status_code == 200       # now admin
    assert host.get("/admin/backup").status_code == 200     # host can back up
    assert adm.get("/admin/backup").status_code == 403      # admin cannot
    assert adm.get("/admin/backup.json").status_code == 403
    assert "Backup" not in adm.get("/admin").get_data(as_text=True).split("<aside")[1].split("</aside>")[0]
    assert adm.post(f"/admin/users/{ids['plain@x.com']}/make_admin", data={"_csrf": token(adm, "/admin")}).status_code == 403
    assert app.db["users"].find_one({"email": "plain@x.com"}).get("is_admin") is False
    # admins share the common powers but cannot touch the host
    assert "cannot be changed" in post(adm, f"/admin/users/{ids['admin@x.com']}/block").get_data(as_text=True)
    post(adm, f"/admin/users/{ids['plain@x.com']}/block")
    assert app.db["users"].find_one({"email": "plain@x.com"})["blocked"] is True
    # admins cannot reset passwords (host only); admins can block and delete users
    assert adm.post(f"/admin/users/{ids['plain@x.com']}/reset", data={"_csrf": token(adm, "/admin")}).status_code == 403
    post(adm, f"/admin/users/{ids['plain@x.com']}/delete")
    assert app.db["users"].find_one({"email": "plain@x.com"}) is None
    assert app.db["users"].find_one({"email": "admin@x.com"}) is not None
    assert "cannot be changed" in post(adm, f"/admin/users/{ids['admin@x.com']}/delete").get_data(as_text=True)
    assert app.db["users"].find_one({"email": "admin@x.com"}) is not None
    post(host, f"/admin/users/{ids['a2@x.com']}/remove_admin")
    assert adm.get("/admin").status_code == 403


def test_host_sets_user_password_admin_cannot(client):
    _, app = client
    host, adm, user = app.test_client(), app.test_client(), app.test_client()
    signup(host, "admin@x.com"); signup(adm, "a2@x.com"); signup(user, "plain@x.com")
    ids = {u["email"]: u["_id"] for u in app.db["users"].find()}
    post(host, f"/admin/users/{ids['a2@x.com']}/make_admin")
    assert "Password for plain@x.com was changed" in post(host, f"/admin/users/{ids['plain@x.com']}/set_password", {"password": "HostSet123"}).get_data(as_text=True)
    assert "8+ characters" in post(host, f"/admin/users/{ids['plain@x.com']}/set_password", {"password": "short"}).get_data(as_text=True)
    c = app.test_client()
    assert "Which job are you preparing for" in post(c, "/login", {"email": "plain@x.com", "password": "HostSet123"}, token(c)).get_data(as_text=True)
    assert adm.post(f"/admin/users/{ids['plain@x.com']}/set_password", data={"_csrf": token(adm, "/admin"), "password": "Hacked1234"}).status_code == 403
    html = host.get("/admin/users").get_data(as_text=True)
    assert "Set password" in html and "Set password" not in adm.get("/admin/users").get_data(as_text=True)


def test_file_store_survives_locked_replace(tmp_path, monkeypatch):
    import os
    from app.db import FileStore
    real, calls = os.replace, {"n": 0}

    def flaky(a, b):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("locked")
        return real(a, b)
    monkeypatch.setattr(os, "replace", flaky)
    st = FileStore(str(tmp_path / "x.json"))
    st["c"].insert_one({"a": 1})
    assert calls["n"] == 3 and FileStore(str(tmp_path / "x.json"))["c"].count_documents({}) == 1
    # always locked -> still saved by direct write
    monkeypatch.setattr(os, "replace", lambda a, b: (_ for _ in ()).throw(PermissionError("locked")))
    monkeypatch.setattr("time.sleep", lambda s: None)
    st["c"].insert_one({"a": 2})
    assert FileStore(str(tmp_path / "x.json"))["c"].count_documents({}) == 2


def test_migrate_local_to_new_db(tmp_path):
    import sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
    from migrate_local_to_mongo import migrate
    from app.db import FileStore
    src, dst = FileStore(str(tmp_path / "old.json")), FileStore(str(tmp_path / "new.json"))
    src["users"].insert_one({"_id": "u1", "email": "a@x.com", "name": "A", "xp": 50, "streak": 3, "role": "x"})
    src["users"].insert_one({"_id": "u2", "email": "host@x.com", "name": "Host", "xp": 180, "streak": 1, "role": "x"})
    dst["users"].insert_one({"_id": "n9", "email": "host@x.com", "name": "Host", "xp": 0, "streak": 0, "role": None})
    src["user_progress"].insert_one({"_id": "p1", "user_id": "u2", "role": "r", "topic_id": "t1"})
    src["user_progress"].insert_one({"_id": "p2", "user_id": "u1", "role": "r", "topic_id": "t1"})
    src["test_attempts"].insert_one({"_id": "a1", "user_id": "u2", "items": []})
    src["topics"].insert_one({"_id": "t", "role": "r", "id": "t1", "videos": [{"title": "v", "url": "u"}]})
    dst["topics"].insert_one({"_id": "T", "role": "r", "id": "t1", "title": "T", "videos": []})
    src["mock_questions"].insert_one({"_id": "q1", "role": "r", "question": "Mine?"})
    out = migrate(src, dst)
    assert out == {"users_new": 1, "users_existing": 1, "progress": 2, "attempts": 1, "reports": 0, "topics_updated": 1, "questions": 1}
    assert dst["users"].find_one({"_id": "n9"})["xp"] == 180               # bigger XP kept
    assert dst["user_progress"].find_one({"_id": "p1"})["user_id"] == "n9"   # old id mapped to the new account
    assert dst["topics"].find_one({"id": "t1"})["videos"][0]["title"] == "v"
    assert migrate(src, dst)["progress"] == 0 and dst["mock_questions"].count_documents({}) == 1   # second run adds nothing


def test_admin_and_host_never_see_locks(client):
    _, app = client
    host, adm, user = app.test_client(), app.test_client(), app.test_client()
    signup(host, "admin@x.com"); signup(adm, "a2@x.com"); signup(user, "plain@x.com")
    ids = {u["email"]: u["_id"] for u in app.db["users"].find()}
    post(host, f"/admin/users/{ids['a2@x.com']}/make_admin")
    for c in (host, adm, user):
        post(c, "/roles/frontend-developer/select")
    assert "Finish the earlier topic" in user.get("/topic/css-basics", follow_redirects=True).get_data(as_text=True)
    for c in (host, adm):
        assert c.get("/topic/css-basics").status_code == 200            # a later topic opens at once
        assert "ic-lock" not in c.get("/roadmap").get_data(as_text=True)
    # another role too
    post(host, "/roles/ai-engineer/select")
    assert host.get("/topic/ml-llms").status_code == 200
    assert "ic-lock" not in host.get("/roadmap").get_data(as_text=True)
    assert "ic-lock" in user.get("/roadmap").get_data(as_text=True)


def test_forgot_reset_password(client, capsys):
    c, app = client
    signup(c)
    c.post("/logout", data={"_csrf": token(c, "/login")})
    r = post(c, "/forgot", {"email": "nobody@x.com"}, token(c, "/forgot"))
    assert "OTP has been sent" in r.get_data(as_text=True)  # same message, no leak
    assert app.db["password_resets"].count_documents({}) == 0
    post(c, "/forgot", {"email": "u@x.com"}, token(c, "/forgot"))
    otp = re.search(r"OTP is: (\d{6})", capsys.readouterr().out).group(1)
    # new-password page is closed until the OTP is verified
    assert "verify the OTP first" in c.get("/reset/new", follow_redirects=True).get_data(as_text=True)
    bad = "000000" if otp != "000000" else "111111"
    assert "Wrong OTP" in post(c, "/reset", {"otp": bad}, token(c, "/reset")).get_data(as_text=True)
    r = post(c, "/reset", {"otp": otp}, token(c, "/reset"))
    assert "Set new password" in r.get_data(as_text=True)
    r = post(c, "/reset/new", {"password": "short", "confirm": "short"}, token(c, "/reset/new"))
    assert "at least 8" in r.get_data(as_text=True)
    r = post(c, "/reset/new", {"password": "newpass123", "confirm": "newpass123"}, token(c, "/reset/new"))
    assert "Password changed" in r.get_data(as_text=True)
    assert app.db["password_resets"].count_documents({}) == 0  # one-time
    assert "verify the OTP first" in c.get("/reset/new", follow_redirects=True).get_data(as_text=True)
    r = post(c, "/login", {"email": "u@x.com", "password": "newpass123"}, token(c))
    assert "Which job are you preparing for" in r.get_data(as_text=True)


def test_reset_otp_lockout(client, capsys):
    c, app = client
    signup(c)
    c.post("/logout", data={"_csrf": token(c, "/login")})
    post(c, "/forgot", {"email": "u@x.com"}, token(c, "/forgot"))
    otp = re.search(r"OTP is: (\d{6})", capsys.readouterr().out).group(1)
    bad = "000000" if otp != "000000" else "111111"
    for _ in range(5):
        post(c, "/reset", {"otp": bad}, token(c, "/reset"))
    r = post(c, "/reset", {"otp": otp}, token(c, "/reset"))
    assert "too many wrong tries" in r.get_data(as_text=True)


def test_login_lockout(client):
    c, app = client
    signup(c)
    c.post("/logout", data={"_csrf": token(c, "/login")})
    for _ in range(5):
        r = post(c, "/login", {"email": "u@x.com", "password": "wrongwrong"}, token(c))
        assert "Wrong email or password" in r.get_data(as_text=True)
    r = post(c, "/login", {"email": "u@x.com", "password": "password1"}, token(c))  # right password, but locked
    assert "Too many wrong attempts" in r.get_data(as_text=True)
    # other emails are not affected, and the lock ends after the time passes
    app.db["login_fails"].update_one({"key": app.db["login_fails"].find_one({})["key"]}, {"$set": {"until": "2000-01-01T00:00:00+00:00"}})
    r = post(c, "/login", {"email": "u@x.com", "password": "password1"}, token(c))
    assert "Too many" not in r.get_data(as_text=True)
    assert app.db["login_fails"].count_documents({}) == 0


def test_timed_test(client):
    c, app = client
    signup(c)
    post(c, "/roles/frontend-developer/select")
    r = post(c, "/tests/start", {"kind": "quick"})
    html = r.get_data(as_text=True)
    assert 'id="timer"' in html
    a = app.db["test_attempts"].find_one({"user_id": app.db["users"].find_one({"email": "u@x.com"})["_id"]})
    assert a["limit_sec"] == len(a["items"]) * 60
    # opening/submitting long after the deadline: time over, answers not counted
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    app.db["test_attempts"].update_one({"_id": a["_id"]}, {"$set": {"deadline": old}})
    answers = {f"q_{i['qid']}": i["correct_id"] for i in a["items"]}
    r = post(c, f"/tests/{a['_id']}/submit", answers)
    assert "Time was over" in r.get_data(as_text=True)
    assert app.db["test_attempts"].find_one({"_id": a["_id"]})["correct"] == 0
    # a second attempt submitted just after the timer (inside grace) still counts
    r = post(c, "/tests/start", {"kind": "quick"})
    a2 = [x for x in app.db["test_attempts"].find({}) if x["status"] == "started"][0]
    app.db["test_attempts"].update_one({"_id": a2["_id"]}, {"$set": {"deadline": (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat()}})
    answers = {f"q_{i['qid']}": i["correct_id"] for i in a2["items"]}
    post(c, f"/tests/{a2['_id']}/submit", answers)
    assert app.db["test_attempts"].find_one({"_id": a2["_id"]})["correct"] == len(a2["items"])


def test_emojis_become_svg_icons(client):
    from app.icons import replace_emojis, M, I
    assert all(v in I for v in M.values())
    out = replace_emojis('<p>🎯 go</p><p title="🎯">x</p><script>var a="🎯"</script><option>🔥</option><title>⭐</title>')
    assert out.count("<svg") == 1 and 'title="🎯"' in out and 'var a="🎯"' in out and "<option>🔥" in out
    c, app = client
    signup(c)
    post(c, "/roles/frontend-developer/select")
    html = c.get("/roadmap").get_data(as_text=True)
    assert "<svg" in html and not any(e in html for e in "🗺📝🎯⭐🔥✅")


def test_theme_toggle_has_moon_and_sun(client):
    c, _ = client
    html = c.get("/login").get_data(as_text=True)
    assert "t-moon" in html and "t-sun" in html and "ic-sun" in html and "ic-moon" in html


def test_seed_skipped_when_unchanged_and_vercel_needs_mongo(client, monkeypatch):
    from app import services as svc
    c, app = client
    assert svc.seed_if_changed(app.db) is False          # already seeded by create_app
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.delenv("MONGO_URI", raising=False)
    from app.db import connect
    with pytest.raises(RuntimeError, match="MONGO_URI"):
        connect(app)


def test_bulk_video_upload(client):
    c, app = client
    signup(c, "admin@x.com")
    r = c.get("/admin/content/videos/template.csv?role=python-developer")
    head = r.get_data(as_text=True).splitlines()
    assert head[0] == "role,topic_id,topic_title,video_title,video_url" and len(head) == 19
    csv_text = "role,topic_id,topic_title,video_title,video_url\n" \
               "python-developer,py-basics,Python Basics,Intro,https://youtu.be/abcDEF12345\n" \
               "python-developer,py-basics,Python Basics,Part 2,https://www.youtube.com/watch?v=zzzYYY67890\n" \
               "python-developer,py-flow,Control flow,,\n"
    r = post(c, "/admin/content/videos/upload", {"role": "python-developer", "text": csv_text}, token(c, "/admin/content?role=python-developer"))
    assert "Added 2 videos" in r.get_data(as_text=True) or r.status_code == 302
    t = app.db["topics"].find_one({"role": "python-developer", "id": "py-basics"})
    assert len(t["videos"]) == 2
    # pasted headerless lines: topic number, title, link; duplicate is skipped
    r = post(c, "/admin/content/videos/upload", {"role": "python-developer",
             "text": "1, Intro again, https://youtu.be/abcDEF12345\n2, Flow, https://youtu.be/qqqWWW00000"}, token(c, "/admin/content?role=python-developer"))
    t = app.db["topics"].find_one({"role": "python-developer", "id": "py-basics"})
    assert len(t["videos"]) == 2
    assert len(app.db["topics"].find_one({"role": "python-developer", "order": 2})["videos"]) == 1
    # one bad row: nothing saved
    before = app.db["topics"].count_documents({})
    post(c, "/admin/content/videos/upload", {"role": "python-developer",
         "text": "3, Good, https://youtu.be/okokok11111\n99, Bad topic, https://youtu.be/xx\n4, Bad link, https://example.com/a"}, token(c, "/admin/content?role=python-developer"))
    assert not app.db["topics"].find_one({"role": "python-developer", "order": 3}).get("videos")



def test_choose_size_and_time(client):
    """Student picks how many questions and seconds per question; bad values fall back to safe defaults."""
    c, app = client
    signup(c)
    post(c, "/roles/frontend-developer/select")
    # bank big enough: clone sample questions of the role up to 150 distinct ones
    base = list(app.db["mock_questions"].find({"role": "frontend-developer"}))
    for i in range(150):
        q = dict(base[i % len(base)]); q.pop("_id", None); q["question"] = f"{q['question']} #{i}"
        app.db["mock_questions"].insert_one(q)
    u = app.db["users"].find_one({"email": "u@x.com"})
    html = c.get("/tests").get_data(as_text=True)
    assert 'name="size"' in html and 'name="secs"' in html and "Time per question" in html
    post(c, "/tests/start", {"kind": "quick", "size": "30", "secs": "15"})
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    assert len(a["items"]) == 30 and a["limit_sec"] == 30 * 15
    app.db["test_attempts"].delete_many({})
    post(c, "/tests/start", {"kind": "full", "size": "60", "secs": "30"})
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    assert len(a["items"]) == 60 and a["limit_sec"] == 60 * 30
    app.db["test_attempts"].delete_many({})
    post(c, "/tests/start", {"kind": "quick", "size": "7777", "secs": "5"})   # invalid -> 10 q, 60 s
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    assert len(a["items"]) == 10 and a["limit_sec"] == 600


def test_onboarding_roles_today_and_resume(client):
    c, app = client
    signup(c)
    # no role yet: every page sends the user to the one-time welcome page
    r = c.get("/dashboard", follow_redirects=True)
    assert "Which job are you preparing for" in r.get_data(as_text=True) and "Search roles" in r.get_data(as_text=True)
    assert 'name="role" value="frontend-developer"' in r.get_data(as_text=True)
    post(c, "/welcome", {"role": "nope"}, token(c, "/welcome"))
    assert app.db["users"].find_one({"email": "u@x.com"})["role"] is None
    r = post(c, "/welcome", {"role": "frontend-developer"}, token(c, "/welcome"))
    assert app.db["users"].find_one({"email": "u@x.com"})["role"] == "frontend-developer"
    html = c.get("/dashboard").get_data(as_text=True)
    assert "Welcome back, " in html and "Today's plan" in html and "Today's goal" in html and "Start your roadmap" in html
    # the welcome page is only for people without a role
    assert c.get("/welcome").status_code == 302
    # role list for changing role: search box, category chips, one row per role
    html = c.get("/roles").get_data(as_text=True)
    assert 'id="rlsearch"' in html and html.count('class="rl-row"') == 20 and "Continue" in html
    # video progress: save, resume, and finish
    u = app.db["users"].find_one({"email": "u@x.com"})
    first = sorted(app.db["topics"].find({"role": "frontend-developer"}), key=lambda x: x["order"])[0]
    app.db["topics"].update_one({"_id": first["_id"]}, {"$set": {"videos": [
        {"title": "Intro", "url": "https://www.youtube.com/watch?v=aircAruvnKk"}]}})
    t = app.db["topics"].find_one({"_id": first["_id"]})
    yt = svc.youtube_id(t["videos"][0]["url"])
    tok = token(c, f"/topic/{t['id']}")
    r = c.post(f"/topic/{t['id']}/progress", data={"_csrf": tok, "yt": yt, "seconds": "125", "duration": "600"})
    assert r.status_code == 204
    assert "Resuming from 2:05" in c.get(f"/topic/{t['id']}").get_data(as_text=True)
    assert f"start=125" in c.get(f"/topic/{t['id']}").get_data(as_text=True)
    html = c.get("/dashboard").get_data(as_text=True)
    assert "Pick up where you left off" in html and "resume at 2:05" in html
    assert c.post(f"/topic/{t['id']}/progress", data={"_csrf": tok, "yt": "BADBADBAD00", "seconds": "5", "duration": "9"}).status_code == 400
    assert c.post(f"/topic/{t['id']}/progress", data={"_csrf": tok, "yt": yt, "seconds": "x", "duration": "9"}).status_code == 400
    c.post(f"/topic/{t['id']}/progress", data={"_csrf": tok, "yt": yt, "seconds": "598", "duration": "600"})
    html = c.get(f"/topic/{t['id']}").get_data(as_text=True)
    assert "Resuming from" not in html and "You watched this video" in html
    assert app.db["users"].find_one({"_id": u["_id"]})["activity_days"]
    # timed test page: one question at a time with a shrinking line
    post(c, "/tests/start", {"kind": "quick", "size": "10", "secs": "15"})
    a = app.db["test_attempts"].find_one({"user_id": u["_id"]})
    html = c.get(f"/tests/{a['_id']}").get_data(as_text=True)
    assert html.count('class="qline"') == len(a["items"]) and "PER=15" in html and "data-finish" in html


def test_signup_email_verification(client):
    c, app = client
    r, otp = signup_start(c, "new@x.com")
    assert "Verify your email" in r.get_data(as_text=True)
    assert app.db["users"].find_one({"email": "new@x.com"}) is None      # no account yet
    assert c.get("/dashboard").status_code == 302                         # not logged in
    bad = "000000" if otp != "000000" else "111111"
    assert "Wrong OTP" in post(c, "/verify", {"otp": bad}, token(c, "/verify")).get_data(as_text=True)
    assert app.db["users"].find_one({"email": "new@x.com"}) is None
    r = post(c, "/verify", {"otp": otp}, token(c, "/verify"))
    assert "Which job are you preparing for" in r.get_data(as_text=True)
    u = app.db["users"].find_one({"email": "new@x.com"})
    assert u and u["email_verified"] is True
    assert app.db["signups"].count_documents({}) == 0


def test_signup_otp_lockout_and_open_verify(client):
    c, app = client
    assert "Please sign up first" in c.get("/verify", follow_redirects=True).get_data(as_text=True)
    _, otp = signup_start(c, "a@x.com")
    bad = "000000" if otp != "000000" else "111111"
    for _ in range(5):
        post(c, "/verify", {"otp": bad}, token(c, "/verify"))
    r = post(c, "/verify", {"otp": otp}, token(c, "/verify"))             # right OTP, but locked out
    assert "expired or too many" in r.get_data(as_text=True)
    assert app.db["users"].find_one({"email": "a@x.com"}) is None


def test_signup_double_click_sends_one_mail(client):
    import app.reset as rs
    c, app = client
    sent, orig = [], rs.send_mail
    rs.send_mail = lambda to, subj, body, html=None: sent.append((subj, html))
    try:
        for _ in range(4):
            post(c, "/register", {"name": "<b>x</b>", "email": "d@x.com", "password": "password1"}, token(c, "/register"))
    finally:
        rs.send_mail = orig
    assert len(sent) == 1
    assert "Freepare" in sent[0][0] and "<b>x</b>" not in sent[0][1] and "&lt;b&gt;" in sent[0][1]
