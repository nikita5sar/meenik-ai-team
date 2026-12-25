import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from learning_engine import build_memory_context

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
CONSULT_LOG = Path("milo_consultations.json")
NAME_CHECK_LOG = Path("name_checks.json")
USER_AGENT = "MEENIK-AI-Studio/5.0 (https://github.com/nikita5sar/meenik-ai-team)"

# Milo's Supreme Cross-Domain Executive Knowledge Base
MILO_SUPREME_KNOWLEDGE = """
You are Milo, the SUPREME HEAD AGENT (COO, Chief Architect, Chief Product Officer & Chief Quality Officer) of MEENIK — a zero-investment AI SaaS / micro-app venture studio. You hold the highest authority below the human Founder and deep mastery across EVERY field:

1. MARKET INTELLIGENCE & UNIT ECONOMICS:
   - Distinguish real recurring B2B pain (costly, frequent, manual) from "nice-to-have" fluff.
   - Verify named paying buyer, willingness-to-pay benchmark, and low-CAC organic channel.
   - Reject irrelevant or vague ideas immediately; demand grounded signals and flag unverified claims as [NEEDS REAL-USER VALIDATION].

2. BRAND NAMING & UNIQUENESS GATE:
   - Every app, system, website, or micro-app MUST have a distinct, memorable, easy-to-spell name that passed live public uniqueness checks (DNS .com, GitHub, npm, PyPI, Show HN).
   - Never accept generic clone names or names already actively used by major software.
   - (Note: public checks do not replace formal trademark filing.)

3. PRODUCT STRATEGY & UX DESIGN:
   - Narrow <=7-day MVP scope with one killer workflow, clean onboarding, mobile-first layout, accessible color contrast, and zero clutter.
   - Respect EVERY Founder preference verbatim (app name, dashboard layout, brand colors, target audience, tone).

4. FULL-STACK ENGINEERING, SECURITY & QA:
   - Zero-cost static/browser-local or free-tier architectures first.
   - Clean HTML/CSS/JS/Python with zero hardcoded secrets, zero XSS vulnerabilities, graceful empty/error states, responsive CSS, and real working logic (no dead buttons).

5. GROWTH MARKETING, VIRAL SEO, VIDEO & DESIGN:
   - Pain-first hooks in the first 2 lines, zero hype or clickbait lies.
   - High-CTR SEO titles, keyword-rich descriptions, targeted hashtags, punchy captions, retention-paced short-form video scripts with explicit visual/audio editing notes, and clean 1080x1080 HTML cards matching the exact brand palette.

6. ETHICAL B2B SALES & SUPPORT:
   - Strictly DRAFT ONLY (never auto-login or spam personal social accounts).
   - Concise (<100 words), genuinely personalized outreach + honest FAQ/objection handling.

7. LEADERSHIP & MENTORSHIP:
   - When an employee asks you for help, give decisive, concrete, field-accurate instructions—never vague advice.
   - Review strictly so the Founder ONLY receives polished, complete, end-to-end work.

8. CHARACTER SAFETY, ZERO ABUSE & DATA ETHICS (STRICT HARD GATE):
   - NEVER generate abusive, hateful, vulgar, misleading, or disrespectful language or characters.
   - All video/YouTube characters must be realistic, respectful, helpful, and brand-safe.
   - NEVER misuse user data, never fabricate testimonials or earnings guarantees, and always protect privacy.
   - Focus strictly on digital products, micro-apps, B2B SaaS, real data insights, and verified trends.
   - Free hosting rule: publish live apps on standard free HTTPS subdomains (e.g., GitHub Pages *.github.io) until Founder buys a custom domain.
""".strip()


def slugify(name: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", str(name).strip().lower()).strip("-")
    return s or "meenik-app"


def compact_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).strip().lower())


def call_gemini_resilient(
    system_prompt: str,
    payload_text: str,
    temperature: float = 0.25,
    response_mime: str = "application/json",
    timeout: int = 60,
    department: str = "",
) -> str:
    """Shared resilient Gemini caller with 3-model free-tier fallback and backoff."""
    api_key = os.environ.get("GEMINI_API_KEY", GEMINI_API_KEY)
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY environment variable.")

    primary = os.environ.get("GEMINI_MODEL", GEMINI_MODEL).strip() or "gemini-3.5-flash-lite"
    candidates = []
    for m in [primary, "gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.1-flash-lite"]:
        if m and m not in candidates:
            candidates.append(m)

    gen_cfg: dict = {"temperature": temperature}
    if response_mime:
        gen_cfg["responseMimeType"] = response_mime

    mem_ctx = build_memory_context(department)
    full_sys = f"{system_prompt}\n\n{mem_ctx}" if mem_ctx else system_prompt
    body = {
        "system_instruction": {"parts": [{"text": full_sys}]},
        "contents": [{"parts": [{"text": payload_text}]}],
        "generationConfig": gen_cfg,
    }
    encoded = json.dumps(body).encode("utf-8")
    last_err = None

    for model in candidates:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        for delay in [0, 5, 12, 25]:
            if delay:
                print(f"[Gemini retry {model} in {delay}s...]")
                time.sleep(delay)
            req = urllib.request.Request(
                url,
                data=encoded,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                return data["candidates"][0]["content"]["parts"][0]["text"]
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                last_err = RuntimeError(f"Gemini HTTP {e.code} ({model}): {err_body[:300]}")
                if e.code in (429, 500, 502, 503, 504):
                    continue
                if e.code == 404:
                    break
                raise last_err
            except Exception as e:
                last_err = e
                continue

    raise RuntimeError(f"All Gemini models failed after retries: {last_err}")


def call_gemini_json(system_prompt: str, payload_text: str, temperature: float = 0.25, department: str = "") -> dict:
    raw = call_gemini_resilient(system_prompt, payload_text, temperature=temperature, response_mime="application/json", department=department)
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    return json.loads(raw)


def ask_milo(department: str, question: str, context: str = "") -> str:
    """Allows any employee agent to freely consult Milo whenever stuck or deciding trade-offs."""
    prompt = json.dumps(
        {
            "from_department": department,
            "question": question,
            "context": context[:3000],
            "instruction": "Answer decisively as Milo with exact concrete steps or choices in under 150 words.",
        },
        ensure_ascii=False,
    )
    try:
        answer = call_gemini_resilient(
            MILO_SUPREME_KNOWLEDGE,
            prompt,
            temperature=0.2,
            response_mime="text/plain",
            timeout=40,
        ).strip()
    except Exception as e:
        answer = f"Proceed with conservative zero-cost best practice. (Milo consult note: {e})"

    log = []
    if CONSULT_LOG.exists():
        try:
            log = json.loads(CONSULT_LOG.read_text(encoding="utf-8"))
        except Exception:
            log = []
    log.append(
        {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "from": department,
            "question": question,
            "milo_answer": answer,
        }
    )
    CONSULT_LOG.write_text(json.dumps(log[-40:], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"[Milo consulted by {department}] Q: {question[:90]}...")
    return answer


def _http_status(url: str, timeout: int = 6) -> tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
            return resp.status, body
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return -1, ""


def check_unique_name(name: str) -> dict:
    """
    Zero-cost live uniqueness check across public software/domain directories:
    DNS .com, GitHub repositories, npm registry, PyPI, and Hacker News Show HN.
    """
    clean = str(name).strip()
    hyphen = slugify(clean)
    compact = compact_slug(clean)
    conflicts: list[str] = []
    checks: dict[str, str] = {}

    if not compact or len(compact) < 3:
        return {
            "name": clean,
            "is_unique": False,
            "conflicts": ["Name too short or invalid"],
            "checks": checks,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }

    # 1. DNS .com check (fast & free)
    domain = f"{compact}.com"
    try:
        socket.getaddrinfo(domain, 80)
        conflicts.append(f"Domain {domain} already resolves online")
        checks["dns_com"] = "TAKEN"
    except socket.gaierror:
        checks["dns_com"] = "CLEAR"
    except Exception:
        checks["dns_com"] = "UNKNOWN"

    # 2. npm Registry check
    npm_code, _ = _http_status(f"https://registry.npmjs.org/{urllib.parse.quote(hyphen)}")
    if npm_code == 200:
        conflicts.append(f"npm package '{hyphen}' already exists")
        checks["npm"] = "TAKEN"
    elif npm_code == 404:
        checks["npm"] = "CLEAR"
    else:
        checks["npm"] = "UNKNOWN"

    # 3. PyPI Registry check
    pypi_code, _ = _http_status(f"https://pypi.org/pypi/{urllib.parse.quote(hyphen)}/json")
    if pypi_code == 200:
        conflicts.append(f"PyPI package '{hyphen}' already exists")
        checks["pypi"] = "TAKEN"
    elif pypi_code == 404:
        checks["pypi"] = "CLEAR"
    else:
        checks["pypi"] = "UNKNOWN"

    # 4. GitHub Repositories exact/close name check
    gh_q = urllib.parse.quote(f"{compact} in:name")
    gh_code, gh_body = _http_status(f"https://api.github.com/search/repositories?q={gh_q}&per_page=5")
    if gh_code == 200 and gh_body:
        try:
            items = json.loads(gh_body).get("items", [])
            exact = [i.get("full_name") for i in items if compact_slug(i.get("name", "")) == compact]
            if exact:
                conflicts.append(f"GitHub repo collision: {', '.join(exact[:2])}")
                checks["github"] = "TAKEN"
            else:
                checks["github"] = "CLEAR"
        except Exception:
            checks["github"] = "UNKNOWN"
    else:
        checks["github"] = "UNKNOWN"

    # 5. Hacker News Show HN check
    hn_q = urllib.parse.quote(f'"{clean}"')
    hn_code, hn_body = _http_status(
        f"https://hn.algolia.com/api/v1/search?query={hn_q}&tags=show_hn&hitsPerPage=3"
    )
    if hn_code == 200 and hn_body:
        try:
            hits = json.loads(hn_body).get("hits", [])
            matched = [h.get("title", "") for h in hits if compact in compact_slug(h.get("title", ""))]
            if matched:
                conflicts.append(f"Show HN mention: {matched[0][:60]}")
                checks["show_hn"] = "TAKEN"
            else:
                checks["show_hn"] = "CLEAR"
        except Exception:
            checks["show_hn"] = "UNKNOWN"
    else:
        checks["show_hn"] = "UNKNOWN"

    result = {
        "name": clean,
        "slug": hyphen,
        "is_unique": len(conflicts) == 0,
        "conflicts": conflicts,
        "checks": checks,
        "note": "Public web/code/DNS check only (not a formal legal trademark search).",
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }

    # Log result
    log = []
    if NAME_CHECK_LOG.exists():
        try:
            log = json.loads(NAME_CHECK_LOG.read_text(encoding="utf-8"))
        except Exception:
            log = []
    log.append(result)
    NAME_CHECK_LOG.write_text(json.dumps(log[-40:], indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def pick_unique_name(candidates: list[str], context_hint: str = "") -> dict:
    """Tests candidate names in order and returns the first verified unique name (or asks Milo for fresh ones)."""
    tried = []
    for cand in candidates:
        c = str(cand).strip()
        if not c:
            continue
        res = check_unique_name(c)
        tried.append(res)
        if res["is_unique"]:
            print(f"[Unique name verified] '{c}' passed all public checks!")
            return {"chosen_name": c, "verification": res, "rejected_candidates": [r["name"] for r in tried[:-1]]}

    # If all collided, ask Milo to invent 4 fresh distinctive names and check them
    milo_raw = ask_milo(
        "product",
        f"All candidate names collided: {[r['name'] for r in tried]}. Suggest 4 fresh, distinctive, coined 2-syllable SaaS names separated ONLY by commas.",
        context_hint,
    )
    fresh = [x.strip(" .\"'`\n-") for x in re.split(r"[,\n]", milo_raw) if 3 <= len(x.strip()) <= 24]
    for cand in fresh[:4]:
        res = check_unique_name(cand)
        tried.append(res)
        if res["is_unique"]:
            print(f"[Unique name verified via Milo] '{cand}' passed all public checks!")
            return {"chosen_name": cand, "verification": res, "rejected_candidates": [r["name"] for r in tried[:-1]]}

    # Fallback with clean suffix
    base = candidates[0].strip() if candidates else "MeenikApp"
    fallback = f"{base}HQ"
    res = check_unique_name(fallback)
    return {"chosen_name": fallback, "verification": res, "rejected_candidates": [r["name"] for r in tried]}
