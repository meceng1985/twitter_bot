
import json
import os
import sys
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BUFFER_API = "https://api.buffer.com"
COINGECKO_API = (
    "https://api.coingecko.com/api/v3/simple/price"
    "?ids=bitcoin,ethereum,solana"
    "&vs_currencies=usd&include_24hr_change=true"
)

TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
CHANNEL_ID = "6b08814e8541f09ecbb45907"
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"
ISTANBUL = ZoneInfo("Europe/Istanbul")


def get_json(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def buffer_request(query, variables=None):
    if not TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN secret is missing.")

    payload = json.dumps({
        "query": query,
        "variables": variables or {}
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

    return result.get("data", {})


def get_market_data():
    print("Fetching live crypto prices...")

    data = get_json(COINGECKO_API)

    coins = {
        "BTC": data["bitcoin"],
        "ETH": data["ethereum"],
        "SOL": data["solana"],
    }

    for symbol, coin in coins.items():
        if "usd" not in coin or "usd_24h_change" not in coin:
            raise RuntimeError(f"Incomplete market data for {symbol}")

    return coins


def money(value):
    return f"${value:,.2f}"


def change(value):
    return f"{value:+.2f}%"


def generate_posts(coins):
    btc = coins["BTC"]
    eth = coins["ETH"]
    sol = coins["SOL"]

    strongest = max(coins, key=lambda x: coins[x]["usd_24h_change"])
    weakest = min(coins, key=lambda x: coins[x]["usd_24h_change"])

    posts = [
        (
            f"Crypto Market Snapshot\n\n"
            f"BTC: {money(btc['usd'])} ({change(btc['usd_24h_change'])})\n"
            f"ETH: {money(eth['usd'])} ({change(eth['usd_24h_change'])})\n"
            f"SOL: {money(sol['usd'])} ({change(sol['usd_24h_change'])})\n\n"
            f"Daily price movements are data points, not trend confirmation.\n"
            f"#Bitcoin #Ethereum #Crypto"
        ),
        (
            f"Relative Strength Check\n\n"
            f"Among BTC, ETH and SOL, {strongest} currently leads "
            f"the 24-hour performance at "
            f"{change(coins[strongest]['usd_24h_change'])}.\n\n"
            f"{weakest} is currently the weakest performer at "
            f"{change(coins[weakest]['usd_24h_change'])}.\n\n"
            f"Relative performance is worth monitoring, but one day "
            f"does not establish a trend.\n"
            f"#CryptoMarkets"
        ),
        (
            f"Bitcoin Market Update\n\n"
            f"BTC is trading at {money(btc['usd'])}.\n"
            f"24-hour change: {change(btc['usd_24h_change'])}.\n\n"
            f"Key question: will the current move attract follow-through, "
            f"or fade in the next trading sessions?\n\n"
            f"Price action matters more than a single daily percentage.\n"
            f"#BTC #Bitcoin"
        ),
        (
            f"End-of-Day Crypto Watch\n\n"
            f"BTC: {money(btc['usd'])}\n"
            f"ETH: {money(eth['usd'])}\n"
            f"SOL: {money(sol['usd'])}\n\n"
            f"Three things to watch:\n"
            f"1. Whether momentum persists.\n"
            f"2. Whether major assets move together.\n"
            f"3. Whether volatility expands or contracts.\n\n"
            f"Stay analytical. Manage risk.\n"
            f"#Crypto #Trading"
        ),
    ]

    return posts


def next_schedule_times():
    now = datetime.now(ISTANBUL)
    times = []

    for hour in (8, 12, 16, 20):
        target = now.replace(
            hour=hour, minute=0, second=0, microsecond=0
        )

        if target <= now + timedelta(minutes=15):
            target += timedelta(days=1)

        times.append(target)

    return times


def schedule_post(text, due_at):
    mutation = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess {
          post {
            id
            dueAt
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
            "mode": "customScheduled",
            "dueAt": due_at.astimezone(timezone.utc).isoformat(),
        }
    }

    result = buffer_request(mutation, variables)
    action = result.get("createPost", {})

    if action.get("message"):
        raise RuntimeError(action["message"])

    if not action.get("post"):
        raise RuntimeError(f"Unexpected Buffer response: {action}")

    return action["post"]


def main():
    print("TradingMinute Bot starting...")
    print(f"Mode: {'DRY RUN - NO PUBLISHING' if DRY_RUN else 'LIVE PUBLISHING'}")

    coins = get_market_data()
    posts = generate_posts(coins)
    times = next_schedule_times()

    print("\nMarket data:")
    for symbol, coin in coins.items():
        print(
            f"{symbol}: {money(coin['usd'])} "
            f"({change(coin['usd_24h_change'])})"
        )

    print("\nGenerated posts:")

    for index, (post, due_at) in enumerate(zip(posts, times), start=1):
        print("\n" + "=" * 50)
        print(f"POST {index}")
        print(f"Scheduled time: {due_at.strftime('%Y-%m-%d %H:%M')} Istanbul")
        print("-" * 50)
        print(post)

        if not DRY_RUN:
            result = schedule_post(post, due_at)
            print(f"BUFFER SCHEDULED: {result.get('id')}")

    print("\nBot run completed.")
    if DRY_RUN:
        print("Dry run only. Nothing was published or scheduled.")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nERROR: {error}")
        sys.exit(1)
