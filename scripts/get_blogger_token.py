"""One-time local OAuth helper. Download a Desktop OAuth client JSON first."""
import json
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/blogger"]

def main():
    client_file = Path("client_secret.json")
    if not client_file.exists():
        raise SystemExit("Put your downloaded Desktop OAuth client JSON at ./client_secret.json")
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES)
    creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    if not creds.refresh_token:
        raise SystemExit("No refresh token returned. Revoke prior app consent and authorize again.")
    print("\nSave these as GitHub Actions secrets (do not commit them):")
    print("BLOGGER_CLIENT_ID=" + creds.client_id)
    print("BLOGGER_CLIENT_SECRET=" + creds.client_secret)
    print("BLOGGER_REFRESH_TOKEN=" + creds.refresh_token)
    print("\nDelete client_secret.json after use and keep the refresh token private.")

if __name__ == "__main__":
    main()
