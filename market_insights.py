import argparse
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timezone

BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_SOURCE = "https://www.bls.gov/data/"
BUFFER_API = "https://api.buffer.com"
BUFFER_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
BUFFER_CHANNEL_ID = "6b08814e8541f09ecbb45907"
STATE_FILE = "posted_insights.json"
MAX_POST_LENGTH = 280

SERIES = {
    "CPI": "CUSR0000SA0",
    "UNEMPLOYMENT": "LNS14000000",
    "HOURLY_EARNINGS": "CES0500000003",
}


def http_request(url, data=None, headers=None):
    request = urllib.request.Request(
        url,
        data=data,
        headers=headers or {"User-Agent": "TradingMinute/1.0", "Accept": "*/*"},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def period_key(item):
    period = item.get("period", "")
    if not period.startswith("M") or period == "M13":
        return None
    try:
        return int(item["year"]), int(period[1:])
    except (ValueError, KeyError):
        return None


def fetch_bls_series():
    current_year = datetime.now(timezone.utc).year
    payload = {
        "seriesid": list(SERIES.values()),
        "startyear": str(current_year - 2),
        "endyear": str(current_year),
    }
    raw = http_request(
        BLS_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "User-Agent": "TradingMinute/1.0",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    response = json.loads(raw.decode("utf-8"))
    if response.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError("BLS API request failed: " + str(response.get("message", response)))

    output = {}
    for series in response.get("Results", {}).get("series", []):
        points = {}
        for item in series.get("data", []):
            key = period_key(item)
            if key is None:
                continue
            try:
                points[key] = float(item["value"])
            except (ValueError, KeyError, TypeError):
                continue
        if points:
            output[series["seriesID"]] = dict(sorted(points.items()))
    missing = [series_id for series_id in SERIES.values() if series_id not in output]
    if missing:
        raise RuntimeError("BLS returned no usable observations for: " + ", ".join(missing))
    return output


def month_label(key):
    year, month = key
    return date(year, month, 1).strftime("%b %Y")


def yoy_change(points, key):
    year, month = key
    prior = (year - 1, month)
    if prior not in points or points[prior] == 0:
        raise ValueError("No matching year-ago observation for " + month_label(key))
    return (points[key] / points[prior] - 1) * 100


def sparkline(values):
    """Compact 12-point relative trend for an X text post."""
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


def yoy_series(points):
    values = []
    for key in sorted(points):
        try:
            values.append(yoy_change(points, key))
        except ValueError:
            continue
    return values[-12:]


def source_note():
    retrieved = datetime.now(timezone.utc).strftime("%d %b %Y")
    return f"BLS data retrieved {retrieved}; BLS.gov cannot vouch for this analysis. {BLS_SOURCE}"


def x_character_count(text):
    import re
    return len(re.sub(r"https?://\\S+", "X" * 23, text))


def trim_to_limit(text):
    if x_character_count(text) <= MAX_POST_LENGTH:
        return text
    raise ValueError(
        f"Insight is {x_character_count(text)} weighted characters; X limit is {MAX_POST_LENGTH}."
    )


def build_chart_post(data):
    today_index = date.today().toordinal() % 3
    metric_order = ["CPI", "UNEMPLOYMENT", "HOURLY_EARNINGS"]
    metric = metric_order[today_index]

    if metric == "CPI":
        points = data[SERIES["CPI"]]
        key = max(points)
        current = yoy_change(points, key)
        prior_key = (key[0], key[1] - 1) if key[1] > 1 else (key[0] - 1, 12)
        prior = yoy_change(points, prior_key) if prior_key in points else None
        movement = ""
        if prior is not None:
            movement = f", {abs(current - prior):.1f} pp {'up' if current > prior else 'down'} m/m"
        post = (
            f"ONE CHART, ONE INSIGHT\n"
            f"US CPI: {current:.1f}% YoY in {month_label(key)}{movement}.\n"
            f"12m trend: {sparkline(yoy_series(points))} (low → high).\n"
            f"Inflation is the pace of price rises, not the price level.\n"
            f"{source_note()}\n#CPI #Inflation #Markets"
        )
        return trim_to_limit(post), f"chart:CPI:{key[0]}-{key[1]:02d}"

    if metric == "UNEMPLOYMENT":
        points = data[SERIES["UNEMPLOYMENT"]]
        key = max(points)
        current = points[key]
        prior_key = (key[0], key[1] - 3)
        if prior_key[1] <= 0:
            prior_key = (prior_key[0] - 1, prior_key[1] + 12)
        prior = points.get(prior_key)
        comparison = ""
        if prior is not None:
            delta = current - prior
            comparison = f", {abs(delta):.1f} pp {'up' if delta > 0 else 'down'} vs 3 months earlier"
        post = (
            f"ONE CHART, ONE INSIGHT\n"
            f"US unemployment: {current:.1f}% in {month_label(key)}{comparison}.\n"
            f"12m trend: {sparkline(list(points.values()))} (low → high).\n"
            f"One monthly reading is a signal, not a verdict.\n"
            f"{source_note()}\n#Jobs #Economics #Markets"
        )
        return trim_to_limit(post), f"chart:UNEMPLOYMENT:{key[0]}-{key[1]:02d}"

    points = data[SERIES["HOURLY_EARNINGS"]]
    key = max(points)
    current = yoy_change(points, key)
    post = (
        f"ONE CHART, ONE INSIGHT\n"
        f"US hourly earnings: +{current:.1f}% YoY in {month_label(key)}.\n"
        f"12m trend: {sparkline(yoy_series(points))} (low → high).\n"
        f"Nominal pay is not every household's purchasing power.\n"
        f"{source_note()}\n#Wages #Economics #Markets"
    )
    return trim_to_limit(post), f"chart:HOURLY_EARNINGS:{key[0]}-{key[1]:02d}"


def build_contrarian_post(data):
    cpi = data[SERIES["CPI"]]
    wages = data[SERIES["HOURLY_EARNINGS"]]
    common = sorted(set(cpi).intersection(wages))
    if not common:
        raise RuntimeError("No overlapping CPI and wage observations from BLS.")

    key = common[-1]
    inflation = yoy_change(cpi, key)
    wage_growth = yoy_change(wages, key)
    gap = round(round(wage_growth, 1) - round(inflation, 1), 1)

    if gap >= 0:
        interpretation = f"Hourly pay outpaced prices by {gap:.1f} pp on this aggregate comparison."
    else:
        interpretation = f"Hourly pay trailed prices by {abs(gap):.1f} pp on this aggregate comparison."

    post = (
        f"THE CONTRARIAN VIEW\n"
        f"US hourly pay: +{wage_growth:.1f}% YoY vs CPI +{inflation:.1f}% ({month_label(key)}).\n"
        f"{interpretation} Not every household experiences the average.\n"
        f"{source_note()}\n#Wages #Inflation #Economics"
    )
    return trim_to_limit(post), f"contrarian:WAGES_CPI:{key[0]}-{key[1]:02d}"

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

    print("TradingMinute data insights")
    print("Mode:", args.mode)
    print("Execution:", "DRY RUN" if dry_run else "LIVE")

    data = fetch_bls_series()
    posts = []
    if args.mode in ("chart", "both"):
        posts.append(("ONE CHART, ONE INSIGHT", *build_chart_post(data)))
    if args.mode in ("contrarian", "both"):
        posts.append(("THE CONTRARIAN VIEW", *build_contrarian_post(data)))

    posted = get_posted_keys()
    for label, text, key in posts:
        print("\n" + label)
        print("Deduplication key:", key)
        print("Weighted X character count:", x_character_count(text))
        print(text)
        if key in posted:
            print("Already published for this data period; skipping.")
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
