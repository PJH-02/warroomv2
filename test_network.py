import json
import urllib.request
from urllib.parse import urlencode

def fetch_json(url: str) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": "test-bot"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "test-bot"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return response.read().decode("utf-8")

print("--- Testing GDELT (DOC API) ---")
try:
    query = "(Federal Reserve inflation rates) sourcelang:eng"
    url = "https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode({
        "query": query,
        "mode": "ArtList",
        "format": "json",
        "maxrecords": 5,
    })
    results = fetch_json(url)
    articles = results.get("articles", [])
    print(f"GDELT DOC API found {len(articles)} items.")
    for item in articles[:2]:
        print(f" - {item.get('title')}")
except Exception as e:
    print(f"GDELT Error: {e}")

print("\n--- Testing RSS Feeds ---")
rss_urls = [
    ("BBC World", "http://feeds.bbci.co.uk/news/world/rss.xml"),
    ("Yahoo Finance", "https://finance.yahoo.com/news/rssindex"),
    ("Al Jazeera Global", "https://www.aljazeera.com/xml/rss/all.xml"),
    ("Yonhap Korea", "https://en.yna.co.kr/RSS/news.xml"),
    ("NYT World", "https://rss.nytimes.com/services/xml/rss/nyt/World.xml"),
    ("WSJ World", "https://feeds.a.dj.com/rss/RSSWorldNews.xml")
]

for name, url in rss_urls:
    try:
        content = fetch_text(url)
        print(f"{name}: OK (Length: {len(content)})")
    except Exception as e:
        print(f"{name}: Failed -> {e}")
