# ZeroToHero Prep (MVP)

Flask app: login, 13 job-role roadmaps with unlocking topics, YouTube lessons, progress/XP/streak,
mock tests (Quick, Topic-wise, Full Mock packs), dashboard with weak areas, admin page.
Theme: Indigo Pulse (light + dark toggle).

## Run
```
python -m venv venv && source venv/bin/activate     # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env      # set SECRET_KEY and ADMIN_EMAIL
python run.py             # open http://127.0.0.1:5000
```
With `MONGO_URI` empty the app uses a local file database (`data/local_db.json`) - fine for trying it out.
For MongoDB Atlas put the connection string in `.env` as `MONGO_URI`.
Roadmaps and sample questions load automatically on start (videos you add are never overwritten).

## Admin
Register with the email set in `ADMIN_EMAIL`. Then open **Admin** to:
- add YouTube links to topics (a topic without videos shows "videos soon" but can still be completed),
- upload question CSVs (columns in `data/questions_sample.csv`; all rows are checked first, nothing is saved if one is wrong).

## What is real, what is sample
- All 20 roles have a roadmap (3 stages, 18 topics each). Videos are empty until you add them in Admin → Content.
- `data/questions_sample.csv` has only 84 sample questions. Full Mock packs are 50 questions, so with this few
  questions you get small packs. Upload your real bank (target 1001 per role) from the Admin page.
- Not included yet: Google login, resume/JD checker, notes/bookmarks, email/push notifications, XP shop.

## Tests
`python -m pytest -q tests` (7 tests: seeding, CSRF, unlock rules, full user flow, shuffle, admin/CSV).
The MongoDB path (`pymongo`) is written but was not run against a real database; test on a small Atlas DB first.

Roadmap data credits: see THIRD_PARTY_NOTICES.md.

## Host and admins
- **Host** = the account whose email is `ADMIN_EMAIL` in `.env`. Only the host can make or remove admins, reset passwords and download the backup. The host account cannot be blocked or changed by others.
- **Admins** (made by the host) can use everything else: overview, users (block, delete), content, questions, reports. They cannot make admins, reset passwords or download the backup.

## Career tools (ATS Score, JD Match, Interview)
- Users: **Career** in the navbar → ATS Score (upload PDF/DOCX/TXT or paste), JD Match (paste a job description), Interview (coming soon).
- Starter keywords: `data/ats/role_keywords.csv` (25 per role, 500 total). Loaded automatically when the `ats_keywords` collection is empty.
- Admin → **ATS data**: upload your own keywords CSV (`role,keyword,weight,aliases`), and a zip/CSV of good resumes (`role-slug__name.pdf`) so the app learns the typical keyword match per role.
- Needs `pip install -r requirements.txt` again (pypdf, python-docx).

## Forgot password
Login page → "Forgot password?" → email → 6-digit OTP by email (valid 10 min, 5 tries) → set new password. Set `SMTP_HOST/PORT/USER/PASS/MAIL_FROM` in `.env` (Brevo SMTP works) to send real emails. Without SMTP, the OTP is printed in the terminal where `python run.py` runs.
