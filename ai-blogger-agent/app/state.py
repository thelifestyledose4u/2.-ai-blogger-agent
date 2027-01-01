import json
from pathlib import Path
from datetime import datetime, timezone

DATA = Path("data")
TOPICS_FILE = DATA / "published_topics.json"
LOG_FILE = DATA / "publishing_log.json"

def _load(path):
    if not path.exists():
        return []
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []

def seen_topics():
    return set(_load(TOPICS_FILE))

def record_topic(topic_key, title, post_id=None, url=None, status="published"):
    DATA.mkdir(exist_ok=True)
    topics = _load(TOPICS_FILE)
    if topic_key not in topics:
        topics.append(topic_key)
    TOPICS_FILE.write_text(json.dumps(topics[-1000:], indent=2), encoding="utf-8")
    log = _load(LOG_FILE)
    log.append({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "topic_key": topic_key, "title": title, "post_id": post_id,
        "url": url, "status": status
    })
    LOG_FILE.write_text(json.dumps(log[-2000:], indent=2), encoding="utf-8")
