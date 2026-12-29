import json
import os
import sys
import urllib.request
from datetime import date, datetime
from zoneinfo import ZoneInfo

BUFFER_API = "https://api.buffer.com"
BUFFER_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
# Reuse the existing Buffer channel connected to the user's current X account.
CHANNEL_ID = "6b08814e8541f09ecbb45907"
STATE_FILE = "posted_retention.json"
START_DATE = date(2026, 12, 29)
TZ = ZoneInfo("Europe/Istanbul")
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"

# Original English posts: discipline, self-observation and practical habit change.
# No claims that abstinence boosts testosterone or guarantees health benefits.
POSTS = [
    "Discipline is not a mood. It is a decision you keep making when the mood disappears.",
    "An urge is a feeling, not an instruction. Notice it. Let it pass. Choose your next action.",
    "Make the next right decision. You do not need to solve the rest of your life tonight.",
    "Your environment is part of your discipline. Remove the easy triggers before testing your willpower.",
    "A difficult moment does not erase your progress. Pause, reset your attention, and continue.",
    "Do not negotiate with a habit you have already decided to leave behind.",
    "Self-control grows through repetition: one deliberate choice, then another.",
    "When an urge hits, change your state: stand up, leave the room, take a walk, or start a task.",
    "Protect your attention. What you repeatedly watch and think about shapes what feels normal.",
    "A streak is a measure of consistency, not your worth as a person.",
    "Build a life that gives you less reason to escape into compulsive habits.",
    "Boredom is not an emergency. Learn to sit with it without reaching for instant stimulation.",
    "Keep your standards clear and your daily plan simple. Complexity is an easy excuse to quit.",
    "Do not confuse intensity with progress. Quiet consistency is still progress.",
    "Track the trigger, not just the outcome. Knowing what precedes an urge gives you leverage.",
    "Late-night scrolling can weaken good intentions. Set a shutdown time and keep your phone away.",
    "You cannot control every thought that appears. You can choose whether to feed it.",
    "Replace the habit, don't just remove it. Have a better action ready before the urge arrives.",
    "One lapse does not define you. Be honest about what happened, learn the pattern, and make a plan.",
    "The goal is not to fear sexuality. The goal is to act intentionally and stay aligned with your values.",
    "Stop counting only the days. Count the promises you kept to yourself today.",
    "A strong routine makes difficult choices easier: sleep, movement, meaningful work, and real connection.",
    "If you feel restless, move your body before you reach for your phone.",
    "Do not turn abstinence into superiority. Make it a private practice in honesty and self-command.",
    "Your attention is finite. Spend it on something you will be glad you built.",
    "Urges rise and fall. Give them time instead of treating them as commands.",
    "Make the decision once, then make your surroundings support it every day.",
    "A clear boundary is easier to follow than a vague promise. Know exactly what your commitment means.",
    "Progress is not a performance for strangers. Keep the work honest, even when nobody sees it.",
    "If a trigger is predictable, prepare for it in advance. A plan beats improvisation under pressure.",
    "Do something meaningful with the time you reclaim. Discipline needs a direction.",
    "You are allowed to have difficult days. You are still responsible for the next choice.",
    "Do not chase dramatic transformations. Build reliable habits that survive ordinary days.",
    "A craving can be uncomfortable without being dangerous. Breathe, wait, and redirect your attention.",
    "Be careful with online claims. Semen retention is a personal practice, not a proven shortcut to superhuman health.",
    "Measure what matters to you: consistency, focus, sleep, mood, and whether your choices match your values.",
    "Avoid the trigger before it becomes a battle. Prevention is a form of discipline.",
    "You do not need to announce every commitment. Sometimes the strongest progress is quiet.",
    "The point is not perfection. The point is becoming more deliberate about how you spend your attention.",
    "Today is another opportunity to act in line with the person you want to become."
]

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return set(data if isinstance(data, list) else [])
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def save_state(key):
    state = load_state()
    state.add(key)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(state)[-500:], f, indent=2)

def publish(text):
    if not BUFFER_TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN is missing.")
    query = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id status } }
        ... on MutationError { message }
      }
    }
    """
    variables = {"input": {
        "text": text,
        "channelId": CHANNEL_ID,
        "schedulingType": "automatic",
        "mode": "shareNow"
    }}
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    request = urllib.request.Request(
        BUFFER_API, data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {BUFFER_TOKEN}"},
        method="POST"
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
    now = datetime.now(TZ)
    today = now.date()
    if today < START_DATE:
        raise RuntimeError("The configured start date is in the future.")
    day_number = (today - START_DATE).days
    # Three daily slots in Europe/Istanbul: 08:17, 14:40, 20:17.
    if (now.hour, now.minute) >= (20, 17):
        slot, slot_name = 2, "evening"
    elif (now.hour, now.minute) >= (14, 40):
        slot, slot_name = 1, "afternoon"
    else:
        slot, slot_name = 0, "morning"
    key = f"{today.isoformat()}-{slot_name}"
    text = POSTS[(day_number * 3 + slot) % len(POSTS)]

    print("Semen Retention English X content bot")
    print("Local time:", now.isoformat())
    print("Slot:", slot_name)
    print("Post:", text)

    if key in load_state():
        print("This slot was already published; skipping.")
        return
    if DRY_RUN:
        print("DRY RUN: nothing was sent to Buffer.")
        return

    result = publish(text)
    save_state(key)
    print("Published to the existing Buffer channel. Post ID:", result["id"])

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("ERROR:", exc)
        sys.exit(1)
