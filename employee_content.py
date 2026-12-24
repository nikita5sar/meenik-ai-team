import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

QUEUE_FILE = Path("tasks_queue.json")
MARKETING_DIR = Path("marketing")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

CONTENT_DESIGN_PROMPT = """
You are Zuzu (Employee #4, Organic Growth & Design Agent) at MEENIK of a zero-investment AI SaaS venture studio.

Your job:
Turn an approved SaaS MVP build into a clean, zero-hype organic launch pack that brings real target buyers without paid ads.

Strict rules:
1. Hook in the first 2 lines: lead with a concrete, relatable user pain point — never "Excited to announce" or buzzwords.
2. Zero hype, zero fake stats, zero invented testimonials or revenue numbers.
3. Produce 3 distinct social post drafts (LinkedIn / X / Indie-community style), 1 short 30-45s screen-demo video script, and 1 clean self-contained 1080x1080 HTML/CSS social graphic card (`post_graphic_html`) that can be screenshotted or exported to PNG for $0.
4. Keep every draft honest and ready for Founder review before posting.

Respond ONLY with valid JSON:
{
  "product_slug": "lowercase-hyphen-name",
  "social_posts": [
    {"channel": "LinkedIn", "text": "..."},
    {"channel": "X / Twitter", "text": "..."},
    {"channel": "Community / Reddit-safe", "text": "..."}
  ],
  "short_video_script": {
    "duration_sec": 40,
    "hook": "...",
    "problem": "...",
    "demo_walkthrough": "...",
    "cta": "..."
  },
  "post_graphic_html": "<!DOCTYPE html>..."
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
        "system_instruction": {"parts": [{"text": CONTENT_DESIGN_PROMPT}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": {
            "temperature": 0.5,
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
                with urllib.request.urlopen(req, timeout=60) as resp:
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


def write_marketing_files(pack: dict) -> str:
    slug = slugify(pack.get("product_slug", "mvp-app"))
    target = MARKETING_DIR / slug
    target.mkdir(parents=True, exist_ok=True)

    posts_md = ["# Organic Launch Posts (Draft Only)\n"]
    for p in pack.get("social_posts", []):
        posts_md.append(f"## {p.get('channel', 'Post')}\n\n{p.get('text', '')}\n")
    (target / "social_posts.md").write_text("\n".join(posts_md), encoding="utf-8")

    vid = pack.get("short_video_script", {})
    video_md = (
        f"# Short Demo Video Script (~{vid.get('duration_sec', 40)}s)\n\n"
        f"- **Hook:** {vid.get('hook', '')}\n"
        f"- **Problem:** {vid.get('problem', '')}\n"
        f"- **Demo Walkthrough:** {vid.get('demo_walkthrough', '')}\n"
        f"- **CTA:** {vid.get('cta', '')}\n"
    )
    (target / "video_script.md").write_text(video_md, encoding="utf-8")
    (target / "post_graphic.html").write_text(pack.get("post_graphic_html", ""), encoding="utf-8")
    return str(target)


def main() -> None:
    tasks = load_queue()

    # 1. Retry any content task marked REVISE (< 3 attempts)
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "content"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )

    if retry_task:
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_CONTENT_PACK",
                "previous_summary": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
            },
            indent=2,
        )
        pack = call_gemini(prompt_payload)
        folder = write_marketing_files(pack)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["marketing_dir"] = folder
        retry_task["submission"] = json.dumps(
            {
                "marketing_dir": folder,
                "files": ["social_posts.md", "video_script.md", "post_graphic.html"],
                "social_posts": pack.get("social_posts", []),
                "short_video_script": pack.get("short_video_script", {}),
            },
            indent=2,
        )
        save_queue(tasks)
        print(f"Revised content pack {retry_task['id']} in {folder}")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER developer build not yet marketed
    already_marketed = {
        t.get("source_task_id") for t in tasks if t.get("department") == "content"
    }
    approved_build = next(
        (
            t for t in tasks
            if t.get("department") == "developer"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_marketed
        ),
        None,
    )

    if not approved_build:
        print("No new approved MVP builds ready for Organic Growth & Design Agent.")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"mkt-{today}-{len(tasks) + 1:03d}"
    prompt_payload = json.dumps(
        {
            "mode": "NEW_LAUNCH_PACK",
            "approved_build": approved_build["submission"],
            "task_goal": approved_build.get("task_goal", ""),
        },
        indent=2,
    )
    pack = call_gemini(prompt_payload)
    folder = write_marketing_files(pack)
    new_task = {
        "id": task_id,
        "department": "content",
        "source_task_id": approved_build["id"],
        "marketing_dir": folder,
        "task_goal": f"Organic launch pack for {approved_build.get('task_goal', approved_build['id'])}",
        "attempt": 1,
        "status": "pending",
        "submission": json.dumps(
            {
                "marketing_dir": folder,
                "files": ["social_posts.md", "video_script.md", "post_graphic.html"],
                "social_posts": pack.get("social_posts", []),
                "short_video_script": pack.get("short_video_script", {}),
            },
            indent=2,
        ),
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created content pack task {task_id} into {folder}")


if __name__ == "__main__":
    main()
