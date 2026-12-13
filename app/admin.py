"""Admin panel: overview, users, content (videos/topics), questions, reports, backup."""
import json
import os
import secrets
from datetime import date, datetime, timedelta, timezone

from flask import (Response, abort, flash, g, redirect, render_template, request,
                   send_file, url_for)
from werkzeug.security import generate_password_hash

from . import services as svc

PER_PAGE = 25


def register(app, db, admin_required, role_topics):
    from functools import wraps

    def owner_required(fn):
        """Only the host (the person whose email is ADMIN_EMAIL in .env)."""
        @wraps(fn)
        @admin_required
        def wrapper(*a, **kw):
            if not g.user.get("is_owner"):
                abort(403, "Only the host can do this.")
            return fn(*a, **kw)
        return wrapper

    names = lambda: {r["slug"]: r["name"] for r in db["job_roles"].find()}

    @app.context_processor
    def admin_ctx():
        u = g.get("user")
        if u and u.get("is_admin"):
            return {"open_reports": db["reports"].count_documents({"status": "open"})}
        return {}

    def paginate(items, page):
        pages = max(1, -(-len(items) // PER_PAGE))
        page = min(max(page, 1), pages)
        return items[(page - 1) * PER_PAGE: page * PER_PAGE], page, pages

    def page_arg():
        try:
            return int(request.args.get("page", 1))
        except ValueError:
            return 1

    # ---------- overview ----------
    @app.route("/admin")
    @admin_required
    def admin():
        users = db["users"].find()
        today = date.today().isoformat()
        week = (date.today() - timedelta(days=7)).isoformat()
        attempts = db["test_attempts"].find({"status": "done"})
        topics = db["topics"].find()
        qcount = {}
        for q in db["mock_questions"].find():
            qcount[q["role"]] = qcount.get(q["role"], 0) + 1
        nm = names()
        per_role = {}
        for u in users:
            if u.get("role"):
                per_role[u["role"]] = per_role.get(u["role"], 0) + 1
        role_bars = sorted(((nm.get(k, k), v) for k, v in per_role.items()), key=lambda x: -x[1])
        coverage = []
        for r in sorted(db["job_roles"].find({"ready": True}), key=lambda r: r["name"]):
            ts = [t for t in topics if t["role"] == r["slug"]]
            qs = {q["topic_id"] for q in db["mock_questions"].find({"role": r["slug"]})}
            coverage.append({"slug": r["slug"], "name": r["name"], "topics": len(ts),
                             "videos": sum(bool(t.get("videos")) for t in ts),
                             "questions": qcount.get(r["slug"], 0),
                             "no_q": sum(t["id"] not in qs for t in ts)})
        stats = {"users": len(users),
                 "new7": sum((u.get("created") or "")[:10] >= week for u in users),
                 "today": sum(u.get("last_active") == today for u in users),
                 "active7": sum((u.get("last_active") or "") >= week for u in users),
                 "tests": len(attempts),
                 "avg": round(sum(a["percent"] for a in attempts) / len(attempts)) if attempts else None,
                 "done": db["user_progress"].count_documents({}),
                 "questions": sum(qcount.values()),
                 "videos": sum(bool(t.get("videos")) for t in topics), "topics": len(topics)}
        recent_users = sorted(users, key=lambda u: u.get("created") or "", reverse=True)[:5]
        reports = db["reports"].find({"status": "open"}, sort=[("created", -1)], limit=5)
        return render_template("admin/overview.html", s=stats, role_bars=role_bars, coverage=coverage,
                               recent_users=recent_users, reports=reports, nm=nm)

    # ---------- users ----------
    @app.route("/admin/users")
    @admin_required
    def admin_users():
        q = request.args.get("q", "").strip().lower()
        users = sorted(db["users"].find(), key=lambda u: u.get("created") or "", reverse=True)
        if q:
            users = [u for u in users if q in u["name"].lower() or q in u["email"]]
        total = len(users)
        rows, page, pages = paginate(users, page_arg())
        return render_template("admin/users.html", users=rows, q=q, page=page, pages=pages, total=total, nm=names(),
                               owner_email=os.environ.get("ADMIN_EMAIL", "").strip().lower())

    @app.route("/admin/users/<uid>/<action>", methods=["POST"])
    @admin_required
    def admin_user_action(uid, action):
        u = db["users"].find_one({"_id": uid})
        if not u:
            abort(404)
        me = u["_id"] == g.user["_id"]
        owner_email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        target_is_owner = bool(owner_email) and u["email"] == owner_email
        if action in ("make_admin", "remove_admin", "reset", "set_password") and not g.user.get("is_owner"):
            abort(403, "Only the host can make or remove admins and reset passwords.")
        if target_is_owner and not me:
            flash("The host account cannot be changed by others.", "error")
        elif action == "block" and not me:
            db["users"].update_one({"_id": uid}, {"$set": {"blocked": True}})
            flash(f"{u['name']} is blocked.", "ok")
        elif action == "delete" and not me:
            for col in ("user_progress", "test_attempts", "reports"):
                db[col].delete_many({"user_id": uid})
            db["users"].delete_many({"_id": uid})
            flash(f"{u['name']} and all their data were deleted.", "ok")
        elif action == "unblock":
            db["users"].update_one({"_id": uid}, {"$set": {"blocked": False}})
            flash(f"{u['name']} is unblocked.", "ok")
        elif action == "reset":
            temp = secrets.token_urlsafe(8)
            db["users"].update_one({"_id": uid}, {"$set": {"password_hash": generate_password_hash(temp)}})
            flash(f"Temporary password for {u['email']}: {temp}  (shown once; ask the user to change it in Profile)", "ok")
        elif action == "set_password":
            pw = request.form.get("password", "")
            if len(pw) < 8:
                flash("Password must be 8+ characters.", "error")
            else:
                db["users"].update_one({"_id": uid}, {"$set": {"password_hash": generate_password_hash(pw)}})
                flash(f"Password for {u['email']} was changed.", "ok")
        elif action == "make_admin":
            db["users"].update_one({"_id": uid}, {"$set": {"is_admin": True}})
            flash(f"{u['name']} is now an admin.", "ok")
        elif action == "remove_admin" and not me:
            db["users"].update_one({"_id": uid}, {"$set": {"is_admin": False}})
            flash(f"{u['name']} is no longer an admin.", "ok")
        else:
            flash("You cannot do that to your own account.", "error")
        return redirect(request.referrer or url_for("admin_users"))

    # ---------- content: videos and topic text ----------
    @app.route("/admin/content", methods=["GET", "POST"])
    @admin_required
    def admin_content():
        slug = request.values.get("role") or g.user.get("role") or "frontend-developer"
        if request.method == "POST":
            action = request.form.get("action")
            t = db["topics"].find_one({"role": slug, "id": request.form.get("topic_id")})
            if not t:
                abort(404)
            if action == "video":
                url = request.form.get("url", "").strip()
                if svc.youtube_id(url):
                    vids = list(t.get("videos", [])) + [{"title": request.form.get("title", "").strip() or "Video", "url": url}]
                    db["topics"].update_one({"_id": t["_id"]}, {"$set": {"videos": vids}})
                    flash("Video added.", "ok")
                else:
                    flash("Paste a valid YouTube link.", "error")
            elif action == "remove_video":
                vids = list(t.get("videos", []))
                try:
                    vids.pop(int(request.form.get("index", -1)))
                    db["topics"].update_one({"_id": t["_id"]}, {"$set": {"videos": vids}})
                    flash("Video removed.", "ok")
                except (ValueError, IndexError):
                    flash("Video not found.", "error")
            elif action == "edit_topic":
                title = request.form.get("title", "").strip()
                desc = request.form.get("description", "").strip()
                if 1 <= len(title) <= 80 and len(desc) <= 400:
                    db["topics"].update_one({"_id": t["_id"]}, {"$set": {"title": title, "description": desc, "edited": True}})
                    flash("Topic updated.", "ok")
                else:
                    flash("Title is required (max 80) and description max 400 characters.", "error")
            return redirect(url_for("admin_content", role=slug) + f"#t-{t['id']}")
        roles = sorted(db["job_roles"].find({"ready": True}), key=lambda r: r["name"])
        topics = role_topics(slug)
        counts = {}
        for q in db["mock_questions"].find({"role": slug}):
            counts[q["topic_id"]] = counts.get(q["topic_id"], 0) + 1
        for t in topics:
            t["yt"] = [dict(v, yt=svc.youtube_id(v.get("url"))) for v in t.get("videos", [])]
        return render_template("admin/content.html", roles=roles, slug=slug, topics=topics, counts=counts,
                               ready=sum(bool(t.get("videos")) for t in topics))

    @app.route("/admin/content/videos/upload", methods=["POST"])
    @admin_required
    def admin_videos_upload():
        slug = request.form.get("role") or "frontend-developer"
        f = request.files.get("file")
        text = f.read().decode("utf-8-sig", "ignore") if f and f.filename else request.form.get("text", "")
        added, skipped, errors = svc.import_videos(db, text, slug)
        for e in errors:
            flash(e, "error")
        if errors:
            flash("Nothing was saved. Fix the rows above and try again.", "error")
        elif not added and not skipped:
            flash("No video links found. Fill the video_url column (or paste lines) and try again.", "error")
        else:
            flash(f"Added {added} video{'s' if added != 1 else ''}" + (f" ({skipped} already existed)." if skipped else "."), "ok")
        return redirect(url_for("admin_content", role=slug))

    @app.route("/admin/content/videos/template.csv")
    @admin_required
    def admin_videos_template():
        """One row per topic (existing videos included, so it doubles as a backup). Fill video_url and upload."""
        import csv
        import io
        slug = request.args.get("role") or "frontend-developer"
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(svc.VIDEO_COLUMNS)
        for t in role_topics(slug):
            vids = t.get("videos") or [{"title": "", "url": ""}]
            for v in vids:
                w.writerow([slug, t["id"], t["title"], v.get("title", ""), v.get("url", "")])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=videos_{slug}.csv"})

    # ---------- questions ----------
    def topic_choices():
        out = []
        nm = names()
        for r in sorted(db["job_roles"].find({"ready": True}), key=lambda r: r["name"]):
            out.append((nm[r["slug"]], r["slug"], role_topics(r["slug"])))
        return out

    @app.route("/admin/questions")
    @admin_required
    def admin_questions():
        role = request.args.get("role", "")
        topic = request.args.get("topic", "")
        q = request.args.get("q", "").strip().lower()
        flag = request.args.get("flag", "")
        stats = svc.question_stats(db)
        reported = {}
        for r in db["reports"].find({"status": "open", "kind": "question"}):
            reported[r["qid"]] = reported.get(r["qid"], 0) + 1
        flt = {"role": role} if role else {}
        items = db["mock_questions"].find(flt)
        if topic:
            items = [x for x in items if x["topic_id"] == topic]
        if q:
            items = [x for x in items if q in x["question"].lower()]
        rows = []
        for x in items:
            c, n = stats.get(x["_id"], [0, 0])
            x["tries"], x["acc"] = n, (round(100 * c / n) if n else None)
            x["reports"] = reported.get(x["_id"], 0)
            if flag == "reported" and not x["reports"]:
                continue
            if flag == "hard" and not (n >= 3 and x["acc"] < 50):
                continue
            rows.append(x)
        rows.sort(key=lambda x: (x["role"], x["topic_id"], x["question"]))
        total = len(rows)
        if flag == "hard":
            rows.sort(key=lambda x: x["acc"])
        rows, page, pages = paginate(rows, page_arg())
        roles = sorted(db["job_roles"].find({"ready": True}), key=lambda r: r["name"])
        topics = role_topics(role) if role else []
        return render_template("admin/questions.html", rows=rows, roles=roles, topics=topics, role=role, topic=topic,
                               q=q, flag=flag, page=page, pages=pages, total=total, nm=names(),
                               bank=db["mock_questions"].count_documents({}), columns=svc.CSV_COLUMNS)

    @app.route("/admin/questions/upload", methods=["POST"])
    @admin_required
    def admin_question_upload():
        f = request.files.get("file")
        if not f:
            flash("Choose a CSV file.", "error")
            return redirect(url_for("admin_questions"))
        try:
            text = f.read().decode("utf-8-sig")
        except UnicodeDecodeError:
            flash("File must be UTF-8 CSV.", "error")
            return redirect(url_for("admin_questions"))
        n, errors = svc.import_questions(db, text)
        if errors:
            for e in errors[:15]:
                flash(e, "error")
            flash("Nothing was imported. Fix the rows above and upload again.", "error")
        else:
            flash(f"Imported {n} questions.", "ok")
        return redirect(url_for("admin_questions"))

    @app.route("/admin/questions/sample.csv")
    @admin_required
    def admin_sample():
        return send_file(os.path.join(app.root_path, "..", "data", "questions_sample.csv"),
                         as_attachment=True, download_name="questions_sample.csv")

    def read_question_form(existing=None):
        """Return (doc, error)."""
        choice = request.form.get("topic", "")
        role, _, tid = choice.partition("|")
        if not db["topics"].find_one({"role": role, "id": tid}):
            return None, "Pick a topic."
        text = request.form.get("question", "").strip()
        opts = [request.form.get(f"opt{i}", "").strip() for i in range(1, 5)]
        if not text or not all(opts):
            return None, "Question and all 4 options are required."
        if len({o.lower() for o in opts}) < 4:
            return None, "Options must be different."
        try:
            correct = int(request.form.get("correct", ""))
            assert 1 <= correct <= 4
        except (ValueError, AssertionError):
            return None, "Choose the correct option."
        dup = [x for x in db["mock_questions"].find({"role": role})
               if x["question"].strip().lower() == text.lower() and x["_id"] != (existing or {}).get("_id")]
        if dup:
            return None, "This question already exists for that role."
        return {"role": role, "topic_id": tid, "question": text,
                "options": [{"id": f"o{i}", "text": o} for i, o in enumerate(opts, 1)],
                "correct_id": f"o{correct}", "explanation": request.form.get("explanation", "").strip()}, None

    @app.route("/admin/questions/new", methods=["GET", "POST"])
    @app.route("/admin/questions/<qid>/edit", methods=["GET", "POST"])
    @admin_required
    def admin_question_edit(qid=None):
        q = db["mock_questions"].find_one({"_id": qid}) if qid else None
        if qid and not q:
            abort(404)
        if request.method == "POST":
            doc, err = read_question_form(q)
            if err:
                flash(err, "error")
            elif q:
                db["mock_questions"].update_one({"_id": qid}, {"$set": doc})
                flash("Question updated.", "ok")
                return redirect(url_for("admin_questions", role=doc["role"]))
            else:
                db["mock_questions"].insert_one(doc)
                flash("Question added.", "ok")
                return redirect(url_for("admin_questions", role=doc["role"]))
        return render_template("admin/question_form.html", q=q, choices=topic_choices(),
                               selected=request.values.get("topic") or (f"{q['role']}|{q['topic_id']}" if q else ""))

    @app.route("/admin/questions/<qid>/delete", methods=["POST"])
    @admin_required
    def admin_question_delete(qid):
        if db["mock_questions"].find_one({"_id": qid}):
            db["mock_questions"].delete_many({"_id": qid})
            flash("Question deleted.", "ok")
        return redirect(request.referrer or url_for("admin_questions"))

    # ---------- reports ----------
    @app.route("/admin/reports")
    @admin_required
    def admin_reports():
        status = request.args.get("status", "open")
        flt = {} if status == "all" else {"status": status}
        rows = db["reports"].find(flt, sort=[("created", -1)])
        live = {x["_id"] for x in db["mock_questions"].find()}
        rows, page, pages = paginate(rows, page_arg())
        return render_template("admin/reports.html", rows=rows, status=status, live=live, page=page, pages=pages,
                               nm=names(), counts={s: db["reports"].count_documents({"status": s}) for s in ("open", "resolved")})

    @app.route("/admin/reports/<rid>/<action>", methods=["POST"])
    @admin_required
    def admin_report_action(rid, action):
        if not db["reports"].find_one({"_id": rid}):
            abort(404)
        if action == "resolve":
            db["reports"].update_one({"_id": rid}, {"$set": {"status": "resolved"}})
        elif action == "reopen":
            db["reports"].update_one({"_id": rid}, {"$set": {"status": "open"}})
        elif action == "delete":
            db["reports"].delete_many({"_id": rid})
        return redirect(request.referrer or url_for("admin_reports"))

    # ---------- backup ----------
    COLLECTIONS = ["users", "job_roles", "topics", "user_progress", "mock_questions", "test_attempts", "reports"]

    @app.route("/admin/backup")
    @owner_required
    def admin_backup():
        return render_template("admin/backup.html", counts={c: db[c].count_documents({}) for c in COLLECTIONS})

    @app.route("/admin/backup.json")
    @owner_required
    def admin_backup_json():
        data = {"exported": datetime.now(timezone.utc).isoformat(), "collections": {}}
        for c in COLLECTIONS:
            docs = db[c].find()
            if c == "users":
                docs = [{k: v for k, v in d.items() if k != "password_hash"} for d in docs]
            data["collections"][c] = docs
        name = f"zerotohero-backup-{date.today().isoformat()}.json"
        return Response(json.dumps(data, indent=1, default=str), mimetype="application/json",
                        headers={"Content-Disposition": f"attachment; filename={name}"})
