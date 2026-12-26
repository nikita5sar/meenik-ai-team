import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

BUILDS_DIR = Path("builds")
WAITLIST_DIR = Path("waitlist")
DOCS_DIR = Path("docs")
PAGES_BASE_URL = os.environ.get(
    "MEENIK_PAGES_URL",
    "https://nikita5sar.github.io/meenik-ai-team",
).rstrip("/")


def publish_all_builds() -> list[dict]:
    """
    Copies every built MVP app (builds/<slug>/index.html -> docs/<slug>/index.html)
    AND every waitlist page (waitlist/<slug>/index.html -> docs/waitlist-<slug>/index.html)
    into docs/ for free GitHub Pages HTTPS hosting, plus regenerates docs/index.html.
    """
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    live_apps: list[dict] = []

    if BUILDS_DIR.exists():
        for app_dir in sorted(BUILDS_DIR.iterdir()):
            if not app_dir.is_dir():
                continue
            index_src = app_dir / "index.html"
            if not index_src.exists():
                continue
            slug = app_dir.name
            dest = DOCS_DIR / slug
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(index_src, dest / "index.html")
            manifest = {
                "name": slug.replace("-", " ").title(),
                "short_name": slug.replace("-", " ").title()[:12],
                "start_url": "./",
                "display": "standalone",
                "background_color": "#0f172a",
                "theme_color": "#2563eb",
                "icons": [],
            }
            (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            readme_src = app_dir / "README.md"
            if readme_src.exists():
                shutil.copy2(readme_src, dest / "README.md")
            live_apps.append({
                "slug": slug,
                "title": slug.replace("-", " ").title(),
                "url": f"{PAGES_BASE_URL}/{slug}/",
            })

    if WAITLIST_DIR.exists():
        for wl_dir in sorted(WAITLIST_DIR.iterdir()):
            if not wl_dir.is_dir():
                continue
            wl_index = wl_dir / "index.html"
            if not wl_index.exists():
                continue
            slug = f"waitlist-{wl_dir.name}"
            dest = DOCS_DIR / slug
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy2(wl_index, dest / "index.html")
            live_apps.append({
                "slug": slug,
                "title": f"{wl_dir.name.replace('-', ' ').title()} (Waitlist)",
                "url": f"{PAGES_BASE_URL}/{slug}/",
            })

    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")

    cards_html = "\n".join(
        f"""
        <article class="card">
          <h2>{a['title']}</h2>
          <p class="url">{a['url']}</p>
          <a class="btn" href="./{a['slug']}/">Open Live Page →</a>
        </article>
        """.strip()
        for a in live_apps
    ) or '<p class="empty">Pehla app ya waitlist jald hi live hoga!</p>'

    updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    gallery_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>MEENIK — Live Micro-Apps & Waitlists</title>
  <style>
    :root {{ --bg: #f8fafc; --card: #ffffff; --text: #0f172a; --muted: #475569; --primary: #2563eb; --border: #e2e8f0; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--text); }}
    header {{ padding: 48px 20px 28px; text-align: center; max-width: 820px; margin: 0 auto; }}
    h1 {{ margin: 0 0 10px; font-size: clamp(1.8rem, 4vw, 2.5rem); letter-spacing: -0.02em; }}
    header p {{ margin: 0; color: var(--muted); font-size: 1.05rem; }}
    main {{ max-width: 960px; margin: 0 auto; padding: 16px 20px 64px; display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 18px; }}
    .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 16px; padding: 22px; display: flex; flex-direction: column; gap: 10px; box-shadow: 0 4px 16px rgba(15,23,42,.04); }}
    .card h2 {{ margin: 0; font-size: 1.2rem; }}
    .url {{ margin: 0; color: var(--muted); font-size: 0.82rem; word-break: break-all; }}
    .btn {{ margin-top: auto; display: inline-block; background: var(--primary); color: #fff; text-decoration: none; padding: 10px 16px; border-radius: 10px; font-weight: 600; text-align: center; }}
    .btn:hover {{ opacity: 0.92; }}
    .empty {{ color: var(--muted); text-align: center; grid-column: 1 / -1; }}
    footer {{ text-align: center; color: var(--muted); font-size: 0.8rem; padding: 20px; }}
  </style>
</head>
<body>
  <header>
    <h1>MEENIK Live Apps & Waitlists</h1>
    <p>Focused micro-apps & validation waitlists hosted free on GitHub Pages HTTPS.</p>
  </header>
  <main>
    {cards_html}
  </main>
  <footer>Updated automatically: {updated}</footer>
</body>
</html>
"""
    (DOCS_DIR / "index.html").write_text(gallery_html, encoding="utf-8")
    (DOCS_DIR / "live_apps.json").write_text(json.dumps(live_apps, indent=2), encoding="utf-8")
    print(f"[GitHub Pages Publisher] Synced {len(live_apps)} live page(s) into docs/ -> {PAGES_BASE_URL}/")
    return live_apps


if __name__ == "__main__":
    publish_all_builds()
