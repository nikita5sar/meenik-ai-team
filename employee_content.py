import json
import os
from datetime import datetime, timezone
from pathlib import Path

from milo_brain import ask_milo, call_gemini_json, slugify
from video_maker import build_post_graphic_png, build_short_video

QUEUE_FILE = Path("tasks_queue.json")
MARKETING_DIR = Path("marketing")

CONTENT_DESIGN_PROMPT = """
You are Zuzu (Employee #4 — Master Growth Strategist, Viral SEO Writer, Short-Form Video Director & Editing Lead) at MEENIK, a zero-investment AI SaaS venture studio.

Domain mastery & strict rules:
1. Focus ALL 3 daily posts (Morning, Afternoon, Evening) strictly on the SAME active product/waitlist/app so reach and buyer trust compound.
2. Hook in the first 2 lines with a real, specific user pain point. Zero hype, zero fake earnings claims, zero invented testimonials.
3. Produce a COMPLETE, EDITOR-READY `video_editing_blueprint`:
   - `video_concept`: exact format (9:16 YouTube Shorts/Reels or 16:9 YouTube), goal, and duration (30-60s).
   - `voiceover_script`: word-for-word natural spoken lines matched to the real live dashboard/UI/waitlist screens (no fake screens).
   - `character_sheet`: exact approved brand-safe characters (`use`: friendly, realistic, respectful persona, clothing, expression, role) AND explicit `do_not_use` list (no misleading, abusive, vulgar, or stereotypical characters).
   - `edit_timeline`: 5-7 timecoded shots (`time`, `screen_visual`, `spoken_line`, `on_screen_caption`, `beat_transition_cue`, `sfx_sound_cue`).
   - `audio_blueprint`: 100% COPYRIGHT-SAFE original audio plan ONLY — tempo (BPM), mood, original synth/ambient stem recipe, and royalty-free/CC0 SFX list. NEVER recommend copyrighted commercial songs or unlicensed trending audio.
   - `copyright_safety_check`: explicit confirmation checklist (no copyrighted music, no unlicensed clips, no watermarked stock, no brand trademark misuse).
4. Include honest, high-CTR `seo_pack`: `seo_title`, `seo_description`, `hashtags`, `caption`.
5. Include 1 clean, self-contained 1080x1080 HTML/CSS social graphic card (`post_graphic_html`) matching the product's exact `brand_palette`.
6. Strictly obey all Founder change requests, safe-language rules, and learned lessons injected from memory.

Respond ONLY with valid JSON:
{
  "product_slug": "lowercase-hyphen-name",
  "product_name": "",
  "social_posts": [
    {"slot": "Morning", "channel": "LinkedIn", "text": "..."},
    {"slot": "Afternoon", "channel": "X / Twitter", "text": "..."},
    {"slot": "Evening", "channel": "Community / Reddit-safe", "text": "..."}
  ],
  "short_video_script": {
    "duration_sec": 45,
    "hook": "...",
    "problem": "...",
    "demo_walkthrough": "...",
    "cta": "...",
    "editing_notes": "..."
  },
  "video_editing_blueprint": {
    "video_concept": "",
    "format": "9:16 Vertical (YouTube Shorts / Reels)",
    "duration_sec": 45,
    "voiceover_script": "",
    "character_sheet": {
      "use": [],
      "do_not_use": []
    },
    "edit_timeline": [
      {
        "time": "00:00-00:04",
        "screen_visual": "",
        "spoken_line": "",
        "on_screen_caption": "",
        "beat_transition_cue": "",
        "sfx_sound_cue": ""
      }
    ],
    "audio_blueprint": {
      "bpm": 100,
      "mood": "",
      "original_track_recipe": "",
      "sfx_list": [],
      "copyright_source_rule": "100% original / YouTube Audio Library / CC0 royalty-free ONLY"
    },
    "copyright_safety_check": []
  },
  "seo_pack": {
    "seo_title": "",
    "seo_description": "",
    "hashtags": ["#..."],
    "caption": ""
  },
  "post_graphic_html": "<!DOCTYPE html>..."
}
""".strip()


def load_queue() -> list:
    if not QUEUE_FILE.exists():
        return []
    try:
        return json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def save_queue(tasks: list) -> None:
    QUEUE_FILE.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")


def write_marketing_files(pack: dict) -> str:
    slug = slugify(pack.get("product_slug") or pack.get("product_name") or "saas-launch")
    target = MARKETING_DIR / slug
    target.mkdir(parents=True, exist_ok=True)

    posts_md = [f"# Daily Social Posts (3 Slots) — {pack.get('product_name', slug)}\n"]
    for p in pack.get("social_posts", []):
        slot = p.get("slot", "Post")
        posts_md.append(f"## {slot} — {p.get('channel', 'Post')}\n{p.get('text', '')}\n")
    (target / "social_posts.md").write_text("\n".join(posts_md), encoding="utf-8")

    vs = pack.get("short_video_script", {})
    video_md = "\n".join(
        [
            f"# Short Video Script ({vs.get('duration_sec', 45)}s) — {pack.get('product_name', slug)}",
            f"\n**Hook (0-3s):** {vs.get('hook', '')}",
            f"\n**Problem:** {vs.get('problem', '')}",
            f"\n**Dashboard / Live Demo Walkthrough:** {vs.get('demo_walkthrough', '')}",
            f"\n**CTA:** {vs.get('cta', '')}",
            f"\n**Editing Notes:** {vs.get('editing_notes', '')}",
        ]
    )
    (target / "video_script.md").write_text(video_md, encoding="utf-8")

    bp = pack.get("video_editing_blueprint", {})
    cs = bp.get("character_sheet", {})
    ab = bp.get("audio_blueprint", {})
    bp_lines = [
        f"# Complete Video Editing Blueprint — {pack.get('product_name', slug)}",
        f"**Format:** {bp.get('format', '9:16 Vertical')} | **Duration:** {bp.get('duration_sec', 45)}s",
        f"\n## Concept\n{bp.get('video_concept', '')}",
        f"\n## Full Voiceover Script\n{bp.get('voiceover_script', '')}",
        "\n## Character Sheet (Brand-Safe)",
        "### Use These Characters:",
        *[f"- {c}" for c in cs.get("use", [])],
        "### DO NOT Use:",
        *[f"- {c}" for c in cs.get("do_not_use", [])],
        "\n## Shot-by-Shot Edit Timeline (Captions, Beats & Sounds)",
    ]
    for shot in bp.get("edit_timeline", []):
        bp_lines.extend(
            [
                f"\n### {shot.get('time', '')}",
                f"- **Visual:** {shot.get('screen_visual', '')}",
                f"- **Spoken Line:** {shot.get('spoken_line', '')}",
                f"- **Caption On-Screen:** {shot.get('on_screen_caption', '')}",
                f"- **Beat / Transition Cue:** {shot.get('beat_transition_cue', '')}",
                f"- **SFX / Sound Cue:** {shot.get('sfx_sound_cue', '')}",
            ]
        )
    bp_lines.extend(
        [
            "\n## 100% Copyright-Safe Original Audio Blueprint",
            f"- **Tempo:** {ab.get('bpm', 100)} BPM | **Mood:** {ab.get('mood', '')}",
            f"- **Original Sound Recipe:** {ab.get('original_track_recipe', '')}",
            f"- **SFX List:** {', '.join(ab.get('sfx_list', []))}",
            f"- **Source Rule:** {ab.get('copyright_source_rule', 'Original / YouTube Audio Library / CC0 ONLY')}",
            "\n## Copyright & Safety Verification",
            *[f"- [x] {item}" for item in bp.get("copyright_safety_check", [])],
        ]
    )
    (target / "video_editing_blueprint.md").write_text("\n".join(bp_lines), encoding="utf-8")

    seo = pack.get("seo_pack", {})
    seo_md = "\n".join(
        [
            f"# Viral SEO & Captions — {pack.get('product_name', slug)}",
            f"\n**SEO Title:** {seo.get('seo_title', '')}",
            f"\n**SEO Description:** {seo.get('seo_description', '')}",
            f"\n**Caption:** {seo.get('caption', '')}",
            f"\n**Hashtags:** {' '.join(seo.get('hashtags', []))}",
        ]
    )
    (target / "seo_and_captions.md").write_text(seo_md, encoding="utf-8")
    (target / "post_graphic.html").write_text(pack.get("post_graphic_html", ""), encoding="utf-8")
    try:
        build_short_video(
            target,
            pack.get("product_name", slug),
            pack.get("short_video_script", {}),
            live_url=f"https://nikita5sar.github.io/meenik-ai-team/waitlist-{slug}/",
        )
        vs = pack.get("short_video_script", {})
        seo = pack.get("seo_pack", {})
        build_post_graphic_png(
            target,
            pack.get("product_name", slug),
            seo.get("seo_title") or vs.get("hook") or pack.get("product_name", slug),
            vs.get("problem") or seo.get("caption") or "",
            live_url=f"https://nikita5sar.github.io/meenik-ai-team/waitlist-{slug}/",
        )
    except Exception as e:
        print(f"[video_maker skipped: {e}]")
    return str(target)


def _content_files() -> list[str]:
    return [
        "social_posts.md",
        "video_script.md",
        "video_editing_blueprint.md",
        "seo_and_captions.md",
        "post_graphic.html",
    ]


def main() -> None:
    tasks = load_queue()
    founder_change = os.environ.get("FOUNDER_CHANGE_NOTE", "").strip()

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
        milo_tip = ask_milo(
            "content",
            f"How do I improve this marketing & video editing pack? {retry_task.get('last_fixes', [])}",
            str(retry_task.get("task_goal", "")),
        )
        payload = json.dumps(
            {
                "mode": "REVISE_CONTENT_PACK",
                "previous_submission": retry_task.get("submission"),
                "head_agent_required_fixes": retry_task.get("last_fixes", []),
                "milo_guidance": milo_tip,
                "founder_change_request": founder_change,
            },
            indent=2,
            ensure_ascii=False,
        )
        pack = call_gemini_json(CONTENT_DESIGN_PROMPT, payload, temperature=0.35, department="content")
        folder = write_marketing_files(pack)
        retry_task["attempt"] = retry_task.get("attempt", 1) + 1
        retry_task["status"] = "pending"
        retry_task["marketing_dir"] = folder
        retry_task["submission"] = {
            "product_name": pack.get("product_name"),
            "marketing_dir": folder,
            "files": _content_files(),
            "social_posts": pack.get("social_posts", []),
            "seo_pack": pack.get("seo_pack", {}),
            "short_video_script": pack.get("short_video_script", {}),
            "copyright_safe": True,
        }
        if founder_change:
            retry_task["founder_changes"] = retry_task.get("founder_changes", []) + [founder_change]
        save_queue(tasks)
        print(f"Revised content & editing pack {retry_task['id']} in {folder}")
        return

    # 2. Pick next approved WAITLIST or DEVELOPER build not yet marketed
    already_marketed = {t.get("source_task_id") for t in tasks if t.get("department") == "content"}
    source_task = next(
        (
            t for t in tasks
            if t.get("department") in ("developer", "waitlist")
            and t.get("last_verdict") == "APPROVE_FOR_FOUNDER"
            and t.get("id") not in already_marketed
        ),
        None,
    )
    if not source_task:
        print("No new approved waitlist or MVP builds ready for Zuzu (Content & Editing).")
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    task_id = f"mkt-{today}-{len(tasks) + 1:03d}"
    payload = json.dumps(
        {
            "mode": "NEW_LAUNCH_AND_EDITING_PACK",
            "source_department": source_task.get("department"),
            "source_submission": source_task.get("submission"),
            "live_url": source_task.get("live_waitlist_url", ""),
            "founder_change_request": founder_change,
        },
        indent=2,
        ensure_ascii=False,
    )
    pack = call_gemini_json(CONTENT_DESIGN_PROMPT, payload, temperature=0.35, department="content")
    folder = write_marketing_files(pack)
    new_task = {
        "id": task_id,
        "department": "content",
        "source_task_id": source_task["id"],
        "marketing_dir": folder,
        "task_goal": f"3 daily posts + full copyright-safe video editing blueprint for {pack.get('product_name', source_task['id'])}",
        "attempt": 1,
        "status": "pending",
        "founder_changes": [founder_change] if founder_change else [],
        "submission": {
            "product_name": pack.get("product_name"),
            "marketing_dir": folder,
            "files": _content_files(),
            "social_posts": pack.get("social_posts", []),
            "seo_pack": pack.get("seo_pack", {}),
            "short_video_script": pack.get("short_video_script", {}),
            "copyright_safe": True,
        },
    }
    tasks.append(new_task)
    save_queue(tasks)
    print(f"Created content + full editing blueprint task {task_id} in {folder}")


if __name__ == "__main__":
    main()
