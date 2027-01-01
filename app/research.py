import logging
from urllib.parse import quote, urlparse

import feedparser
import requests
import trafilatura
from bs4 import BeautifulSoup
from tenacity import retry, stop_after_attempt, wait_exponential

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LifestyleDoseResearchBot/1.0; +https://thelifestyledose4u.blogspot.com/)"
}
log = logging.getLogger(__name__)
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
def search_news(query, limit=8):
    # Google News RSS results are discovery leads, not verified facts.
    url = "https://news.google.com/rss/search?q=" + quote(query) + "&hl=en-US&gl=US&ceid=US:en"
    response = SESSION.get(url, timeout=20)
    response.raise_for_status()
    feed = feedparser.parse(response.content)
    out = []
    for entry in feed.entries[:limit]:
        out.append({
            "title": getattr(entry, "title", ""),
            "link": getattr(entry, "link", ""),
            "published": getattr(entry, "published", ""),
            "summary": BeautifulSoup(
                getattr(entry, "summary", ""), "html.parser"
            ).get_text(" ", strip=True)[:1200],
        })
    return out


def fetch_primary_excerpt(url, max_chars=7000):
    """Resolve a news redirect and extract the publisher's article body.

    Returns {url, excerpt}; returns None when only a headline/snippet is
    available. Does not attempt to bypass paywalls or access restrictions.
    """
    try:
        response = SESSION.get(url, timeout=(8, 20), allow_redirects=True)
        response.raise_for_status()
        final_url = response.url
        content_type = response.headers.get("content-type", "").lower()
        if "html" not in content_type and "text/" not in content_type:
            return None

        downloaded = response.text
        extracted = trafilatura.extract(
            downloaded,
            url=final_url,
            include_comments=False,
            include_tables=True,
            include_links=False,
            favor_recall=True,
            deduplicate=True,
        )
        if not extracted:
            # Conservative fallback for ordinary article HTML.
            soup = BeautifulSoup(downloaded, "html.parser")
            for node in soup(["script", "style", "nav", "footer", "header",
                              "aside", "form", "noscript"]):
                node.decompose()
            candidates = soup.find_all(["article", "main"])
            if candidates:
                text = " ".join(candidates[0].get_text(" ", strip=True).split())
            else:
                text = " ".join(soup.get_text(" ", strip=True).split())
            extracted = text if len(text) >= 800 else ""

        excerpt = " ".join(extracted.split())[:max_chars]
        if len(excerpt) < 800:
            log.info("Insufficient article body from %s (only %d chars)",
                     urlparse(final_url).netloc, len(excerpt))
            return None
        return {"url": final_url, "excerpt": excerpt}
    except requests.RequestException as exc:
        log.info("Could not fetch research source %s: %s", url, exc)
        return None
    except Exception as exc:
        log.info("Could not extract research source %s: %s", url, exc)
        return None
