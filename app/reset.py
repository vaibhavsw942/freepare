"""Forgot / reset password by emailed 6-digit OTP. Sends via SMTP (e.g. Brevo); if SMTP is not
configured, the OTP is printed in the terminal (fine for local use)."""
import hashlib
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from flask import flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

TTL_MIN = 10
MAX_TRIES = 5


def _h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def send_mail(to, subject, body):
    host = os.environ.get("SMTP_HOST")
    if not host:
        print(f"\n[MAIL not configured] To: {to}\n{subject}\n{body}\n", flush=True)
        return False
    m = EmailMessage()
    m["From"] = os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER", "")
    m["To"], m["Subject"] = to, subject
    m.set_content(body)
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=15) as s:
        s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
        s.send_message(m)
    return True


def register(app, db):
    from flask import session
    now = lambda: datetime.now(timezone.utc)

    @app.route("/forgot", methods=["GET", "POST"])
    def forgot():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            u = db["users"].find_one({"email": email})
            cutoff = (now() - timedelta(minutes=10)).isoformat()
            recent = [r for r in db["password_resets"].find({"user_id": u["_id"]}) if r["created"] > cutoff] if u else []
            if u and not u.get("blocked") and len(recent) < 3:
                otp = f"{secrets.randbelow(10**6):06d}"
                db["password_resets"].delete_many({"user_id": u["_id"]})
                db["password_resets"].insert_one({
                    "user_id": u["_id"], "hash": _h(u["_id"] + otp), "tries": 0,
                    "created": now().isoformat(),
                    "expires": (now() + timedelta(minutes=TTL_MIN)).isoformat()})
                try:
                    send_mail(email, "Your ZeroToHero password reset OTP",
                              f"Hi {u.get('name', '')},\n\nYour OTP is: {otp}\n\n"
                              f"It is valid for {TTL_MIN} minutes. Do not share it with anyone.\n"
                              "If you didn't ask for this, ignore this email.")
                except Exception as e:  # don't reveal whether the email exists
                    print("Mail error:", e, flush=True)
            session["reset_email"] = email
            flash("If this email is registered, a 6-digit OTP has been sent. Check your inbox (and spam).", "ok")
            return redirect(url_for("reset"))
        return render_template("forgot.html")

    @app.route("/reset", methods=["GET", "POST"])
    def reset():
        """Step 2: verify the OTP only."""
        email = session.get("reset_email")
        if not email:
            return redirect(url_for("forgot"))
        if request.method == "POST":
            u = db["users"].find_one({"email": email})
            r = db["password_resets"].find_one({"user_id": u["_id"]}) if u else None
            otp = request.form.get("otp", "").strip()
            if not r or r["expires"] < now().isoformat() or r["tries"] >= MAX_TRIES:
                flash("OTP expired or too many wrong tries. Ask for a new OTP.", "error")
                return redirect(url_for("forgot"))
            if not secrets.compare_digest(_h(u["_id"] + otp), r["hash"]):
                db["password_resets"].update_one({"_id": r["_id"]}, {"$inc": {"tries": 1}})
                flash("Wrong OTP.", "error")
            else:
                session["reset_ok"] = u["_id"]
                flash("OTP verified. Now set your new password.", "ok")
                return redirect(url_for("reset_new"))
        return render_template("reset.html", email=email)

    @app.route("/reset/new", methods=["GET", "POST"])
    def reset_new():
        """Step 3: set the new password (only after the OTP was verified)."""
        uid, email = session.get("reset_ok"), session.get("reset_email")
        u = db["users"].find_one({"_id": uid}) if uid else None
        r = db["password_resets"].find_one({"user_id": uid}) if u else None
        if not u or not r or r["expires"] < now().isoformat() or u["email"] != email:
            session.pop("reset_ok", None)
            flash("Please verify the OTP first.", "error")
            return redirect(url_for("forgot"))
        if request.method == "POST":
            pw = request.form.get("password", "")
            if len(pw) < 8:
                flash("Password must be at least 8 characters.", "error")
            elif pw != request.form.get("confirm", ""):
                flash("Passwords do not match.", "error")
            else:
                db["users"].update_one({"_id": uid}, {"$set": {"password_hash": generate_password_hash(pw)}})
                db["password_resets"].delete_many({"user_id": uid})
                session.pop("reset_ok", None)
                session.pop("reset_email", None)
                flash("Password changed. Please log in.", "ok")
                return redirect(url_for("login"))
        return render_template("reset_new.html")
