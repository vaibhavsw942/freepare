"""Reload roadmap JSON files (and sample questions if the bank is empty). Safe to run again."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from app import create_app

app = create_app()   # create_app already seeds
db = app.db
print("roles:", db["job_roles"].count_documents({}), "topics:", db["topics"].count_documents({}),
      "questions:", db["mock_questions"].count_documents({}))
