"""Copy data from the old local file database (data/local_db.json) into MongoDB Atlas.

Usage (from the project folder, with MONGO_URI set in .env):
    python scripts/migrate_local_to_mongo.py
    python scripts/migrate_local_to_mongo.py path/to/other_local_db.json

Safe to run twice: nothing is duplicated and the source file is never changed.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def migrate(src, dst):
    """src and dst are databases with the app's collection API. Returns a summary dict."""
    out = {"users_new": 0, "users_existing": 0, "progress": 0, "attempts": 0, "reports": 0,
           "topics_updated": 0, "questions": 0}
    idmap = {}
    for u in src["users"].find():
        ex = dst["users"].find_one({"email": u["email"]})
        if ex:   # same email already in the new database: keep it, map old id -> new id, keep the bigger XP
            idmap[u["_id"]] = ex["_id"]
            dst["users"].update_one({"_id": ex["_id"]}, {"$set": {
                "xp": max(ex.get("xp", 0), u.get("xp", 0)), "streak": max(ex.get("streak", 0), u.get("streak", 0)),
                "role": ex.get("role") or u.get("role")}})
            out["users_existing"] += 1
        else:
            dst["users"].insert_one(u)
            idmap[u["_id"]] = u["_id"]
            out["users_new"] += 1
    for col, key in (("user_progress", "progress"), ("test_attempts", "attempts"), ("reports", "reports")):
        for d in src[col].find():
            d = dict(d)
            if d.get("user_id") not in idmap:
                continue
            d["user_id"] = idmap[d["user_id"]]
            if dst[col].find_one({"_id": d["_id"]}):
                continue
            if col == "user_progress" and dst[col].find_one({"user_id": d["user_id"], "role": d["role"], "topic_id": d["topic_id"]}):
                continue
            dst[col].insert_one(d)
            out[key] += 1
    for t in src["topics"].find():
        upd = {}
        if t.get("videos"):
            upd["videos"] = t["videos"]
        if t.get("edited"):
            upd.update(title=t["title"], description=t["description"], edited=True)
        if upd and dst["topics"].find_one({"role": t["role"], "id": t["id"]}):
            dst["topics"].update_one({"role": t["role"], "id": t["id"]}, {"$set": upd})
            out["topics_updated"] += 1
    have = {(q["role"], q["question"].strip().lower()) for q in dst["mock_questions"].find()}
    for q in src["mock_questions"].find():
        k = (q["role"], q["question"].strip().lower())
        if k not in have:
            dst["mock_questions"].insert_one(q)
            have.add(k)
            out["questions"] += 1
    return out


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    if not os.environ.get("MONGO_URI", "").strip():
        sys.exit("MONGO_URI is empty in .env. Set it to your Atlas connection string first.")
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "local_db.json")
    if not os.path.exists(path):
        sys.exit(f"File not found: {os.path.abspath(path)}")
    from app import create_app
    from app.db import FileStore
    app = create_app()                       # connects to MongoDB and loads roadmaps
    src = FileStore(os.path.abspath(path))
    print("Copying from", os.path.abspath(path))
    for k, v in migrate(src, app.db).items():
        print(f"  {k}: {v}")
    print("Done.")
