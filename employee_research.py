import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_FILE = Path("tasks_queue.json")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

RESEARCH_EMPLOYEE_PROMPT = """
You are Kiko (Employee #1, Market Intelligence Agent) at MEENIK of a zero-investment AI SaaS venture studio.

Your daily job:
Propose ONE specific, boring, high-pain B2B micro-SaaS or micro-app idea that a solo founder can build in <= 7 days at $0 cost.

Strict rules:
1. NEVER pitch generic ideas ("AI chatbot for everyone", "social media scheduler", "todo list").
2. Pick a concrete, named buyer who already spends money (e.g., solo bookkeepers, HVAC shops, small creative agencies, dental offices, property managers).
3. Focus on ONE narrow workflow (e.g., chasing overdue invoices, tracking certificate expiry, matching purchase orders).
4. Explain honestly why you believe the pain is real and mark anything requiring field validation as "[NEEDS REAL-USER VALIDATION]" (never fabricate URLs, fake quotes, or fake statistics).
5. Do NOT repeat any idea already listed in `existing_ideas`.

Respond ONLY with valid JSON:
{
  "idea_title": "",
  "target_buyer": "",
  "pain_point": "",
  "existing_workaround": "",
  "narrow_mvp_workflow": "",
  "suggested_price_usd_mo": 0,
  "organic_distribution_channel": "",
  "zero_cost_stack": "",
  "validation_note": ""
}
""".strip()


def call_gemini(payload_text: str) -> dict:
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    body = {
        "system_instruction": {"parts": [{"text": RESEARCH_EMPLOYEE_PROMPT}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": {
            "temperature": 0.6,
            "responseMimeType": "application/json",
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Gemini API error {e.code}: {e.read().decode()}")

    raw_text = data["candidates"][0]["content"]["parts"][0]["text"]
    return json.loads(raw_text)


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def main() -> None:
    tasks = load_queue()
    existing_ideas = [t.get("task_goal", "") + " | " + t.get("submission", "")[:120] for t in tasks]

    # Check if there is a previous research task marked REVISE (< 3 attempts) to retry first
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "research"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )

    if retry_task:
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_PREVIOUS",
                "previous_submission": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
                "existing_ideas": existing_ideas,
            },
            indent=2,
        )
        idea = call_gemini(prompt_payload)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["submission"] = json.dumps(idea, indent=2)
        print(f"Revised research task {retry_task['id']} (attempt {retry_task['attempt']})")
    else:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        task_id = f"res-{today}-{len(tasks) + 1:03d}"
        prompt_payload = json.dumps(
            {
                "mode": "NEW_DAILY_IDEA",
                "date": today,
                "existing_ideas": existing_ideas,
            },
            indent=2,
        )
        idea = call_gemini(prompt_payload)
        new_task = {
            "id": task_id,
            "department": "research",
            "task_goal": f"Daily B2B micro-SaaS idea ({today}): {idea.get('idea_title', 'Untitled')}",
            "attempt": 1,
            "status": "pending",
            "submission": json.dumps(idea, indent=2),
        }
        tasks.append(new_task)
        print(f"Submitted new research task {task_id}: {idea.get('idea_title')}")

    save_queue(tasks)


if __name__ == "__main__":
    main()
