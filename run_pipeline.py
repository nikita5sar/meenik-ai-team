import json
import os
import subprocess
import sys
import time
from pathlib import Path

from growth_monitor import check_payment_milestone, is_waitlist_validated, record_daily_posts, update_active_product
from head_agent import notify_telegram, review_all_pending, send_final_package_to_founder
from learning_engine import record_founder_preference, record_trend_insight
from publish_pages import publish_all_builds

QUEUE_FILE = Path("tasks_queue.json")


def load_tasks() -> list:
    if not QUEUE_FILE.exists():
        return []
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_tasks(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def run_step(script_name: str, env_extra: dict | None = None) -> bool:
    env = os.environ.copy()
    if env_extra:
        env.update(env_extra)
    print(f"\n=== Running {script_name} ===")
    res = subprocess.run([sys.executable, script_name], env=env, check=False)
    time.sleep(2)
    return res.returncode == 0


def run_with_milo_gate(script_name: str, department: str, env_extra: dict | None = None, max_rounds: int = 2) -> list[dict]:
    """Runs an employee agent and lets Milo review internally (retrying up to max_rounds silently)."""
    latest_reviews = []
    for attempt in range(1, max_rounds + 1):
        ok = run_step(script_name, env_extra=env_extra)
        if not ok:
            print(f"[Warning] {script_name} exited with non-zero status on round {attempt}.")
            break
        reviews = review_all_pending(silent=True)
        dept_reviews = [r for r in reviews if r.get("department") == department]
        if not dept_reviews:
            break
        latest_reviews = dept_reviews
        verdict = dept_reviews[-1]["review"].get("verdict")
        if verdict == "APPROVE_FOR_FOUNDER":
            print(f"[Milo INTERNAL PASS] {department} approved silently.")
            break
        if verdict == "REJECT":
            print(f"[Milo INTERNAL REJECT] {department} rejected.")
            break
        print(f"[Milo INTERNAL REVISE] Sending {department} back to fix issues (round {attempt}/{max_rounds})...")
    return latest_reviews


def mark_founder_change_targets(change_note: str) -> list[str]:
    """Routes a free-text Founder Telegram change request to the exact affected department(s)."""
    tasks = load_tasks()
    if not tasks:
        return []
    low = change_note.lower()
    targets: set[str] = set()

    if any(k in low for k in ["waitlist", "signup", "form", "landing"]):
        targets.add("waitlist")
    if any(k in low for k in ["name", "naam", "rename", "brand"]):
        targets.update(["product", "developer", "content", "outreach"])
    if any(k in low for k in ["color", "colour", "dashboard", "theme", "ui", "ux", "layout", "font", "button", "design", "dark", "light", "green", "blue", "red", "purple", "pink", "orange", "yellow"]):
        targets.update(["developer", "content"])
    if any(k in low for k in ["post", "video", "script", "seo", "hashtag", "caption", "reel", "graphic", "hook"]):
        targets.add("content")
    if any(k in low for k in ["email", "dm", "outreach", "faq", "reply", "message", "sales"]):
        targets.add("outreach")

    if not targets:
        # Default safe fallback for generic app/website changes
        targets.update(["developer", "content"])

    marked = []
    for dept in ["product", "developer", "content", "outreach"]:
        if dept not in targets:
            continue
        dept_tasks = [t for t in tasks if t.get("department") == dept]
        if not dept_tasks:
            continue
        latest = dept_tasks[-1]
        latest["last_verdict"] = "REVISE"
        latest["status"] = "reviewed"
        # Reset attempt floor if needed so Founder's explicit change ALWAYS runs
        if latest.get("attempt", 1) >= 3:
            latest["attempt"] = 2
        fixes = latest.get("last_fixes", [])
        fixes.append(f"FOUNDER CHANGE REQUEST (MANDATORY): {change_note}")
        latest["last_fixes"] = fixes
        latest["founder_changes"] = latest.get("founder_changes", []) + [change_note]
        marked.append(dept)

    if marked:
        save_tasks(tasks)
        print(f"[Founder change routed] -> {marked}")
    return marked


def collect_latest_chain() -> list[dict]:
    """Collects the latest task per department for the final complete launch package."""
    tasks = load_tasks()
    if not tasks:
        return []
    chain = []
    for dept in ["research", "product", "waitlist", "developer", "content", "outreach"]:
        dept_tasks = [t for t in tasks if t.get("department") == dept]
        if dept_tasks:
            chain.append(dept_tasks[-1])
    return chain


def main() -> None:
    change_note = os.environ.get("FOUNDER_CHANGE_NOTE", "").strip()
    custom_topic = os.environ.get("CUSTOM_TOPIC", "").strip()
    env_extra = {}
    if change_note:
        env_extra["FOUNDER_CHANGE_NOTE"] = change_note
    if custom_topic:
        env_extra["CUSTOM_TOPIC"] = custom_topic

    before_ids = {t.get("id") for t in load_tasks()}
    touched_depts: set[str] = set()

    if change_note:
        print(f"[Pipeline Mode] APPLY FOUNDER CHANGE: {change_note}")
        record_founder_preference(change_note)
        marked = mark_founder_change_targets(change_note)
        for dept, script in [
            ("product", "employee_product.py"),
            ("developer", "employee_developer.py"),
            ("content", "employee_content.py"),
            ("outreach", "employee_outreach.py"),
        ]:
            if dept in marked:
                run_with_milo_gate(script, dept, env_extra=env_extra, max_rounds=2)
                touched_depts.add(dept)
    else:
        print("[Pipeline Mode] FULL CONNECTED STUDIO WORKFLOW (Kiko -> Pip -> Byte -> Zuzu -> Toto, Milo Silent QA)")
        for dept, script in [
            ("research", "employee_research.py"),
            ("product", "employee_product.py"),
            ("waitlist", "employee_waitlist.py"),
            ("content", "employee_content.py"),
            ("outreach", "employee_outreach.py"),
        ]:
            reviews = run_with_milo_gate(script, dept, env_extra=env_extra, max_rounds=2)
            if reviews:
                touched_depts.add(dept)

        # Real App Build Gate: Byte ONLY builds the full app once waitlist demand is validated (or Founder sends "build now")
        if is_waitlist_validated():
            print("[WAITLIST VALIDATED] Unlocking Byte for full real app build!")
            dev_reviews = run_with_milo_gate("employee_developer.py", "developer", env_extra=env_extra, max_rounds=2)
            if dev_reviews:
                touched_depts.add("developer")
        else:
            print("[WAITLIST GATE] Holding full real app build until signups reach target (or Founder sends: build now).")

    after_tasks = load_tasks()
    new_tasks = [t for t in after_tasks if t.get("id") not in before_ids]

    live_apps = publish_all_builds()
    if live_apps:
        latest_app = live_apps[-1]
        update_active_product(latest_app['title'], latest_app['url'])
    if 'content' in touched_depts:
        record_daily_posts(3)

    for nt in new_tasks:
        if nt.get("department") == "research":
            goal = str(nt.get("task_goal", "")).strip()
            if goal:
                record_trend_insight(goal)

    if new_tasks or touched_depts:
        chain = collect_latest_chain()
        send_final_package_to_founder(chain, change_note=change_note)
        if live_apps:
            urls = '\n'.join(f"- {a['title']}: {a['url']}" for a in live_apps[-3:])
            notify_telegram(f"MEENIK · FREE LIVE LINKS (GitHub Pages HTTPS)\n{urls}")

    should_pay_alert, pay_msg = check_payment_milestone()
    if should_pay_alert:
        notify_telegram(pay_msg)
    else:
        print("[Pipeline] Nothing new was generated today.")
        notify_telegram(
            "MEENIK · MILO UPDATE\n"
            "Sab kuch pehle se updated hai — koi naya pending task nahi mila.\n"
            "Naya research karwane ke liye bhejo: research <topic>"
        )


if __name__ == "__main__":
    main()
