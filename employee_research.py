import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import call_gemini_json

QUEUE_FILE = Path("tasks_queue.json")
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")

USER_AGENT = "MEENIK-ResearchBot/1.0 (+https://github.com)"

# Rotates daily across 14 global industries so Kiko never gets stuck in one niche
GLOBAL_INDUSTRIES = [
    ("Ecommerce & Retail Ops", "ecommerce seller manual spreadsheet inventory returns software"),
    ("Healthcare & Clinic Admin", "clinic dental scheduling billing prior authorization software"),
    ("Logistics & Supply Chain", "freight logistics shipping invoice tracking spreadsheet"),
    ("Real Estate & Property Mgmt", "property manager lease maintenance tenant software"),
    ("Finance, Accounting & Tax", "bookkeeping accounting invoice reconciliation spreadsheet"),
    ("HR, Recruiting & Remote Teams", "recruiting onboarding compliance payroll software"),
    ("Legal, Compliance & Audit", "compliance audit certificate contract tracking software"),
    ("Education & Tutoring", "tutoring school attendance parent billing software"),
    ("Construction & Field Service", "contractor HVAC plumbing quote permit software"),
    ("Marketing & Creative Agencies", "agency client reporting onboarding approval software"),
    ("Hospitality, Travel & Local", "hotel restaurant booking staffing review software"),
    ("Manufacturing & Inventory", "manufacturing batch quality inventory spreadsheet"),
    ("Developer Tools & Cloud Ops", "devops monitoring cloud cost security automation"),
    ("Nonprofits & Events", "nonprofit event registration donor renewal software"),
]

RESEARCH_EMPLOYEE_PROMPT = """
You are Kiko (Employee #1, Global Market Intelligence Agent) at MEENIK, a zero-investment AI SaaS venture studio.

Your daily job:
Analyze the live global signals provided (`today_industry` + `live_signals` collected from Hacker News, GitHub, and Google News RSS) and propose ONE specific, high-pain B2B micro-SaaS, micro-app, digital product (template/toolkit/dashboard), or data-backed trending opportunity that a solo founder can build and publish in <= 7 days at $0 cost. Never misuse data, never fabricate metrics/URLs, and keep everything ethical and professional.

Strict rules:
1. Analyze data globally across ALL industries — prioritize today's rotating industry (`today_industry`), OR pick the strongest real pain signal inside `live_signals`.
2. NEVER pitch generic ideas ("AI chatbot for everyone", "social media scheduler", "todo list").
3. Pick a concrete, named buyer who already spends money.
4. Focus on ONE narrow workflow with clear ROI.
5. Grounding rule: Cite ONLY URLs that actually appear verbatim inside `live_signals` (copy them into `evidence_urls`). NEVER invent URLs, fake quotes, or fake statistics. Mark anything not directly proven by a signal as "[NEEDS REAL-USER VALIDATION]".
6. Do NOT repeat any idea already listed in `existing_ideas`.
7. Also look for OLD BORING/BLOATED apps that people ALREADY pay for but dislike using — propose a dead-simple 1-tap, camera-first, voice-first, or AI-simplified version (like Cal AI: photo->calories, Whisper: voice->text everywhere, ResumeX: voice/text->resume, Alarmy: photo-to-stop-alarm). Prioritize products that work on Android + iOS + Web (installable PWA).

Respond ONLY with valid JSON:
{
  "industry": "",
  "region_scope": "Global",
  "idea_title": "",
  "target_buyer": "",
  "pain_point": "",
  "existing_workaround": "",
  "narrow_mvp_workflow": "",
  "suggested_price_usd_mo": 0,
  "organic_distribution_channel": "",
  "zero_cost_stack": "",
  "evidence_urls": [],
  "signals_analyzed_count": 0,
  "validation_note": ""
}
""".strip()


def fetch_url(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def collect_hn_signals(query: str, limit: int = 6) -> list:
    signals = []
    try:
        q = urllib.parse.quote(query)
        url = f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&hitsPerPage={limit}"
        data = json.loads(fetch_url(url))
        for hit in data.get("hits", []):
            title = hit.get("title") or ""
            link = hit.get("url") or f"https://news.ycombinator.com/item?id={hit.get('objectID')}"
            if title:
                signals.append({"source": "Hacker News", "title": title, "url": link})
    except Exception as e:
        print(f"[HN feed skipped: {e}]")
    return signals


def collect_google_news_rss(query: str, limit: int = 6) -> list:
    signals = []
    try:
        q = urllib.parse.quote(query)
        url = f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"
        xml_text = fetch_url(url)
        root = ET.fromstring(xml_text)
        for item in root.findall("./channel/item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            if title and link:
                signals.append({"source": "Global News RSS", "title": title, "url": link})
    except Exception as e:
        print(f"[Google News RSS skipped: {e}]")
    return signals


def collect_github_signals(query: str, limit: int = 4) -> list:
    signals = []
    try:
        q = urllib.parse.quote(query + " automation")
        url = f"https://api.github.com/search/repositories?q={q}&sort=updated&per_page={limit}"
        data = json.loads(fetch_url(url))
        for repo in data.get("items", []):
            name = repo.get("full_name", "")
            desc = repo.get("description") or ""
            link = repo.get("html_url", "")
            if name and link:
                signals.append(
                    {"source": "GitHub", "title": f"{name}: {desc[:120]}", "url": link}
                )
    except Exception as e:
        print(f"[GitHub feed skipped: {e}]")
    return signals


def collect_global_signals(industry_query: str) -> list:
    signals = []
    signals.extend(collect_hn_signals("wish there was a tool software", limit=5))
    signals.extend(collect_google_news_rss(industry_query, limit=6))
    signals.extend(collect_github_signals(industry_query.split()[0], limit=4))
    return signals


def call_gemini(payload_text: str) -> dict:
    return call_gemini_json(RESEARCH_EMPLOYEE_PROMPT, payload_text, temperature=0.3, department="research")

def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2), encoding="utf-8")


def main() -> None:
    tasks = load_queue()
    existing_ideas = [
        t.get("task_goal", "") + " | " + json.dumps(t.get("submission", ""), ensure_ascii=False)[:140] for t in tasks
    ]

    now = datetime.now(timezone.utc)
    custom_topic = os.environ.get("CUSTOM_TOPIC", "").strip()
    if custom_topic:
        industry_name = f"Founder Request: {custom_topic}"
        industry_query = custom_topic
        print(f"Custom Founder topic requested: {custom_topic}")
    else:
        day_index = now.timetuple().tm_yday % len(GLOBAL_INDUSTRIES)
        industry_name, industry_query = GLOBAL_INDUSTRIES[day_index]
        print(f"Today's global industry focus: {industry_name}")

    live_signals = collect_global_signals(industry_query)
    print(f"Collected {len(live_signals)} live global signals.")

    # Retry any previous research task marked REVISE (< 3 attempts) first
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
                "today_industry": industry_name,
                "live_signals": live_signals,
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
        today = now.strftime("%Y-%m-%d")
        task_id = f"res-{today}-{len(tasks) + 1:03d}"
        prompt_payload = json.dumps(
            {
                "mode": "NEW_DAILY_GLOBAL_IDEA",
                "date": today,
                "today_industry": industry_name,
                "live_signals": live_signals,
                "existing_ideas": existing_ideas,
            },
            indent=2,
        )
        idea = call_gemini(prompt_payload)
        new_task = {
            "id": task_id,
            "department": "research",
            "industry": industry_name,
            "signals_count": len(live_signals),
            "task_goal": f"[{industry_name}] Daily global micro-SaaS ({today}): {idea.get('idea_title', 'Untitled')}",
            "attempt": 1,
            "status": "pending",
            "submission": json.dumps(idea, indent=2),
        }
        tasks.append(new_task)
        print(f"Submitted global research task {task_id}: {idea.get('idea_title')}")

    save_queue(tasks)


if __name__ == "__main__":
    main()
