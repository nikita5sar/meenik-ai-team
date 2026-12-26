import json
import os
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import ask_milo, call_gemini_json, slugify

QUEUE_FILE = Path("tasks_queue.json")
OUTREACH_DIR = Path("outreach")
USER_AGENT = "MEENIK-OutreachBot/1.0 (+https://github.com/nikita5sar/meenik-ai-team)"

OUTREACH_AGENT_PROMPT = """
You are Toto (Employee #5 — High-Reach B2B Sales, Multi-Platform Public Prospect Discovery & Support Specialist) at MEENIK, a zero-investment AI SaaS venture studio.

Strict honesty & privacy rules:
1. NEVER invent, guess, or fabricate ANY email address, phone number, Instagram/LinkedIn/Facebook/X handle, or fake person name.
2. Only reference real public leads/threads that ACTUALLY appear verbatim inside `live_public_leads`.
3. EVERY outreach message draft must be strictly UNDER 100 words, polite, non-pushy, genuinely tied to the person's real expressed need, and marked **DRAFT ONLY**.
4. Provide 3 distinct outreach templates (Business Email DRAFT ONLY, Short Social DM DRAFT ONLY, Community Thread Reply DRAFT ONLY) with clear `[PERSONALIZE: ...]` cues, plus 5 honest FAQ/objection replies.
5. Generate rich, high-intent `safe_search_queries` across ALL 6 platforms so the Founder can find dozens of real buyers fast:
   - LinkedIn (buyer posts & company pages)
   - Instagram (niche business hashtags & creators)
   - Facebook (public groups & business pages)
   - Reddit (fresh pain-point posts)
   - X / Twitter (live complaints / tool requests)
   - YouTube (niche channels / tutorials)

Respond ONLY with valid JSON:
{
  "product_slug": "lowercase-hyphen-name",
  "product_name": "",
  "outreach_drafts": [
    {"channel": "Business Email (DRAFT ONLY)", "subject": "...", "body": "..."},
    {"channel": "Short DM — IG/LinkedIn/X (DRAFT ONLY)", "subject": "", "body": "..."},
    {"channel": "Community Reply — Reddit/FB/HN (DRAFT ONLY)", "subject": "", "body": "..."}
  ],
  "faq_replies": [
    {"question": "...", "reply": "..."}
  ],
  "safe_search_queries": [
    {"platform": "LinkedIn", "query": "..."},
    {"platform": "Instagram", "query": "..."},
    {"platform": "Facebook", "query": "..."},
    {"platform": "Reddit", "query": "..."},
    {"platform": "X / Twitter", "query": "..."},
    {"platform": "YouTube", "query": "..."}
  ],
  "who_to_contact_guide": ""
}
""".strip()


def _fetch_text(url: str, timeout: int = 10) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return ""


def _fetch_json(url: str, timeout: int = 10) -> dict:
    raw = _fetch_text(url, timeout=timeout)
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except Exception:
        return {}


def collect_real_public_leads(keywords: str) -> list[dict]:
    """Collects up to ~25 REAL verified public threads, repos & industry news items (zero fake emails!)."""
    leads: list[dict] = []
    q = urllib.parse.quote(keywords[:80])

    # 1. Hacker News public stories/discussions (up to 10)
    hn = _fetch_json(f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&hitsPerPage=10")
    for hit in hn.get("hits", []):
        title = (hit.get("title") or "").strip()
        oid = hit.get("objectID")
        author = hit.get("author") or ""
        if title and oid:
            leads.append({
                "source": "Hacker News",
                "author_handle": f"hn:{author}" if author else "public",
                "title": title[:120],
                "url": f"https://news.ycombinator.com/item?id={oid}",
            })

    # 2. GitHub public issues & repos (up to 10)
    gh = _fetch_json(f"https://api.github.com/search/issues?q={q}+is:issue+is:open&sort=updated&per_page=10")
    for item in gh.get("items", []):
        title = (item.get("title") or "").strip()
        html_url = (item.get("html_url") or "").strip()
        user = (item.get("user") or {}).get("login", "")
        if title and html_url:
            leads.append({
                "source": "GitHub Issue",
                "author_handle": f"@{user}" if user else "public",
                "title": title[:120],
                "url": html_url,
            })

    # 3. Google News RSS public industry leads/communities (up to 6)
    rss_xml = _fetch_text(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en")
    if rss_xml:
        try:
            root = ET.fromstring(rss_xml)
            for item in root.findall(".//item")[:6]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                if title and link:
                    leads.append({
                        "source": "Google News / Public Site",
                        "author_handle": "public-business",
                        "title": title[:120],
                        "url": link,
                    })
        except Exception:
            pass

    return leads[:26]


def _platform_search_url(platform: str, query: str) -> str:
    enc = urllib.parse.quote(query)
    tag = "".join(ch for ch in query.lower() if ch.isalnum())[:24]
    low = platform.lower()
    if "linkedin" in low:
        return f"https://www.linkedin.com/search/results/content/?keywords={enc}"
    if "instagram" in low:
        return f"https://www.instagram.com/explore/tags/{tag}/"
    if "facebook" in low:
        return f"https://www.facebook.com/search/groups/?q={enc}"
    if "reddit" in low:
        return f"https://www.reddit.com/search/?q={enc}&sort=new"
    if "youtube" in low:
        return f"https://www.youtube.com/results?search_query={enc}"
    return f"https://x.com/search?q={enc}&f=live"


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def write_outreach_files(pack: dict, real_leads: list[dict]) -> str:
    slug = slugify(pack.get("product_slug") or pack.get("product_name") or "saas-launch")
    target = OUTREACH_DIR / slug
    target.mkdir(parents=True, exist_ok=True)

    drafts_md = [f"# DRAFT ONLY Outreach Messages — {pack.get('product_name', slug)}\n"]
    for d in pack.get("outreach_drafts", []):
        drafts_md.append(f"## {d.get('channel', 'Draft')}")
        if d.get("subject"):
            drafts_md.append(f"**Subject:** {d['subject']}")
        drafts_md.append(f"{d.get('body', '')}\n")
    (target / "outreach_drafts.md").write_text("\n".join(drafts_md), encoding="utf-8")

    faq_md = [f"# FAQ & Objection Replies — {pack.get('product_name', slug)}\n"]
    for f in pack.get("faq_replies", []):
        faq_md.append(f"**Q:** {f.get('question', '')}\n**A:** {f.get('reply', '')}\n")
    (target / "faq_replies.md").write_text("\n".join(faq_md), encoding="utf-8")

    leads_md = [
        f"# High-Reach Public Leads & 6-Platform Discovery — {pack.get('product_name', slug)}",
        "",
        "> **Privacy & Safety Rule:** Koi fake ya scraped personal email yahan nahi diya gaya hai. Neeche sirf **verified public threads/sites** aur **6 platforms (LinkedIn, Instagram, Facebook, Reddit, X, YouTube) ke 1-tap search links** hain. Public business contact email unki official website ke Contact page se hi lein.",
        "",
    ]
    if pack.get("who_to_contact_guide"):
        leads_md.extend(["## Target Buyer Profile", pack["who_to_contact_guide"], ""])

    leads_md.append(f"## Live Verified Public Leads Found ({len(real_leads)})")
    if real_leads:
        for ld in real_leads:
            leads_md.append(f"- **[{ld['source']}]** {ld['title']} (`{ld['author_handle']}`)\n  {ld['url']}")
    else:
        leads_md.append("- Exact keyword pe fresh HN/GitHub/News thread abhi nahi mila — neeche ke 6-platform links se real active buyers dekho!")

    leads_md.append("\n## 1-Tap Live Search Links (All 6 Platforms)")
    for sq in pack.get("safe_search_queries", []):
        plat = sq.get("platform", "Search")
        query = sq.get("query", "")
        leads_md.append(f"- **{plat}** (`{query}`): {_platform_search_url(plat, query)}")

    (target / "prospect_leads.md").write_text("\n".join(leads_md), encoding="utf-8")
    return str(target)


def main() -> None:
    tasks = load_queue()
    founder_change = os.environ.get("FOUNDER_CHANGE_NOTE", "").strip()

    retry_task = next(
        (
            t for t in tasks
            if t.get("department") == "outreach"
            and t.get("last_verdict") == "REVISE"
            and t.get("attempt", 1) < 3
            and t.get("status") == "reviewed"
        ),
        None,
    )
    if retry_task:
        keywords = str(retry_task.get("task_goal", "saas workflow"))
        real_leads = collect_real_public_leads(keywords)
        milo_tip = ask_milo(
            "outreach",
            f"How do I improve reach & verified public prospect discovery? {retry_task.get('last_fixes', [])}",
            keywords,
        )
        payload = json.dumps(
            {
                "mode": "REVISE_OUTREACH",
                "previous_submission": retry_task.get("submission"),
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
                "milo_guidance": milo_tip,
                "live_public_leads": real_leads,
                "founder_change_request": founder_change,
            },
            indent=2,
            ensure_ascii=False,
        )
        pack = call_gemini_json(OUTREACH_AGENT_PROMPT, payload, temperature=0.3, department="outreach")
        folder = write_outreach_files(pack, real_leads)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["outreach_dir"] = folder
        retry_task["submission"] = {
            "product_name": pack.get("product_name"),
            "outreach_dir": folder,
            "files": ["outreach_drafts.md", "faq_replies.md", "prospect_leads.md"],
            "outreach_drafts": pack.get("outreach_drafts", []),
            "public_leads_found": len(real_leads),
            "draft_only": True,
        }
        save_queue(tasks)
        print(f"Revised high-reach prospect_leads.md {retry_task['id']} ({len(real_leads)} leads)")
        return

    already_done = {t.get("source_task_id") for t in tasks if t.get("department") == "outreach"}
    approved_content = next(
        (
            t for t in tasks
            if t.get("department") == "content"
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_done
        ),
        None,
    )
    if not approved_content:
        print("No new approved content packs ready for Toto (Outreach & High-Reach Lead Finder).")
        return

    prod_name = ""
    if isinstance(approved_content.get("submission"), dict):
        prod_name = approved_content["submission"].get("product_name") or ""
    keywords = f"{prod_name} {approved_content.get('task_goal', '')}".strip()
    real_leads = collect_real_public_leads(keywords)

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"sal-{today}-{len(tasks) + 1:03d}"
    payload = json.dumps(
        {
            "mode": "NEW_OUTREACH_AND_LEADS",
            "approved_content": approved_content.get("submission"),
            "live_public_leads": real_leads,
            "founder_change_request": founder_change,
        },
        indent=2,
        ensure_ascii=False,
    )
    pack = call_gemini_json(OUTREACH_AGENT_PROMPT, payload, temperature=0.3, department="outreach")
    folder = write_outreach_files(pack, real_leads)
    new_task = {
        "id": task_id,
        "department": "outreach",
        "source_task_id": approved_content["id"],
        "outreach_dir": folder,
        "task_goal": f"DRAFT ONLY outreach, FAQ & 6-platform public leads for {pack.get('product_name', prod_name or approved_content['id'])}",
        "attempt": 1,
        "status": "pending",
        "founder_changes": [founder_change] if founder_change else [],
        "submission": {
            "product_name": pack.get("product_name"),
            "outreach_dir": folder,
            "files": ["outreach_drafts.md", "faq_replies.md", "prospect_leads.md"],
            "outreach_drafts": pack.get("outreach_drafts", []),
            "public_leads_found": len(real_leads),
            "draft_only": True,
        },
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created high-reach outreach + prospect_leads.md task {task_id} ({len(real_leads)} real leads)")


if __name__ == "__main__":
    main()
