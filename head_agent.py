import json
import mimetypes
import os
import urllib.request
import uuid
from pathlib import Path

from learning_engine import record_review_lesson
from milo_brain import MILO_SUPREME_KNOWLEDGE, call_gemini_json

QUEUE_FILE = Path("tasks_queue.json")
RESULTS_FILE = Path("review_log.json")

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

HEAD_AGENT_PROMPT = f"""
{MILO_SUPREME_KNOWLEDGE}

You are executing your formal QA & Approval Gate review for one employee submission inside MEENIK.
Evaluate strictly against BOTH the Global Gates and the Department Gate:

Global Gates (automatic REJECT or REVISE if failed):
1. Grounding: Claims, stats, prices, and user quotes must be backed by real evidence or explicitly flagged [NEEDS REAL-USER VALIDATION]. Zero fabricated URLs or fake reviews.
2. Zero-Cost Rule: Must fit within ₹0/$0 free tiers until revenue exists.
3. Brand & Safety: No spam, no account-banning automation, no exposed secrets, no irrelevant filler work.
4. Unique Name Compliance: If this is a product/developer/content/outreach task, verify it uses the verified unique product name (no generic/taken clone name).
5. Founder Preferences: Any Founder change request (app name, dashboard layout, brand colors, tone) MUST be obeyed faithfully.

Department Gates:
- research: Recurring B2B pain, named paying buyer, <=7-day MVP workflow, organic channel, honest validation notes.
- product: Scores >= 75/100 on SaaS rubric (Pain 30, WTP 25, <=7-day MVP 20, Organic 15, Zero-Cost 10) AND includes verified unique name check.
- developer: Clean runnable single-file app (`index.html`), mobile-responsive, accessible colors, working logic (no dead buttons), error handling, deploy README, QA checklist, zero hardcoded secrets.
- content: Pain-first hook (first 2 lines), exact unique app name & colors, SEO title/description/hashtags/captions, short-form video script WITH editing notes, 1080x1080 graphic card, clear CTA, zero hype.
- waitlist: Pain-first headline, honest 3 value bullets, email signup form with safe fallback, exact unique product name & brand colors, zero fake testimonials/countdown timers.
- outreach: Personalized, concise (<100 words), non-pushy, honest FAQ replies, strictly marked DRAFT ONLY.

Decision Rules:
- Return APPROVE_FOR_FOUNDER only if score >= 75 AND all Global + Department gates pass.
- Return REVISE if fixable and attempt < 3, with 2-5 concrete, numbered fixes.
- Return REJECT if fundamentally flawed, unsafe, spammy, or irrelevant.

Respond ONLY with valid JSON:
{{
  "verdict": "APPROVE_FOR_FOUNDER" | "REVISE" | "REJECT",
  "score": 0,
  "passed_gates": [],
  "failed_gates": [],
  "required_fixes": [],
  "founder_summary": ""
}}
""".strip()


def notify_telegram(message: str, reply_markup: dict | None = None) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print("[Telegram skipped — missing env vars]\n" + message)
        return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    body: dict = {"chat_id": TELEGRAM_CHAT_ID, "text": message[:4000]}
    if reply_markup:
        body["reply_markup"] = reply_markup
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            resp.read()
    except Exception as e:
        print(f"[Telegram sendMessage failed: {e}]")


def send_telegram_document(file_path: Path, caption: str = "") -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        print(f"[Telegram doc skipped] {file_path}")
        return
    if not file_path.exists() or not file_path.is_file():
        return
    if file_path.stat().st_size == 0 or file_path.stat().st_size > 45 * 1024 * 1024:
        return

    boundary = f"----MeenikBoundary{uuid.uuid4().hex}"
    mime_type, _ = mimetypes.guess_type(str(file_path))
    if not mime_type:
        mime_type = "application/octet-stream"

    parts: list[bytes] = []

    def add_field(name: str, value: str) -> None:
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )

    add_field("chat_id", str(TELEGRAM_CHAT_ID))
    if caption:
        add_field("caption", caption[:1000])

    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="document"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime_type}\r\n\r\n".encode("utf-8")
    )
    parts.append(file_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendDocument",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            resp.read()
    except Exception as e:
        print(f"[Telegram sendDocument failed for {file_path.name}: {e}]")




def send_telegram_photo(file_path: Path, caption: str = "") -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    if not file_path.exists() or file_path.stat().st_size == 0:
        return
    boundary = f"----MeenikImg{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in [("chat_id", str(TELEGRAM_CHAT_ID)), ("caption", caption[:1000])]:
        if v:
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"{file_path.name}\"\r\n"
        f"Content-Type: image/png\r\n\r\n".encode("utf-8")
    )
    parts.append(file_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            resp.read()
        print(f"[Telegram] Sent photo {file_path.name}")
    except Exception as e:
        print(f"[Telegram sendPhoto failed: {e}]")

def send_telegram_video(file_path: Path, caption: str = "") -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    if not file_path.exists() or file_path.stat().st_size == 0 or file_path.stat().st_size > 48 * 1024 * 1024:
        return
    boundary = f"----MeenikVid{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for k, v in [("chat_id", str(TELEGRAM_CHAT_ID)), ("caption", caption[:1000]), ("supports_streaming", "true")]:
        if v:
            parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode("utf-8"))
    parts.append(
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"video\"; filename=\"{file_path.name}\"\r\n"
        f"Content-Type: video/mp4\r\n\r\n".encode("utf-8")
    )
    parts.append(file_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendVideo",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            resp.read()
        print(f"[Telegram] Sent video {file_path.name}")
    except Exception as e:
        print(f"[Telegram sendVideo failed: {e}]")

def approval_keyboard(project_id: str) -> dict:
    return {
        "inline_keyboard": [
            [
                {"text": "Approve ✅", "callback_data": f"approve:{project_id}"},
                {"text": "Request Changes 🔄", "callback_data": f"revise:{project_id}"},
                {"text": "Reject ❌", "callback_data": f"reject:{project_id}"},
            ]
        ]
    }


def review_employee_work(task: dict) -> dict:
    """Internal Milo review — NEVER spams Founder Telegram for intermediate employee tasks."""
    payload = json.dumps(
        {
            "department": task["department"],
            "task_goal": task.get("task_goal", ""),
            "attempt": task.get("attempt", 1),
            "founder_changes": task.get("founder_changes", []),
            "submission": task["submission"],
        },
        indent=2,
        ensure_ascii=False,
    )
    return call_gemini_json(HEAD_AGENT_PROMPT, payload, temperature=0.15, department=task.get("department", ""))


def review_all_pending(silent: bool = True) -> list[dict]:
    """Reviews every pending task in tasks_queue.json and records results."""
    if not QUEUE_FILE.exists():
        print("No tasks_queue.json found.")
        return []

    tasks = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    results = []
    if RESULTS_FILE.exists():
        try:
            results = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))
        except Exception:
            results = []

    new_reviews = []
    updated = False
    for task in tasks:
        if task.get("status") != "pending":
            continue
        review = review_employee_work(task)
        task["status"] = "reviewed"
        task["last_verdict"] = review.get("verdict")
        task["last_score"] = review.get("score")
        task["last_fixes"] = review.get("required_fixes", [])
        entry = {
            "task_id": task.get("id"),
            "department": task["department"],
            "review": review,
        }
        results.append(entry)
        new_reviews.append(entry)
        record_review_lesson(
            task["department"],
            review.get("verdict", ""),
            int(review.get("score") or 0),
            review.get("required_fixes", []),
            review.get("founder_summary", ""),
        )
        print(f"[Milo reviewed] {task.get('id')} ({task['department']}): {review.get('verdict')} ({review.get('score')}/100)")
        updated = True

    if updated:
        QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")
        RESULTS_FILE.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    if not silent and new_reviews:
        lines = [
            f"- {r['task_id']} ({r['department']}): {r['review'].get('verdict')} ({r['review'].get('score')}/100)"
            for r in new_reviews
        ]
        notify_telegram("MEENIK · MILO REPORT\n" + "\n".join(lines))

    return new_reviews


def send_final_package_to_founder(project_tasks: list[dict], change_note: str = "") -> None:
    """
    Sends ONE polished FINAL COMPLETE APPROVAL package to the Founder on Telegram
    after Milo has finished checking ALL employees internally.
    """
    if not project_tasks:
        notify_telegram(
            "MEENIK · MILO STATUS\n"
            "Aaj koi complete naya package ready nahi tha. Koi naya topic bhejne ke liye likho:\n"
            "research <topic>"
        )
        return

    # Find key tasks in the chain
    by_dept = {t.get("department"): t for t in project_tasks}
    prod = by_dept.get("product")
    wl = by_dept.get("waitlist")
    dev = by_dept.get("developer")
    content = by_dept.get("content")
    outreach = by_dept.get("outreach")

    anchor = outreach or content or dev or prod or project_tasks[-1]
    project_id = anchor.get("id", "project")

    app_name = "MEENIK Micro-App"
    unique_status = "Not checked"
    if prod and isinstance(prod.get("submission"), dict):
        sub = prod["submission"]
        app_name = sub.get("app_name") or sub.get("product_name") or app_name
        uc = sub.get("unique_name_check", {})
        if isinstance(uc, dict) and uc:
            unique_status = "UNIQUE VERIFIED (DNS/GitHub/npm/PyPI/HN)" if uc.get("is_unique") else f"Check warnings: {', '.join(uc.get('conflicts', []))}"
    elif dev and isinstance(dev.get("submission"), dict):
        app_name = dev["submission"].get("app_name") or app_name

    lines = [
        "MEENIK · FINAL COMPLETE PACKAGE (Milo Approved)",
        f"Product Name: {app_name}",
        f"Name Check: {unique_status}",
        f"Project ID: {project_id}",
    ]
    if change_note:
        lines.append(f"Applied Founder Change: {change_note}")

    lines.append("\nMilo Internal QA Scores:")
    for dept_label, key in [
        ("Kiko (Research)", "research"),
        ("Pip (Product)", "product"),
        ("Nori (Waitlist)", "waitlist"),
        ("Byte (Real App Build)", "developer"),
        ("Zuzu (SEO/Video/Design)", "content"),
        ("Toto (Outreach/FAQ Draft)", "outreach"),
    ]:
        t = by_dept.get(key)
        if t:
            lines.append(f"- {dept_label}: {t.get('last_verdict', 'DONE')} ({t.get('last_score', '-')}/100)")

    lines.append(
        "\nNeeche saari preview files bhej rhi hu. Check karke buttons tap karo — "
        "ya agar colour, dashboard, app ka name ya kuch bhi change karwana ho to "
        "seedha yahan message likh kar bhej do! (e.g. 'app ka colour emerald green kar do' ya 'naam badal ke NovaTask kar do')"
    )
    notify_telegram("\n".join(lines), reply_markup=approval_keyboard(project_id))

    # Attach all preview files directly in Telegram
    attachments: list[tuple[Path, str]] = []
    if wl and wl.get("waitlist_dir"):
        w = Path(wl["waitlist_dir"])
        attachments.extend([
            (w / "index.html", f"Waitlist Page Preview — {app_name} (share karke signups dekho)"),
            (w / "google_form_questions.md", f"Google Form 5-Question Survey — {app_name}"),
            (w / "README.md", f"Waitlist Summary & Email Alert Setup — {app_name}"),
        ])
    if dev and dev.get("build_dir"):
        b = Path(dev["build_dir"])
        attachments.extend([
            (b / "index.html", f"App Preview — {app_name} (browser me open karke dekho)"),
            (b / "README.md", f"Deploy Steps — {app_name}"),
            (b / "qa_checklist.json", f"QA Checklist — {app_name}"),
        ])
    if content and content.get("marketing_dir"):
        m = Path(content["marketing_dir"])
        attachments.extend([
            (m / "social_posts.md", f"Social Posts — {app_name}"),
            (m / "video_script.md", f"Video Script + Editing Notes — {app_name}"),
            (m / "video_editing_blueprint.md", f"Complete Editing Blueprint (Characters, Captions, Beats, Copyright-Safe Sound) — {app_name}"),
            (m / "seo_and_captions.md", f"Viral SEO Title, Desc, Hashtags & Captions — {app_name}"),
            (m / "post_graphic.html", f"Post Graphic Card — {app_name} (browser me open karo)"),
        ])
    if outreach and outreach.get("outreach_dir"):
        o = Path(outreach["outreach_dir"])
        attachments.extend([
            (o / "outreach_drafts.md", f"DRAFT ONLY Outreach — {app_name}"),
            (o / "faq_replies.md", f"FAQ & Support Replies — {app_name}"),
            (o / "prospect_leads.md", f"Who To Contact (Real Public Leads & Search Links) — {app_name}"),
        ])

    for path, caption in attachments:
        send_telegram_document(path, caption)
    if content and content.get("marketing_dir"):
        mp4 = Path(content["marketing_dir"]) / "short_video.mp4"
        if mp4.exists():
            send_telegram_video(mp4, f"Ready-to-Post Short Video (9:16, 100% Original Audio) — {app_name}")
        png = Path(content["marketing_dir"]) / "post_graphic.png"
        if png.exists():
            send_telegram_photo(png, f"Ready-to-Post 1080x1080 Social Graphic — {app_name}")


def main() -> None:
    reviews = review_all_pending(silent=True)
    if not reviews:
        print("No pending tasks for Milo to review.")


if __name__ == "__main__":
    main()
