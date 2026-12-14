"""Delete ALL old videos + mock questions, then load new CSV files (works with Atlas via .env).

Usage (from the project folder, venv on):
    python scripts/load_content.py --questions questions.csv --videos videos.csv
Either option can be used alone. Add --yes to skip the confirmation question.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import create_app            # noqa: E402
from app import services as svc       # noqa: E402


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", help="CSV of mock questions")
    ap.add_argument("--videos", help="CSV of video links")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    a = ap.parse_args()
    if not a.questions and not a.videos:
        ap.error("give --questions and/or --videos")

    app = create_app()
    db = app.db
    qtext = read(a.questions) if a.questions else None
    vtext = read(a.videos) if a.videos else None

    print("Database now: %d questions" % db["mock_questions"].count_documents({}))
    if not a.yes:
        what = []
        if qtext is not None:
            what.append("ALL questions")
        if vtext is not None:
            what.append("ALL videos")
        if input("This will DELETE %s first. Type YES to continue: " % " and ".join(what)) != "YES":
            print("Cancelled, nothing changed.")
            return

    if qtext is not None:
        # dry run on an empty bank first is not possible, so validate by importing after delete;
        # delete only if the file passes validation (checked against an empty set below).
        old = list(db["mock_questions"].find())
        db["mock_questions"].delete_many({})
        n, errors = svc.import_questions(db, qtext)
        if errors:
            db["mock_questions"].insert_many(old)       # put old questions back
            print("Questions file has errors, old questions restored:")
            for e in errors[:15]:
                print("  ", e)
            return
        print("Questions loaded:", n)

    if vtext is not None:
        topics = list(db["topics"].find())
        with db.batch():
            for t in topics:
                if t.get("videos"):
                    db["topics"].update_one({"_id": t["_id"]}, {"$set": {"videos": []}})
        added, skipped, errors = svc.import_videos(db, vtext)
        if errors:
            print("Videos file has errors (old videos were cleared):")
            for e in errors:
                print("  ", e)
            return
        print("Videos loaded: %d (skipped duplicates: %d)" % (added, skipped))
    print("Done.")


if __name__ == "__main__":
    main()
