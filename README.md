# AI Blogger Agent (GitHub Actions + Blogger)

A Python automation starter that reads US Google Trends RSS, researches topics using Google News RSS and accessible article pages, drafts with Gemini first and Groq as fallback, runs deterministic quality checks, then publishes to Blogger through the official Blogger API.

## Important editorial limitation

This is an automation starter, not a guarantee of factual accuracy or SEO performance. The quality gate checks structure, length, basic HTML safety and source-link presence; it does **not** independently prove every sentence. Start with `DRY_RUN=true`, review several outputs, and only then enable automatic publishing. Consider requiring human approval for health, finance, legal, politics, emergencies, allegations, and other high-impact subjects. The prompt tells the model to skip topics it cannot responsibly cover, but prompts are not a safety guarantee.

## Architecture

1. Google Trends RSS (`geo=US`) supplies trending topic candidates.
2. Google News RSS provides research leads; a best-effort fetch extracts accessible page text.
3. Gemini API is primary; Groq is fallback.
4. Validation rejects weak/unsafe-format articles and requires at least one research URL to be included.
5. A Wikimedia Commons search optionally adds a reusable feature image with creator/license attribution.
6. Blogger API v3 publishes the HTML post.
7. Live publishing records are tracked in JSON files under `data/`. During dry runs, approved articles are saved as JSON files under `drafts/` and uploaded as a downloadable GitHub Actions artifact (kept for 14 days).

No paid AI API is required. Free tiers and quotas can change; configure both providers and monitor their dashboards. This project does not generate images: it avoids unreliable promises of free image-generation quotas and avoids unlicensed hotlinked images. Add only images you own or have permission to use, with required attribution/license details.

## 1. Create the Blogger blog

1. Create or select a blog at https://www.blogger.com/.
2. Open Blogger Settings and confirm the blog is public and ready.
3. Copy the numeric Blog ID. You can find it in Blogger's dashboard URL or retrieve it through the Blogger API.

## 2. Create Google OAuth credentials

1. Open https://console.cloud.google.com/ and create/select a Google Cloud project.
2. Enable **Blogger API** for that project.
3. Configure the OAuth consent screen. Add the Blogger scope:
   `https://www.googleapis.com/auth/blogger`
4. Create an OAuth Client ID (Desktop app is suitable for the one-time local token flow).
5. Download the Desktop OAuth client JSON and save it as `client_secret.json` in the project root (do not commit it).
6. Install requirements and run `python scripts/get_blogger_token.py`. Complete the browser consent flow. Copy the printed client ID, client secret and refresh token into GitHub Actions secrets. Delete `client_secret.json` after use.
7. If the OAuth consent app remains in Testing mode, refresh tokens for external test users can expire after seven days. For durable unattended publishing, configure the consent screen appropriately and follow Google's verification/publishing requirements. Do not assume a test-mode refresh token will run forever.

The runtime exchanges the refresh token for an access token. It does not store the short-lived access token.

## 3. Create free AI API keys

- Gemini: https://aistudio.google.com/app/apikey
- Groq: https://console.groq.com/keys

Free-tier models, rate limits, and availability vary by account and can change. The code tries Gemini `gemini-3.5-flash-lite`, then Groq `openai/gpt-oss-20b`. If a model is no longer available to your free tier, update the model name in `app/ai.py`.

## 4. Create the GitHub repository

1. Create a **private** GitHub repository (recommended; a public repository exposes source code and prompts).
2. Upload the project files, preserving folder structure.
3. In **Settings → Secrets and variables → Actions**, add:
   - `GEMINI_API_KEY`
   - `GROQ_API_KEY`
   - `BLOGGER_CLIENT_ID`
   - `BLOGGER_CLIENT_SECRET`
   - `BLOGGER_REFRESH_TOKEN`
   - `BLOGGER_BLOG_ID`
4. Never put API keys in source files, commits, issues, or logs.
5. Ensure the default branch is the branch containing `.github/workflows/blogger.yml`.

## 5. Test before publishing

For local testing:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and export its values into your shell (or use a local dotenv loader; none is included by default). Set `DRY_RUN=true`, then run:

```bash
python -m app.main
```

The agent will not publish while dry-run is true. Each approved dry-run article is saved in `drafts/` and uploaded to the workflow run as an artifact named `approved-drafts-run-...`. Open the successful run in Actions, scroll to **Artifacts**, and download it to review the complete article and its verified source excerpts. Dry runs do not mark topics as published.

## 6. Enable scheduled publishing

The included workflow runs three times daily at 09:40, 14:40 and 19:40 UTC (times are UTC, not US local time; daylight-saving shifts apply). Edit the cron expression in `.github/workflows/blogger.yml` to suit your preferred US time zone. GitHub scheduled workflows can be delayed during high load and run only from the default branch.

Run **Actions → AI Blogger Agent → Run workflow** for a manual test. The workflow currently keeps `DRY_RUN=true`; approved drafts are uploaded as workflow artifacts and nothing is published. Do not change this setting until you have reviewed multiple drafts and explicitly decided to enable live publishing.

The workflow input `count` is capped by the application at 3. The scheduled workflow defaults to one article per run, giving up to three per day. A run may publish fewer if trends/research/quality checks do not pass.

## 7. Operating and troubleshooting

- **429 / quota exceeded:** the code falls back from Gemini to Groq. If both are rate-limited, the run fails rather than publishing a weak article. Reduce run frequency or article count.
- **No trends:** the public Trends RSS feed is not a guaranteed API; if unavailable, the run exits without publishing.
- **OAuth invalid_grant:** re-authorize and replace the refresh token. Check consent-screen publishing status and token expiry.
- **Blogger permission error:** verify the OAuth account owns or can publish to the blog, Blogger API is enabled, and the scope is correct.
- **Duplicate after timeout:** a network timeout after Blogger accepted a post but before the workflow saved its ID can create an ambiguous result. Check Blogger before manually retrying. For production hardening, add a pre-publish Blogger search/idempotency marker.
- **Git push rejected:** check repository Actions permissions and ensure `GITHUB_TOKEN` has contents write permission.
- **Image policy:** only use images you own or whose license explicitly permits your use. Record creator, source, license and attribution. Do not hotlink arbitrary image search results.

## Known limitations / next hardening steps

- The Google Trends RSS feed is a public feed, not a contractual API.
- Google News RSS results are discovery leads, not authoritative verification.
- The article quality gate is intentionally conservative but cannot fact-check every claim.
- It does not generate original AI images or upload image binaries to Blogger; it embeds a Wikimedia Commons thumbnail and attribution when a suitable license is found.
- State is stored in Git; use a database or artifact store if the project grows.
- For production, add source-specific verification, duplicate detection against Blogger's existing posts, HTML sanitization, image licensing checks, and a manual review queue for high-impact topics.

## Research evidence and source-grounding review

The agent saves the extracted publisher text used during drafting and auditing in each
dry-run JSON artifact under `research_evidence`. This lets a human reviewer inspect
the evidence itself rather than relying only on short source summaries.

The grounding audit now asks the reviewer model to list material factual claims
individually and attach verbatim evidence quotes plus the exact publisher URL for
each supported claim. The application checks that those quotes appear in the
corresponding extracted source text and rejects unsupported, contradicted, uncertain,
or untraceable claims. This is an additional screening layer, not a guarantee of
truth: publisher reporting and model assessments can still be wrong.

Keep `DRY_RUN=true` while reviewing several generated artifacts. Do not enable live
Blogger publishing based only on a successful automated audit.
