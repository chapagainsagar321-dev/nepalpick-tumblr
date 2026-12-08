import json
import os
import random
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import pytumblr
import requests
from bs4 import BeautifulSoup

FEED_URL = "https://nepalpick.com/feed.xml"
POSTED_FILE = "posted_tumblr.json"
TUMBLR_BLOG = "nepalpick"
POST_STATE = "published"  # Switch to "published" after checking your first draft!


def load_posted():
    if os.path.exists(POSTED_FILE):
        with open(POSTED_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_posted(posted):
    with open(POSTED_FILE, "w", encoding="utf-8") as f:
        json.dump(posted, f, indent=2)


def clean_text(raw):
    text = BeautifulSoup(raw or "", "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def clean_url(url):
    return (url or "").split("?")[0].strip()


def fetch_newest_unposted(posted_urls):
    resp = requests.get(FEED_URL, timeout=30)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    items = []
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"))
        link = clean_url(item.findtext("link"))
        summary = clean_text(item.findtext("description"))
        if link and link not in posted_urls:
            items.append({"title": title, "link": link, "summary": summary})

    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns):
            title = clean_text(entry.findtext("atom:title", default="", namespaces=ns))
            link_el = entry.find("atom:link", ns)
            link = clean_url(link_el.attrib.get("href", "") if link_el is not None else "")
            summary = clean_text(
                entry.findtext("atom:summary", default="", namespaces=ns)
                or entry.findtext("atom:content", default="", namespaces=ns)
            )
            if link and link not in posted_urls:
                items.append({"title": title, "link": link, "summary": summary})

    if not items:
        raise RuntimeError("No new unposted pages found in feed.xml.")
    return items[0]


def get_pin_url(page_url):
    path = urlparse(page_url).path.strip("/")
    pin_url = f"https://nepalpick.com/images/pins/{path}.jpg"
    try:
        r = requests.get(pin_url, timeout=15, stream=True)
        if r.status_code == 200 and "image" in r.headers.get("Content-Type", ""):
            return pin_url
    except Exception:
        pass

    try:
        page = requests.get(page_url, timeout=20)
        if page.status_code == 200:
            soup = BeautifulSoup(page.text, "html.parser")
            og = soup.find("meta", property="og:image")
            if og and og.get("content"):
                return og["content"].strip()
    except Exception:
        pass
    return None


def post_to_tumblr(item):
    keys = re.findall(r"['\"]([^'\"]+)['\"]", os.environ["TUMBLR_CREDS"])
    if len(keys) < 4:
        raise RuntimeError("Could not find 4 keys inside TUMBLR_CREDS.")
    client = pytumblr.TumblrRestClient(keys[0], keys[1], keys[2], keys[3])

    title_clean = item["title"].replace(" | Nepal Pick", "").strip()
    utm_link = f"{item['link']}?utm_source=tumblr&utm_medium=social"
    tags = ["nepal travel", "himalayas", "trekking in nepal", "travel guide", "nepal pick"]

    pin_url = get_pin_url(item["link"])
    local_imgs = [f for f in os.listdir(".") if f.lower().endswith((".jpg", ".jpeg", ".png"))]
    caption = (
        f"<p><strong>{title_clean}</strong></p>"
        f"<p>{item['summary']}</p>"
        f"<p><em>Check current permit rules, prices, and schedules before you book.</em></p>"
        f'<p><a href="{utm_link}">Read the full guide on Nepal Pick &rarr;</a></p>'
    )

    if pin_url:
        res = client.create_photo(
            TUMBLR_BLOG, state=POST_STATE, tags=tags, caption=caption, link=utm_link, source=pin_url
        )
    elif local_imgs:
        chosen = random.choice(local_imgs)
        res = client.create_photo(
            TUMBLR_BLOG, state=POST_STATE, tags=tags, caption=caption, link=utm_link, data=chosen
        )
    else:
        res = client.create_link(
            TUMBLR_BLOG, state=POST_STATE, title=title_clean, url=utm_link, description=item["summary"], tags=tags
        )

    if isinstance(res, dict) and res.get("meta", {}).get("status", 200) >= 400:
        raise RuntimeError(f"Tumblr API error: {res}")
    print("Tumblr post created:", res)


def main():
    posted = load_posted()
    item = fetch_newest_unposted(set(posted))
    print("Selected page for Nepal Pick Tumblr:", item["title"], item["link"])

    post_to_tumblr(item)

    posted.append(item["link"])
    save_posted(posted)


if __name__ == "__main__":
    main()
