import requests
import time
import os
from datetime import datetime, timedelta

# ─────────────────────────────────────────
#  CONFIGURATION
# ─────────────────────────────────────────
CRCON_URL = "https://svii-crcon.radicalgamingstats.com/api/get_public_info"
DISCORD_WEBHOOK = os.getenv("DISCORD_WEBHOOK", "YOUR_WEBHOOK_URL_HERE")

RISE_THRESHOLDS = [10, 25, 50, 75]   # fire when count rises through these
DROP_THRESHOLDS = [75, 50]           # fire when count drops below these

LIVE_AT = 75      # "Live" status when at or above this
SEED_BELOW = 50   # "Seeding" status when below this

POLL_INTERVAL = 180    # seconds between checks (3 minutes)
COOLDOWN_MINUTES = 15  # minimum minutes between alerts for the same threshold
# ─────────────────────────────────────────


def format_time(seconds):
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def get_server_info():
    try:
        r = requests.get(CRCON_URL, timeout=10)
        r.raise_for_status()
        data = r.json()["result"]
        return {
            "player_count":   data["player_count"],
            "max_players":    data["max_player_count"],
            "map":            data["current_map"]["map"]["pretty_name"],
            "time_remaining": data["time_remaining"],
        }
    except Exception as e:
        print(f"[{ts()}] Error fetching server info: {e}")
        return None


def ts():
    return datetime.now().strftime("%H:%M:%S")


def is_on_cooldown(last_fired: dict, key: str) -> bool:
    if key not in last_fired:
        return False
    return datetime.now() - last_fired[key] < timedelta(minutes=COOLDOWN_MINUTES)


def get_status(count):
    if count >= LIVE_AT:
        return "Live"
    elif count >= SEED_BELOW:
        return "Filling"
    else:
        return "Seeding"


def get_trend(current, previous):
    if previous is None or current == previous:
        return "—"
    return "↑ Up" if current > previous else "↓ Down"


def send_alert(title: str, info: dict, color: int, prev_count):
    status = get_status(info["player_count"])
    trend  = get_trend(info["player_count"], prev_count)

    embed = {
        "title": title,
        "color": color,
        "fields": [
            {"name": "Status",     "value": status,                              "inline": True},
            {"name": "Population", "value": f"{info['player_count']}/{info['max_players']}", "inline": True},
            {"name": "Trend",      "value": trend,                               "inline": True},
            {"name": "Map",        "value": info["map"],                         "inline": False},
        ],
        "timestamp": datetime.utcnow().isoformat() + "Z"
    }
    try:
        r = requests.post(DISCORD_WEBHOOK, json={"embeds": [embed]}, timeout=10)
        r.raise_for_status()
        print(f"[{ts()}] ✓ Posted: {title}")
    except Exception as e:
        print(f"[{ts()}] ✗ Webhook error: {e}")


def main():
    print("─" * 40)
    print("  HLL Server Notification Bot")
    print(f"  Rise alerts at: {RISE_THRESHOLDS}")
    print(f"  Drop alerts at: {DROP_THRESHOLDS}")
    print(f"  Poll interval:  {POLL_INTERVAL}s")
    print(f"  Cooldown:       {COOLDOWN_MINUTES} min")
    print("─" * 40)

    last_fired: dict = {}
    prev_count = None

    while True:
        info = get_server_info()

        if info:
            count = info["player_count"]
            print(f"[{ts()}] {count}/{info['max_players']} — {info['map']}")

            if prev_count is not None:

                # ── RISING alerts ──────────────────────────────────
                for threshold in RISE_THRESHOLDS:
                    if prev_count < threshold <= count:
                        key = f"rise_{threshold}"
                        if not is_on_cooldown(last_fired, key):
                            if threshold >= LIVE_AT:
                                title = f"🟢 Server has reached {threshold} players"
                                color = 0x57F287
                            elif count < SEED_BELOW:
                                title = f"🌱 Server has reached {threshold} players"
                                color = 0xFEE75C
                            else:
                                title = f"📈 Server has reached {threshold} players"
                                color = 0xFFA500
                            send_alert(title, info, color, prev_count)
                            last_fired[key] = datetime.now()

                # ── DROPPING alerts ────────────────────────────────
                for threshold in DROP_THRESHOLDS:
                    if prev_count >= threshold > count:
                        key = f"drop_{threshold}"
                        if not is_on_cooldown(last_fired, key):
                            if count < SEED_BELOW:
                                title = f"🌱 Server dropped below {threshold} players"
                                color = 0xFEE75C
                            else:
                                title = f"📉 Server dropped below {threshold} players"
                                color = 0xED4245
                            send_alert(title, info, color, prev_count)
                            last_fired[key] = datetime.now()

            prev_count = count

        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    main()
