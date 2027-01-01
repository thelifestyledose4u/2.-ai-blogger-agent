import hashlib
import logging
import time
from app.config import settings
from app.trends import fetch_trending_topics
from app.research import search_news, fetch_primary_excerpt
from app.ai import write_article
from app.quality import validate_article
from app.state import seen_topics, record_topic
from app.blogger import service_from_refresh_token, publish_post
from app.images import add_feature_image

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("blogger-agent")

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
    published = 0
    for topic in trends:
        if published >= settings.max_articles:
            break
        key = topic_key(topic["title"])
        if key in existing:
            continue
        news = search_news(topic["title"], limit=8)
        if len(news) < 2:
            log.info("Skipping %s: insufficient news leads", topic["title"])
            continue
        excerpts = []
        for item in news[:4]:
            excerpt = fetch_primary_excerpt(item["link"])
            if excerpt:
                excerpts.append({"url": item["link"], "excerpt": excerpt})
        article = write_article(topic, news, excerpts,
                                settings.gemini_api_key, settings.groq_api_key)
        ok, errors = validate_article(article, news)
        if not ok:
            log.warning("Quality gate rejected %r: %s", topic["title"], "; ".join(errors))
            continue
        article = add_feature_image(article)
        if settings.dry_run:
            log.info("DRY RUN approved: %s (%s words)", article["title"],
                     len(article["html"].split()))
            # Do not mark a dry-run topic as published; it should be eligible
            # for a later live run after the owner reviews the output.
            published += 1
            continue

        # Publish only after validation. On an ambiguous timeout, the workflow state
        # may not yet contain the post ID; check Blogger posts before retrying manually.
        try:
            result = publish_post(service, settings.blogger_blog_id, article)
        except Exception:
            log.exception("Blogger publishing failed for %s", article["title"])
            raise
        record_topic(key, article["title"], result.get("id"), result.get("url"))
        existing.add(key)
        published += 1
        log.info("Published: %s", result.get("url"))
        time.sleep(2)

    log.info("Run complete. Approved/published this run: %d", published)

if __name__ == "__main__":
    main()
