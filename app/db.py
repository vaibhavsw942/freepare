"""Database layer.

If MONGO_URI is set -> real MongoDB (pymongo).
If not           -> small JSON-file database with the same few methods, so the app
                    runs with zero setup. Only the methods used by this app exist.
"""
import contextlib
import json
import os
import threading
import time
import uuid


def _match(doc, flt):
    for k, v in (flt or {}).items():
        val = doc.get(k)
        if isinstance(v, dict) and "$in" in v:
            if val not in v["$in"]:
                return False
        elif val != v:
            return False
    return True


class FileCollection:
    def __init__(self, store, name):
        self.store, self.name = store, name

    @property
    def docs(self):
        return self.store.data.setdefault(self.name, {})

    def find(self, flt=None, sort=None, limit=0):
        res = [dict(d) for d in self.docs.values() if _match(d, flt)]
        for key, direction in reversed(sort or []):
            res.sort(key=lambda d: (d.get(key) is None, d.get(key)), reverse=direction < 0)
        return res[:limit] if limit else res

    def find_one(self, flt=None):
        r = self.find(flt, limit=1)
        return r[0] if r else None

    def insert_one(self, doc):
        doc = dict(doc)
        doc.setdefault("_id", uuid.uuid4().hex)
        with self.store.lock:
            self.docs[doc["_id"]] = doc
            self.store.save()
        return doc["_id"]

    def insert_many(self, docs):
        with self.store.lock:
            for d in docs:
                d = dict(d)
                d.setdefault("_id", uuid.uuid4().hex)
                self.docs[d["_id"]] = d
            self.store.save()

    def update_one(self, flt, update, upsert=False):
        with self.store.lock:
            target = next((d for d in self.docs.values() if _match(d, flt)), None)
            if target is None:
                if not upsert:
                    return
                target = {k: v for k, v in flt.items() if not isinstance(v, dict)}
                target["_id"] = uuid.uuid4().hex
                target.update(update.get("$setOnInsert", {}))
                self.docs[target["_id"]] = target
            target.update(update.get("$set", {}))
            for k, v in update.get("$inc", {}).items():
                target[k] = target.get(k, 0) + v
            self.store.save()

    def delete_many(self, flt=None):
        with self.store.lock:
            for d in self.find(flt):
                self.docs.pop(d["_id"], None)
            self.store.save()

    def count_documents(self, flt=None):
        return len(self.find(flt))


class FileStore:
    def __init__(self, path):
        self.path, self.lock = path, threading.RLock()
        self.data, self._defer = {}, 0
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)

    @contextlib.contextmanager
    def batch(self):
        """Many writes, one file save (much faster, and fewer file-lock problems on Windows/OneDrive)."""
        self._defer += 1
        try:
            yield
        finally:
            self._defer -= 1
            if not self._defer:
                self.save()

    def save(self):
        if self._defer:
            return
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        # On Windows, OneDrive or antivirus can lock the file for a moment: retry, then write directly.
        for _ in range(8):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:
                time.sleep(0.25)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        try:
            os.remove(tmp)
        except OSError:
            pass

    def __getitem__(self, name):
        return FileCollection(self, name)


class MongoWrapper:
    """Thin wrapper so calls look the same: find(flt, sort=[(k, 1)], limit=n)."""

    def __init__(self, db):
        self.db = db

    def batch(self):
        return contextlib.nullcontext()

    def __getitem__(self, name):
        return MongoCollection(self.db[name])


class MongoCollection:
    def __init__(self, col):
        self.col = col

    def find(self, flt=None, sort=None, limit=0):
        cur = self.col.find(flt or {})
        if sort:
            cur = cur.sort(sort)
        if limit:
            cur = cur.limit(limit)
        return list(cur)

    def find_one(self, flt=None):
        return self.col.find_one(flt or {})

    def insert_one(self, doc):
        doc = dict(doc)
        doc.setdefault("_id", uuid.uuid4().hex)   # string ids everywhere (safe for sessions and URLs)
        self.col.insert_one(doc)
        return doc["_id"]

    def insert_many(self, docs):
        docs = [dict(d) for d in docs]
        for d in docs:
            d.setdefault("_id", uuid.uuid4().hex)
        for i in range(0, len(docs), 2000):      # one network call per 2000 docs, not per doc
            self.col.insert_many(docs[i:i + 2000])

    def update_one(self, flt, update, upsert=False):
        if upsert:
            update = dict(update)
            update["$setOnInsert"] = dict(update.get("$setOnInsert", {}), _id=uuid.uuid4().hex)
        self.col.update_one(flt, update, upsert=upsert)

    def delete_many(self, flt=None):
        self.col.delete_many(flt or {})

    def count_documents(self, flt=None):
        return self.col.count_documents(flt or {})


def connect(app):
    uri = os.environ.get("MONGO_URI", "").strip()
    if uri:
        from pymongo import MongoClient
        client = MongoClient(uri, serverSelectionTimeoutMS=8000)
        db = client[os.environ.get("MONGO_DB", "zerotohero")]
        for col, keys in (("users", ["email"]), ("topics", ["role", "id"]),
                          ("user_progress", ["user_id", "role", "topic_id"]),
                          ("mock_questions", ["role", "topic_id"]),
                          ("test_attempts", ["user_id"]), ("reports", ["status"])):
            db[col].create_index([(k, 1) for k in keys])
        return MongoWrapper(db)
    if os.environ.get("VERCEL"):
        raise RuntimeError("MONGO_URI is not set. In Vercel: Settings -> Environment Variables -> add MONGO_URI "
                           "(and MONGO_DB, SECRET_KEY, ADMIN_EMAIL), then Redeploy.")
    path = app.config.get("LOCAL_DB_PATH") or os.path.join(app.root_path, "..", "data", "local_db.json")
    return FileStore(os.path.abspath(path))
