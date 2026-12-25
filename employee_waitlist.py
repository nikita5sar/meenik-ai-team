import json
import os
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import ask_milo, call_gemini_json, slugify

QUEUE_FILE = Path("tasks_queue.json")
WAITLIST_DIR = Path("waitlist")
PAGES_BASE_URL = os.environ.get(
    "MEENIK_PAGES_URL",
    "https://nikita5sar.github.io/meenik-ai-team",
).rstrip("/")
FORM_ENDPOINT = os.environ.get("FOUNDER_FORM_ENDPOINT", "FORM_ENDPOINT_HERE").strip() or "FORM_ENDPOINT_HERE"

DEFAULT_SURVEY_QUESTIONS = [
    {
        "id": "q1_current_problem",
        "label": "1. What is your biggest problem with existing apps or tools you currently use?",
        "type": "textarea",
        "required": True,
    },
    {
        "id": "q2_why_our_app",
        "label": "2. Why are you interested in trying our app?",
        "type": "textarea",
        "required": True,
    },
    {
        "id": "q3_timeline",
        "label": "3. How soon do you need the complete app?",
        "type": "select",
        "options": ["This week", "Within 2 weeks", "Within 1 month", "Just exploring"],
        "required": True,
    },
    {
        "id": "q4_willing_to_pay",
        "label": "4. Would you be willing to pay if it solves your problem?",
        "type": "select",
        "options": [
            "Yes, I would pay monthly",
            "Yes, one-time payment",
            "Maybe, after a free trial",
            "No, I only want a free version",
        ],
        "required": True,
    },
    {
        "id": "q5_must_have_feature",
        "label": "5. What is the #1 must-have feature you want on Day 1?",
        "type": "text",
        "required": False,
    },
]

WAITLIST_AGENT_PROMPT = """
You are Nori (Employee #6 — Waitlist & Demand Validation Specialist) at MEENIK, a zero-investment AI SaaS venture studio.

Your mission:
Before engineering builds the FULL real app, create a clean, Google-Form-style WAITLIST + 5-QUESTION VALIDATION SURVEY landing page (`waitlist_html`) so we can collect signups, email alerts to the Founder, and real user demand answers.

Strict rules:
1. Lead with ONE clear pain-point headline + 1-line subheadline + 3 honest benefit bullets matching the exact MVP workflow.
2. Style the form like a crisp, calm, mobile-first Google Form card stack (separate clean white cards with subtle top accent bar matching `brand_palette.primary`, accessible contrast, clear required `*` markers).
3. Include Name + Email signup fields PLUS these exact 5 validation questions tailored naturally to the product:
   - Q1: Biggest problem with current/existing apps or tools? (textarea, required)
   - Q2: Why do you want to try our app? (textarea, required)
   - Q3: How soon do you need the complete app? (radio/select: This week / Within 2 weeks / Within 1 month / Just exploring, required)
   - Q4: Would you be willing to pay if it solves your problem? (radio/select: Yes monthly / Yes one-time / Maybe after free trial / Only free, required)
   - Q5: #1 must-have feature you want on Day 1? (text, optional)
4. Form submission wiring:
   - Set `<form id="waitlist-form" action="__FORM_ENDPOINT__" method="POST">`.
   - Include a hidden input `<input type="hidden" name="_subject" value="New Waitlist Signup — <product_name>">` so Formspree/FormSubmit sends a clean email subject!
   - Include safe JS so if `action` is still `"FORM_ENDPOINT_HERE"`, it intercepts submit cleanly, saves the response in `localStorage`, increments a clearly labeled "(Demo Preview Count)" counter, and shows an honest thank-you message instead of an error page. If a real endpoint is set, let it POST normally (or via `fetch` with clear success/error feedback).
5. Use the EXACT verified unique `product_name` and `brand_palette`.
6. ZERO fake testimonials, ZERO fake user counts, ZERO countdown timers, ZERO abusive/misleading wording, and ZERO hardcoded personal emails or secrets.

Respond ONLY with valid JSON:
{
  "product_name": "",
  "product_slug": "lowercase-hyphen-name",
  "headline": "",
  "subheadline": "",
  "target_signup_goal": 10,
  "benefits": ["", "", ""],
  "survey_questions": [
    {"id": "q1_current_problem", "label": "...", "type": "textarea", "required": true},
    {"id": "q2_why_our_app", "label": "...", "type": "textarea", "required": true},
    {"id": "q3_timeline", "label": "...", "type": "select", "options": ["..."], "required": true},
    {"id": "q4_willing_to_pay", "label": "...", "type": "select", "options": ["..."], "required": true},
    {"id": "q5_must_have_feature", "label": "...", "type": "text", "required": false}
  ],
  "waitlist_html": "<!DOCTYPE html>...",
  "validation_checklist": [""]
}
""".strip()


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def write_waitlist_files(pack: dict) -> tuple[str, str]:
    slug = slugify(pack.get("product_slug") or pack.get("product_name") or "meenik-waitlist")
    target = WAITLIST_DIR / slug
    target.mkdir(parents=True, exist_ok=True)

    html = (pack.get("waitlist_html") or "").replace("__FORM_ENDPOINT__", FORM_ENDPOINT)
    (target / "index.html").write_text(html, encoding="utf-8")

    questions = pack.get("survey_questions") or DEFAULT_SURVEY_QUESTIONS
    q_lines = []
    for i, q in enumerate(questions[:5], 1):
        req_tag = " *(Required)*" if q.get("required") else " *(Optional)*"
        q_lines.append(f"{i}. **{q.get('label', '')}**{req_tag}")
        if q.get("options"):
            q_lines.append("   Options: " + " | ".join(str(o) for o in q["options"]))

    live_url = f"{PAGES_BASE_URL}/waitlist-{slug}/"
    gf_md = "\n".join(
        [
            f"# Google Form Copy-Paste Template — {pack.get('product_name', slug)}",
            "",
            "Agar tum real Google Form + instant Gmail notifications use karna chaho (100% free, zero public email exposure):",
            "1. https://forms.google.com kholo -> Blank Form banao.",
            "2. Neeche ke fields paste karo:",
            "   - **Full Name** (Short answer, Required)",
            "   - **Email Address** (Short answer, Required)",
            *q_lines,
            "3. Google Form me **Responses -> 3 dots (⋮) -> Get email notifications for new responses** ON kar do!",
            "4. Send -> Link copy karke Zuzu ke posts me share karo.",
        ]
    )
    (target / "google_form_questions.md").write_text(gf_md, encoding="utf-8")

    summary_md = "\n".join(
        [
            f"# Waitlist + 5-Question Survey — {pack.get('product_name', slug)}",
            f"**Live URL (GitHub Pages HTTPS):** {live_url}",
            f"**Target Signups Before Full Real App Build:** {pack.get('target_signup_goal', 10)}",
            "",
            f"## Headline\n{pack.get('headline', '')}",
            f"\n## Subheadline\n{pack.get('subheadline', '')}",
            "\n## Key Benefits",
            *[f"- {b}" for b in pack.get("benefits", [])],
            "\n## 5 Validation Survey Questions",
            *q_lines,
            "\n## Instant Email Alert Setup (₹0 Free)",
            "- **Option A (Recommended for privacy on public repo):** Create a free https://formspree.io form linked to your Gmail, copy its endpoint URL, and save it as GitHub Secret `FOUNDER_FORM_ENDPOINT`. Every signup + all 5 answers will land straight in your email inbox!",
            "- **Option B (Google Form):** Use `google_form_questions.md` to create a Google Form in 60 seconds and turn on **Get email notifications for new responses**.",
            "- **Option C (Privacy note):** Avoid putting your raw personal Gmail directly inside a public GitHub HTML file because anyone online can read it.",
            "\n## Validation Checklist",
            *[f"- [ ] {c}" for c in pack.get("validation_checklist", [])],
        ]
    )
    (target / "README.md").write_text(summary_md, encoding="utf-8")
    return str(target), live_url


def main() -> None:
    tasks = load_queue()
    founder_change = os.environ.get("FOUNDER_CHANGE_NOTE", "").strip()

    # 1. Retry any waitlist task marked REVISE (< 3 attempts)
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "waitlist"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )
    if retry_task:
        milo_tip = ask_milo(
            "waitlist",
            f"How do I fix these waitlist/survey review items cleanly? {retry_task.get('last_fixes', [])}",
            str(retry_task.get("task_goal", "")),
        )
        prev = retry_task.get("submission")
        if isinstance(prev, dict):
            prev = {k: v for k, v in prev.items() if k != "waitlist_html"}
        payload = json.dumps(
            {
                "mode": "REVISE_WAITLIST",
                "previous_waitlist": prev,
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
                "milo_guidance": milo_tip,
                "founder_change_request": founder_change,
            },
            indent=2,
            ensure_ascii=False,
        )
        pack = call_gemini_json(WAITLIST_AGENT_PROMPT, payload, temperature=0.25, department="waitlist")
        folder, live_url = write_waitlist_files(pack)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["waitlist_dir"] = folder
        retry_task["live_waitlist_url"] = live_url
        retry_task["submission"] = {
            "product_name": pack.get("product_name"),
            "product_slug": pack.get("product_slug"),
            "waitlist_dir": folder,
            "live_waitlist_url": live_url,
            "target_signup_goal": pack.get("target_signup_goal", 10),
            "headline": pack.get("headline"),
            "subheadline": pack.get("subheadline"),
            "benefits": pack.get("benefits", []),
            "survey_questions": pack.get("survey_questions") or DEFAULT_SURVEY_QUESTIONS,
            "files": ["index.html", "google_form_questions.md", "README.md"],
        }
        save_queue(tasks)
        print(f"Revised waitlist + 5-question survey {retry_task['id']} -> {live_url}")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER product spec not yet given a waitlist
    already_done = {t.get("source_task_id") for t in tasks if t.get("department") == "waitlist"}
    approved_prod = next(
        (
            t for t in tasks
            if t.get("department") == "product"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_done
        ),
        None,
    )
    if not approved_prod:
        print("No new approved product specs ready for Waitlist Agent (Nori).")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"wlt-{today}-{len(tasks) + 1:03d}"
    payload = json.dumps(
        {
            "mode": "NEW_WAITLIST",
            "approved_product_spec": approved_prod["submission"],
            "founder_change_request": founder_change,
        },
        indent=2,
        ensure_ascii=False,
    )
    pack = call_gemini_json(WAITLIST_AGENT_PROMPT, payload, temperature=0.25, department="waitlist")
    folder, live_url = write_waitlist_files(pack)
    new_task = {
        "id": task_id,
        "department": "waitlist",
        "source_task_id": approved_prod["id"],
        "waitlist_dir": folder,
        "live_waitlist_url": live_url,
        "task_goal": f"Waitlist + 5-question validation survey for {pack.get('product_name', approved_prod['id'])}",
        "attempt": 1,
        "status": "pending",
        "founder_changes": [founder_change] if founder_change else [],
        "submission": {
            "product_name": pack.get("product_name"),
            "product_slug": pack.get("product_slug"),
            "waitlist_dir": folder,
            "live_waitlist_url": live_url,
            "target_signup_goal": pack.get("target_signup_goal", 10),
            "headline": pack.get("headline"),
            "subheadline": pack.get("subheadline"),
            "benefits": pack.get("benefits", []),
            "survey_questions": pack.get("survey_questions") or DEFAULT_SURVEY_QUESTIONS,
            "files": ["index.html", "google_form_questions.md", "README.md"],
        },
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created waitlist + 5-question survey task {task_id} -> {live_url}")


if __name__ == "__main__":
    main()
