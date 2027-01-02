import re
from urllib.parse import urlparse

BANNED = [
    r"\bguaranteed cure\b", r"\b100% safe\b", r"\bwithout any risk\b",
    r"\bdiagnose yourself\b"
]

CONFIRMED_LINEUP_CLAIM = re.compile(
    r"\b(confirmed\s+(starting\s+)?line[- ]?ups?|"
    r"confirmed\s+starting\s+xi|starting\s+xi)\b",
    re.I,
)
CONFIRMED_LINEUP_EVIDENCE = re.compile(
    r"\bconfirmed\b.{0,80}\b(line[- ]?ups?|starting\s+xi)\b|"
    r"\b(line[- ]?ups?|starting\s+xi)\b.{0,80}\bconfirmed\b",
    re.I,
)
PREDICTED_LINEUP_EVIDENCE = re.compile(
    r"\b(predicted|projected|probable|expected)\b.{0,80}\b(line[- ]?ups?|starting\s+xi)\b|"
    r"\b(line[- ]?ups?|starting\s+xi)\b.{0,80}\b(predicted|projected|probable|expected)\b",
    re.I,
)


def _plain_text(html):
    return re.sub(r"<[^>]+>", " ", html or "")


def _domain(url):
    host = (urlparse(url).hostname or "").lower()
    return host.removeprefix("www.")


def validate_article(article, news):
    errors = []
    if article.get("skip"):
        return False, [article.get("reason", "Model recommended skipping")]

    title = (article.get("title") or "").strip()
    desc = (article.get("meta_description") or "").strip()
    html = (article.get("html") or "").strip()
    text = _plain_text(html)

    if not 25 <= len(title) <= 110:
        errors.append("Title must be 25-110 characters.")
    if not 70 <= len(desc) <= 170:
        errors.append("Meta description must be 70-170 characters.")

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

    researched_by_url = {}
    for item in news:
        url = item.get("link") or item.get("source_url")
        if url:
            researched_by_url[url] = item

    urls = article.get("source_urls") or []
    if not urls:
        errors.append("No source URLs supplied.")
    else:
        unknown_urls = [url for url in urls if url not in researched_by_url]
        if unknown_urls:
            errors.append(
                f"{len(unknown_urls)} cited source URL(s) were not in the verified research set."
            )
        known_urls = [url for url in urls if url in researched_by_url]
        domains = {_domain(url) for url in known_urls}
        if len(domains) < 2:
            errors.append("At least two distinct verified publisher domains must be cited.")

    for url in urls:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            errors.append("Invalid source URL.")
            break

    html_links = set(re.findall(r'href\\s*=\\s*["\\']([^"\\']+)["\\']', html, re.I))
    for url in urls:
        if url in researched_by_url and url not in html_links:
            errors.append("Every cited source URL must be linked in the article's source note.")
            break

    # Confirmed-lineup claims require explicit support from two independent sources.
    if CONFIRMED_LINEUP_CLAIM.search(title + " " + text):
        confirming_domains = set()
        for url in urls:
            source = researched_by_url.get(url)
            if not source:
                continue
            evidence = (source.get("title") or "") + " " + (source.get("summary") or "")
            if CONFIRMED_LINEUP_EVIDENCE.search(evidence):
                confirming_domains.add(_domain(url))
        if len(confirming_domains) < 2:
            errors.append(
                "Confirmed-lineup claims need explicit confirmation in at least two "
                "independent verified publisher sources; otherwise label them predicted "
                "or remove the claim."
            )

    if re.search(r"<script\b|javascript:", html, re.I):
        errors.append("Unsafe HTML detected.")
    return not errors, errors
