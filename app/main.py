import hashlib
import logging
import time

from app.config import settings
from app.trends import fetch_trending_topics
from app.research import search_news, fetch_primary_excerpts
from app.ai import write_article
from app.quality import validate_article
from app.state import seen_topics, record_topic
from app.blogger import service_from_refresh_token, publish_post
from app.images import add_feature_image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("blogger-agent")

MIN_SOURCE_CHARS = 800
MIN_TOTAL_EVIDENCE_CHARS = 2000

def topic_key(title):
    return hashlib.sha256(" ".join(title.lower().split()).encode()).hexdigest()

def main():
    if not settings.gemini_api_key and not settings.groq_api_key:
        raise SystemExit("Set GEMINI_API_KEY and/or GROQ_API_KEY.")
    if not settings.dry_run and not settings.blogger_ready:
        raise SystemExit("Blogger credentials are incomplete.")
    service = None
    if not settings.dry_run:
        service = service_from_refresh_token(
            settings.blogger_client_id, settings.blogger_client_secret,
            settings.blogger_refresh_token
        )

    existing = seen_topics()
    trends = fetch_trending_topics(settings.target_country, limit=30)
    if not trends:
        raise SystemExit("No Google Trends RSS items received.")

    approved = 0
    for topic in trends:
        if approved >= settings.max_articles:
            break
        key = topic_key(topic["title"])
        if key in existing:
            continue

        try:
            news = search_news(topic["title"], limit=8)
            if len(news) < 2:
                log.info("Skipping %s: insufficient news leads", topic["title"])
                continue

            excerpts = []
            seen_urls = set()
            research_leads = news[:8]
            extracted_results = fetch_primary_excerpts(
                [item["link"] for item in research_leads]
            )
            for item, extracted in zip(research_leads, extracted_results):
                if not extracted:
                    continue
                source_url = extracted["url"]
                if source_url in seen_urls:
                    continue
                seen_urls.add(source_url)
                item["source_url"] = source_url
                excerpts.append({
                    "url": source_url,
                    "title": item.get("title", ""),
                    "excerpt": extracted["excerpt"],
                })

            substantive = [x for x in excerpts if len(x["excerpt"]) >= MIN_SOURCE_CHARS]
            total_chars = sum(len(x["excerpt"]) for x in substantive)
            if len(substantive) < 2 or total_chars < MIN_TOTAL_EVIDENCE_CHARS:
                log.info(
                    "Skipping %s: insufficient full-text research (%d sources, %d chars)",
                    topic["title"], len(substantive), total_chars
                )
                continue

            # Give the writer only verified publisher URLs and extracted article
            # bodies. Google News RSS links remain discovery leads and are not
            # passed into the evidence set used to draft the article.
            verified_sources = [
                {
                    "title": item.get("title", ""),
                    "link": item["url"],
                    "summary": item["excerpt"][:1200],
                }
                for item in substantive
            ]
            article = write_article(
                topic, verified_sources, substantive,
                settings.gemini_api_key, settings.groq_api_key
            )
            ok, errors = validate_article(article, verified_sources)
            if not ok:
                log.warning("Quality gate rejected %r: %s",
                            topic["title"], "; ".join(errors))
                continue

            article = add_feature_image(article)
            if settings.dry_run:
                word_count = len(article["html"].split())
                log.info("DRY RUN approved: %s (%s words)", article["title"], word_count)
                approved += 1
                continue

            result = publish_post(service, settings.blogger_blog_id, article)
            record_topic(key, article["title"], result.get("id"), result.get("url"))
            existing.add(key)
            approved += 1
            log.info("Published: %s", result.get("url"))
            time.sleep(2)

        except Exception:
            # One unavailable topic/provider must not crash the entire scheduled run.
            log.exception("Topic processing failed for %r; continuing to next topic",
                          topic.get("title", "unknown"))
            continue

    log.info("Run complete. Approved/published this run: %d", approved)

if __name__ == "__main__":
    main()
