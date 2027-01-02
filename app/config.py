import os
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    groq_api_key: str = os.getenv("GROQ_API_KEY", "")
    blogger_client_id: str = os.getenv("BLOGGER_CLIENT_ID", "")
    blogger_client_secret: str = os.getenv("BLOGGER_CLIENT_SECRET", "")
    blogger_refresh_token: str = os.getenv("BLOGGER_REFRESH_TOKEN", "")
    blogger_blog_id: str = os.getenv("BLOGGER_BLOG_ID", "")
    target_country: str = os.getenv("TARGET_COUNTRY", "US")
    max_articles: int = max(1, min(int(os.getenv("MAX_ARTICLES_PER_RUN", "1")), 1))
    dry_run: bool = os.getenv("DRY_RUN", "true").lower() == "true"
    blogger_draft_only: bool = os.getenv("BLOGGER_DRAFT_ONLY", "true").lower() == "true"

    @property
    def blogger_ready(self) -> bool:
        return all([self.blogger_client_id, self.blogger_client_secret,
                    self.blogger_refresh_token, self.blogger_blog_id])

settings = Settings()
