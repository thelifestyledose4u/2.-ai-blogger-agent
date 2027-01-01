import requests
from bs4 import BeautifulSoup

API = "https://commons.wikimedia.org/w/api.php"
ALLOWED_LICENSES = ("CC BY", "CC0", "Public domain", "Public Domain")

def find_commons_image(query):
    """Find a reusable Wikimedia Commons image and return its URL + attribution."""
    params = {
        "action": "query", "format": "json", "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}", "gsrnamespace": 6,
        "gsrlimit": 8, "prop": "imageinfo", "iiprop": "url|extmetadata",
        "iiurlwidth": 1200
    }
    try:
        data = requests.get(API, params=params, timeout=15,
                            headers={"User-Agent": "BloggerAgent/1.0 (content publishing bot)"}).json()
    except Exception:
        return None
    pages = (data.get("query") or {}).get("pages") or {}
    for page in pages.values():
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        license_name = BeautifulSoup(meta.get("LicenseShortName", {}).get("value", ""),
                                     "html.parser").get_text(" ", strip=True)
        license_url = meta.get("LicenseUrl", {}).get("value", "")
        # Restrict to common reuse-friendly licenses; verify each result manually
        # during initial testing and follow the license terms in the attribution.
        if not any(x.lower() in license_name.lower() for x in ALLOWED_LICENSES):
            continue
        image_url = info.get("thumburl") or info.get("url")
        if not image_url:
            continue
        title = page.get("title", "Wikimedia Commons image")
        artist = BeautifulSoup(meta.get("Artist", {}).get("value", "Unknown"),
                               "html.parser").get_text(" ", strip=True)
        description = BeautifulSoup(meta.get("ImageDescription", {}).get("value", ""),
                                    "html.parser").get_text(" ", strip=True)
        file_page = "https://commons.wikimedia.org/wiki/" + title.replace(" ", "_")
        return {
            "url": image_url, "page": file_page, "title": title,
            "artist": artist[:300], "license": license_name,
            "license_url": license_url, "description": description[:300]
        }
    return None

def add_feature_image(article):
    image = find_commons_image(article.get("image_query") or article.get("title", ""))
    if not image:
        return article
    caption = (
        f'<figcaption>Image: <a href="{image["page"]}">{image["title"]}</a>; '
        f'creator: {image["artist"]}; license: '
        f'<a href="{image["license_url"]}">{image["license"]}</a>.</figcaption>'
    )
    figure = (
        f'<figure><img src="{image["url"]}" alt="{article["title"]}" '
        f'width="1200" style="max-width:100%;height:auto" />{caption}</figure>'
    )
    article["html"] = figure + "\n" + article["html"]
    return article
