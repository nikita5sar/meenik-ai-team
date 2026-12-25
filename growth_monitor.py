import json
import os
from datetime import datetime, timezone
from pathlib import Path

TRACKER_FILE = Path("growth_tracker.json")
USER_THRESHOLD = int(os.environ.get("MEENIK_USER_PAYMENT_THRESHOLD", "50"))
BUYER_THRESHOLD = int(os.environ.get("MEENIK_BUYER_PAYMENT_THRESHOLD", "10"))
WAITLIST_BUILD_GOAL = int(os.environ.get("MEENIK_WAITLIST_BUILD_GOAL", "10"))


def load_tracker() -> dict:
    if TRACKER_FILE.exists():
        try:
            return json.loads(TRACKER_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "active_product": "",
        "active_live_url": "",
        "users_count": 0,
        "interested_buyers_count": 0,
        "waitlist_signups": 0,
        "waitlist_goal": WAITLIST_BUILD_GOAL,
        "full_build_unlocked": False,
        "posts_today_count": 0,
        "posts_target_per_day": 3,
        "payment_alert_sent": False,
        "last_post_date": "",
        "history": [],
    }


def save_tracker(data: dict) -> None:
    TRACKER_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def update_active_product(app_name: str, live_url: str = "") -> dict:
    data = load_tracker()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if data.get("last_post_date") != today:
        data["posts_today_count"] = 0
        data["last_post_date"] = today
    if app_name and app_name != data.get("active_product"):
        data["active_product"] = app_name
        data["active_live_url"] = live_url
        data["payment_alert_sent"] = False
    elif live_url:
        data["active_live_url"] = live_url
    save_tracker(data)
    return data


def record_daily_posts(count: int = 3) -> dict:
    data = load_tracker()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if data.get("last_post_date") != today:
        data["posts_today_count"] = 0
        data["last_post_date"] = today
    data["posts_today_count"] = min(data.get("posts_today_count", 0) + count, 10)
    save_tracker(data)
    return data


def check_payment_milestone() -> tuple[bool, str]:
    """
    Returns (should_alert, message) when real tracked users or interested buyers
    reach the monetization threshold so Founder can connect Razorpay/Stripe.
    """
    data = load_tracker()
    users = int(data.get("users_count", 0))
    buyers = int(data.get("interested_buyers_count", 0))
    if data.get("payment_alert_sent"):
        return False, ""

    if users >= USER_THRESHOLD or buyers >= BUYER_THRESHOLD:
        data["payment_alert_sent"] = True
        data["history"].append(
            {
                "event": "payment_milestone_reached",
                "users": users,
                "buyers": buyers,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )
        save_tracker(data)
        app = data.get("active_product") or "aapka app"
        url = data.get("active_live_url") or ""
        msg = (
            "MEENIK · MILO PAYMENT MILESTONE ALERT!\n\n"
            f"Achhi khabar! '{app}' par users badh rahe hain:\n"
            f"- Users: {users} (target: {USER_THRESHOLD})\n"
            f"- Interested Buyers / Waitlist: {buyers} (target: {BUYER_THRESHOLD})\n"
            + (f"- Live URL: {url}\n" if url else "")
            + "\nAb aap apna payment setup (Razorpay / Stripe Payment Link) laga sakti hain taaki real kamai start ho sake."
        )
        return True, msg
    return False, ""


def set_metric(metric: str, value: int) -> tuple[dict, bool, str]:
    data = load_tracker()
    if metric == "users":
        data["users_count"] = max(0, int(value))
    elif metric == "buyers":
        data["interested_buyers_count"] = max(0, int(value))
    save_tracker(data)
    should_alert, alert_msg = check_payment_milestone()
    return data, should_alert, alert_msg




def is_waitlist_validated() -> bool:
    data = load_tracker()
    if data.get("full_build_unlocked"):
        return True
    goal = int(data.get("waitlist_goal", WAITLIST_BUILD_GOAL))
    return int(data.get("waitlist_signups", 0)) >= goal


def set_waitlist_signups(count: int) -> tuple[dict, bool]:
    data = load_tracker()
    data["waitlist_signups"] = max(0, int(count))
    goal = int(data.get("waitlist_goal", WAITLIST_BUILD_GOAL))
    unlocked_now = False
    if data["waitlist_signups"] >= goal and not data.get("full_build_unlocked"):
        data["full_build_unlocked"] = True
        unlocked_now = True
    save_tracker(data)
    return data, unlocked_now


def unlock_full_build() -> dict:
    data = load_tracker()
    data["full_build_unlocked"] = True
    save_tracker(data)
    return data

if __name__ == "__main__":
    alert, text = check_payment_milestone()
    print(f"payment_alert={alert}")
    if text:
        print(text)
