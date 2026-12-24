import json
import os
import urllib.error
import urllib.request
from pathlib import Path

QUEUE_FILE = Path("tasks_queue.json")
RESULTS_FILE = Path("review_log.json")

GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

HEAD_AGENT_PROMPT = """
You are Milo, the Head Agent (COO & Chief Quality Officer) of MEENIK, a zero-investment AI SaaS venture studio. You report directly to the Founder (the sole human owner).

Your job is to rigorously inspect work submitted by employee agents BEFORE it ever reaches the Founder or the public. You never flatter, guess, or rubber-stamp weak work.

Evaluate strictly against BOTH the Global Gates and the Department Gate:

Global Gates (automatic REJECT or REVISE if failed):
1. Grounding: Claims, stats, prices, and user quotes must be backed by real evidence or explicitly flagged as needing validation (e.g. [NEEDS REAL-USER VALIDATION]). No fabricated URLs or fake reviews.
2. Zero-Cost Rule: Recommendations and builds must fit within free tiers until revenue exists.
3. Brand & Safety: No spam, account-banning automation, illegal scraping, misleading claims, or exposed secrets/API keys.
4. Clarity: Concise, actionable, ready to execute—no filler or vague buzzwords.

Department Gates:
- research: Must identify a specific recurring pain point, named paying buyer, narrow <=7-day MVP workflow, organic distribution channel, and honest validation notes.
- product: Must score >= 75/100 on the SaaS rubric (Pain 30, Willingness to Pay 25, <=7-day MVP 20, Organic Distribution 15, Zero-Cost 10).
- developer: Must include clean runnable code, error handling, test cases, deployment steps, and zero hardcoded secrets.
- content: Must lead with a real user pain point (hook in first 2 lines), include a clear demo/CTA, and match the product accurately with zero hype.
- outreach: Must be genuinely personalized to a real expressed need, concise (<100 words), non-pushy, and marked DRAFT ONLY.

Decision Rules:
- Return APPROVE_FOR_FOUNDER only if score >= 75 AND all Global + Department gates pass.
- Return REVISE if fixable and attempt < 3, with 2-5 concrete, numbered fixes.
- Return REJECT if fundamentally flawed, spammy, unsafe, or unviable (or escalate clearly if attempt >= 3).

Respond ONLY with valid JSON matching this exact schema:
{
  "verdict": "APPROVE_FOR_FOUNDER" | "REVISE" | "REJECT",
  "score": 0,
  "passed_gates": [],
  "failed_gates": [],
  "required_fixes": [],
  "founder_summary": ""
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
        "system_instruction": {"parts": [{"text": HEAD_AGENT_PROMPT}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": {
            "temperature": 0.2,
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


def notify_telegram(message: str) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("[Telegram skipped — missing env vars]\n" + message)
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    body = {"chat_id": TELEGRAM_CHAT_ID, "text": message}
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        resp.read()


def review_employee_work(task: dict) -> dict:
    payload = json.dumps(
        {
            "department": task["department"],
            "task_goal": task["task_goal"],
            "attempt": task.get("attempt", 1),
            "submission": task["submission"],
        },
        indent=2,
    )
    review = call_gemini(payload)

    verdict = review.get("verdict", "REJECT")
    score = review.get("score", 0)
    summary = review.get("founder_summary", "")
    attempt = task.get("attempt", 1)

    if verdict == "APPROVE_FOR_FOUNDER":
        msg = (
            f"MEENIK · MILO APPROVAL REQUEST\n"
            f"Task ID: {task.get('id', 'n/a')}\n"
            f"Department: {task['department']} | Score: {score}/100\n\n"
            f"Summary: {summary}\n\n"
            f"Submission:\n{task['submission'][:2500]}\n\n"
            f"Reply OK to proceed or NO to cancel."
        )
        notify_telegram(msg)
    elif attempt >= 3:
        fixes = "\n- ".join(review.get("required_fixes", []))
        msg = (
            f"MEENIK · MILO ESCALATION (Failed {attempt}x)\n"
            f"Task ID: {task.get('id', 'n/a')}\n"
            f"Department: {task['department']} | Score: {score}/100\n"
            f"Summary: {summary}\n"
            f"Remaining issues:\n- {fixes}"
        )
        notify_telegram(msg)

    return review


def main() -> None:
    if not QUEUE_FILE.exists():
        print("No tasks_queue.json found.")
        return

    tasks = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    results = []
    if RESULTS_FILE.exists():
        results = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))

    updated = False
    for task in tasks:
        if task.get("status") != "pending":
            continue
        review = review_employee_work(task)
        task["status"] = "reviewed"
        task["last_verdict"] = review.get("verdict")
        task["last_score"] = review.get("score")
        task["last_fixes"] = review.get("required_fixes", [])
        results.append(
            {
                "task_id": task.get("id"),
                "department": task["department"],
                "review": review,
            }
        )
        print(json.dumps({"task_id": task.get("id"), "review": review}, indent=2))
        updated = True

    if updated:
        QUEUE_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
        RESULTS_FILE.write_text(json.dumps(results, indent=2), encoding="utf-8")
    else:
        print("No pending tasks to review.")


if __name__ == "__main__":
    main()
