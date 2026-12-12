"""Career tools: ATS score checker, JD matcher, Interview (coming soon) + admin ATS data page."""
import csv
import io
import os
from datetime import datetime, timezone

from flask import Response, flash, g, redirect, render_template, request, url_for

from . import ats

KW_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "ats", "role_keywords.csv")


def register(app, db, login_required, admin_required):
    app.config.setdefault("MAX_CONTENT_LENGTH", 64 * 1024 * 1024)

    def roles():
        return [r for r in db["job_roles"].find() if r.get("ready")]

    def seed_keywords():
        if db["ats_keywords"].count_documents({}) or not os.path.exists(KW_FILE):
            return
        valid = {r["slug"] for r in db["job_roles"].find()}
        with open(KW_FILE, "rb") as f:
            rows = ats.parse_keywords_csv(f.read(), valid)
        with db.batch():
            db["ats_keywords"].insert_many(rows)

    seed_keywords()

    def kws(role):
        return db["ats_keywords"].find({"role": role})

    def bench(role):
        b = db["ats_benchmark"].find_one({"role": role})
        return b["median"] if b else None

    def get_resume():
        f = request.files.get("resume")
        if f and f.filename:
            return ats.extract_text(f.filename, f.read(ats.MAX_UPLOAD + 1))
        return (request.form.get("resume_text") or "").strip()

    def pick_role():
        slug = request.form.get("role") or request.args.get("role") or g.user.get("role")
        valid = {r["slug"] for r in roles()}
        return slug if slug in valid else (g.user.get("role") if g.user.get("role") in valid else None)

    def save_check(kind, role, score):
        db["ats_checks"].insert_one({"user_id": g.user["_id"], "kind": kind, "role": role, "score": score,
                                     "created": datetime.now(timezone.utc).isoformat()})

    def history(kind):
        rows = db["ats_checks"].find({"user_id": g.user["_id"], "kind": kind}, sort=[("created", -1)], limit=5)
        return rows

    def tool(kind, tpl):
        role = pick_role()
        result, text = None, ""
        if request.method == "POST":
            try:
                text = get_resume()
                jd = (request.form.get("jd") or "").strip()
                if len(text) < 80:
                    raise ValueError("Resume text is too short or could not be read. Paste your resume text instead.")
                if role is None:
                    raise ValueError("Choose a role.")
                k = kws(role)
                if kind == "ats":
                    result = ats.score_resume(text, k, bench(role))
                    save_check("ats", role, result["score"])
                else:
                    if len(jd) < 80:
                        raise ValueError("Paste the full job description (at least a few lines).")
                    result = ats.jd_match(text, jd, k)
                    save_check("jd", role, result["percent"])
            except ValueError as e:
                flash(str(e), "error")
        return render_template(tpl, result=result, roles=roles(), role=role, history=history(kind),
                               names={r["slug"]: r["name"] for r in db["job_roles"].find()})

    @app.route("/ats", methods=["GET", "POST"])
    @login_required
    def ats_check():
        return tool("ats", "ats.html")

    @app.route("/jd", methods=["GET", "POST"])
    @login_required
    def jd_match():
        return tool("jd", "jd.html")

    @app.route("/interview")
    @login_required
    def interview():
        return render_template("interview.html")

    # ---------- admin ----------
    def summary():
        rs = {r["slug"]: r["name"] for r in db["job_roles"].find()}
        cnt = {}
        for k in db["ats_keywords"].find():
            cnt[k["role"]] = cnt.get(k["role"], 0) + 1
        b = {x["role"]: x for x in db["ats_benchmark"].find()}
        return [{"slug": s, "name": n, "kw": cnt.get(s, 0), "bench": b.get(s)} for s, n in rs.items()]

    @app.route("/admin/ats")
    @admin_required
    def admin_ats():
        return render_template("admin/ats.html", rows=summary(),
                               checks=db["ats_checks"].count_documents({}))

    @app.route("/admin/ats/keywords", methods=["POST"])
    @admin_required
    def admin_ats_keywords():
        f = request.files.get("file")
        try:
            if not f or not f.filename:
                raise ValueError("Choose a CSV file.")
            rows = ats.parse_keywords_csv(f.read(), {r["slug"] for r in db["job_roles"].find()})
            with db.batch():
                for role in {r["role"] for r in rows}:
                    db["ats_keywords"].delete_many({"role": role})
                db["ats_keywords"].insert_many(rows)
            flash(f"Saved {len(rows)} keywords for {len({r['role'] for r in rows})} roles.", "ok")
        except ValueError as e:
            flash(str(e), "error")
        return redirect(url_for("admin_ats"))

    @app.route("/admin/ats/resumes", methods=["POST"])
    @admin_required
    def admin_ats_resumes():
        f = request.files.get("file")
        try:
            if not f or not f.filename:
                raise ValueError("Choose a .zip or .csv file.")
            valid = {r["slug"] for r in db["job_roles"].find()}
            raw = f.read()
            if f.filename.lower().endswith(".zip"):
                texts, skipped = ats.read_resume_zip(raw, valid)
            elif f.filename.lower().endswith(".csv"):
                texts, skipped = {}, 0
                for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "ignore"))):
                    role = (r.get("role") or "").strip().lower()
                    if role in valid and (r.get("text") or "").strip():
                        texts.setdefault(role, []).append(r["text"])
                    else:
                        skipped += 1
            else:
                raise ValueError("Only .zip or .csv is allowed.")
            by_role = {r: kws(r) for r in texts}
            res = ats.build_benchmark(texts, by_role)
            if not res:
                raise ValueError("No usable resumes found. Name files like 'role-slug__name.pdf'.")
            with db.batch():
                for role, v in res.items():
                    db["ats_benchmark"].update_one({"role": role}, {"$set": v}, upsert=True)
            flash(f"Learned from {sum(v['n'] for v in res.values())} resumes across {len(res)} roles"
                  f"{f' ({skipped} skipped)' if skipped else ''}.", "ok")
        except Exception as e:
            flash(str(e) if isinstance(e, ValueError) else "Could not read this file.", "error")
        return redirect(url_for("admin_ats"))

    @app.route("/admin/ats/keywords.csv")
    @admin_required
    def admin_ats_download():
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow(["role", "keyword", "weight", "aliases"])
        for k in db["ats_keywords"].find(sort=[("role", 1)]):
            w.writerow([k["role"], k["keyword"], k.get("weight", 1), "|".join(k.get("aliases") or [])])
        return Response(out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=role_keywords.csv"})
