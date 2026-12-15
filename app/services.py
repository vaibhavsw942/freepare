import csv
import glob
import io
import json
import os
import random
import re
import uuid
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROADMAP_DIR = os.path.join(HERE, "..", "data", "roadmaps")
SAMPLE_CSV = os.path.join(HERE, "..", "data", "questions_sample.csv")

# Roles that have no roadmap file yet: (slug, name, category). All 20 roles have one now.
PENDING_ROLES = []
SECONDS_PER_QUESTION = 60   # default; the student can pick one of SECONDS_CHOICES
SECONDS_CHOICES = (15, 30, 45, 60)
SIZE_CHOICES = (10, 30, 60, 100)
FULL_PRESETS = ((30, "Mini"), (60, "Standard"), (100, "Full"))
GRACE_SECONDS = 60           # network slack after the timer ends
LOGIN_MAX_FAILS = 5          # wrong passwords allowed ...
LOGIN_WINDOW_MIN = 15        # ... within this many minutes, then locked for as long
XP_TOPIC = 10
FULL_MOCK_SIZE = 50
QUICK_SIZE = 10
TOPIC_TEST_SIZE = 10


# ---------- seeding ----------
def seed(db):
    """Load roadmap JSON files into the database. Safe to run again: videos already
    saved in the database are never overwritten."""
    for path in sorted(glob.glob(os.path.join(ROADMAP_DIR, "*.json"))):
        with open(path, encoding="utf-8") as f:
            r = json.load(f)
        db["job_roles"].update_one(
            {"slug": r["slug"]},
            {"$set": {"name": r["role"], "category": r["category"], "ready": True, "stages": r["stages"]}},
            upsert=True)
        for t in r["topics"]:
            existing = db["topics"].find_one({"role": r["slug"], "id": t["id"]})
            doc = {k: t[k] for k in ("title", "icon", "stage", "level", "order", "description", "unlocks")}
            doc["videos"] = (existing or {}).get("videos") or t.get("videos", [])
            if (existing or {}).get("edited"):      # admin changed the text: keep it
                doc["title"], doc["description"] = existing["title"], existing["description"]
            db["topics"].update_one({"role": r["slug"], "id": t["id"]}, {"$set": doc}, upsert=True)
    for slug, name, cat in PENDING_ROLES:
        if not db["job_roles"].find_one({"slug": slug}):
            db["job_roles"].update_one({"slug": slug}, {"$set": {"name": name, "category": cat, "ready": False, "stages": []}}, upsert=True)
    sample = os.path.join(HERE, "..", "data", "questions_sample.csv")
    if os.path.exists(sample) and db["mock_questions"].count_documents({}) == 0:
        with open(sample, encoding="utf-8") as f:
            import_questions(db, f.read())


# ---------- roadmap ----------
def topic_states(topics, done_ids):
    """Return {topic_id: 'done'|'open'|'locked'}.
    Finishing a topic opens (a) the topics in its `unlocks` list and (b) the next topic
    by `order`. (b) guarantees no topic is ever stuck behind a dead end. Topic 1 is always open."""
    ordered = sorted(topics, key=lambda t: t["order"])
    nxt = {a["id"]: b["id"] for a, b in zip(ordered, ordered[1:])}
    opened = {ordered[0]["id"]} if ordered else set()
    for t in ordered:
        if t["id"] in done_ids:
            opened.update(t.get("unlocks") or [])
            if t["id"] in nxt:
                opened.add(nxt[t["id"]])
    return {t["id"]: ("done" if t["id"] in done_ids else "open" if t["id"] in opened else "locked") for t in ordered}


def youtube_id(url):
    from urllib.parse import urlparse, parse_qs
    u = urlparse(url or "")
    if u.netloc.endswith("youtu.be"):
        return u.path.strip("/") or None
    if "youtube.com" in u.netloc:
        if u.path.startswith(("/embed/", "/shorts/")):
            return u.path.split("/")[2]
        return (parse_qs(u.query).get("v") or [None])[0]
    return None


# ---------- XP / streak ----------
def touch_activity(db, user, xp=0):
    """Count today as an active day (streak, week strip) and add XP."""
    today = date.today()
    iso = today.isoformat()
    days = list(user.get("activity_days") or [])
    if xp == 0 and iso in days:               # nothing new to save (video progress calls this often)
        return
    last = date.fromisoformat(user["last_active"]) if user.get("last_active") else None
    streak = user.get("streak", 0)
    if last != today:
        streak = streak + 1 if last == today - timedelta(days=1) else 1
    if iso not in days:
        days.append(iso)
    db["users"].update_one({"_id": user["_id"]},
                           {"$set": {"last_active": iso, "streak": streak, "activity_days": days[-90:],
                                     "xp": user.get("xp", 0) + xp}})


def week_strip(user):
    """Monday..Sunday of this week: [{label, state}] where state is done / today / missed / future."""
    today = date.today()
    monday = today - timedelta(days=today.weekday())
    days = set(user.get("activity_days") or [])
    if user.get("last_active"):
        days.add(user["last_active"])
    out = []
    for i, label in enumerate("MTWTFSS"):
        d = monday + timedelta(days=i)
        if d.isoformat() in days:
            state = "done"
        elif d == today:
            state = "today"
        else:
            state = "future" if d > today else "missed"
        out.append({"label": label, "state": state, "today": d == today})
    return out


def initials(name):
    """Short badge text for a role: DBA, QA, DO or the first letters of the first two words."""
    name = name or ""
    m = re.search(r"\(([A-Z]{2,4})\)", name)
    if m:
        return m.group(1)
    if name.lower().startswith("devops"):
        return "DO"
    if name.lower().startswith("ui/ux"):
        return "UX"
    words = [w for w in re.split(r"[\s/&()-]+", name) if w and w[0].isalpha()]
    return ("".join(w[0] for w in words[:2]) or "?").upper()


def save_video_progress(db, user, role, topic, yt, seconds, duration):
    """Remember where a user stopped in a video. Near the end counts as watched and restarts at 0."""
    seconds = max(0, min(int(seconds), 86400))
    duration = max(0, min(int(duration), 86400))
    done = duration > 0 and seconds >= duration - 5
    if done:
        seconds = 0
    now = datetime.now(timezone.utc).isoformat()
    doc = {"user_id": user["_id"], "role": role, "topic_id": topic, "yt": yt, "seconds": seconds,
           "duration": duration, "done": done, "updated": now, "day": date.today().isoformat()}
    cur = db["video_progress"].find_one({"user_id": user["_id"], "topic_id": topic, "yt": yt})
    if cur:
        doc["done"] = done or bool(cur.get("done"))
        db["video_progress"].update_one({"_id": cur["_id"]}, {"$set": doc})
    else:
        db["video_progress"].insert_one(doc)
    touch_activity(db, user)


def fmt_time(sec):
    sec = int(sec or 0)
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


# ---------- questions ----------
CSV_COLUMNS = ["role", "topic_id", "question", "option_a", "option_b", "option_c", "option_d", "correct", "explanation"]


def import_questions(db, text):
    """Validate and import a CSV. Returns (imported, errors). Nothing is saved if a row is bad."""
    reader = csv.DictReader(io.StringIO(text))
    missing = [c for c in CSV_COLUMNS if c not in (reader.fieldnames or [])]
    if missing:
        return 0, [f"Missing columns: {', '.join(missing)}"]
    rows, errors = [], []
    roles = {r["slug"] for r in db["job_roles"].find()}
    topic_ids = {}
    for t in db["topics"].find():
        topic_ids.setdefault(t["role"], set()).add(t["id"])
    seen = {(q["role"], q["question"].strip().lower()) for q in db["mock_questions"].find()}
    existing = set(seen)
    for n, row in enumerate(reader, start=2):
        row = {k: (v or "").strip().replace('""', '"') for k, v in row.items()}
        if row["role"] not in roles:
            errors.append(f"Row {n}: unknown role '{row['role']}'")
            continue
        if row["topic_id"] not in topic_ids.get(row["role"], set()):
            errors.append(f"Row {n}: topic '{row['topic_id']}' is not in {row['role']}")
            continue
        opts = [row[f"option_{c}"] for c in "abcd"]
        if not row["question"] or not all(opts):
            errors.append(f"Row {n}: question and all 4 options are required")
            continue
        if len(set(opts)) < 4:  # case-sensitive: "tail -f" and "tail -F" differ
            errors.append(f"Row {n}: options must be different")
            continue
        if row["correct"].upper() not in list("ABCD"):
            errors.append(f"Row {n}: correct must be A, B, C or D")
            continue
        key = (row["role"], row["question"].lower())
        if key in seen:
            if key in existing:      # already in the bank (e.g. the sample questions): just skip it
                continue
            errors.append(f"Row {n}: duplicate question")
            continue
        seen.add(key)
        ids = [f"o{i}" for i in range(1, 5)]
        rows.append({"role": row["role"], "topic_id": row["topic_id"], "question": row["question"],
                     "options": [{"id": i, "text": t} for i, t in zip(ids, opts)],
                     "correct_id": ids["ABCD".index(row["correct"].upper())],
                     "explanation": row["explanation"]})
    if errors:
        return 0, errors
    db["mock_questions"].insert_many(rows)
    return len(rows), []


# ---------- mock tests ----------
def clean_size(v, default=10):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return v if v in SIZE_CHOICES else default


def clean_seconds(v):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return SECONDS_PER_QUESTION
    return v if v in SECONDS_CHOICES else SECONDS_PER_QUESTION


def build_test(db, role, kind, topic_id=None, size=10):
    """Pick `size` random questions, shuffle questions and options. Correct answer is an option id, so shuffling is safe.
    Quick = random from the whole role. Topic = one topic. Full = spread evenly over all topics."""
    bank = db["mock_questions"].find({"role": role})
    size = clean_size(size)
    if kind == "topic":
        bank = [q for q in bank if q["topic_id"] == topic_id]
    elif kind == "full":
        by_topic = {}
        for q in bank:
            by_topic.setdefault(q["topic_id"], []).append(q)
        for qs in by_topic.values():
            random.shuffle(qs)
        groups = list(by_topic.values())
        random.shuffle(groups)
        bank = []
        while groups and len(bank) < size:          # round-robin: one question per topic at a time
            for qs in list(groups):
                bank.append(qs.pop())
                if not qs:
                    groups.remove(qs)
    random.shuffle(bank)
    picked = bank[:size]
    items = []
    for q in picked:
        opts = list(q["options"])
        random.shuffle(opts)
        items.append({"qid": q["_id"], "topic_id": q["topic_id"], "question": q["question"],
                      "options": opts, "correct_id": q["correct_id"], "explanation": q.get("explanation", ""),
                      "answer_id": None, "is_correct": None})
    return items


def grade(items, answers):
    correct = 0
    for it in items:
        it["answer_id"] = answers.get(it["qid"])
        it["is_correct"] = it["answer_id"] == it["correct_id"]
        correct += it["is_correct"]
    return correct


def weak_topics(db, user_id, role, limit=5):
    """Topics where accuracy is below 60%, from all answers the user has given."""
    stats = {}
    for a in db["test_attempts"].find({"user_id": user_id, "role": role}):
        for it in a["items"]:
            s = stats.setdefault(it["topic_id"], [0, 0])
            s[1] += 1
            s[0] += bool(it["is_correct"])
    titles = {t["id"]: t["title"] for t in db["topics"].find({"role": role})}
    out = [{"topic_id": k, "title": titles.get(k, k), "accuracy": round(100 * c / n), "answered": n}
           for k, (c, n) in stats.items() if n >= 2 and c / n < 0.6]
    return sorted(out, key=lambda x: x["accuracy"])[:limit]


def question_stats(db):
    """{question_id: [correct, total]} from all finished attempts."""
    stats = {}
    for a in db["test_attempts"].find({"status": "done"}):
        for it in a["items"]:
            st = stats.setdefault(it["qid"], [0, 0])
            st[1] += 1
            st[0] += bool(it["is_correct"])
    return stats


def seed_if_changed(db):
    """Run seed() only when the roadmap/question files changed since the last run.
    Makes serverless cold starts (Vercel) fast: no 360-topic re-seed on every start."""
    import hashlib
    h = hashlib.sha256()
    for path in sorted(glob.glob(os.path.join(ROADMAP_DIR, "*.json"))) + [SAMPLE_CSV]:
        if os.path.exists(path):
            with open(path, "rb") as f:
                h.update(f.read())
    fp = h.hexdigest()
    meta = db["meta"].find_one({"key": "seed"})
    if meta and meta.get("fp") == fp and db["job_roles"].count_documents({}):
        return False
    seed(db)
    db["meta"].update_one({"key": "seed"}, {"$set": {"fp": fp}}, upsert=True)
    return True


# ---------- bulk YouTube videos ----------
VIDEO_COLUMNS = ["role", "topic_id", "topic_title", "video_title", "video_url"]


def import_videos(db, text, default_role=None):
    """Bulk-add YouTube videos. Rows: [role,] topic, [title,] url. `topic` can be the topic id,
    its number (order) or its exact title. All rows are checked first; if any row is bad, nothing is saved.
    Returns (added, skipped_duplicates, errors)."""
    import csv
    import io
    text = (text or "").lstrip("﻿")
    rows = [r for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
    if not rows:
        return 0, 0, ["The file is empty."]
    head = [c.strip().lower() for c in rows[0]]
    alias = {"topic": "topic", "topic_id": "topic", "topic_no": "topic", "role": "role", "title": "title",
             "video_title": "title", "url": "url", "video_url": "url", "link": "url", "youtube": "url"}
    if "url" in {alias.get(h) for h in head} or "video_url" in head:
        cols = [alias.get(h) for h in head]
        data = rows[1:]
    else:  # no header: topic,title,url  or  role,topic,title,url
        cols = ["role", "topic", "title", "url"] if len(rows[0]) >= 4 else ["topic", "title", "url"]
        if len(rows[0]) == 2:
            cols = ["topic", "url"]
        data = rows
    topics_by_role, errors, plan = {}, [], []
    for n, r in enumerate(data, start=2 if data is not rows else 1):
        rec = {c: (r[i].strip() if i < len(r) else "") for i, c in enumerate(cols) if c}
        url = rec.get("url", "")
        if not url and not rec.get("topic"):
            continue
        role = (rec.get("role") or default_role or "").lower()
        if not url:       # template rows that are still empty are simply skipped
            continue
        if role not in topics_by_role:
            topics_by_role[role] = list(db["topics"].find({"role": role}))
        ts = topics_by_role[role]
        key = rec.get("topic", "").lower()
        t = next((x for x in ts if x["id"].lower() == key or str(x.get("order")) == key
                  or x["title"].lower() == key), None)
        if not ts:
            errors.append(f"Row {n}: unknown role '{role}'")
        elif not t:
            errors.append(f"Row {n}: topic '{rec.get('topic', '')}' not found in {role}")
        elif not youtube_id(url):
            errors.append(f"Row {n}: not a valid YouTube link")
        else:
            plan.append((t, rec.get("title") or "Video", url))
    if errors:
        return 0, 0, errors[:10]
    added = skipped = 0
    with db.batch():
        for t in {id(p[0]): p[0] for p in plan}.values():
            current = list(db["topics"].find_one({"_id": t["_id"]}).get("videos", []))
            have = {youtube_id(v.get("url")) for v in current}
            new = []
            for pt, title, url in plan:
                if pt["_id"] != t["_id"]:
                    continue
                vid = youtube_id(url)
                if vid in have:
                    skipped += 1
                    continue
                have.add(vid)
                new.append({"title": title, "url": url})
                added += 1
            if new:
                db["topics"].update_one({"_id": t["_id"]}, {"$set": {"videos": current + new}})
    return added, skipped, []
