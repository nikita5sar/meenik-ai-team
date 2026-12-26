import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

from growth_monitor import set_metric, set_waitlist_signups, unlock_full_build
from learning_engine import format_memory_summary

QUEUE_FILE = Path("tasks_queue.json")
STATE_FILE = Path("telegram_state.json")

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = str(os.environ.get("TELEGRAM_CHAT_ID", "")).strip()
GITHUB_OUTPUT = os.environ.get("GITHUB_OUTPUT", "")

CHANGE_KEYWORDS = (
    "change", "badal", "rename", "color", "colour", "dashboard", "theme",
    "design", "layout", "font", "button", "logo", "name", "naam", "ui", "ux",
    "update", "edit", "modify", "fix", "kar do", "kardo", "rakh", "hata",
    "green", "blue", "red", "purple", "pink", "dark", "light", "orange", "yellow",
)


def tg_call(method: str, payload: dict) -> dict:
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/{method}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def send_reply(text: str, reply_markup: dict | None = None) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("[Telegram reply skipped]\n" + text)
        return
    payload: dict = {"chat_id": TELEGRAM_CHAT_ID, "text": text[:4000]}
    if reply_markup:
        payload["reply_markup"] = reply_markup
    try:
        tg_call("sendMessage", payload)
    except Exception as e:
        print(f"[Telegram sendMessage failed: {e}]")


def answer_callback(callback_id: str, text: str) -> None:
    try:
        tg_call("answerCallbackQuery", {"callback_query_id": callback_id, "text": text[:190]})
    except Exception as e:
        print(f"[answerCallbackQuery failed: {e}]")


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"last_update_id": 0, "pending_topics": [], "awaiting_feedback_for": ""}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def load_tasks() -> list:
    if QUEUE_FILE.exists():
        try:
            return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_tasks(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def build_status_text(tasks: list, state: dict) -> str:
    if not tasks:
        return "MEENIK Status:\nAbhi tasks_queue.json khali hai."
    total = len(tasks)
    approved = sum(1 for t in tasks if t.get("founder_decision") == "APPROVED")
    rejected = sum(1 for t in tasks if t.get("founder_decision") == "REJECTED")
    ready = sum(1 for t in tasks if t.get("last_verdict") == "APPROVE_FOR_FOUNDER" and not t.get("founder_decision"))
    lines = [
        "MEENIK · LIVE STATUS",
        f"Total tasks: {total} | Ready for you: {ready} | Approved: {approved} | Rejected: {rejected}",
    ]
    if state.get("pending_topics"):
        lines.append("Queued topics: " + ", ".join(state["pending_topics"]))
    lines.append("\nLatest 5 items:")
    for t in tasks[-5:]:
        verdict = t.get("founder_decision") or t.get("last_verdict") or t.get("status", "pending")
        score = t.get("last_score")
        score_str = f" ({score}/100)" if score is not None else ""
        lines.append(f"- {t.get('id')} [{t.get('department')}]: {verdict}{score_str}")
    return "\n".join(lines)


def apply_founder_action(tasks: list, action: str, task_id: str) -> tuple[bool, str]:
    target = next((t for t in tasks if str(t.get("id", "")).strip().lower() == task_id.strip().lower()), None)
    if not target:
        return False, f"Task ID '{task_id}' nahi mila. /status bhej kar sahi ID dekh lo."
    if action == "approve":
        target["founder_decision"] = "APPROVED"
        return True, f"Approved! '{target['id']}' final approved mark ho gaya."
    if action == "reject":
        target["founder_decision"] = "REJECTED"
        return True, f"Rejected! '{target['id']}' cancel kar diya gaya."
    if action == "revise":
        target["founder_decision"] = "REVISE_REQUESTED"
        return True, (
            f"Okay! '{target['id']}' me kya change karna hai?\n"
            "Seedha apna message bhej do — jaise:\n"
            "• app ka colour emerald green kar do\n"
            "• naam badal ke NovaTask kar do\n"
            "• dashboard layout aur simple banao"
        )
    return False, "Unknown action."


def write_gh_output(should_run: bool, custom_topic: str, founder_change: str) -> None:
    def clean(val: str) -> str:
        return val.replace("\n", " ").replace("\r", " ").strip()

    if not GITHUB_OUTPUT:
        print(f"[Output] should_run={str(should_run).lower()} custom_topic={clean(custom_topic)} founder_change={clean(founder_change)}")
        return
    with open(GITHUB_OUTPUT, "a", encoding="utf-8") as fh:
        fh.write(f"should_run={str(should_run).lower()}\n")
        fh.write(f"custom_topic={clean(custom_topic)}\n")
        fh.write(f"founder_change={clean(founder_change)}\n")


def handle_text_command(text: str, tasks: list, state: dict) -> tuple[bool, bool, str, str]:
    """Returns (tasks_changed, should_run, custom_topic, founder_change)."""
    raw = text.strip()
    lower = raw.lower()

    if lower in ("/start", "/help", "help", "commands", "menu"):
        send_reply(
            "MEENIK Telegram Control:\n\n"
            "1) research <topic>\n   Kisi naye topic pe poori team (Kiko->Pip->Byte->Zuzu->Toto) chalane ke liye.\n\n"
            "2) Direct Change Request (koi special code nahi!):\n   Seedha likh do kya pasand nahi aaya:\n"
            "   • app ka colour purple kar do\n"
            "   • naam badal ke PulseDesk kar do\n"
            "   • dashboard clean aur dark theme karo\n\n"
            "3) run — Auto global research + complete launch pack.\n"
            "4) status — Live summary dekhne ke liye.\n"
            "5) approve <id> | reject <id> — Ya seedha message ke buttons tap karo.\n\n"
            "Note: Milo saare employees ka kaam khud check karega aur tumhe sirf FINAL complete package + previews bhejega."
        )
        return False, False, "", ""


    if lower in ("build now", "/build", "build", "start build"):
        unlock_full_build()
        send_reply("Unlocked! Waitlist gate bypass ho gaya hai — ab Byte aur poori team REAL APP build karna shuru kar rhi hai.")
        return False, True, "", ""

    m_wl = re.match(r"^/?waitlist\s+(\d+)$", raw, flags=re.IGNORECASE)
    if m_wl:
        cnt = int(m_wl.group(1))
        data, unlocked = set_waitlist_signups(cnt)
        if unlocked:
            send_reply(
                f"Validation Target Hit! Waitlist signups = {cnt} (goal: {data.get('waitlist_goal', 10)}).\n"
                "Ab poori MEENIK team REAL APP build karne ja rhi hai!"
            )
            return False, True, "", ""
        send_reply(
            f"Waitlist signups updated: {cnt} / {data.get('waitlist_goal', 10)}.\n"
            "Goal reach hote hi Byte real app start kar degi (ya turant start ke liye bhejo: build now)."
        )
        return False, False, "", ""


    if lower in ("/memory", "memory", "learned", "/learned", "skills"):
        send_reply(format_memory_summary())
        return False, False, "", ""


    if lower in ("publish", "publish it", "publish kar do", "publish kar do sab kuchh", "links", "/links", "live", "/live"):
        live_file = Path("docs/live_apps.json")
        if live_file.exists():
            try:
                apps = json.loads(live_file.read_text(encoding="utf-8"))
            except Exception:
                apps = []
            if apps:
                lines = ["MEENIK · ALREADY LIVE LINKS (GitHub Pages HTTPS):"]
                for a in apps:
                    lines.append(f"- {a.get('title')}: {a.get('url')}")
                lines.append("\nReal app unlock karne ke liye bhejo: build now (ya waitlist 10).")
                send_reply("\n".join(lines))
                return False, False, "", ""
        send_reply("Abhi docs/live_apps.json ready nahi hai — team ko run karke publish kar rhi hu!")
        return False, True, "", ""

    if lower in ("ok", "okay", "ok approved", "approved", "approve"):
        latest_ready = next(
            (t for t in reversed(tasks) if t.get("last_verdict") == "APPROVE_FOR_FOUNDER" and not t.get("founder_decision")),
            None,
        )
        if latest_ready:
            latest_ready["founder_decision"] = "APPROVED"
            send_reply(f"Approved! Latest item '{latest_ready['id']}' ({latest_ready.get('department')}) mark ho gaya.")
            return True, False, "", ""
        send_reply("Sab items already approved hain! Live links dekhne ke liye bhejo: /links")
        return False, False, "", ""

    if lower in ("/status", "status"):
        send_reply(build_status_text(tasks, state))
        return False, False, "", ""

    if lower in ("/run", "run", "run now"):
        state["awaiting_feedback_for"] = ""
        send_reply("Okay! Poori MEENIK team start kar rhi hu. Milo sab internally check karke sirf FINAL complete package & previews Telegram pe bhejega.")
        return False, True, "", ""

    m_res = re.match(r"^/?(?:research|find|topic)\s+(.+)$", raw, flags=re.IGNORECASE | re.DOTALL)
    if m_res:
        topic = m_res.group(1).strip()
        state["awaiting_feedback_for"] = ""
        state.setdefault("pending_topics", []).append(topic)
        send_reply(
            f"Got it! Topic mil gaya:\n\"{topic}\"\n\n"
            "Kiko research karegi -> Pip unique name check karegi -> Byte app banayegi -> Zuzu SEO/video/design -> Toto drafts -> Milo sab check karke sirf FINAL complete package bhejegi."
        )
        return False, True, topic, ""


    m_met = re.match(r"^/?(users|buyers|waitlist)\s+(\d+)$", raw, flags=re.IGNORECASE)
    if m_met:
        kind = "users" if m_met.group(1).lower() == "users" else "buyers"
        val = int(m_met.group(2))
        data, should_alert, alert_msg = set_metric(kind, val)
        send_reply(
            f"Updated! {kind.title()} = {val} (Product: {data.get('active_product') or 'current app'})."
        )
        if should_alert:
            send_reply(alert_msg)
        return False, False, "", ""

    m_act = re.match(r"^/?(approve|ok|reject|no)\s+(\S+)$", raw, flags=re.IGNORECASE)
    if m_act:
        verb = m_act.group(1).lower()
        task_id = m_act.group(2).strip()
        action = "approve" if verb in ("approve", "ok") else "reject"
        changed, msg = apply_founder_action(tasks, action, task_id)
        send_reply(msg)
        return changed, False, "", ""

    # Free-text Founder Change Request (either after tapping Request Changes OR natural message with change keywords)
    awaiting = bool(state.get("awaiting_feedback_for"))
    looks_like_change = any(kw in lower for kw in CHANGE_KEYWORDS)
    if awaiting or looks_like_change:
        state["awaiting_feedback_for"] = ""
        send_reply(
            f"Samajh gayi! Tumhara change note Milo ko de diya hai:\n\"{raw}\"\n\n"
            "Team ab sirf zaroori parts update karegi (unique name check ke saath agar naam change hai) aur updated FINAL preview Telegram pe bhejegi."
        )
        return False, True, "", raw

    send_reply(
        "Ye message samajh nahi aaya. Aise bhejo:\n"
        "• research <topic>\n"
        "• app ka colour green kar do\n"
        "• naam badal ke NovaTask kar do\n"
        "• /help"
    )
    return False, False, "", ""


def main() -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID; skipping listener.")
        write_gh_output(False, "", "")
        return

    state = load_state()
    tasks = load_tasks()
    last_id = int(state.get("last_update_id", 0))

    try:
        res = tg_call("getUpdates", {"offset": last_id + 1, "timeout": 1, "allowed_updates": ["message", "callback_query"]})
    except urllib.error.HTTPError as e:
        print(f"Telegram getUpdates HTTP error {e.code}: {e.read().decode('utf-8', errors='ignore')}")
        write_gh_output(False, "", "")
        return
    except Exception as e:
        print(f"Telegram getUpdates failed: {e}")
        write_gh_output(False, "", "")
        return

    updates = res.get("result", [])
    tasks_changed = False
    state_changed = False
    trigger_pipeline = False
    topic_to_run = ""
    change_to_apply = ""

    for upd in updates:
        upd_id = int(upd.get("update_id", 0))
        if upd_id > last_id:
            last_id = upd_id
            state["last_update_id"] = last_id
            state_changed = True

        cb = upd.get("callback_query")
        if cb:
            cb_id = cb.get("id", "")
            chat_id = str(cb.get("message", {}).get("chat", {}).get("id", "")).strip()
            if chat_id != TELEGRAM_CHAT_ID:
                continue
            data = str(cb.get("data", ""))
            if ":" in data:
                action, task_id = data.split(":", 1)
                if action in ("approve", "reject", "revise"):
                    changed, msg = apply_founder_action(tasks, action, task_id)
                    if changed:
                        tasks_changed = True
                    if action == "revise":
                        state["awaiting_feedback_for"] = task_id
                        state_changed = True
                    answer_callback(cb_id, "Send your change note!" if action == "revise" else f"{action.title()}d")
                    send_reply(msg)
            continue

        msg = upd.get("message")
        if msg:
            chat_id = str(msg.get("chat", {}).get("id", "")).strip()
            if chat_id != TELEGRAM_CHAT_ID:
                continue
            text = msg.get("text", "")
            if not text:
                continue
            t_changed, should_run, c_topic, f_change = handle_text_command(text, tasks, state)
            if t_changed:
                tasks_changed = True
            if should_run:
                trigger_pipeline = True
                if c_topic:
                    topic_to_run = c_topic
                    state_changed = True
                if f_change:
                    change_to_apply = f_change
                    state_changed = True

    if trigger_pipeline and topic_to_run and topic_to_run in state.get("pending_topics", []):
        state["pending_topics"].remove(topic_to_run)
        state_changed = True

    if tasks_changed:
        save_tasks(tasks)
    if state_changed:
        save_state(state)

    write_gh_output(trigger_pipeline, topic_to_run, change_to_apply)
    print(f"Processed {len(updates)} updates | trigger={trigger_pipeline} | change={bool(change_to_apply)}")


if __name__ == "__main__":
    main()
