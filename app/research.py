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


def _extract_publisher_excerpt(url, max_chars=7000):
    """Fetch and extract public article text from an already-resolved publisher URL."""
    try:
        response = SESSION.get(url, timeout=(8, 20), allow_redirects=True)
        response.raise_for_status()
        final_url = response.url
        final_host = urlparse(final_url).netloc.lower()
        if final_host.endswith("news.google.com"):
            log.info("Publisher redirect returned to Google News; skipping: %s", final_url)
            return None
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
            log.info("Insufficient article body from publisher %s (only %d chars)",
                     urlparse(final_url).netloc, len(excerpt))
            return None
        return {"url": final_url, "excerpt": excerpt}
    except requests.RequestException as exc:
        log.info("Could not fetch publisher article %s: %s", url, exc)
        return None
    except Exception as exc:
        log.info("Could not extract publisher article %s: %s", url, exc)
        return None


def fetch_primary_excerpts(urls, max_chars=7000):
    """Resolve Google News links in one batch, then extract public publisher pages.

    Results align with input URLs. Unresolvable, blocked, or paywalled sources
    return None; no access restrictions are bypassed.
    """
    urls = list(urls)
    resolved = {}
    google_positions = [
        i for i, url in enumerate(urls)
        if urlparse(url).netloc.lower().endswith("news.google.com")
    ]
    google_urls = [urls[i] for i in google_positions]

    if google_urls:
        try:
            # Batch mode shares one Google decoding request across the topic's
            # links instead of making a separate decode request per article.
            decoded_results = gnewsdecoder(google_urls, interval=1, timeout=25)
            if isinstance(decoded_results, dict):
                decoded_results = [decoded_results]
            if not isinstance(decoded_results, list):
                decoded_results = []
            for position, result in zip(google_positions, decoded_results):
                if not isinstance(result, dict) or not result.get("success"):
                    message = result.get("message", "unknown decoder response") if isinstance(result, dict) else "missing decoder result"
                    log.info("Google News link could not be decoded: %s", message)
                    continue
                publisher_url = result.get("decoded_url", "")
                parsed = urlparse(publisher_url)
                if parsed.scheme not in ("http", "https") or not parsed.netloc:
                    log.info("Google News decoder returned an invalid publisher URL")
                    continue
                if parsed.netloc.lower().endswith("news.google.com"):
                    log.info("Google News decoder returned another Google URL; skipping")
                    continue
                resolved[position] = publisher_url
                log.info("Resolved Google News link to publisher: %s", parsed.netloc)
            if len(decoded_results) != len(google_urls):
                log.warning("Google News decoder returned %d results for %d links",
                            len(decoded_results), len(google_urls))
        except Exception as exc:
            log.warning("Google News batch decoding failed: %s", exc)

    output = []
    for index, original_url in enumerate(urls):
        host = urlparse(original_url).netloc.lower()
        if host.endswith("news.google.com"):
            publisher_url = resolved.get(index)
            if not publisher_url:
                output.append(None)
                continue
        else:
            publisher_url = original_url
        output.append(_extract_publisher_excerpt(publisher_url, max_chars=max_chars))
    return output


def fetch_primary_excerpt(url, max_chars=7000):
    """Backward-compatible single-link wrapper around the batch extractor."""
    results = fetch_primary_excerpts([url], max_chars=max_chars)
    return results[0] if results else None
