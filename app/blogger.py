from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = ["https://www.googleapis.com/auth/blogger"]

def service_from_refresh_token(client_id, client_secret, refresh_token):
    creds = Credentials(
        None, refresh_token=refresh_token, token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id, client_secret=client_secret, scopes=SCOPES
    )
    creds.refresh(Request())
    return build("blogger", "v3", credentials=creds, cache_discovery=False)

def publish_post(service, blog_id, article, is_draft=False):
    labels = article.get("labels") or ["Trending"]
    body = {
        "kind": "blogger#post",
        "title": article["title"],
        "content": article["html"],
        "labels": [str(x)[:50] for x in labels[:10]],
        "customMetaData": article.get("meta_description", "")
    }
    return service.posts().insert(
        blogId=blog_id, body=body, isDraft=is_draft
    ).execute()
