import feedparser
from urllib.parse import quote
from bs4 import BeautifulSoup
import requests
from tenacity import retry, stop_after_attempt, wait_exponential

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; BloggerResearchBot/1.0)"}

@retry(stop=stop_after_attempt(3), wait=wait_exponential(min=1, max=8))
def search_news(query, limit=8):
    # Google News RSS search; results are leads, not proof.
    url = "https://news.google.com/rss/search?q=" + quote(query) + "&hl=en-US&gl=US&ceid=US:en"
    feed = feedparser.parse(url)
    out = []
    for e in feed.entries[:limit]:
        out.append({
            "title": getattr(e, "title", ""),
            "link": getattr(e, "link", ""),
            "published": getattr(e, "published", ""),
            "summary": BeautifulSoup(getattr(e, "summary", ""), "html.parser").get_text(" ", strip=True)[:1200]
        })
    return out

def fetch_primary_excerpt(url, max_chars=5000):
    # Best-effort page extraction. Robots, paywalls and site terms still apply.
    try:
        r = requests.get(url, headers=HEADERS, timeout=12)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for node in soup(["script", "style", "nav", "footer", "header", "aside"]):
            node.decompose()
        text = " ".join(soup.get_text(" ", strip=True).split())
        return text[:max_chars]
    except Exception:
        return ""
