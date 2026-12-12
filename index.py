# Vercel entry point (Vercel looks for `app` in index.py). Local: use `python run.py`.
from app import create_app

app = create_app()
