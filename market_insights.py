import argparse
import json
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone

TREASURY_XML = (
    "https://home.treasury.gov/resource-center/data-chart-center/"
    "interest-rates/pages/xml"
)
TREASURY_SOURCE = (
    "https://home.treasury.gov/resource-center/data-chart-center/"
    "interest-rates/TextView?type=daily_treasury_yield_curve"
)
BUFFER_API = "https://api.buffer.com"
BUFFER_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
BUFFER_CHANNEL_ID = "6b08814e8541f09ecbb45907"
STATE_FILE = "posted_insights.json"
MAX_POST_LENGTH = 280

ATOM_NS = "{http://www.w3.org/2005/Atom}"
PROPERTIES_NS = "{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}"


def fetch_url(url):
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "TradingMinute/1.0",
            "Accept": "application/atom+xml, application/xml, text/xml",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def parse_treasury_date(value):
    value = (value or "").strip()
    if value.startswith("datetime'") and value.endswith("'"):
        value = value[len("datetime'"):-1]
    return date.fromisoformat(value[:10])


def parse_rate(value):
    if value is None:
        return None
    value = value.strip()
    if not value or value.lower() == "null":
        return None
    value = value.rstrip("dDfFmM")
    try:
        return float(value)
    except ValueError:
        return None


def parse_treasury_feed(xml_data):
    root = ET.fromstring(xml_data)
    records = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        properties = entry.find(f".//{PROPERTIES_NS}properties")
        if properties is None:
            continue
        fields = {
            child.tag.rsplit("}", 1)[-1]: child.text
            for child in list(properties)
        }
        observation_date = fields.get("NEW_DATE")
        if not observation_date:
            continue
        try:
            day = parse_treasury_date(observation_date)
        except ValueError:
            continue

        two_year = parse_rate(fields.get("BC_2YEAR"))
        ten_year = parse_rate(fields.get("BC_10YEAR"))
        if two_year is None or ten_year is None:
            continue
        records.append({
            "date": day,
            "two_year": two_year,
            "ten_year": ten_year,
        })
    return records


def fetch_treasury_history():
    current_year = datetime.now(timezone.utc).year
    records = []
    errors = []
    for year in (current_year - 1, current_year):
        url = (
            f"{TREASURY_XML}?data=daily_treasury_yield_curve"
            f"&field_tdr_date_value={year}"
        )
        try:
            records.extend(parse_treasury_feed(fetch_url(url)))
        except Exception as error:
            errors.append(f"{year}: {error}")

    # Do not silently generate a post from stale or partial data.
    records = sorted(
        {record["date"]: record for record in records}.values(),
        key=lambda record: record["date"],
    )
    if len(records) < 2:
        raise RuntimeError(
            "Could not retrieve enough official Treasury yield observations. "
            + "; ".join(errors)
        )
    latest_age = (date.today() - records[-1]["date"]).days
    if latest_age > 7:
        raise RuntimeError(
            f"Latest Treasury observation is {latest_age} days old; refusing to post stale data."
        )
    print("Treasury observations:", len(records))
    print("Latest observation:", records[-1]["date"].isoformat())
    if errors:
        print("Older-year feed warning:", "; ".join(errors))
    return records


def sparkline(values):
    values = values[-12:]
    if len(values) < 2:
        return "n/a"
    low, high = min(values), max(values)
    levels = "▁▂▃▄▅▆▇█"
    if high == low:
        return levels[3] * len(values)
    return "".join(
        levels[round((value - low) / (high - low) * (len(levels) - 1))]
        for value in values
    )


def x_character_count(text):
    return len(re.sub(r"https?://\\S+", "X" * 23, text))


def check_x_limit(text):
    count = x_character_count(text)
    if count > MAX_POST_LENGTH:
        raise ValueError(
            f"Insight is {count} weighted characters; X limit is {MAX_POST_LENGTH}."
        )
    return text


def observation_pair(records):
    latest = records[-1]
    previous = records[-21] if len(records) >= 21 else records[0]
    return latest, previous


def source_note():
    retrieved = datetime.now(timezone.utc).strftime("%d %b %Y")
    return f"US Treasury data, retrieved {retrieved}: {TREASURY_SOURCE}"


def build_chart_post(records):
    latest, previous = observation_pair(records)
    change_bps = round((latest["ten_year"] - previous["ten_year"]) * 100)
    direction = "up" if change_bps > 0 else "down" if change_bps < 0 else "unchanged"
    comparison = (
        f"{abs(change_bps)} bp {direction} over 20 sessions"
        if len(records) >= 21
        else f"{abs(change_bps)} bp {direction} since the first available session"
    )
    values = [record["ten_year"] for record in records[-12:]]
    post = (
        f"ONE CHART, ONE INSIGHT\n"
        f"US 10Y Treasury yield: {latest['ten_year']:.2f}% on {latest['date'].strftime('%d %b')}.\n"
        f"{comparison}. 12-session trend: {sparkline(values)} (low → high).\n"
        f"Long yields influence borrowing costs and asset valuations.\n"
        f"{source_note()}\n#Bonds #Rates #Markets"
    )
    return check_x_limit(post), f"chart:10Y:{latest['date'].isoformat()}"


def build_contrarian_post(records):
    latest, previous = observation_pair(records)
    latest_spread = (latest["ten_year"] - latest["two_year"]) * 100
    previous_spread = (previous["ten_year"] - previous["two_year"]) * 100
    spread_change = round(latest_spread - previous_spread)
    ten_year_change = round((latest["ten_year"] - previous["ten_year"]) * 100)
    two_year_change = round((latest["two_year"] - previous["two_year"]) * 100)

    if spread_change > 0:
        movement = f"2s10s steepened {spread_change} bp"
    elif spread_change < 0:
        movement = f"2s10s flattened {abs(spread_change)} bp"
    else:
        movement = "2s10s was broadly unchanged"

    post = (
        f"THE CONTRARIAN VIEW\n"
        f"US 2s10s spread: {latest_spread:+.0f} bp; {movement} over 20 sessions.\n"
        f"10Y moved {ten_year_change:+} bp; 2Y moved {two_year_change:+} bp. "
        f"The curve can tell a more nuanced story than 'rates up/down'.\n"
        f"{source_note()}\n#Bonds #Rates #Macro #Markets"
    )
    return check_x_limit(post), f"contrarian:2S10S:{latest['date'].isoformat()}"


def get_posted_keys():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            value = json.load(file)
            return set(value if isinstance(value, list) else [])
    except (FileNotFoundError, json.JSONDecodeError):
        return set()


def save_posted_key(key):
    keys = get_posted_keys()
    keys.add(key)
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(sorted(keys)[-500:], file, indent=2)


def publish_to_buffer(text):
    if not BUFFER_TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN is missing.")

    query = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post { id status }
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
            "channelId": BUFFER_CHANNEL_ID,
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
            "Authorization": f"Bearer {BUFFER_TOKEN}",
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["chart", "contrarian", "both"], default="both")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    dry_run = args.dry_run or os.environ.get("DRY_RUN", "true").lower() == "true"

    print("TradingMinute daily Treasury insights")
    print("Mode:", args.mode)
    print("Execution:", "DRY RUN" if dry_run else "LIVE")

    records = fetch_treasury_history()
    posts = []
    if args.mode in ("chart", "both"):
        posts.append(("ONE CHART, ONE INSIGHT", *build_chart_post(records)))
    if args.mode in ("contrarian", "both"):
        posts.append(("THE CONTRARIAN VIEW", *build_contrarian_post(records)))

    posted = get_posted_keys()
    for label, text, key in posts:
        print("\n" + label)
        print("Deduplication key:", key)
        print("Weighted X character count:", x_character_count(text))
        print(text)
        if key in posted:
            print("Already published for this Treasury date; skipping.")
            continue
        if dry_run:
            print("Dry run: nothing published.")
            continue
        result = publish_to_buffer(text)
        save_posted_key(key)
        print("Published to Buffer. Post ID:", result["id"])


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print("ERROR:", error)
        sys.exit(1)
