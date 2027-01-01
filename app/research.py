import logging
from urllib.parse import quote, urlparse

import feedparser
import requests
import trafilatura
from googlenewsdecoder import gnewsdecoder
from bs4 import BeautifulSoup
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_random_exponential,
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LifestyleDoseResearchBot/1.0; +https://thelifestyledose4u.blogspot.com/)",
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
}
log = logging.getLogger(__name__)
SESSION = requests.Session()
SESSION.headers.update(HEADERS)


def _retryable_http_error(exc):
    if isinstance(exc, requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else 0
        return status == 429 or status >= 500
    return isinstance(exc, (requests.Timeout, requests.ConnectionError))


@retry(
    retry=retry_if_exception(_retryable_http_error),
    stop=stop_after_attempt(4),
    wait=wait_random_exponential(multiplier=2, min=5, max=45),
    reraise=True,
)
def _download_rss(url):
    response = SESSION.get(url, timeout=(10, 30))
    response.raise_for_status()
    return response.content


def _parse_news_feed(content, limit):
    feed = feedparser.parse(content)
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


def search_news(query, limit=8):
    # Google News RSS is the primary discovery source. Bing News RSS is a
    # fallback when Google temporarily rate-limits or returns server errors.
    google_url = (
        "https://news.google.com/rss/search?q=" + quote(query)
        + "&hl=en-US&gl=US&ceid=US:en"
    )
    try:
        items = _parse_news_feed(_download_rss(google_url), limit)
        if items:
            return items
        log.warning("Google News returned no RSS entries for %r; trying Bing News", query)
    except requests.RequestException as exc:
        log.warning("Google News unavailable for %r: %s; trying Bing News", query, exc)

    bing_url = (
        "https://www.bing.com/news/search?q=" + quote(query)
        + "&format=rss&setlang=en-us&cc=us"
    )
    try:
        items = _parse_news_feed(_download_rss(bing_url), limit)
        if not items:
            log.warning("Bing News returned no RSS entries for %r", query)
        return items
    except requests.RequestException as exc:
        log.warning("Bing News also unavailable for %r: %s", query, exc)
        return []


def fetch_primary_excerpt(url, max_chars=7000):
    """Resolve a news redirect and extract the publisher's article body.

    Returns {url, excerpt}; returns None when only a headline/snippet is
    available. Does not attempt to bypass paywalls or access restrictions.
    """
    try:
        # Google News RSS links are opaque wrappers, not publisher URLs.
        # Decode them first; downloading the wrapper often returns 429 or
        # a non-article response. Bing RSS links normally point directly
        # to publishers and do not need this step.
        parsed_url = urlparse(url)
        if parsed_url.netloc.lower().endswith("news.google.com"):
            decoded = gnewsdecoder(url, interval=1, timeout=15)
            if not decoded or not decoded.get("success") or not decoded.get("decoded_url"):
                log.info("Could not decode Google News article URL; skipping source: %s", url)
                return None
            url = decoded["decoded_url"]
            log.info("Resolved Google News link to publisher: %s", urlparse(url).netloc)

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
