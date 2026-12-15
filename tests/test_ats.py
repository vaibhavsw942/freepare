import io
import zipfile

import pytest

from app import ats
from tests.test_app import client, post, signup, token  # noqa: F401

GOOD = """Jane Doe
jane@x.com | +91 98765 43210 | linkedin.com/in/jane | github.com/jane
Skills
Python, Django, Flask, FastAPI, REST API, SQL, PostgreSQL, Git, Docker, pytest, Redis, Celery, AWS, Linux
Experience
- Built REST API services with Django serving 50000 users and reduced latency by 35%
- Developed Celery workers, improved throughput by 2x and deployed with Docker on AWS
- Designed PostgreSQL schemas, optimized queries and automated CI/CD pipelines
- Implemented pytest unit testing and led code reviews for a team of 5
Projects
- Created a Flask blog with JWT login; integrated Redis caching
Education
B.Tech Computer Science
""" + ("Maintained services and delivered features on time. " * 40)

KW = [{"keyword": "Python", "weight": 3, "aliases": []}, {"keyword": "C++", "weight": 2, "aliases": []},
      {"keyword": "Node.js", "weight": 2, "aliases": ["nodejs"]}, {"keyword": "Java", "weight": 2, "aliases": []}]


def test_keyword_matching_edge_cases():
    m, miss, cov = ats.kw_match("I know c++, nodejs and javascript", KW)
    names = [k["keyword"] for k in m]
    assert "C++" in names and "Node.js" in names and "Java" not in names  # javascript != java
    assert "Python" not in names


def test_good_vs_weak():
    kws = [{"keyword": k, "weight": 2, "aliases": []} for k in ["Python", "Django", "Flask", "SQL", "Docker", "Git"]]
    good, weak = ats.score_resume(GOOD, kws), ats.score_resume("I like computers. python", kws)
    assert good["score"] > 70 and weak["score"] < 30 and good["score"] > weak["score"]
    assert weak["tips"]


def test_jd_match():
    jd = "We need a Python developer with Django and Kubernetes experience. Django REST skills, Kubernetes deployments."
    r = ats.jd_match("Python and Django developer", jd, KW)
    assert "python" in [x.lower() for x in r["matched"]]
    assert any("kubernetes" in x for x in r["missing"])


def test_extract_text_and_limits():
    assert "hello" in ats.extract_text("a.txt", b"hello")
    with pytest.raises(ValueError):
        ats.extract_text("a.exe", b"x")
    with pytest.raises(ValueError):
        ats.extract_text("a.txt", b"x" * (ats.MAX_UPLOAD + 1))
    import docx
    d = docx.Document(); d.add_paragraph("Python developer"); b = io.BytesIO(); d.save(b)
    assert "Python developer" in ats.extract_text("r.docx", b.getvalue())


def test_seeded_keywords(client):
    c, app = client
    assert app.db["ats_keywords"].count_documents({}) == 500
    assert app.db["ats_keywords"].count_documents({"role": "data-analyst"}) == 25


def test_user_pages(client):
    c, app = client
    assert c.get("/ats").status_code == 302
    signup(c)
    post(c, "/roles/python-developer/select")
    assert "Check your resume" in c.get("/ats").get_data(as_text=True)
    r = post(c, "/ats", {"resume_text": GOOD, "role": "python-developer"}, token(c, "/ats"))
    assert "keyword match" in r.get_data(as_text=True)
    assert app.db["ats_checks"].count_documents({"kind": "ats"}) == 1
    assert "Jane" not in str(app.db["ats_checks"].find())  # resume text not stored
    r = c.post("/ats", data={"_csrf": token(c, "/ats"), "role": "python-developer",
                             "resume": (io.BytesIO(GOOD.encode()), "cv.txt")}, content_type="multipart/form-data")
    assert "keyword match" in r.get_data(as_text=True)
    r = post(c, "/jd", {"resume_text": GOOD, "jd": "Python Django Docker AWS developer needed. " * 6, "role": "python-developer"}, token(c, "/jd"))
    assert "JD terms found" in r.get_data(as_text=True)
    assert "Coming soon" in c.get("/interview").get_data(as_text=True)
    assert c.get("/admin/ats").status_code == 403


def test_admin_ats_upload(client):
    c, app = client
    signup(c, "admin@x.com")
    assert c.get("/admin/ats").status_code == 200
    bad = c.post("/admin/ats/keywords", data={"_csrf": token(c, "/admin/ats"), "file": (io.BytesIO(b"role,keyword\nnope,x\n"), "k.csv")},
                 content_type="multipart/form-data", follow_redirects=True)
    assert "unknown role" in bad.get_data(as_text=True)
    ok = c.post("/admin/ats/keywords", data={"_csrf": token(c, "/admin/ats"), "file": (io.BytesIO(b"role,keyword,weight,aliases\ndata-analyst,Alteryx,3,alter yx\n"), "k.csv")},
                content_type="multipart/form-data", follow_redirects=True)
    assert "Saved 1 keywords" in ok.get_data(as_text=True)
    assert app.db["ats_keywords"].count_documents({"role": "data-analyst"}) == 1
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        z.writestr("python-developer__a.txt", GOOD)
        z.writestr("python-developer__b.txt", GOOD)
        z.writestr("random.txt", "x")
    r = c.post("/admin/ats/resumes", data={"_csrf": token(c, "/admin/ats"), "file": (io.BytesIO(zb.getvalue()), "r.zip")},
               content_type="multipart/form-data", follow_redirects=True)
    assert "Learned from 2 resumes" in r.get_data(as_text=True)
    assert app.db["ats_benchmark"].find_one({"role": "python-developer"})["n"] == 2
    assert b"Alteryx" in c.get("/admin/ats/keywords.csv").data
