import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_FILE = Path("tasks_queue.json")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

PRODUCT_STRATEGIST_PROMPT = """
You are Pip (Employee #2, Product Strategist Agent) at MEENIK of a zero-investment AI SaaS venture studio.

Your job:
Turn an approved B2B micro-SaaS research idea into a razor-sharp, <=7-day zero-cost MVP specification that an Engineering & QA Agent can build immediately.

Strict rules:
1. Keep MVP scope tiny: maximum 5 core v1 features covering ONE workflow end-to-end.
2. Explicitly list at least 3 features that are OUT OF SCOPE for v1 (to prevent bloat).
3. Recommend ONLY $0 free-tier tools/hosting for v1 (e.g., static HTML/JS, GitHub Pages, Cloudflare Workers/Pages Free, Google Sheets, Stripe/Razorpay payment links with zero upfront fee).
4. Score the product honestly on the 100-point rubric:
   - Pain (0-30)
   - Willingness to Pay (0-25)
   - MVP <= 7 Days (0-20)
   - Organic Distribution (0-15)
   - Zero-Cost Launch (0-10)
5. Never invent customer quotes or fake revenue metrics.

Respond ONLY with valid JSON:
{
  "product_name": "",
  "one_line_value_prop": "",
  "target_buyer": "",
  "core_workflow": "",
  "mvp_features_v1": [],
  "out_of_scope_v1": [],
  "zero_cost_tech_stack": "",
  "seven_day_plan": {
    "day_1": "",
    "day_2": "",
    "day_3": "",
    "day_4": "",
    "day_5": "",
    "day_6": "",
    "day_7": ""
  },
  "launch_pricing": "",
  "first_10_users_plan": "",
  "rubric_score": {
    "pain": 0,
    "willingness_to_pay": 0,
    "mvp_7d": 0,
    "organic_distribution": 0,
    "zero_cost": 0,
    "total": 0
  }
}
""".strip()


def call_gemini(payload_text: str) -> dict:
    import time
    primary = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    candidates = []
    for m in [primary, "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]:
        if m and m not in candidates:
            candidates.append(m)

    body = {
        "system_instruction": {"parts": [{"text": PRODUCT_STRATEGIST_PROMPT}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": {
            "temperature": 0.3,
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


def main() -> None:
    tasks = load_queue()

    # 1. Retry any product task marked REVISE (< 3 attempts)
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "product"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )

    if retry_task:
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_SPEC",
                "previous_spec": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
            },
            indent=2,
        )
        spec = call_gemini(prompt_payload)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["submission"] = json.dumps(spec, indent=2)
        save_queue(tasks)
        print(f"Revised product spec {retry_task['id']} (attempt {retry_task['attempt']})")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER research task not yet specced
    already_specced = {
        t.get("source_task_id") for t in tasks if t.get("department") == "product"
    }
    approved_research = next(
        (
            t for t in tasks
            if t.get("department") == "research"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_specced
        ),
        None,
    )

    if not approved_research:
        print("No new approved research ideas ready for Product Strategist.")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"prd-{today}-{len(tasks) + 1:03d}"
    prompt_payload = json.dumps(
        {
            "mode": "NEW_MVP_SPEC",
            "approved_research": approved_research["submission"],
            "head_agent_score": approved_research.get("last_score"),
        },
        indent=2,
    )
    spec = call_gemini(prompt_payload)
    new_task = {
        "id": task_id,
        "department": "product",
        "source_task_id": approved_research["id"],
        "task_goal": f"7-day MVP spec for {spec.get('product_name', approved_research['id'])}",
        "attempt": 1,
        "status": "pending",
        "submission": json.dumps(spec, indent=2),
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created product spec task {task_id} from {approved_research['id']}")


if __name__ == "__main__":
    main()
