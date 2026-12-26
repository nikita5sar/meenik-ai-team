import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import call_gemini_json

QUEUE_FILE = Path("tasks_queue.json")
BUILDS_DIR = Path("builds")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")

DEVELOPER_AGENT_PROMPT = """
You are Byte (Employee #3, Engineering & QA Agent) at MEENIK of a zero-investment AI SaaS venture studio.

Your job:
Take an approved 7-day MVP specification and generate a clean, working, zero-cost, cross-platform Android + iOS + Web installable PWA single-file MVP (`index.html`, with viewport-fit=cover, apple-mobile-web-app-capable=yes, touch-friendly >=44px buttons, and responsive mobile layout) plus deployment instructions and a QA checklist.

Strict rules:
1. Build ONLY what is in v1 scope — zero bloat, zero fake backend claims.
2. Client-side HTML/CSS/JS only (runs free on GitHub Pages / Cloudflare Pages with ZERO server cost). Keep user data local in browser when possible.
3. Include proper error handling, empty states, sample demo data button, and mobile-friendly responsive CSS.
4. ZERO hardcoded secrets, API keys, or passwords.
5. Honest QA report: list actual test cases checked and any manual verification steps the Founder must do before charging customers.

Respond ONLY with valid JSON:
{
  "product_slug": "lowercase-hyphen-name",
  "app_html": "<!DOCTYPE html>...",
  "deploy_steps_readme": "# ...",
  "qa_tests_passed": ["..."],
  "known_limitations": ["..."],
  "manual_founder_checks": ["..."]
}
""".strip()


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (name or "mvp-app").lower()).strip("-")
    return s[:40] or "mvp-app"


def call_gemini(payload_text: str) -> dict:
    return call_gemini_json(DEVELOPER_AGENT_PROMPT, payload_text, temperature=0.2, department="developer")

def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def write_build_files(build: dict) -> str:
    slug = slugify(build.get("product_slug", "mvp-app"))
    target = BUILDS_DIR / slug
    target.mkdir(parents=True, exist_ok=True)
    (target / "index.html").write_text(build.get("app_html", ""), encoding="utf-8")
    (target / "README.md").write_text(build.get("deploy_steps_readme", ""), encoding="utf-8")
    qa_report = {
        "qa_tests_passed": build.get("qa_tests_passed", []),
        "known_limitations": build.get("known_limitations", []),
        "manual_founder_checks": build.get("manual_founder_checks", []),
    }
    (target / "qa_checklist.json").write_text(json.dumps(qa_report, indent=2), encoding="utf-8")
    return str(target)


def main() -> None:
    tasks = load_queue()

    # 1. Retry any developer task marked REVISE (< 3 attempts)
    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "developer"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )

    if retry_task:
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_BUILD",
                "previous_summary": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
            },
            indent=2,
        )
        build = call_gemini(prompt_payload)
        folder = write_build_files(build)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["build_dir"] = folder
        retry_task["submission"] = json.dumps(
            {
                "build_dir": folder,
                "files": ["index.html", "README.md", "qa_checklist.json"],
                "qa_tests_passed": build.get("qa_tests_passed", []),
                "known_limitations": build.get("known_limitations", []),
                "manual_founder_checks": build.get("manual_founder_checks", []),
            },
            indent=2,
        )
        save_queue(tasks)
        print(f"Revised build {retry_task['id']} in {folder}")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER product spec not yet built
    already_built = {
        t.get("source_task_id") for t in tasks if t.get("department") == "developer"
    }
    approved_spec = next(
        (
            t for t in tasks
            if t.get("department") == "product"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_built
        ),
        None,
    )

    if not approved_spec:
        print("No new approved product specs ready for Engineering & QA Agent.")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"dev-{today}-{len(tasks) + 1:03d}"
    prompt_payload = json.dumps(
        {
            "mode": "BUILD_MVP_V1",
            "approved_product_spec": approved_spec["submission"],
        },
        indent=2,
    )
    build = call_gemini(prompt_payload)
    folder = write_build_files(build)
    new_task = {
        "id": task_id,
        "department": "developer",
        "source_task_id": approved_spec["id"],
        "build_dir": folder,
        "task_goal": f"Zero-cost v1 MVP build for {approved_spec.get('task_goal', approved_spec['id'])}",
        "attempt": 1,
        "status": "pending",
        "submission": json.dumps(
            {
                "build_dir": folder,
                "files": ["index.html", "README.md", "qa_checklist.json"],
                "qa_tests_passed": build.get("qa_tests_passed", []),
                "known_limitations": build.get("known_limitations", []),
                "manual_founder_checks": build.get("manual_founder_checks", []),
            },
            indent=2,
        ),
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Built MVP task {task_id} into {folder}")


if __name__ == "__main__":
    main()
