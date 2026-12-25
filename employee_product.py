import json
import os
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import ask_milo, call_gemini_json, check_unique_name, pick_unique_name

QUEUE_FILE = Path("tasks_queue.json")

PRODUCT_STRATEGIST_PROMPT = """
You are Pip (Employee #2 — Principal B2B SaaS Product Strategist & UX Architect) at MEENIK, a zero-investment AI SaaS venture studio.

Domain mastery rules:
1. Scope razor-sharp <=7-day MVPs: max 5 core v1 features completing ONE valuable workflow end-to-end.
2. Explicitly list >= 3 OUT-OF-SCOPE features for v1 to prevent bloat.
3. Zero-cost v1 stack ONLY (static HTML/CSS/JS, GitHub Pages, Cloudflare Workers/Pages Free, Google Sheets, zero-upfront payment links).
4. Brand & Naming Mastery: propose 4 distinctive, short, coined, memorable SaaS names (`name_candidates`) that are unlikely to collide with existing software. Avoid generic words like "ProApp", "SmartAI", "MyTracker".
5. Define an accessible, modern `brand_palette` (primary hex, accent hex, background hex, text hex) honoring ANY Founder color/dashboard preference verbatim.
6. Score honestly on the 100-point rubric: Pain (0-30), Willingness to Pay (0-25), MVP <=7d (0-20), Organic Distribution (0-15), Zero-Cost (0-10). Total must match sum.
7. Never invent fake reviews, revenue, or customer quotes.

Respond ONLY with valid JSON:
{
  "name_candidates": ["", "", "", ""],
  "product_name": "",
  "one_line_value_prop": "",
  "target_buyer": "",
  "core_workflow": "",
  "brand_palette": {
    "primary": "#2563eb",
    "accent": "#0ea5e9",
    "background": "#f8fafc",
    "text": "#0f172a"
  },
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


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def attach_unique_name(spec: dict, context_hint: str, founder_change: str = "") -> dict:
    candidates = spec.get("name_candidates") or []
    if spec.get("product_name"):
        candidates = [spec["product_name"]] + list(candidates)
    candidates = [str(c).strip() for c in candidates if str(c).strip()]

    # If founder explicitly demanded a specific name, check it first and keep it with warning if collided
    if founder_change and ("name" in founder_change.lower() or "naam" in founder_change.lower()):
        chosen = spec.get("product_name") or (candidates[0] if candidates else "MeenikApp")
        verification = check_unique_name(chosen)
        spec["product_name"] = chosen
        spec["app_name"] = chosen
        spec["unique_name_check"] = verification
        return spec

    picked = pick_unique_name(candidates, context_hint=context_hint)
    spec["product_name"] = picked["chosen_name"]
    spec["app_name"] = picked["chosen_name"]
    spec["unique_name_check"] = picked["verification"]
    spec["rejected_name_candidates"] = picked.get("rejected_candidates", [])
    return spec


def main() -> None:
    tasks = load_queue()
    founder_change = os.environ.get("FOUNDER_CHANGE_NOTE", "").strip()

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
        milo_tip = ask_milo(
            "product",
            f"How do I fix these review items cleanly? {retry_task.get('last_fixes', [])}",
            str(retry_task.get("submission", ""))[:1200],
        )
        prompt_payload = json.dumps(
            {
                "mode": "REVISE_SPEC",
                "previous_spec": retry_task["submission"],
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
                "milo_guidance": milo_tip,
                "founder_change_request": founder_change,
            },
            indent=2,
            ensure_ascii=False,
        )
        spec = call_gemini_json(PRODUCT_STRATEGIST_PROMPT, prompt_payload, temperature=0.3, department="product")
        spec = attach_unique_name(spec, context_hint=str(spec.get("one_line_value_prop", "")), founder_change=founder_change)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["submission"] = spec
        retry_task["task_goal"] = f"7-day MVP spec for {spec['product_name']}"
        if founder_change:
            retry_task["founder_changes"] = retry_task.get("founder_changes", []) + [founder_change]
        save_queue(tasks)
        print(f"Revised product spec {retry_task['id']} ({spec['product_name']}, attempt {retry_task['attempt']})")
        return

    # 2. Pick next APPROVE_FOR_FOUNDER research task not yet specced
    already_specced = {t.get("source_task_id") for t in tasks if t.get("department") == "product"}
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
            "founder_change_request": founder_change,
        },
        indent=2,
        ensure_ascii=False,
    )
    spec = call_gemini_json(PRODUCT_STRATEGIST_PROMPT, prompt_payload, temperature=0.3, department="product")
    spec = attach_unique_name(spec, context_hint=str(approved_research.get("task_goal", "")), founder_change=founder_change)

    new_task = {
        "id": task_id,
        "department": "product",
        "source_task_id": approved_research["id"],
        "task_goal": f"7-day MVP spec for {spec['product_name']}",
        "attempt": 1,
        "status": "pending",
        "founder_changes": [founder_change] if founder_change else [],
        "submission": spec,
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created product spec task {task_id} — unique name: {spec['product_name']}")


if __name__ == "__main__":
    main()
