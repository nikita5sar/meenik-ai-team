import asyncio
import json
import math
import shutil
import struct
import subprocess
import wave
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    import edge_tts
    HAS_EDGE_TTS = True
except ImportError:
    HAS_EDGE_TTS = False

WIDTH, HEIGHT = 1080, 1920
SAMPLE_RATE = 22050


def _load_font(size: int, bold: bool = False):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        bbox = draw.textbbox((0, 0), trial, font=font)
        if bbox[2] - bbox[0] <= max_width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines[:8]


def _make_original_ambient_wav(out_wav: Path, duration_sec: float) -> None:
    """Generates a gentle 100% original copyright-free soft ambient chord pad (no external music!)."""
    n_samples = int(max(1.0, duration_sec) * SAMPLE_RATE)
    freqs = (220.0, 277.18, 329.63)  # Soft A-major pad
    with wave.open(str(out_wav), "w") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        frames = bytearray()
        for i in range(n_samples):
            t = i / SAMPLE_RATE
            env = 0.5 - 0.5 * math.cos(min(1.0, t / 0.8) * math.pi)
            fade_out = 1.0 if t < duration_sec - 1.2 else max(0.0, (duration_sec - t) / 1.2)
            lfo = 0.85 + 0.15 * math.sin(2 * math.pi * 0.25 * t)
            val = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
            sample = int(max(-1.0, min(1.0, val * 0.09 * env * fade_out * lfo)) * 32767)
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(frames)


def _render_slide(out_png: Path, badge: str, headline: str, body: str, primary: str, accent: str, index: int, total: int) -> None:
    img = Image.new("RGB", (WIDTH, HEIGHT), (15, 23, 42))
    draw = ImageDraw.Draw(img)

    # Clean gradient-like top accent band + bottom subtle bar
    draw.rectangle([0, 0, WIDTH, 26], fill=primary)
    draw.rectangle([0, HEIGHT - 20, WIDTH, HEIGHT], fill=accent)

    # Decorative rounded soft card
    card_margin = 72
    draw.rounded_rectangle(
        [card_margin, 240, WIDTH - card_margin, HEIGHT - 260],
        radius=42,
        fill=(30, 41, 59),
        outline=accent,
        width=4,
    )

    f_badge = _load_font(42, bold=True)
    f_head = _load_font(74, bold=True)
    f_body = _load_font(48, bold=False)
    f_foot = _load_font(36, bold=True)

    # Badge pill
    badge_txt = badge.upper()[:28]
    bb = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = bb[2] - bb[0] + 64
    draw.rounded_rectangle([120, 320, 120 + bw, 404], radius=24, fill=primary)
    draw.text((152, 336), badge_txt, fill=(255, 255, 255), font=f_badge)

    # Headline
    y = 480
    for line in _wrap_text(draw, headline, f_head, WIDTH - 240):
        draw.text((120, y), line, fill=(248, 250, 252), font=f_head)
        y += 96

    # Body caption
    y += 40
    for line in _wrap_text(draw, body, f_body, WIDTH - 240):
        draw.text((120, y), line, fill=(203, 213, 225), font=f_body)
        y += 66

    # Progress dots at bottom
    dot_y = HEIGHT - 170
    dot_gap = 44
    start_x = WIDTH // 2 - ((total - 1) * dot_gap) // 2
    for i in range(total):
        cx = start_x + i * dot_gap
        color = accent if i == index else (71, 85, 105)
        draw.ellipse([cx - 10, dot_y - 10, cx + 10, dot_y + 10], fill=color)

    draw.text((120, HEIGHT - 100), "MEENIK AI STUDIO · 100% ORIGINAL AUDIO", fill=(148, 163, 184), font=f_foot)
    img.save(out_png)


async def _tts_async(text: str, out_mp3: Path, voice: str = "en-US-AriaNeural") -> None:
    comm = edge_tts.Communicate(text, voice)
    await comm.save(str(out_mp3))


def _get_audio_duration(audio_path: Path) -> float:
    if not shutil.which("ffprobe"):
        return 24.0
    res = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path),
        ],
        capture_output=True, text=True, check=False,
    )
    try:
        return max(6.0, float(res.stdout.strip()))
    except Exception:
        return 24.0


def build_short_video(marketing_dir: str | Path, product_name: str, video_script: dict, live_url: str = "", primary: str = "#2563eb", accent: str = "#0ea5e9") -> Path | None:
    """
    Renders a real, downloadable 1080x1920 (9:16) SaaS Short MP4 using:
    Pillow (branded slides + bold captions) + edge-tts (free voiceover) +
    100% original synthesized ambient audio + ffmpeg.
    """
    if not (HAS_PIL and shutil.which("ffmpeg")):
        print("[video_maker] Skipped — Pillow or ffmpeg missing.")
        return None

    mdir = Path(marketing_dir)
    mdir.mkdir(parents=True, exist_ok=True)
    tmp = mdir / "_vid_tmp"
    tmp.mkdir(parents=True, exist_ok=True)

    hook = str(video_script.get("hook") or f"Stop wasting hours on manual work.").strip()
    problem = str(video_script.get("problem") or "Most old tools are slow, bloated, and frustrating.").strip()
    demo = str(video_script.get("demo_walkthrough") or f"{product_name} solves it cleanly in one simple workflow.").strip()
    cta = str(video_script.get("cta") or f"Try {product_name} now — link in bio.").strip()
    if live_url:
        cta_body = f"{cta}\n\n{live_url}"
    else:
        cta_body = cta

    slides_data = [
        ("HOOK", product_name, hook),
        ("THE PROBLEM", "Tired of old tools?", problem),
        ("THE SOLUTION", f"Meet {product_name}", demo),
        ("TRY IT NOW", "Join Free Today", cta_body),
    ]

    slide_paths = []
    for i, (badge, head, body) in enumerate(slides_data):
        out_p = tmp / f"slide_{i}.png"
        _render_slide(out_p, badge, head, body, primary, accent, i, len(slides_data))
        slide_paths.append(out_p)

    voice_text = f"{hook}. {problem}. {demo}. {cta}"
    vo_mp3 = tmp / "voice.mp3"
    has_vo = False
    if HAS_EDGE_TTS:
        try:
            asyncio.run(_tts_async(voice_text, vo_mp3))
            has_vo = vo_mp3.exists() and vo_mp3.stat().st_size > 1000
        except Exception as e:
            print(f"[video_maker] edge-tts skipped: {e}")

    total_dur = _get_audio_duration(vo_mp3) + 1.0 if has_vo else 20.0
    per_slide = round(total_dur / len(slide_paths), 2)

    bg_wav = tmp / "ambient.wav"
    _make_original_ambient_wav(bg_wav, total_dur + 0.5)

    concat_txt = tmp / "concat.txt"
    lines = []
    for p in slide_paths:
        lines.append(f"file '{p.resolve()}'")
        lines.append(f"duration {per_slide}")
    lines.append(f"file '{slide_paths[-1].resolve()}'")
    concat_txt.write_text("\n".join(lines), encoding="utf-8")

    out_mp4 = mdir / "short_video.mp4"
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
    if has_vo:
        cmd.extend([
            "-i", str(vo_mp3),
            "-i", str(bg_wav),
            "-filter_complex", "[1:a]volume=1.0[vo];[2:a]volume=0.35[bg];[vo][bg]amix=inputs=2:duration=first[aout]",
            "-map", "0:v", "-map", "[aout]",
        ])
    else:
        cmd.extend(["-i", str(bg_wav), "-map", "0:v", "-map", "1:a", "-shortest"])

    cmd.extend([
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "24",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        "-shortest",
        str(out_mp4),
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    shutil.rmtree(tmp, ignore_errors=True)

    if res.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 5000:
        print(f"[video_maker] Created downloadable Short: {out_mp4} ({out_mp4.stat().st_size} bytes)")
        return out_mp4
    print(f"[video_maker] ffmpeg failed: {res.stderr[-300:]}")
    return None


def build_post_graphic_png(
    marketing_dir: str | Path,
    product_name: str,
    headline: str,
    subtitle: str,
    live_url: str = "",
    primary: str = "#2563eb",
    accent: str = "#0ea5e9",
) -> Path | None:
    """Renders a crisp ready-to-post 1080x1080 square PNG social card using Pillow (₹0)."""
    if not HAS_PIL:
        print("[video_maker] PNG card skipped — Pillow missing.")
        return None
    mdir = Path(marketing_dir)
    mdir.mkdir(parents=True, exist_ok=True)
    out_png = mdir / "post_graphic.png"

    size = 1080
    img = Image.new("RGB", (size, size), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, size, 24], fill=primary)
    draw.rectangle([0, size - 20, size, size], fill=accent)
    draw.rounded_rectangle([64, 64, size - 64, size - 64], radius=36, fill=(30, 41, 59), outline=accent, width=4)

    f_badge = _load_font(34, bold=True)
    f_head = _load_font(66, bold=True)
    f_sub = _load_font(40, bold=False)
    f_url = _load_font(30, bold=True)

    badge_txt = product_name.upper()[:24]
    bb = draw.textbbox((0, 0), badge_txt, font=f_badge)
    bw = bb[2] - bb[0] + 56
    draw.rounded_rectangle([120, 128, 120 + bw, 198], radius=20, fill=primary)
    draw.text((148, 144), badge_txt, fill=(255, 255, 255), font=f_badge)

    y = 260
    for line in _wrap_text(draw, headline, f_head, size - 240)[:4]:
        draw.text((120, y), line, fill=(248, 250, 252), font=f_head)
        y += 84

    y += 30
    for line in _wrap_text(draw, subtitle, f_sub, size - 240)[:4]:
        draw.text((120, y), line, fill=(203, 213, 225), font=f_sub)
        y += 56

    if live_url:
        draw.rounded_rectangle([120, size - 230, size - 120, size - 148], radius=18, fill=primary)
        draw.text((152, size - 206), live_url.replace("https://", "")[:46], fill=(255, 255, 255), font=f_url)

    draw.text((120, size - 118), "MEENIK AI STUDIO · READY TO POST", fill=(148, 163, 184), font=_load_font(26, bold=True))
    img.save(out_png)
    print(f"[video_maker] Created 1080x1080 PNG card: {out_png} ({out_png.stat().st_size} bytes)")
    return out_png
