# MEENIK — AI SaaS Venture Studio (Full 6-Agent Team)

Automatically runs every day at **09:00 IST** via GitHub Actions even when your laptop is closed.

## Meet the MEENIK Team
- **Milo** (`head_agent.py`) — Head Agent / COO (Checks everyone's work, sends score >= 75 approvals to Telegram)
- **Kiko** (`employee_research.py`) — E1 · Market Intelligence (Daily B2B micro-SaaS pain-point research)
- **Pip** (`employee_product.py`) — E2 · Product Strategist (7-day zero-cost MVP specs)
- **Byte** (`employee_developer.py`) — E3 · Engineering & QA (Runnable `builds/<product>/` MVP apps)
- **Zuzu** (`employee_content.py`) — E4 · Organic Growth & Design (Social posts, video scripts & HTML graphic cards)
- **Toto** (`employee_outreach.py`) — E5 · Sales & Support (Draft-only outreach <100 words & FAQ replies)

## Setup (Zero Cost)
1. Upload all files to a **Public** GitHub repository (keep `.github/workflows/run_company.yml` in that exact path).
2. Add GitHub Secrets (`Settings -> Secrets and variables -> Actions`):
   - `GEMINI_API_KEY`
   - `GEMINI_MODEL` (optional; default `gemini-2.5-flash`)
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
3. Open **Actions -> Run MEENIK AI Team -> Run workflow**.
