import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from html import unescape

BUFFER_API = "https://api.buffer.com"
TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
CHANNEL_ID = "6b08814e8541f09ecbb45907"
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"
STATE_FILE = "posted_articles.json"
MAX_POST_LENGTH = 280

# A mix of macroeconomic, equity, regulatory and crypto sources.
# The bot continues if an individual feed is temporarily unavailable.
SOURCE_FEEDS = [
    {
        "name": "CNBC Top News",
        "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html",
        "topic": "markets",
        "format": "DAILY MARKET SETUP",
    },
    {
        "name": "CNBC Finance",
        "url": "https://www.cnbc.com/id/15839135/device/rss/rss.html",
        "topic": "stocks",
        "format": "COMPANY & SECTOR WATCH",
        "format": "COMPANY & SECTOR WATCH",
    },
    {
        "name": "Federal Reserve",
        "url": "https://www.federalreserve.gov/feeds/press_all.xml",
        "topic": "economics",
        "format": "MACRO CONNECTION",
    },
    {
        "name": "SEC",
        "url": "https://www.sec.gov/news/pressreleases.rss",
        "topic": "stocks",
    },
    {
        "name": "CoinDesk",
        "url": "https://www.coindesk.com/arc/outboundfeeds/rss/",
        "topic": "crypto",
        "format": "DIGITAL ASSETS WATCH",
    },
]

# Company-name detection supplements explicit cashtags. Keep aliases specific
# to avoid turning ordinary words into misleading ticker labels.
ASSET_PATTERNS = {
    "BTC": [r"\bbitcoin\b", r"\$BTC\b"],
    "ETH": [r"\bethereum\b", r"\bether\b", r"\$ETH\b"],
    "SOL": [r"\bsolana\b", r"\$SOL\b"],
    "XMR": [r"\bmonero\b", r"\$XMR\b"],
    "XRP": [r"\bxrp\b", r"\$XRP\b"],
    "ADA": [r"\bcardano\b", r"\$ADA\b"],
    "BNB": [r"\bbnb\b", r"\bbinance coin\b", r"\$BNB\b"],
    "DOGE": [r"\bdogecoin\b", r"\$DOGE\b"],
    "LINK": [r"\bchainlink\b", r"\$LINK\b"],
    "AVAX": [r"\bavalanche\b", r"\$AVAX\b"],
    "DOT": [r"\bpolkadot\b", r"\$DOT\b"],
    "LTC": [r"\blitecoin\b", r"\$LTC\b"],
    "SUI": [r"\bsui\b", r"\$SUI\b"],
    "TON": [r"\btoncoin\b", r"\$TON\b"],
    "ZEC": [r"\bzcash\b", r"\$ZEC\b"],
    "NVDA": [r"\bnvidia\b", r"\$NVDA\b"],
    "AAPL": [r"\bapple\b", r"\$AAPL\b"],
    "MSFT": [r"\bmicrosoft\b", r"\$MSFT\b"],
    "GOOGL": [r"\balphabet\b", r"\bgoogle\b", r"\$GOOGL\b", r"\$GOOG\b"],
    "AMZN": [r"\bamazon\b", r"\$AMZN\b"],
    "META": [r"\bmeta platforms\b", r"\bfacebook\b", r"\$META\b"],
    "TSLA": [r"\btesla\b", r"\$TSLA\b"],
    "AMD": [r"\badvanced micro devices\b", r"\bamd\b", r"\$AMD\b"],
    "AVGO": [r"\bbroadcom\b", r"\$AVGO\b"],
    "INTC": [r"\bintel\b", r"\$INTC\b"],
    "JPM": [r"\bjpmorgan\b", r"\bj\.p\. morgan\b", r"\$JPM\b"],
    "GS": [r"\bgoldman sachs\b", r"\$GS\b"],
    "BRK.B": [r"\bberkshire hathaway\b", r"\$BRK\.B\b"],
    "WMT": [r"\bwalmart\b", r"\$WMT\b"],
    "COST": [r"\bcostco\b", r"\$COST\b"],
    "NFLX": [r"\bnetflix\b", r"\$NFLX\b"],
    "DIS": [r"\bdisney\b", r"\$DIS\b"],
    "BA": [r"\bboeing\b", r"\$BA\b"],
    "XOM": [r"\bexxon\b", r"\$XOM\b"],
    "CVX": [r"\bchevron\b", r"\$CVX\b"],
}


def fetch_url(url, headers=None):
    default_headers = {
        "User-Agent": "TradingMinuteBot/1.0 (market news reader)",
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    }
    request = urllib.request.Request(url, headers=headers or default_headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def clean_text(value):
    value = re.sub(r"<[^>]+>", " ", value or "")
    value = unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def get_seen_articles():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            return json.load(file)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def detect_tickers(title, description=""):
    combined = title + " " + description
    found = []
    for ticker, patterns in ASSET_PATTERNS.items():
        if any(re.search(pattern, combined, re.IGNORECASE) for pattern in patterns):
            found.append(ticker)

    # Preserve explicit cashtags even when a company is not in the alias list.
    cashtags = re.findall(
        r"(?<!\w)\$([A-Za-z][A-Za-z0-9.]{0,9})\b",
        combined
    )
    for ticker in cashtags:
        ticker = ticker.upper()
        if ticker not in found:
            found.append(ticker)

    return found[:3]


def make_excerpt(description):
    description = clean_text(description)
    if not description:
        return ""

    match = re.search(r"^(.{1,180}?[.!?])(?:\s|$)", description)
    if match:
        return match.group(1)

    if len(description) > 180:
        return description[:177].rsplit(" ", 1)[0] + "..."
    return description


def fetch_latest_news():
    now = datetime.now(timezone.utc)
    seen = get_seen_articles()
    candidates = []

    for feed in SOURCE_FEEDS:
        print(f"Fetching {feed['name']}...")
        try:
            xml_data = fetch_url(feed["url"])
            root = ET.fromstring(xml_data)
            items = root.findall(".//item")
            if not items:
                print(f"No RSS items found in {feed['name']}.")
                continue

            for item in items:
                title = clean_text(item.findtext("title"))
                description = clean_text(item.findtext("description"))
                link = (item.findtext("link") or "").strip()
                guid = (item.findtext("guid") or link).strip()
                pub_date = item.findtext("pubDate")

                if not title or not link or not guid or not pub_date:
                    continue
                if guid in seen:
                    continue

                try:
                    published = parsedate_to_datetime(pub_date)
                    if published.tzinfo is None:
                        published = published.replace(tzinfo=timezone.utc)
                    published = published.astimezone(timezone.utc)
                except (ValueError, TypeError):
                    continue

                age = now - published
                if age < timedelta(0) or age > timedelta(hours=24):
                    continue

                candidates.append({
                    "title": title,
                    "description": description,
                    "link": link,
                    "guid": guid,
                    "published": published,
                    "source": feed["name"],
                    "topic": feed["topic"],
                    "format": feed["format"],
                    "tickers": detect_tickers(title, description),
                })
        except Exception as error:
            print(f"Feed unavailable ({feed['name']}): {error}")

    candidates.sort(key=lambda article: article["published"], reverse=True)
    return candidates[0] if candidates else None


def shorten_text(text, limit):
    if len(text) <= limit:
        return text
    if limit <= 3:
        return text[:limit]
    shortened = text[:limit - 3].rsplit(" ", 1)[0].rstrip()
    if not shortened:
        shortened = text[:limit - 3].rstrip()
    return shortened + "..."


def topic_hashtags(article):
    topic = article["topic"]
    if topic == "crypto":
        return ["#Crypto", "#Markets"]
    if topic == "economics":
        return ["#Economics", "#Markets"]
    if topic == "stocks":
        return ["#Stocks", "#Markets"]
    return ["#Markets", "#Finance"]


def x_character_count(text):
    # X counts each URL as a fixed 23 characters, regardless of its raw length.
    weighted = re.sub(r"https?://\S+", "X" * 23, text)
    return len(weighted)


def create_post_text(article):
    title = clean_text(article["title"])
    excerpt = make_excerpt(article["description"])
    link = article["link"]
    tickers = article["tickers"]

    tags = []
    for ticker in tickers:
        tags.extend(["$" + ticker, "#" + ticker.replace(".", "")])
    tags.extend(topic_hashtags(article))
    tags = list(dict.fromkeys(tags))

    header = article.get("format", "MARKET BRIEF")
    source_line = f"Source: {article['source']}\n{link}"
    footer = "\n\n" + " ".join(tags)

    title = shorten_text(title, 125)
    excerpt = shorten_text(excerpt, 120) if excerpt else ""
    text = header + "\n\n" + title
    if excerpt:
        text += "\n\nContext: " + excerpt
    text += "\n\n" + source_line + footer

    while x_character_count(text) > MAX_POST_LENGTH and excerpt and len(excerpt) > 35:
        excerpt = shorten_text(excerpt, max(30, len(excerpt) - 15))
        text = header + "\n\n" + title
        if excerpt:
            text += "\n\nContext: " + excerpt
        text += "\n\n" + source_line + footer

    while x_character_count(text) > MAX_POST_LENGTH and len(title) > 55:
        title = shorten_text(title, len(title) - 15)
        text = header + "\n\n" + title
        if excerpt:
            text += "\n\nContext: " + excerpt
        text += "\n\n" + source_line + footer

    if x_character_count(text) > MAX_POST_LENGTH:
        text = header + "\n\n" + title + "\n\n" + source_line + footer

    if x_character_count(text) > MAX_POST_LENGTH:
        raise ValueError(
            f"Generated post is {x_character_count(text)} weighted characters, over the X limit."
        )
    return text


def publish_to_buffer(text):
    if not TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN is missing.")

    query = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            status
          }
        }
        ... on MutationError {
          message
        }
      }
    }
    """

    variables = {
        "input": {
            "text": text,
            "channelId": CHANNEL_ID,
            "schedulingType": "automatic",
            "mode": "shareNow"
        }
    }

    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        BUFFER_API,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {TOKEN}",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if result.get("errors"):
        raise RuntimeError(str(result["errors"]))

    action = result.get("data", {}).get("createPost", {})
    if action.get("message"):
        raise RuntimeError(action["message"])

    post = action.get("post")
    if not post:
        raise RuntimeError(f"Unexpected Buffer response: {action}")
    return post


def save_seen_article(guid):
    seen = get_seen_articles()
    if guid not in seen:
        seen.append(guid)
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(seen[-300:], file, indent=2)


def main():
    print("TradingMinute Markets & Economics Bot")
    print("Mode:", "DRY RUN" if DRY_RUN else "LIVE")

    article = fetch_latest_news()
    if not article:
        print("No new article found in the supported feeds within the last 24 hours.")
        print("Nothing to publish.")
        return

    text = create_post_text(article)
    print("\nSelected article:")
    print(article["title"])
    print("\nSource:", article["source"])
    print("Published:", article["published"].isoformat())
    print("Topic:", article["topic"])
    print("Series:", article["format"])
    print("Detected tickers:", article["tickers"] or "None")
    print("\nGenerated X post:\n")
    print(text)
    print("X character count:", x_character_count(text))

    if DRY_RUN:
        print("\nDry run: nothing published.")
        return

    result = publish_to_buffer(text)
    save_seen_article(article["guid"])
    print("\nSuccessfully sent to Buffer.")
    print("Post ID:", result["id"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nERROR:", error)
        sys.exit(1)
