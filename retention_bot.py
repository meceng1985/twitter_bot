import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

BUFFER_API = "https://api.buffer.com"
BUFFER_TOKEN = os.environ.get("BUFFER_ACCESS_TOKEN")
# Reuse the existing Buffer channel connected to the user's current X account.
CHANNEL_ID = "6b08814e8541f09ecbb45907"
STATE_FILE = "posted_retention.json"
START_DATE = date(2026, 12, 29)
TZ = ZoneInfo("Europe/Istanbul")
DRY_RUN = os.environ.get("DRY_RUN", "true").lower() == "true"

POSTS = [
    "Semen retention is a must when your goal is to master your impulses instead of obeying them.",
    "Stay pure with semen retention. Protect your attention, respect your commitment, and keep moving forward.",
    "You were not born to be ruled by every impulse. Practice semen retention. Choose discipline over instant gratification.",
    "Semen retention starts with one decision: no porn, no masturbation, no ejaculation. Stay true to your commitment.",
    "Your urges do not define you. Your response does. Stay committed to semen retention.",
    "Make semen retention part of your daily discipline. No excuses. No bargaining. One day at a time.",
    "Stay strong. Stay focused. Stay committed to semen retention.",
    "Semen retention is not about hating desire. It is about deciding that desire will not make your choices for you.",
    "Don't trade your standards for a few seconds of pleasure. Stay disciplined. Stay on semen retention.",
    "Every time you refuse an old habit, you reinforce a new decision. Keep going with semen retention.",
    "Your body can feel an urge. Your mind can still choose. Semen retention is a practice of self-command.",
    "Stay pure. Stay deliberate. Stay on your semen retention journey.",
    "Discipline is built in private. Keep your semen retention commitment when nobody is watching.",
    "Semen retention demands consistency, not perfection. If you stumble, learn, reset, and continue.",
    "Do not let a temporary urge overrule a promise you made to yourself. Semen retention means staying in control.",
    "Porn is not a requirement. Masturbation is not an order. Choose your path. Choose semen retention.",
    "One urge. One decision. One more day of semen retention. Keep your word.",
    "Stay away from triggers that pull you away from your semen retention commitment. Make discipline easier.",
    "Semen retention is a choice to live with intention. Put your energy into work, training, learning, and purpose.",
    "Do not surrender your attention to endless scrolling and instant stimulation. Protect your semen retention goals.",
    "Stay pure with semen retention: clear boundaries, a focused mind, and actions that match your values.",
    "You have a purpose bigger than a passing urge. Remember why you chose semen retention.",
    "Real self-control is quiet. No performance, no announcements. Just consistent semen retention.",
    "Semen retention is a must for the man who has decided to stop living on autopilot.",
    "Do not worship pleasure. Do not fear desire. Lead yourself. Stay committed to semen retention.",
    "Your commitment matters most when it becomes inconvenient. Keep your semen retention standards.",
    "Be stronger than the trigger, not harsher toward yourself. Continue your semen retention practice.",
    "Semen retention is not magic. It is a deliberate boundary. Keep it because you chose it.",
    "Stop feeding the habit you are trying to leave. Close the tab. Put down the phone. Stay on semen retention.",
    "Choose long-term self-respect over short-term impulse. Semen retention begins with that choice.",
    "Stay disciplined when you are alone. That is where your semen retention commitment is tested.",
    "Do not live like a slave to instinct. Practice restraint. Practice semen retention. Direct your life with purpose.",
    "Semen retention is a daily promise to act intentionally. Make today count.",
    "Keep your mind clear of triggers and your schedule full of meaningful action. Stay committed to semen retention.",
    "An urge is not an emergency. Breathe, move, redirect, and continue your semen retention journey.",
    "Stay pure with semen retention. Let your actions speak louder than your excuses.",
    "Your streak is not your identity. Your choices are yours. Keep building discipline through semen retention.",
    "Do not let boredom decide for you. Find something meaningful to do and protect your semen retention commitment.",
    "Semen retention requires a clear reason. Write yours down and read it when temptation appears.",
    "Be the one who decides. Not the algorithm, not the trigger, not the impulse. Semen retention is self-command.",
    "Porn trains you to seek easy stimulation. Build better habits and stay committed to semen retention.",
    "Do not confuse a strong urge with a real need. Let the feeling pass. Stay on semen retention.",
    "Semen retention is a must if you want to practice restraint instead of chasing every impulse.",
    "Stay focused on your goals. Keep your boundaries. Keep your semen retention commitment.",
    "Every day is a fresh chance to choose discipline. Keep going with semen retention.",
    "Purity is not about judging others. It is about staying faithful to the standard you set for yourself. Semen retention.",
    "Do not make promises in the morning and abandon them at night. Protect your semen retention routine.",
    "Your attention is valuable. Stop giving it away to porn and compulsive habits. Choose semen retention.",
    "Stay patient. Stay consistent. Semen retention is a practice, not a shortcut.",
    "Do not let one difficult moment write the story of your day. Reset and continue semen retention.",
    "Self-mastery means choosing what matters over what is easy. Stay on semen retention.",
    "Your future is built by repeated decisions. Make today's decision count. Semen retention.",
    "Keep your hands off the old habit and your focus on the life you are building. Stay committed to semen retention.",
    "Do not chase instant relief every time discomfort appears. Learn to sit with it. Practice semen retention.",
    "Semen retention is not a substitute for purpose. Build a purpose worth protecting.",
    "Stay pure. Stay sharp. Stay in control. Semen retention starts with your next decision.",
    "Do not let a screen control your standards. Block the trigger and protect your semen retention commitment.",
    "You are not here to obey every impulse. You are here to choose your direction. Stay on semen retention.",
    "Semen retention is a personal discipline. No hype, no excuses, just a clear commitment kept day by day.",
    "Respect your own word. If you chose semen retention, act like that decision matters.",
    "Stay consistent with semen retention. Build your character through the choices nobody sees.",
    "One moment of anger can put you in jail. One bad trade can leave you broke. One weak moment can undo months of discipline. Semen retention demands control: no excuses, no bullshit.",
    "If celibacy is part of your standard, choose a partner who shares that value. Never abandon your principles just to keep someone's attention.",
    "A person who cannot resist every urge is not free. Self-control means refusing what conflicts with your values. Semen retention is one way to train that discipline.",
    "If you believe ejaculation belongs within commitment and procreation, live by that conviction. Do not let a culture of instant gratification define your standards.",
    "God gave you the ability to create life. Treat that power with responsibility, not carelessness. Let your beliefs guide your choices.",
    "Your standards mean nothing if you abandon them whenever temptation appears. Keep your word. Practice semen retention.",
    "Not every desire deserves to be satisfied. Not every opportunity deserves a yes. Discipline is the ability to say no.",
    "Do not demand self-control from a partner while refusing to practice it yourself. Set the standard, then live it.",
    "If someone mocks your commitment to celibacy or semen retention, you do not need their approval. You need consistency.",
    "You can call it old-fashioned, strict, or extreme. If semen retention reflects your values, have the courage to stand by them."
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

def publish(text, due_at=None):
    if not BUFFER_TOKEN:
        raise RuntimeError("BUFFER_ACCESS_TOKEN is missing.")
    query = """
    mutation CreatePost($input: CreatePostInput!) {
      createPost(input: $input) {
        ... on PostActionSuccess { post { id status dueAt } }
        ... on MutationError { message }
      }
    }
    """
    post_input = {
        "text": text,
        "channelId": CHANNEL_ID,
        "schedulingType": "automatic",
        "mode": "customScheduled" if due_at else "addToQueue"
    }
    if due_at:
        post_input["dueAt"] = due_at
    variables = {"input": post_input}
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

    # One-off proof mode: schedule a real automatic X post exactly N minutes
    # after this runner starts, using Buffer's customScheduled mode.
    test_minutes = os.environ.get("TEST_SCHEDULE_MINUTES", "").strip()
    if test_minutes:
        minutes = int(test_minutes)
        if not 1 <= minutes <= 60:
            raise RuntimeError("TEST_SCHEDULE_MINUTES must be between 1 and 60.")
        due_at = (now + timedelta(minutes=minutes)).astimezone(timezone.utc)
        due_at_iso = due_at.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        test_text = "Your urges do not define you. Your response does. Stay committed to semen retention."
        print("ONE-OFF AUTOMATIC BUFFER TEST")
        print("Runner local time:", now.isoformat())
        print("Requested delay:", minutes, "minutes")
        print("Requested publish time (UTC):", due_at_iso)
        print("Post:", test_text)
        result = publish(test_text, due_at=due_at_iso)
        print("Buffer accepted scheduled post. Post ID:", result["id"])
        print("Confirmed Buffer dueAt (UTC):", result.get("dueAt"))
        return

    today = now.date()
    # Six daily posting windows in Europe/Istanbul. Each window ends when the
    # next one begins, so 22:19 and 23:03 cannot claim the same run.
    slots = [
        (4 * 60 + 19, 0, "morning"),
        (11 * 60 + 19, 1, "afternoon"),
        (15 * 60 + 40, 2, "late_afternoon"),
        (21 * 60 + 5, 3, "evening_early"),
        (22 * 60 + 19, 4, "evening"),
        (23 * 60 + 3, 5, "late_evening"),
    ]
    current_minute = now.hour * 60 + now.minute

    # The 23:03 slot remains eligible until the next day's 04:19 slot.
    if current_minute >= slots[-1][0]:
        due = slots[-1]
        slot_date = today
    elif current_minute < slots[0][0]:
        due = slots[-1]
        slot_date = today.fromordinal(today.toordinal() - 1)
    else:
        due = next(
            (slots[i] for i in range(len(slots) - 1)
             if slots[i][0] <= current_minute < slots[i + 1][0]),
            None
        )
        slot_date = today

    if due is None:
        print("Outside all publication windows; nothing to publish.")
        return
    if slot_date < START_DATE:
        print("Before the configured start date; nothing to publish.")
        return

    target_minute, slot, slot_name = due
    day_number = (slot_date - START_DATE).days
    key = f"{slot_date.isoformat()}-{slot_name}"
    # Six distinct posts per day; Buffer places each one in the next queue slot.
    content_index = day_number * len(slots) + slot
    text = POSTS[content_index % len(POSTS)]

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
    print("Added to the existing Buffer queue. Post ID:", result["id"])
    print("Buffer scheduled time (UTC):", result.get("dueAt"))

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("ERROR:", exc)
        sys.exit(1)
