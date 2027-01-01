import re
from urllib.parse import urlparse

BANNED = [
    r"\bguaranteed cure\b", r"\b100% safe\b", r"\bwithout any risk\b",
    r"\bdiagnose yourself\b"
]

def validate_article(article, news):
    errors = []
    if article.get("skip"):
        return False, [article.get("reason", "Model recommended skipping")]
    title = (article.get("title") or "").strip()
    desc = (article.get("meta_description") or "").strip()
    html = (article.get("html") or "").strip()
    if not 25 <= len(title) <= 110:
        errors.append("Title must be 25–110 characters.")
    if not 70 <= len(desc) <= 170:
        errors.append("Meta description must be 70–170 characters.")
    text = re.sub(r"<[^>]+>", " ", html)
    words = re.findall(r"\b[\w'-]+\b", text)
    if len(words) < 450:
        errors.append(f"Article is too short ({len(words)} words; minimum 450).")
    if len(words) > 2200:
        errors.append(f"Article is unusually long ({len(words)} words; maximum 2200).")
    if len(re.findall(r"<h2\b", html, re.I)) < 2:
        errors.append("Article needs at least two H2 sections.")
    if not re.search(r"<p\b", html, re.I):
        errors.append("Article has no paragraph markup.")
    for pattern in BANNED:
        if re.search(pattern, text, re.I):
            errors.append(f"Potentially unsafe absolute claim detected: {pattern}")
    urls = article.get("source_urls") or []
    valid_news_urls = {x.get("link") for x in news}
    if not urls:
        errors.append("No source URLs supplied.")
    if not any(u in valid_news_urls for u in urls):
        errors.append("No cited source URL matches the research results.")
    for u in urls:
        if urlparse(u).scheme not in ("http", "https"):
            errors.append("Invalid source URL.")
            break
    if re.search(r"<script\b|javascript:", html, re.I):
        errors.append("Unsafe HTML detected.")
    return not errors, errors
