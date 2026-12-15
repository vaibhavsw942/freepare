"""Forgot / reset password by emailed 6-digit OTP. Sends via SMTP (e.g. Brevo); if SMTP is not
configured, the OTP is printed in the terminal (fine for local use)."""
import hashlib
from html import escape
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

from flask import flash, redirect, render_template, request, url_for
from werkzeug.security import generate_password_hash

TTL_MIN = 10
MAX_TRIES = 5


def _h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def send_mail(to, subject, body, html=None):
    host = os.environ.get("SMTP_HOST")
    if not host:
        print(f"\n[MAIL not configured] To: {to}\n{subject}\n{body}\n", flush=True)
        return False
    m = EmailMessage()
    addr = parseaddr(os.environ.get("MAIL_FROM") or os.environ.get("SMTP_USER", ""))[1]
    m["From"] = formataddr((os.environ.get("MAIL_FROM_NAME", "Placx"), addr))
    m["To"], m["Subject"] = to, subject
    m.set_content(body)
    if html:
        m.add_alternative(html, subtype="html")
    with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", 587)), timeout=15) as s:
        s.starttls()
        if os.environ.get("SMTP_USER"):
            s.login(os.environ["SMTP_USER"], os.environ.get("SMTP_PASS", ""))
        s.send_message(m)
    return True


def otp_html(name, otp, heading, note):
    name = escape(name or "")
    site = os.environ.get("SITE_URL", "https://freepare.vercel.app").rstrip("/")
    return f"""<div style="background:#f4f4fa;padding:24px 12px;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" width="100%" style="max-width:460px;margin:0 auto;background:#ffffff;border-radius:14px;padding:28px 24px;text-align:center">
<tr><td><img src="{site}/static/brand/logo-192.png" width="56" height="56" alt="Placx" style="border-radius:14px">
<div style="font-size:22px;font-weight:800;color:#1b1b2f;margin-top:8px">Placx</div>
<div style="font-size:11px;letter-spacing:3px;color:#6b6b85;margin-bottom:22px">YOUR CAREER LAUNCHPAD</div>
<div style="font-size:16px;color:#1b1b2f;margin-bottom:6px">Hi {name},</div>
<div style="font-size:14px;color:#6b6b85;margin-bottom:16px">{heading}</div>
<div style="font-size:34px;letter-spacing:8px;font-weight:800;color:#5B4FE5;background:#f0eefe;border-radius:12px;padding:14px 0;margin:0 12px">{otp}</div>
<div style="font-size:13px;color:#6b6b85;margin-top:16px">Valid for {TTL_MIN} minutes. Do not share this code with anyone.</div>
<div style="font-size:12px;color:#9a9ab5;margin-top:14px">{note}</div></td></tr></table></div>"""


def start_signup(db, email, name, pw_hash):
    """Save a pending sign-up and email an OTP. Returns False if the email could not be sent.
    A second request within 45 s does not send another mail (stops 3-4 mails from double clicks)."""
    n = datetime.now(timezone.utc)
    old = db["signups"].find_one({"email": email})
    if old and old["created"] > (n - timedelta(seconds=45)).isoformat():
        db["signups"].update_one({"_id": old["_id"]}, {"$set": {"name": name, "password_hash": pw_hash}})
        return True
    otp = f"{secrets.randbelow(10**6):06d}"
    db["signups"].delete_many({"email": email})
    db["signups"].insert_one({"email": email, "name": name, "password_hash": pw_hash, "hash": _h(email + otp),
                              "tries": 0, "created": n.isoformat(),
                              "expires": (n + timedelta(minutes=TTL_MIN)).isoformat()})
    try:
        send_mail(email, "Verify your email for Placx",
                  f"Hi {name},\n\nYour verification OTP is: {otp}\n\n"
                  f"It is valid for {TTL_MIN} minutes. Do not share it with anyone.\n"
                  "If you didn't sign up, ignore this email.",
                  otp_html(name, otp, "Use this code to verify your email and finish sign up.",
                           "If you didn't sign up, you can ignore this email."))
    except Exception as e:
        print("Mail error:", repr(e), flush=True)
        db["signups"].delete_many({"email": email})
        return False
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
            fresh = [r for r in recent if r["created"] > (now() - timedelta(seconds=45)).isoformat()]
            if u and not u.get("blocked") and len(recent) < 3 and not fresh:
                otp = f"{secrets.randbelow(10**6):06d}"
                db["password_resets"].delete_many({"user_id": u["_id"]})
                db["password_resets"].insert_one({
                    "user_id": u["_id"], "hash": _h(u["_id"] + otp), "tries": 0,
                    "created": now().isoformat(),
                    "expires": (now() + timedelta(minutes=TTL_MIN)).isoformat()})
                try:
                    send_mail(email, "Your Placx password reset OTP",
                              f"Hi {u.get('name', '')},\n\nYour OTP is: {otp}\n\n"
                              f"It is valid for {TTL_MIN} minutes. Do not share it with anyone.\n"
                              "If you didn't ask for this, ignore this email.",
                              otp_html(u.get("name", ""), otp, "Use this code to reset your password.",
                                       "If you didn't ask for this, you can ignore this email."))
                except Exception as e:  # don't reveal whether the email exists
                    print("Mail error:", repr(e), flush=True)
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

    @app.route("/verify", methods=["GET", "POST"])
    def verify_email():
        """Finish sign-up: the account is created only after the emailed OTP is correct."""
        email = session.get("signup_email")
        rec = db["signups"].find_one({"email": email}) if email else None
        if not rec:
            flash("Please sign up first.", "error")
            return redirect(url_for("register"))
        if request.method == "POST":
            otp = request.form.get("otp", "").strip()
            if rec["expires"] < now().isoformat() or rec["tries"] >= MAX_TRIES:
                flash("OTP expired or too many wrong tries. Please sign up again.", "error")
                db["signups"].delete_many({"email": email})
                return redirect(url_for("register"))
            if not secrets.compare_digest(_h(email + otp), rec["hash"]):
                db["signups"].update_one({"_id": rec["_id"]}, {"$inc": {"tries": 1}})
                flash("Wrong OTP.", "error")
            elif db["users"].find_one({"email": email}):
                db["signups"].delete_many({"email": email})
                flash("This email is already registered. Please log in.", "error")
                return redirect(url_for("login"))
            else:
                admin = email == os.environ.get("ADMIN_EMAIL", "").strip().lower() and bool(email)
                uid = db["users"].insert_one({"name": rec["name"], "email": email, "password_hash": rec["password_hash"],
                                              "role": None, "xp": 0, "streak": 0, "last_active": None,
                                              "is_admin": admin, "email_verified": True,
                                              "created": now().isoformat()})
                db["signups"].delete_many({"email": email})
                session.clear()
                session["uid"] = uid
                return redirect(url_for("welcome"))
        return render_template("verify.html", email=email)

    @app.route("/verify/resend", methods=["POST"])
    def verify_resend():
        email = session.get("signup_email")
        rec = db["signups"].find_one({"email": email}) if email else None
        if not rec:
            return redirect(url_for("register"))
        if rec["created"] > (now() - timedelta(seconds=45)).isoformat():
            flash("Please wait a few seconds before asking for a new OTP.", "error")
        elif start_signup(db, email, rec["name"], rec["password_hash"]):
            flash("A new OTP has been sent.", "ok")
        else:
            flash("Could not send the email right now. Try again.", "error")
        return redirect(url_for("verify_email"))
