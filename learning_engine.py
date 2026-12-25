import json
from datetime import datetime, timezone
from pathlib import Path

MEMORY_FILE = Path("agent_memory.json")
MAX_ITEMS_PER_LIST = 15

DEFAULT_MEMORY = {
    "founder_preferences": [
        "Zero-cost (₹0 / $0) free-tier tools and hosting ONLY until revenue exists.",
        "Always check unique product names publicly before building.",
        "Safe, respectful, professional characters and language ONLY — zero abuse or misleading hype.",
        "Always validate with a Waitlist + 5-question survey BEFORE building the full real app.",
    ],
    "department_lessons": {
        "research": [],
        "product": [],
        "waitlist": [],
        "developer": [],
        "content": [],
        "outreach": [],
    },
    "trend_insights": [],
    "winning_patterns": [],
    "updated_at": "",
}


def load_memory() -> dict:
    if MEMORY_FILE.exists():
        try:
            data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("founder_preferences", list(DEFAULT_MEMORY["founder_preferences"]))
                data.setdefault("department_lessons", {k: [] for k in DEFAULT_MEMORY["department_lessons"]})
                data.setdefault("trend_insights", [])
                data.setdefault("winning_patterns", [])
                return data
        except Exception:
            pass
    return json.loads(json.dumps(DEFAULT_MEMORY))


def save_memory(mem: dict) -> None:
    mem["updated_at"] = datetime.now(timezone.utc).isoformat()
    MEMORY_FILE.write_text(json.dumps(mem, indent=2, ensure_ascii=False), encoding="utf-8")


def _append_unique(items: list, new_text: str, cap: int = MAX_ITEMS_PER_LIST) -> bool:
    clean = " ".join(str(new_text).strip().split())
    if not clean or len(clean) < 8:
        return False
    low = clean.lower()
    if any(low == str(existing).strip().lower() for existing in items):
        return False
    items.append(clean[:220])
    if len(items) > cap:
        del items[: len(items) - cap]
    return True


def record_founder_preference(note: str) -> bool:
    """Saves any Founder Telegram change request as a permanent rule for future work."""
    mem = load_memory()
    added = _append_unique(mem["founder_preferences"], f"Founder rule: {note}", cap=20)
    if added:
        save_memory(mem)
        print(f"[Learning] Saved new Founder preference: {note[:90]}")
    return added


def record_review_lesson(department: str, verdict: str, score: int, required_fixes: list, summary: str = "") -> None:
    """Learns concrete mistakes to avoid (on REVISE/REJECT) or winning patterns (on high-score APPROVE)."""
    mem = load_memory()
    dept_map = mem.setdefault("department_lessons", {})
    dept_list = dept_map.setdefault(department, [])
    changed = False

    if verdict in ("REVISE", "REJECT"):
        for fix in (required_fixes or [])[:3]:
            if _append_unique(dept_list, f"Avoid/Fix: {fix}"):
                changed = True
    elif verdict == "APPROVE_FOR_FOUNDER" and int(score or 0) >= 85 and summary:
        if _append_unique(mem["winning_patterns"], f"[{department} {score}/100] {summary}", cap=12):
            changed = True

    if changed:
        save_memory(mem)
        print(f"[Learning] Updated {department} playbook from Milo review ({verdict}, {score}/100).")


def record_trend_insight(insight: str) -> bool:
    """Saves verified daily market/tech/SEO trend takeaways from live signals."""
    mem = load_memory()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    added = _append_unique(mem["trend_insights"], f"[{today}] {insight}", cap=15)
    if added:
        save_memory(mem)
        print(f"[Learning] Saved trend insight: {insight[:90]}")
    return added


def build_memory_context(department: str = "") -> str:
    """Formats concise learned rules to inject into agent system prompts automatically."""
    mem = load_memory()
    parts = []
    if mem.get("founder_preferences"):
        parts.append("PERMANENT FOUNDER PREFERENCES (ALWAYS OBEY):")
        parts.extend(f"- {p}" for p in mem["founder_preferences"][-10:])
    if department and mem.get("department_lessons", {}).get(department):
        parts.append(f"\nPAST {department.upper()} LESSONS (DO NOT REPEAT MISTAKES):")
        parts.extend(f"- {l}" for l in mem["department_lessons"][department][-8:])
    if mem.get("trend_insights"):
        parts.append("\nRECENT VERIFIED TREND INSIGHTS:")
        parts.extend(f"- {t}" for t in mem["trend_insights"][-6:])
    if mem.get("winning_patterns"):
        parts.append("\nPROVEN WINNING PATTERNS:")
        parts.extend(f"- {w}" for w in mem["winning_patterns"][-5:])
    return "\n".join(parts).strip()


def format_memory_summary() -> str:
    mem = load_memory()
    lines = [
        "MEENIK · TEAM LEARNING MEMORY",
        f"Founder rules saved: {len(mem.get('founder_preferences', []))}",
        f"Recent trend insights: {len(mem.get('trend_insights', []))}",
        f"Winning patterns: {len(mem.get('winning_patterns', []))}",
        "",
        "Latest Founder rules:",
    ]
    for p in mem.get("founder_preferences", [])[-5:]:
        lines.append(f"- {p}")
    dept_counts = {k: len(v) for k, v in mem.get("department_lessons", {}).items() if v}
    if dept_counts:
        lines.append("\nLessons learned per agent:")
        for k, c in dept_counts.items():
            lines.append(f"- {k}: {c} lesson(s)")
    if mem.get("trend_insights"):
        lines.append("\nLatest trend notes:")
        for t in mem["trend_insights"][-3:]:
            lines.append(f"- {t}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_memory_summary())
