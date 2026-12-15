"""ATS score + JD matcher. Pure Python, no AI: keyword matching against a role keyword list."""
import csv
import io
import re
from collections import Counter

MAX_UPLOAD = 2 * 1024 * 1024
ALLOWED = (".pdf", ".docx", ".txt")


def extract_text(filename, data):
    name = (filename or "").lower()
    if not name.endswith(ALLOWED):
        raise ValueError("Only PDF, DOCX or TXT files are allowed.")
    if len(data) > MAX_UPLOAD:
        raise ValueError("File is too big (max 2 MB).")
    try:
        if name.endswith(".txt"):
            return data.decode("utf-8", "ignore")
        if name.endswith(".pdf"):
            from pypdf import PdfReader
            r = PdfReader(io.BytesIO(data))
            return "\n".join((p.extract_text() or "") for p in r.pages[:10])
        import docx
        d = docx.Document(io.BytesIO(data))
        parts = [p.text for p in d.paragraphs]
        for t in d.tables:
            for row in t.rows:
                parts += [c.text for c in row.cells]
        return "\n".join(parts)
    except Exception:
        raise ValueError("Could not read this file. Try another file or paste the text.")


def _pat(term):
    words = [re.escape(w) for w in re.split(r"[\s\-/]+", term.strip().lower()) if w]
    return re.compile(r"(?<![a-z0-9+#])" + r"[\s\-/]+".join(words) + r"(?![a-z0-9+#])")


def has_term(text_l, term):
    return bool(_pat(term).search(text_l))


def kw_match(text, keywords):
    """keywords: list of dicts {keyword, weight, aliases:[...]}. Returns (matched, missing, coverage 0-1)."""
    t = text.lower()
    matched, missing, got, total = [], [], 0, 0
    for k in keywords:
        w = k.get("weight", 1)
        total += w
        if any(has_term(t, x) for x in [k["keyword"]] + list(k.get("aliases") or [])):
            matched.append(k)
            got += w
        else:
            missing.append(k)
    missing.sort(key=lambda k: -k.get("weight", 1))
    return matched, missing, (got / total if total else 0)


SECTIONS = {
    "Experience": r"\b(experience|employment|work history|internship)\b",
    "Education": r"\b(education|academic|qualification|degree|b\.?tech|bachelor|master)\b",
    "Skills": r"\b(skills|technical skills|technologies|tools)\b",
    "Projects": r"\b(projects?|portfolio)\b",
}
VERBS = ("built", "developed", "designed", "implemented", "created", "led", "managed", "improved",
         "optimized", "reduced", "increased", "automated", "deployed", "launched", "analyzed",
         "migrated", "integrated", "tested", "maintained", "delivered", "resolved", "configured")


def score_resume(text, keywords, benchmark=None):
    t = text.lower()
    n_words = len(re.findall(r"\w+", t))
    matched, missing, cov = kw_match(text, keywords)
    target = min(0.85, max(0.35, benchmark or 0.6))
    kw_pts = round(45 * min(1, cov / target), 1)
    found = [s for s, p in SECTIONS.items() if re.search(p, t)]
    sec_pts = min(15, len(found) * 5) if len(found) < 3 else 15
    email = bool(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text))
    phone = bool(re.search(r"(\+?\d[\d\s\-()]{8,}\d)", text))
    link = bool(re.search(r"linkedin\.com|github\.com", t))
    con_pts = 4 * email + 3 * phone + 3 * link
    verbs = sum(1 for v in VERBS if re.search(r"\b" + v + r"\b", t))
    metrics = len(re.findall(r"\d+\s?%|\b\d{2,}\+?\s?(users|customers|requests|projects|ms|clients|records)|\$\s?\d+|\b\d+x\b", t))
    bullets = len(re.findall(r"^\s*[-•*▪●]", text, re.M))
    qual_pts = min(7, verbs * 1.2) + min(7, metrics * 2.3) + min(6, bullets * 1.0)
    qual_pts = round(qual_pts, 1)
    if 250 <= n_words <= 1100:
        len_pts = 10
    elif 150 <= n_words < 250 or 1100 < n_words <= 1500:
        len_pts = 6
    else:
        len_pts = 2 if n_words >= 50 else 0
    total = round(min(100, kw_pts + sec_pts + con_pts + qual_pts + len_pts))
    tips = []
    if missing:
        tips.append("Add these important skills (only if you really have them): " + ", ".join(k["keyword"] for k in missing[:6]) + ".")
    for s in SECTIONS:
        if s not in found:
            tips.append(f"Add a clear '{s}' section heading.")
    if not email:
        tips.append("Add your email address.")
    if not phone:
        tips.append("Add your phone number.")
    if not link:
        tips.append("Add your LinkedIn or GitHub link.")
    if verbs < 4:
        tips.append("Start bullet points with action words (Built, Developed, Improved...).")
    if metrics < 2:
        tips.append("Add numbers to show impact (e.g. 'reduced load time by 30%').")
    if bullets < 4:
        tips.append("Use bullet points (-, •) for achievements.")
    if n_words < 250:
        tips.append("Resume looks short. Add more detail about projects and work.")
    if n_words > 1100:
        tips.append("Resume is long. Try to keep it to 1-2 pages.")
    return {
        "score": total,
        "parts": [("Keywords", kw_pts, 45), ("Sections", sec_pts, 15), ("Contact", con_pts, 10),
                  ("Writing quality", qual_pts, 20), ("Length", len_pts, 10)],
        "matched": [k["keyword"] for k in matched], "missing": [k["keyword"] for k in missing],
        "coverage": round(cov * 100), "words": n_words, "tips": tips[:8],
    }


STOP = set("""a an the and or of to in for with on at by from as is are was were be been being this that these those
it its we you your our their they he she i will can may must should would could have has had do does did not no
but if than then so such into over under about across per via etc using use used work working team teams
experience years year strong good excellent ability able knowledge skills skill required requirements responsibilities
responsible role job position candidate looking seeking company join plus preferred must-have nice including include
across ensure support within new other more also well all any both each who what which where when how""".split())


def jd_terms(jd, keywords, limit=30):
    """Important terms in a JD: known role keywords found in it + frequent words/bigrams."""
    t = jd.lower()
    terms = {}
    for k in keywords:
        for x in [k["keyword"]] + list(k.get("aliases") or []):
            if has_term(t, x):
                terms[k["keyword"].lower()] = (k["keyword"], 100 + k.get("weight", 1))
                break
    words = [w for w in re.findall(r"[a-z][a-z0-9+#.]*[a-z0-9+#]|[a-z]", t) if w not in STOP and len(w) > 2]
    c = Counter(words)
    c.update(" ".join(p) for p in zip(words, words[1:]) if p[0] not in STOP and p[1] not in STOP)
    for term, n in c.most_common(80):
        if n >= 2 and term not in terms and not any(term in k for k in terms):
            terms[term] = (term, n)
    ranked = sorted(terms.values(), key=lambda x: -x[1])[:limit]
    return [r[0] for r in ranked]


def jd_match(resume, jd, keywords):
    terms = jd_terms(jd, keywords)
    t = resume.lower()
    hit = [x for x in terms if has_term(t, x)]
    miss = [x for x in terms if x not in hit]
    pct = round(100 * len(hit) / len(terms)) if terms else 0
    known = {k["keyword"].lower() for k in keywords}
    groups = []
    for name, pick in (("Role skills", lambda x: x.lower() in known), ("Other JD terms", lambda x: x.lower() not in known)):
        tot = [x for x in terms if pick(x)]
        if tot:
            groups.append((name, len([x for x in tot if x in hit]), len(tot)))
    # what the score would be after adding the first 2 missing terms
    after = round(100 * (len(hit) + min(2, len(miss))) / len(terms)) if terms else 0
    return {"percent": pct, "matched": hit, "missing": miss, "total": len(terms),
            "groups": groups, "after2": after}


# ---------- keyword CSV / benchmark ----------
def parse_keywords_csv(raw, valid_roles):
    text = raw.decode("utf-8-sig", "ignore") if isinstance(raw, bytes) else raw
    rd = csv.DictReader(io.StringIO(text))
    need = {"role", "keyword"}
    if not rd.fieldnames or not need <= {f.strip().lower() for f in rd.fieldnames}:
        raise ValueError("CSV needs columns: role,keyword,weight,aliases")
    rows, errors, seen = [], [], set()
    for i, r in enumerate(rd, start=2):
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in r.items()}
        role, kw = r.get("role", "").lower(), r.get("keyword", "")
        if role not in valid_roles:
            errors.append(f"Row {i}: unknown role '{role}'")
            continue
        if not kw:
            errors.append(f"Row {i}: keyword is empty")
            continue
        try:
            w = int(r.get("weight") or 1)
        except ValueError:
            errors.append(f"Row {i}: weight must be a number")
            continue
        if (role, kw.lower()) in seen:
            continue
        seen.add((role, kw.lower()))
        rows.append({"role": role, "keyword": kw, "weight": max(1, min(5, w)),
                     "aliases": [a.strip() for a in r.get("aliases", "").split("|") if a.strip()]})
    if errors:
        raise ValueError("\n".join(errors[:10]))
    if not rows:
        raise ValueError("No keywords found in the file.")
    return rows


def build_benchmark(texts_by_role, keywords_by_role):
    """texts_by_role: {role: [resume text]}. Returns {role: {median, n}}: typical keyword coverage of good resumes."""
    out = {}
    for role, texts in texts_by_role.items():
        kws = keywords_by_role.get(role)
        if not kws or not texts:
            continue
        covs = sorted(kw_match(x, kws)[2] for x in texts)
        out[role] = {"median": round(covs[len(covs) // 2], 3), "n": len(covs)}
    return out


def read_resume_zip(data, valid_roles):
    """Zip of resumes named roleslug__anything.pdf|docx|txt (or in role folders)."""
    import zipfile
    zf = zipfile.ZipFile(io.BytesIO(data))
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > 200 or sum(i.file_size for i in infos) > 100 * 1024 * 1024:
        raise ValueError("Zip too large (max 200 files, 100 MB).")
    res, skipped = {}, 0
    for i in infos:
        base = i.filename.replace("\\", "/")
        parts = base.split("/")
        fname = parts[-1]
        role = fname.split("__")[0].lower() if "__" in fname else (parts[-2].lower() if len(parts) > 1 else "")
        if role not in valid_roles or not fname.lower().endswith(ALLOWED) or i.file_size > MAX_UPLOAD:
            skipped += 1
            continue
        try:
            res.setdefault(role, []).append(extract_text(fname, zf.read(i)))
        except ValueError:
            skipped += 1
    return res, skipped
