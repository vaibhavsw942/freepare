import os
import secrets
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from . import services as svc
from .db import connect


def create_app(config=None):
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-only-change-me")
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config.update(config or {})
    db = connect(app)
    app.db = db
    with db.batch():
        svc.seed_if_changed(db)

    # ---------- helpers ----------
    @app.before_request
    def load_user():
        g.user = db["users"].find_one({"_id": session["uid"]}) if "uid" in session else None
        if request.method == "POST" and not app.config.get("TESTING_NO_CSRF"):
            if not secrets.compare_digest(request.form.get("_csrf", ""), session.get("_csrf", "x")):
                abort(400, "Bad form token. Reload the page and try again.")
        if g.user:
            owner_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
            g.user["is_owner"] = bool(owner_email) and g.user["email"] == owner_email
            if g.user["is_owner"] and not g.user.get("is_admin"):   # the host is always an admin
                db["users"].update_one({"_id": g.user["_id"]}, {"$set": {"is_admin": True}})
                g.user["is_admin"] = True
        if g.user and g.user.get("blocked"):
            session.clear()
            g.user = None
            flash("Your account is blocked. Please contact the admin.", "error")

    app.jinja_env.filters["initials"] = svc.initials
    app.jinja_env.filters["mmss"] = svc.fmt_time

    @app.context_processor
    def inject():
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_hex(16)
        return {"csrf_token": session["_csrf"], "me": g.get("user")}

    def login_required(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            if not g.user:
                return redirect(url_for("login"))
            return fn(*a, **kw)
        return wrapper

    def role_required(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if not g.user.get("role"):
                return redirect(url_for("welcome"))
            return fn(*a, **kw)
        return wrapper

    def admin_required(fn):
        @wraps(fn)
        @login_required
        def wrapper(*a, **kw):
            if not g.user.get("is_admin"):
                abort(403)
            return fn(*a, **kw)
        return wrapper

    def role_topics(slug):
        return sorted(db["topics"].find({"role": slug}), key=lambda t: t["order"])

    def done_set(uid, slug):
        return {p["topic_id"] for p in db["user_progress"].find({"user_id": uid, "role": slug})}

    def states_for(topics, done):
        """Topic states for the current user. Host and admins see no locks: every topic is open."""
        states = svc.topic_states(topics, done)
        if g.user and g.user.get("is_admin"):
            return {tid: ("done" if tid in done else "open") for tid in states}
        return states

    # ---------- auth ----------
    @app.route("/")
    def home():
        if g.user:
            return redirect(url_for("dashboard"))
        return render_template("home.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            pw = request.form.get("password", "")
            if not name or "@" not in email or len(pw) < 8:
                flash("Enter your name, a valid email and a password of 8+ characters.", "error")
            elif db["users"].find_one({"email": email}):
                flash("This email is already registered. Please log in.", "error")
            else:
                admin = email == os.environ.get("ADMIN_EMAIL", "").strip().lower() and bool(email)
                uid = db["users"].insert_one({"name": name, "email": email, "password_hash": generate_password_hash(pw),
                                              "role": None, "xp": 0, "streak": 0, "last_active": None,
                                              "is_admin": admin, "created": datetime.now(timezone.utc).isoformat()})
                session.clear()
                session["uid"] = uid
                return redirect(url_for("welcome"))
        return render_template("auth.html", mode="register")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            key = f"{email}|{request.remote_addr}"
            now = datetime.now(timezone.utc)
            rec = db["login_fails"].find_one({"key": key})
            if rec and rec.get("until") and rec["until"] > now.isoformat():
                mins = max(1, int((datetime.fromisoformat(rec["until"]) - now).total_seconds() // 60) + 1)
                flash(f"Too many wrong attempts. Try again in {mins} min, or use Forgot password.", "error")
                return render_template("auth.html", mode="login")
            u = db["users"].find_one({"email": email})
            if u and u.get("blocked"):
                flash("Your account is blocked. Please contact the admin.", "error")
            elif u and check_password_hash(u["password_hash"], request.form.get("password", "")):
                db["login_fails"].delete_many({"key": key})
                session.clear()
                session["uid"] = u["_id"]
                return redirect(url_for("dashboard"))
            else:
                fresh = rec and rec.get("first") and rec["first"] > (now - timedelta(minutes=svc.LOGIN_WINDOW_MIN)).isoformat()
                count = (rec["count"] if fresh else 0) + 1
                upd = {"count": count, "first": rec["first"] if fresh else now.isoformat(), "until": None}
                if count >= svc.LOGIN_MAX_FAILS:
                    upd["until"] = (now + timedelta(minutes=svc.LOGIN_WINDOW_MIN)).isoformat()
                    upd["count"] = 0
                    upd["first"] = None
                db["login_fails"].update_one({"key": key}, {"$set": upd}, upsert=True)
            flash("Wrong email or password.", "error")
        return render_template("auth.html", mode="login")

    @app.route("/logout", methods=["POST"])
    def logout():
        session.clear()
        return redirect(url_for("home"))

    # ---------- role choice ----------
    def role_cards():
        """All roles with topic counts, for the welcome and role pages."""
        counts = {}
        for t in db["topics"].find():
            counts[t["role"]] = counts.get(t["role"], 0) + 1
        out = []
        for i, r in enumerate(sorted(db["job_roles"].find(), key=lambda r: (not r["ready"], r["category"], r["name"]))):
            out.append(dict(r, topics=counts.get(r["slug"], 0), shade=i % 6 + 1))
        return out

    def choose_role(slug, back):
        r = db["job_roles"].find_one({"slug": slug})
        if not r or not r["ready"]:
            flash("This roadmap is coming soon.", "error")
            return redirect(url_for(back))
        db["users"].update_one({"_id": g.user["_id"]}, {"$set": {"role": slug}})
        return redirect(url_for("dashboard"))

    @app.route("/welcome", methods=["GET", "POST"])
    @login_required
    def welcome():
        """First page after sign-up: shown only until the user has picked a role."""
        if g.user.get("role"):
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            return choose_role(request.form.get("role", ""), "welcome")
        return render_template("welcome.html", roles=role_cards())

    @app.route("/roles")
    @login_required
    def roles():
        cards = role_cards()
        cats = []
        for r in cards:
            if r["category"] not in cats:
                cats.append(r["category"])
        return render_template("roles.html", roles=cards, cats=cats)

    @app.route("/roles/<slug>/select", methods=["POST"])
    @login_required
    def select_role(slug):
        r = db["job_roles"].find_one({"slug": slug})
        if not r or not r["ready"]:
            flash("This roadmap is coming soon.", "error")
            return redirect(url_for("roles"))
        db["users"].update_one({"_id": g.user["_id"]}, {"$set": {"role": slug}})
        return redirect(url_for("roadmap"))

    # ---------- roadmap ----------
    @app.route("/roadmap")
    @role_required
    def roadmap():
        slug = g.user["role"]
        role = db["job_roles"].find_one({"slug": slug})
        topics = role_topics(slug)
        done = done_set(g.user["_id"], slug)
        states = states_for(topics, done)
        stages = [{"stage": s, "topics": [dict(t, state=states[t["id"]]) for t in topics if t["stage"] == s["number"]]}
                  for s in role["stages"]]
        pct = round(100 * len(done) / len(topics)) if topics else 0
        return render_template("roadmap.html", role=role, stages=stages, pct=pct, done=len(done), total=len(topics))

    @app.route("/topic/<tid>")
    @role_required
    def topic(tid):
        slug = g.user["role"]
        topics = role_topics(slug)
        t = next((x for x in topics if x["id"] == tid), None)
        if not t:
            abort(404)
        states = states_for(topics, done_set(g.user["_id"], slug))
        if states[tid] == "locked":
            flash("Finish the earlier topic first to unlock this one.", "error")
            return redirect(url_for("roadmap"))
        vids = [{"title": v.get("title", "Video"), "yt": svc.youtube_id(v.get("url"))} for v in t.get("videos", [])]
        vids = [v for v in vids if v["yt"]]
        saved = {p["yt"]: p for p in db["video_progress"].find({"user_id": g.user["_id"], "topic_id": tid})}
        for v in vids:
            p = saved.get(v["yt"])
            v["start"] = int(p["seconds"]) if p and not p.get("done") else 0
            v["watched"] = bool(p and p.get("done"))
        return render_template("topic.html", t=t, videos=vids, state=states[tid])

    @app.route("/topic/<tid>/progress", methods=["POST"])
    @role_required
    def video_progress(tid):
        """Called by the topic page every few seconds while a video plays, so the user can resume later."""
        slug = g.user["role"]
        t = next((x for x in role_topics(slug) if x["id"] == tid), None)
        if not t:
            abort(404)
        yt = request.form.get("yt", "")
        if yt not in {svc.youtube_id(v.get("url")) for v in t.get("videos", [])}:
            abort(400)
        try:
            seconds = float(request.form.get("seconds", 0))
            duration = float(request.form.get("duration", 0))
        except ValueError:
            abort(400)
        svc.save_video_progress(db, g.user, slug, tid, yt, seconds, duration)
        return "", 204

    @app.route("/topic/<tid>/complete", methods=["POST"])
    @role_required
    def complete(tid):
        slug = g.user["role"]
        topics = role_topics(slug)
        if not any(x["id"] == tid for x in topics):
            abort(404)
        states = states_for(topics, done_set(g.user["_id"], slug))
        if states[tid] == "open":
            db["user_progress"].insert_one({"user_id": g.user["_id"], "role": slug, "topic_id": tid,
                                            "completed_at": datetime.now(timezone.utc).isoformat(),
                                            "day": date.today().isoformat()})
            svc.touch_activity(db, g.user, xp=svc.XP_TOPIC)
            flash(f"Topic complete! +{svc.XP_TOPIC} XP", "ok")
        return redirect(url_for("roadmap"))

    # ---------- mock tests ----------
    @app.route("/tests")
    @role_required
    def tests():
        slug = g.user["role"]
        qs = db["mock_questions"].find({"role": slug})
        per_topic = {}
        for q in qs:
            per_topic[q["topic_id"]] = per_topic.get(q["topic_id"], 0) + 1
        topics = [dict(t, count=per_topic.get(t["id"], 0)) for t in role_topics(slug)]
        recent = sorted(db["test_attempts"].find({"user_id": g.user["_id"], "status": "done"}),
                        key=lambda a: a["finished"], reverse=True)[:5]
        return render_template("tests.html", total=len(qs), topics=topics, recent=recent,
                               sizes=svc.SIZE_CHOICES, secs=svc.SECONDS_CHOICES, presets=svc.FULL_PRESETS,
                               default_secs=svc.SECONDS_PER_QUESTION)

    @app.route("/tests/start", methods=["POST"])
    @role_required
    def start_test():
        slug = g.user["role"]
        kind = request.form.get("kind", "quick")
        tid = request.form.get("topic_id")
        size = svc.clean_size(request.form.get("size"))
        per_q = svc.clean_seconds(request.form.get("secs"))
        items = svc.build_test(db, slug, kind, tid, size)
        if not items:
            flash("No questions available for this test yet.", "error")
            return redirect(url_for("tests"))
        label = {"quick": "Quick Test", "topic": "Topic Test", "full": "Full Mock"}.get(kind, "Test")
        label = f"{label} ({len(items)} q, {per_q}s each)"
        started = datetime.now(timezone.utc)
        limit = len(items) * per_q
        aid = db["test_attempts"].insert_one({"user_id": g.user["_id"], "role": slug, "kind": kind, "label": label,
                                              "items": items, "status": "started", "limit_sec": limit, "per_q": per_q,
                                              "started": started.isoformat(),
                                              "deadline": (started + timedelta(seconds=limit)).isoformat()})
        return redirect(url_for("take_test", aid=aid))

    def own_attempt(aid):
        a = db["test_attempts"].find_one({"_id": aid})
        if not a or a["user_id"] != g.user["_id"]:
            abort(404)
        return a

    def seconds_left(a):
        """Seconds left on the clock; None if this attempt has no timer (older attempts)."""
        if not a.get("deadline"):
            return None
        return (datetime.fromisoformat(a["deadline"]) - datetime.now(timezone.utc)).total_seconds()

    def finish(a, answers, timed_out=False):
        correct = svc.grade(a["items"], answers)
        total = len(a["items"])
        db["test_attempts"].update_one({"_id": a["_id"]}, {"$set": {
            "items": a["items"], "status": "done", "correct": correct, "total": total, "timed_out": timed_out,
            "percent": round(100 * correct / total), "finished": datetime.now(timezone.utc).isoformat(),
            "day": date.today().isoformat()}})
        svc.touch_activity(db, g.user, xp=correct * 2)

    @app.route("/tests/<aid>")
    @role_required
    def take_test(aid):
        a = own_attempt(aid)
        if a["status"] == "done":
            return redirect(url_for("result", aid=aid))
        left = seconds_left(a)
        if left is not None and left < -svc.GRACE_SECONDS:  # time is over and nothing was submitted
            finish(a, {}, timed_out=True)
            return redirect(url_for("result", aid=aid))
        safe = [{"qid": i["qid"], "question": i["question"], "options": i["options"]} for i in a["items"]]
        per_q = a.get("per_q") or (a["limit_sec"] // len(a["items"]) if a.get("limit_sec") else 0)
        return render_template("take_test.html", a=a, items=safe, left=None if left is None else max(0, int(left)),
                               per_q=per_q if left is not None else 0)

    @app.route("/tests/<aid>/submit", methods=["POST"])
    @role_required
    def submit_test(aid):
        a = own_attempt(aid)
        if a["status"] != "done":
            left = seconds_left(a)
            if left is not None and left < -svc.GRACE_SECONDS:  # submitted too late: answers don't count
                finish(a, {}, timed_out=True)
            else:
                answers = {i["qid"]: request.form.get(f"q_{i['qid']}") for i in a["items"]}
                finish(a, answers, timed_out=left is not None and left < 0)
        return redirect(url_for("result", aid=aid))

    @app.route("/tests/<aid>/result")
    @role_required
    def result(aid):
        a = own_attempt(aid)
        if a["status"] != "done":
            return redirect(url_for("take_test", aid=aid))
        return render_template("result.html", a=a)

    # ---------- today (home for signed-in users) ----------
    @app.route("/dashboard")
    @role_required
    def dashboard():
        uid, slug = g.user["_id"], g.user["role"]
        today = date.today().isoformat()
        role = db["job_roles"].find_one({"slug": slug})
        topics = role_topics(slug)
        by_id = {t["id"]: t for t in topics}
        done = done_set(uid, slug)
        states = states_for(topics, done)
        next_topic = next((t for t in topics if states[t["id"]] == "open"), None)
        attempts = sorted(db["test_attempts"].find({"user_id": uid, "role": slug, "status": "done"}),
                          key=lambda a: a["finished"])
        chart = {"labels": [a["label"] for a in attempts][-10:], "scores": [a["percent"] for a in attempts][-10:]}
        stage_pct = []
        for s_ in role["stages"]:
            ts = [t for t in topics if t["stage"] == s_["number"]]
            stage_pct.append({"name": s_["name"], "pct": round(100 * sum(t["id"] in done for t in ts) / len(ts)) if ts else 0})
        weak = svc.weak_topics(db, uid, slug)

        # where to continue: the video the user stopped in last, otherwise the next open topic
        vp = sorted((p for p in db["video_progress"].find({"user_id": uid, "role": slug}) if p["topic_id"] in by_id),
                    key=lambda p: p["updated"], reverse=True)
        resume = None
        last = next((p for p in vp if not p.get("done") and p["seconds"] > 0 and p["topic_id"] not in done), None)
        if last:
            resume = {"topic": by_id[last["topic_id"]], "seconds": last["seconds"]}
        go = resume["topic"] if resume else next_topic

        watched_today = any(p.get("day") == today for p in vp) or any(
            p["role"] == slug and p.get("day") == today
            for p in db["user_progress"].find({"user_id": uid}))
        tested_today = any(a.get("day") == today for a in attempts)
        tasks = [
            {"label": "Check in and review your plan", "hint": "Done, you are here", "done": True, "href": None, "xp": None},
            {"label": "Watch a video lesson" if not go else f"Watch: {go['title']}", "hint": "Keeps your streak going",
             "done": watched_today, "href": url_for("topic", tid=go["id"]) if go else url_for("roadmap"), "primary": True},
            {"label": "Take a quick test", "hint": "10 questions, any topic", "done": tested_today,
             "href": url_for("tests"), "primary": False},
        ]
        tasks_done = sum(t["done"] for t in tasks)
        weak_go = by_id.get(weak[0]["topic_id"]) if weak else None
        return render_template("dashboard.html", role=role, done=len(done), total=len(topics),
                               pct=round(100 * len(done) / len(topics)) if topics else 0,
                               go=go, resume=resume, chart=chart, stage_pct=stage_pct, weak=weak, weak_go=weak_go,
                               recent=attempts[-5:][::-1], tasks=tasks, tasks_done=tasks_done,
                               tasks_pct=round(100 * tasks_done / len(tasks)), week=svc.week_strip(g.user),
                               go_stage=next((s_["name"] for s_ in role["stages"] if go and s_["number"] == go["stage"]), ""))

    # ---------- profile ----------
    @app.route("/profile")
    @login_required
    def profile():
        u = g.user
        done = db["test_attempts"].find({"user_id": u["_id"], "status": "done"})
        role = db["job_roles"].find_one({"slug": u["role"]}) if u.get("role") else None
        xp = u.get("xp", 0)
        stats = {"level": xp // 100 + 1, "to_next": 100 - xp % 100, "level_pct": xp % 100,
                 "topics": db["user_progress"].count_documents({"user_id": u["_id"]}),
                 "tests": len(done),
                 "avg": round(sum(a["percent"] for a in done) / len(done)) if done else None,
                 "best": max((a["percent"] for a in done), default=None),
                 "since": (u.get("created") or "")[:10]}
        return render_template("profile.html", role=role, stats=stats)

    @app.route("/profile/name", methods=["POST"])
    @login_required
    def profile_name():
        name = request.form.get("name", "").strip()
        if 1 <= len(name) <= 60:
            db["users"].update_one({"_id": g.user["_id"]}, {"$set": {"name": name}})
            flash("Name updated.", "ok")
        else:
            flash("Name must be 1 to 60 characters.", "error")
        return redirect(url_for("profile"))

    @app.route("/profile/password", methods=["POST"])
    @login_required
    def profile_password():
        old, new = request.form.get("old", ""), request.form.get("new", "")
        if not check_password_hash(g.user["password_hash"], old):
            flash("Current password is wrong.", "error")
        elif len(new) < 8:
            flash("New password must be 8+ characters.", "error")
        else:
            db["users"].update_one({"_id": g.user["_id"]}, {"$set": {"password_hash": generate_password_hash(new)}})
            flash("Password changed.", "ok")
        return redirect(url_for("profile"))

    # ---------- reports and feedback (user side) ----------
    def too_many_reports():
        return db["reports"].count_documents({"user_id": g.user["_id"], "status": "open"}) >= 15

    @app.route("/report", methods=["POST"])
    @role_required
    def report_question():
        a = db["test_attempts"].find_one({"_id": request.form.get("aid", "")})
        qid = request.form.get("qid", "")
        item = next((i for i in a["items"] if i["qid"] == qid), None) if a and a["user_id"] == g.user["_id"] else None
        if not item:
            abort(404)
        if db["reports"].find_one({"user_id": g.user["_id"], "qid": qid, "status": "open"}):
            flash("You already reported this question. Thanks!", "ok")
        elif too_many_reports():
            flash("You have many open reports. Please wait for the admin to review them.", "error")
        else:
            db["reports"].insert_one({"kind": "question", "user_id": g.user["_id"], "user_name": g.user["name"],
                                      "role": a["role"], "qid": qid, "question": item["question"],
                                      "text": request.form.get("reason", "Other")[:200], "status": "open",
                                      "created": datetime.now(timezone.utc).isoformat()})
            flash("Report sent. Thank you!", "ok")
        return redirect(url_for("result", aid=a["_id"]))

    @app.route("/feedback", methods=["GET", "POST"])
    @login_required
    def feedback():
        if request.method == "POST":
            text = request.form.get("text", "").strip()
            kind = request.form.get("kind", "feedback")
            if kind not in ("feedback", "bug", "idea"):
                kind = "feedback"
            if not 3 <= len(text) <= 1000:
                flash("Write between 3 and 1000 characters.", "error")
            elif too_many_reports():
                flash("You have many open reports. Please wait for the admin to review them.", "error")
            else:
                db["reports"].insert_one({"kind": kind, "user_id": g.user["_id"], "user_name": g.user["name"],
                                          "role": g.user.get("role"), "text": text, "status": "open",
                                          "created": datetime.now(timezone.utc).isoformat()})
                flash("Thanks! Your message reached the admin.", "ok")
                return redirect(url_for("feedback"))
        return render_template("feedback.html")

    from .admin import register as register_admin
    register_admin(app, db, admin_required, role_topics)
    from .icons import install as install_icons
    install_icons(app)
    from .reset import register as register_reset
    register_reset(app, db)
    from .career import register as register_career
    register_career(app, db, login_required, admin_required)

    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(400)
    def err(e):
        return render_template("error.html", e=e), e.code

    return app
