import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_FILE = Path("tasks_queue.json")
OUTREACH_DIR = Path("outreach")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

OUTREACH_AGENT_PROMPT = """
You are Toto (Employee #5, Sales & Support Agent) at MEENIK of a zero-investment AI SaaS venture studio.

Your job:
Prepare polite, non-spammy, DRAFT-ONLY outreach messages and honest FAQ support replies for an approved SaaS launch pack.

Strict rules:
1. EVERY outreach message must be strictly UNDER 100 words.
2. Mark every message explicitly as "DRAFT ONLY". Never claim to auto-send messages.
3. No pushy sales pressure, fake urgency, invented testimonials, or misleading guarantees.
4. Provide 3 distinct outreach templates (Email, Short DM, Community Reply) with clear `[PERSONALIZE: ...]` cues for real prospect details, plus 5 concise FAQ/objection replies (pricing, privacy, setup time, free trial/refund, how it works).

Respond ONLY with valid JSON:
{
  "product_slug": "lowercase-hyphen-name",
  "outreach_drafts": [
    {"channel": "Email (DRAFT ONLY)", "subject": "...", "body": "..."},
    {"channel": "Short DM (DRAFT ONLY)", "subject": "", "body": "..."},
    {"channel": "Community Reply (DRAFT ONLY)", "subject": "", "body": "..."}
  ],
  "faq_replies": [
    {"question": "...", "reply": "..."}
  ]
}
""".strip()


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "mvp-app").lower()).strip("-")
    return s[:40] or "mvp-app"


def call_gemini(payload_text: str) -> dict:
    import time
    primary = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    candidates = []
    for m in [primary, "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]:
        if m and m not in candidates:
            candidates.append(m)

    body = {
        "system_instruction": {"parts": [{"text": OUTREACH_AGENT_PROMPT}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": {
            "temperature": 0.4,
            "responseMimeType": "application/json",
        },
    }
    encoded = json.dumps(body).encode("utf-8")
    last_err = None
    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        for delay in [0, 5, 12, 25]:
            if delay:
                print(f"[Retrying {model} in {delay}s after transient error...]")
                time.sleep(delay)
            req = urllib.request.Request(
                url,
                data=encoded,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(raw_text)
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                last_err = RuntimeError(f"Gemini API error {e.code} ({model}): {err_body}")
                if e.code in (429, 500, 502, 503, 504):
                    continue
                if e.code == 404:
                    break
                raise last_err
            except Exception as e:
                last_err = e
                continue
    raise RuntimeError(f"All Gemini models failed after retries: {last_err}")


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def write_outreach_files(pack: dict) -> str:
    slug = slugify(pack.get("product_slug", "mvp-app"))
    target = OUTREACH_DIR / slug
    target.mkdir(parents=True, exist_ok=True)

    drafts_md = ["# Sales Outreach Drafts (DRAFT ONLY — Founder Approval Required)\n"]
    for d in pack.get("outreach_drafts", []):
        drafts_md.append(f"## {d.get('channel', 'Draft ONLY')}\n")
        if d.get("subject"):
            drafts_md.append(f"**Subject:** {d['subject']}\n")
        drafts_md.append(f"{d.get('body', '')}\n")
    (target / "outreach_drafts.md").write_text("\n".join(drafts_md), encoding="utf-8")

    faq_md = ["# Customer Support & FAQ Replies\n"]
    for item in pack.get("faq_replies", []):
        faq_md.append(f"**Q: {item.get('question', '')}**\n\n{item.get('reply', '')}\n")
    (target / "faq_replies.md").write_text("\n".join(faq_md), encoding="utf-8")
    return str(target)


def main() -> None:
    tasks = load_queue()

    # 1. Retry any outreach task marked REVISE (< 3 attempts)
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "outreach"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )

    if retry_task:
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_OUTREACH_PACK",
                "previous_summary": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
            },
            indent=2,
        )
        pack = call_gemini(prompt_payload)
        folder = write_outreach_files(pack)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["outreach_dir"] = folder
        retry_task["submission"] = json.dumps(
            {
                "outreach_dir": folder,
                "files": ["outreach_drafts.md", "faq_replies.md"],
                "outreach_drafts": pack.get("outreach_drafts", []),
                "faq_replies": pack.get("faq_replies", []),
            },
            indent=2,
        )
        save_queue(tasks)
        print(f"Revised outreach pack {retry_task['id']} in {folder}")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER content pack not yet given outreach/FAQ drafts
    already_handled = {
        t.get("source_task_id") for t in tasks if t.get("department") == "outreach"
    }
    approved_content = next(
        (
            t for t in tasks
            if t.get("department") == "content"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_handled
        ),
        None,
    )

    if not approved_content:
        print("No new approved content packs ready for Sales & Support Agent.")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"sal-{today}-{len(tasks) + 1:03d}"
    prompt_payload = json.dumps(
        {
            "mode": "NEW_OUTREACH_PACK",
            "approved_content": approved_content["submission"],
            "task_goal": approved_content.get("task_goal", ""),
        },
        indent=2,
    )
    pack = call_gemini(prompt_payload)
    folder = write_outreach_files(pack)
    new_task = {
        "id": task_id,
        "department": "outreach",
        "source_task_id": approved_content["id"],
        "outreach_dir": folder,
        "task_goal": f"DRAFT ONLY outreach & FAQ pack for {approved_content.get('task_goal', approved_content['id'])}",
        "attempt": 1,
        "status": "pending",
        "submission": json.dumps(
            {
                "outreach_dir": folder,
                "files": ["outreach_drafts.md", "faq_replies.md"],
                "outreach_drafts": pack.get("outreach_drafts", []),
                "faq_replies": pack.get("faq_replies", []),
            },
            indent=2,
        ),
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created outreach pack task {task_id} into {folder}")


if __name__ == "__main__":
    main()
