"""Copy app/static -> public/static so Vercel's CDN serves CSS/JS/logo.
Run once after you change anything inside app/static, then commit `public/`."""
import os, shutil
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dst = os.path.join(root, "public", "static")
shutil.rmtree(dst, ignore_errors=True)
shutil.copytree(os.path.join(root, "app", "static"), dst)
print("copied to", dst)
