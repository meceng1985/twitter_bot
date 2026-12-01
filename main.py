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
RSS_URL = "https://www.coindesk.com/arc/outboundfeeds/rss/"
TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
CHANNEL_ID = "6b08814e8541f09ecbb45907"
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"
STATE_FILE = "posted_articles.json"

COINS = {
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
    "KMD": [r"\bkomodo\b", r"\$KMD\b"],
}


def fetch_url(url, headers=None):
    request = urllib.request.Request(
        url,
        headers=headers or {"User-Agent": "TradingMinuteBot/1.0"}
    )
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


def detect_tickers(text):
    found = []

    # Detect configured coin names and tickers.
    for ticker, patterns in COINS.items():
        if any(re.search(pattern, text, re.IGNORECASE) for pattern in patterns):
            found.append(ticker)

    # Also detect cashtags not listed in COINS, such as $KMD.
    cashtags = re.findall(
        r"(?<!\w)\$([A-Za-z][A-Za-z0-9]{0,9})\b",
        text
    )

    for ticker in cashtags:
        ticker = ticker.upper()
        if ticker not in found:
            found.append(ticker)

    return found


def make_excerpt(description):
    description = clean_text(description)

    if not description:
        return ""

    # Prefer a complete sentence.
    match = re.search(r"^(.{1,220}?[.!?])(?:\s|$)", description)

    if match:
        return match.group(1)

    # If there is no complete sentence, shorten cleanly.
    if len(description) > 220:
        shortened = description[:217].rsplit(" ", 1)[0]
        return shortened + "..."

    return description


def fetch_latest_news():
    print("Fetching CoinDesk RSS news...")

    xml_data = fetch_url(RSS_URL)
    root = ET.fromstring(xml_data)

    items = root.findall(".//item")
    now = datetime.now(timezone.utc)
    seen = get_seen_articles()

    candidates = []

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

        # Ignore old or future-dated stories.
        if age < timedelta(0) or age > timedelta(hours=6):
            continue

        tickers = detect_tickers(title + " " + description)

        candidates.append({
            "title": title,
            "description": description,
            "link": link,
            "guid": guid,
            "published": published,
            "tickers": tickers,
        })

    candidates.sort(
        key=lambda article: article["published"],
        reverse=True
    )

    return candidates[0] if candidates else None


MAX_POST_LENGTH = 280


def shorten_text(text, limit):
    if len(text) <= limit:
        return text
    if limit <= 3:
        return text[:limit]

    shortened = text[:limit - 3].rsplit(" ", 1)[0].rstrip()
    if not shortened:
        shortened = text[:limit - 3].rstrip()

    return shortened + "..."


def create_post_text(article):
    title = clean_text(article["title"])
    excerpt = make_excerpt(article["description"])
    link = article["link"]
    tickers = article["tickers"]

    ticker_line = " ".join("$" + ticker for ticker in tickers)

    footer = "\n\nSource: CoinDesk\n" + link
    if ticker_line:
        footer += "\n\n" + ticker_line
    footer += "\n#CryptoNews"

    prefix = "CRYPTO NEWS\n\n"

    title_limit = MAX_POST_LENGTH - len(prefix) - len(footer)
    if title_limit < 1:
        raise ValueError("The link and fixed post text are too long to fit.")

    title = shorten_text(title, title_limit)
    text = prefix + title + footer

    excerpt_limit = MAX_POST_LENGTH - len(text) - 2
    if excerpt and excerpt_limit > 0:
        excerpt = shorten_text(excerpt, excerpt_limit)
        text = prefix + title + "\n\n" + excerpt + footer

    if len(text) > MAX_POST_LENGTH:
        raise ValueError(
            f"Generated post is {len(text)} characters, over the limit."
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

    payload = json.dumps({
        "query": query,
        "variables": variables
    }).encode("utf-8")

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
        json.dump(seen[-200:], file, indent=2)


def main():
    print("TradingMinute News Bot")
    print("Mode:", "DRY RUN" if DRY_RUN else "LIVE")

    article = fetch_latest_news()

    if not article:
        print("No new CoinDesk article found in the last 6 hours.")
        print("Nothing to publish.")
        return

    text = create_post_text(article)

    print("\nSelected article:")
    print(article["title"])

    print("\nPublished article date:")
    print(article["published"].isoformat())

    print("\nDetected tickers:")
    print(article["tickers"] or "None")

    print("\nGenerated X post:\n")
    print(text)

    if DRY_RUN:
        print("\nDry run: nothing published.")
        return

    result = publish_to_buffer(text)

    # Save the article only after Buffer accepts the post.
    save_seen_article(article["guid"])

    print("\nSuccessfully sent to Buffer.")
    print("Post ID:", result["id"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("\nERROR:", error)
        sys.exit(1)
