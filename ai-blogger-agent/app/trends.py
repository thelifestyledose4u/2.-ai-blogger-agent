import feedparser
from urllib.parse import quote
from datetime import datetime, timezone
from dateutil import parser as dateparser

def fetch_trending_topics(country="US", limit=30):
    # Google Trends public trending RSS. It is an unofficial public feed;
    # availability/format may change. No scraping or pytrends dependency.
    url = f"https://trends.google.com/trending/rss?geo={quote(country)}"
    feed = feedparser.parse(url)
    items = []
    for entry in feed.entries[:limit]:
        title = (getattr(entry, "title", "") or "").strip()
        if not title:
            continue
        published = getattr(entry, "published", "")
        try:
            dt = dateparser.parse(published).astimezone(timezone.utc).isoformat() if published else ""
        except Exception:
            dt = ""
        items.append({
            "title": title,
            "traffic": getattr(entry, "ht_approx_traffic", ""),
            "published": dt,
            "link": getattr(entry, "link", "")
        })
    return items
