from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import threading
import time
from typing import Callable, Optional
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import imageio_ffmpeg

from src.voice_teacher import (
    DEFAULT_ELEVENLABS_VOICE_ID,
    normalize_text_for_speech,
    synthesize_with_fallback,
)

VIDEO_W = 1280
VIDEO_H = 720
FPS = 2  # Slide presentations need 2 FPS; encodes ~12x faster than 24 FPS with identical visual clarity

_MPL_LOCK = threading.Lock()


def _load_font(size: int, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Loads a clean Unicode or monospace font supporting English, Hindi Devanagari, and math/box symbols."""
    if mono:
        candidates = [
            "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
            "C:/Windows/Fonts/lucon.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
            if bold
            else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        ]
    elif bold:
        candidates = [
            "C:/Windows/Fonts/NirmalaB.ttf",
            "C:/Windows/Fonts/segoeuib.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
    else:
        candidates = [
            "C:/Windows/Fonts/Nirmala.ttf",
            "C:/Windows/Fonts/segoeui.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]

    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    max_width: int,
) -> list[str]:
    """Wraps text cleanly to fit inside max_width pixels."""
    lines: list[str] = []
    for paragraph in text.splitlines():
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            test = f"{current} {word}"
            bbox = draw.textbbox((0, 0), test, font=font)
            if (bbox[2] - bbox[0]) <= max_width:
                current = test
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def _render_formula_badge(latex_expr: str, max_w: int = 1080, max_h: int = 145) -> Optional[Image.Image]:
    """Thread-safe LaTeX equation renderer onto a crisp transparent RGBA image."""
    clean_tex = latex_expr.strip().strip("$").strip()
    if not clean_tex:
        return None

    clean_tex = re.sub(r"\\dfrac", r"\\frac", clean_tex)
    clean_tex = re.sub(r"\\tfrac", r"\\frac", clean_tex)
    clean_tex = re.sub(r"\\mathscr\{L\}", r"\\mathcal{L}", clean_tex)
    clean_tex = re.sub(r"\\text\{([^}]*)\}", r"\\mathrm{\1}", clean_tex)

    with _MPL_LOCK:
        fig = plt.figure(figsize=(8.5, 1.4), dpi=200)
        fig.patch.set_alpha(0.0)
        try:
            txt = fig.text(
                0.5,
                0.5,
                f"${clean_tex}$",
                fontsize=19,
                color="#38bdf8",
                ha="center",
                va="center",
                usetex=False,
                math_fontfamily="cm",
            )
            fig.canvas.draw()
            renderer = fig.canvas.get_renderer()
            bbox = txt.get_window_extent(renderer=renderer)
            if bbox.width <= 1 or bbox.height <= 1:
                return None

            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=200, transparent=True)
            buf.seek(0)
            im = Image.open(buf).convert("RGBA")
            crop_box = im.getchannel("A").getbbox()
            if crop_box:
                im = im.crop(crop_box)

            scale = min(max_w / max(1, im.width), max_h / max(1, im.height), 1.3)
            new_w = max(1, int(im.width * scale))
            new_h = max(1, int(im.height * scale))
            return im.resize((new_w, new_h), Image.Resampling.LANCZOS)
        except Exception:
            return None
        finally:
            plt.close(fig)


def _call_json_with_retry(api_key: str, prompt: str, max_tokens: int = 8192) -> list[dict]:
    """Calls Gemini JSON generation with retry/fallback across models."""
    client = genai.Client(api_key=api_key)
    for model_name in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.35,
                        max_output_tokens=max_tokens,
                        response_mime_type="application/json",
                    ),
                )
                if response.text:
                    data = json.loads(response.text)
                    if isinstance(data, list) and data:
                        return data
            except Exception as exc:
                err_str = str(exc)
                if any(code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED")) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
    return []


def _plan_comprehensive_lecture(
    study_text: str,
    output_lang: str,
    api_key: str,
    min_minutes: int = 30,
) -> list[dict]:
    """
    Plans all lecture sections IN PARALLEL (~3–4 seconds total) to generate 28–32 slides
    (~4,500+ spoken words = 30+ minutes) covering every concept, point, formula, and diagram.
    """
    key = api_key or os.environ.get("GEMINI_API_KEY", "")
    lang_note = (
        "Write spoken_narration in clear, natural Hindi/Hinglish (Devanagari script for Hindi sentences, keeping technical terms clear). Keep slide titles, bullets, and diagram labels clear."
        if "Hindi" in output_lang
        else "Write spoken_narration, slide bullets, and diagram labels in clear, engaging Indian university professor English."
    )

    if min_minutes <= 5:
        target_batches = [
            (0, "Complete Lecture Overview", 1, 6, 120),
        ]
    else:
        target_batches = [
            (0, "Part 1 of 4: Foundations, Core Definitions, Properties & Visual Architecture", 1, 8, 155),
            (1, "Part 2 of 4: Theorems, Derivations, System Workflows & Key Formulas", 9, 16, 155),
            (2, "Part 3 of 4: Step-by-Step Worked Examples (Basic to Moderate Numericals & Traces)", 17, 24, 155),
            (3, "Part 4 of 4: Advanced University Exam Problems, Edge Cases & Complete Revision", 25, 32, 155),
        ]

    all_slides: list[dict] = []
    if key:
        def _fetch_batch(batch_tuple: tuple[int, str, int, int, int]) -> tuple[int, list[dict]]:
            b_idx, part_label, start_num, end_num, words_per_slide = batch_tuple
            slide_count = end_num - start_num + 1
            prompt = f"""
You are a university professor recording a comprehensive 30+ minute classroom video lecture covering EVERY concept, bullet point, formula, and diagram in the study material below.

ASSIGNED SECTION: {part_label} (Generate EXACTLY {slide_count} detailed slides: Slide {start_num} to Slide {end_num}).
Focus strictly on your assigned section so all 4 parts fit together seamlessly without overlap.
{lang_note}

Return ONLY a valid JSON array of {slide_count} slide objects. Each object MUST include:
- "title": descriptive slide title (max 58 chars)
- "tag": short badge (e.g., "CONCEPT", "DIAGRAM", "THEOREM", "EXAMPLE 1", "EXAMPLE 2", "EXAM REVISION")
- "formula_latex": clean LaTeX equation string if mathematical (e.g., "\\mathcal{{L}}\\{{f(t)\\}} = \\int_0^\\infty e^{{-st}}f(t)\\,dt") or "" if conceptual/diagram slide
- "diagram_steps": list of 3 to 5 sequential block-diagram nodes showing workflow/architecture/derivation flow (e.g., ["Input Signal f(t)", "Multiply by Kernel e^(-st)", "Integrate 0 to Infinity", "Frequency Domain F(s)"]) — include whenever explaining a process, architecture, classification, or multi-step method; otherwise []
- "bullets": list of 4 to 5 thorough, exam-ready points (max 105 chars each)
- "spoken_narration": a rich, patient classroom teacher explanation of {words_per_slide} to {words_per_slide + 35} words (8 to 11 full sentences) explaining every bullet point, diagram block, and mathematical step in depth. Plain spoken words ONLY — NO markdown symbols (`#`, `*`), NO backslashes.

STUDY MATERIAL:
{study_text[:22000]}
"""
            return b_idx, _call_json_with_retry(key, prompt, max_tokens=8192)

        ordered_results: dict[int, list[dict]] = {}
        with ThreadPoolExecutor(max_workers=len(target_batches)) as pool:
            futures = [pool.submit(_fetch_batch, b) for b in target_batches]
            for fut in as_completed(futures):
                b_idx, slides_chunk = fut.result()
                ordered_results[b_idx] = slides_chunk

        for idx in sorted(ordered_results.keys()):
            all_slides.extend(ordered_results[idx])

    if not all_slides:
        lines = [ln.strip(" -#*>") for ln in study_text.splitlines() if ln.strip()]
        all_slides = [
            {
                "title": "Topic Overview & Core Concepts",
                "tag": "LECTURE SUMMARY",
                "formula_latex": "",
                "diagram_steps": ["Concept Definition", "Core Properties", "Worked Examples", "Exam Summary"],
                "bullets": lines[:5] or ["Review key definitions", "Study core formulas", "Practice exam problems"],
                "spoken_narration": "Let us review every core concept, diagram, and exam problem from your study notes step by step.",
            }
        ]

    return all_slides


def _draw_diagram_pipeline(
    draw: ImageDraw.ImageDraw,
    steps: list[str],
    x_left: int,
    y_top: int,
    width: int,
    height: int,
) -> None:
    """Draws a crisp horizontal block-diagram / flowchart inside the slide card."""
    clean_steps = [str(s).strip() for s in steps if str(s).strip()][:5]
    if not clean_steps:
        return

    draw.rounded_rectangle(
        [x_left, y_top, x_left + width, y_top + height],
        radius=14,
        fill=(13, 21, 38),
        outline=(56, 189, 248),
        width=2,
    )

    n = len(clean_steps)
    arrow_w = 34
    pad_x = 18
    total_arrows = arrow_w * (n - 1)
    box_w = max(120, (width - pad_x * 2 - total_arrows) // n)
    box_h = height - 26
    y_box = y_top + 13

    node_font = _load_font(17, bold=True)
    arrow_font = _load_font(22, bold=True)

    for idx, step_label in enumerate(clean_steps):
        bx = x_left + pad_x + idx * (box_w + arrow_w)
        draw.rounded_rectangle(
            [bx, y_box, bx + box_w, y_box + box_h],
            radius=10,
            fill=(23, 37, 64),
            outline=(52, 211, 153) if idx == n - 1 else (99, 102, 241),
            width=2,
        )
        wrapped = _wrap_text(draw, step_label, node_font, box_w - 16)[:3]
        total_txt_h = len(wrapped) * 21
        ty = y_box + max(6, (box_h - total_txt_h) // 2)
        for line in wrapped:
            bbox = draw.textbbox((0, 0), line, font=node_font)
            tw = bbox[2] - bbox[0]
            tx = bx + max(6, (box_w - tw) // 2)
            draw.text((tx, ty), line, font=node_font, fill=(241, 245, 249))
            ty += 21

        if idx < n - 1:
            ax = bx + box_w + 7
            ay = y_box + box_h // 2 - 14
            draw.text((ax, ay), "➔", font=arrow_font, fill=(56, 189, 248))


def _draw_slide_image(
    slide: dict,
    slide_idx: int,
    total_slides: int,
    reveal_ratio: float = 1.0,
) -> Image.Image:
    """Renders a 1280x720 HD dark-glassmorphism lecture slide with formulas, diagrams, and progressive bullets."""
    img = Image.new("RGB", (VIDEO_W, VIDEO_H), color=(11, 17, 32))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, VIDEO_W, 8], fill=(56, 189, 248))

    card_left, card_top, card_right, card_bottom = 44, 30, VIDEO_W - 44, VIDEO_H - 38
    draw.rounded_rectangle(
        [card_left, card_top, card_right, card_bottom],
        radius=22,
        fill=(15, 23, 42),
        outline=(51, 65, 85),
        width=2,
    )

    tag_font = _load_font(17, bold=True)
    title_font = _load_font(31, bold=True)
    bullet_font = _load_font(22, bold=False)
    footer_font = _load_font(17, bold=False)

    tag_text = str(slide.get("tag", "STUDY SLIDE")).upper()[:28]
    draw.rounded_rectangle([78, 52, 78 + max(155, len(tag_text) * 12 + 30), 86], radius=15, fill=(14, 116, 144))
    draw.text((94, 58), tag_text, font=tag_font, fill=(224, 242, 254))

    counter_txt = f"Slide {slide_idx} / {total_slides}"
    draw.text((VIDEO_W - 220, 58), counter_txt, font=tag_font, fill=(148, 163, 184))

    title_txt = str(slide.get("title", "Concept Overview"))
    wrapped_title = _wrap_text(draw, title_txt, title_font, VIDEO_W - 170)[:2]
    y_cursor = 102
    for t_line in wrapped_title:
        draw.text((78, y_cursor), t_line, font=title_font, fill=(248, 250, 252))
        y_cursor += 39

    draw.line([78, y_cursor + 5, VIDEO_W - 78, y_cursor + 5], fill=(56, 189, 248), width=2)
    y_cursor += 18

    formula_tex = str(slide.get("formula_latex", "")).strip()
    if formula_tex:
        formula_img = _render_formula_badge(formula_tex, max_w=VIDEO_W - 210, max_h=120)
        if formula_img is not None:
            box_h = formula_img.height + 22
            draw.rounded_rectangle(
                [78, y_cursor, VIDEO_W - 78, y_cursor + box_h],
                radius=14,
                fill=(17, 24, 39),
                outline=(56, 189, 248),
                width=2,
            )
            fx = (VIDEO_W - formula_img.width) // 2
            fy = y_cursor + (box_h - formula_img.height) // 2
            img.paste(formula_img, (fx, fy), formula_img)
            y_cursor += box_h + 16

    diagram_steps = slide.get("diagram_steps") or []
    if isinstance(diagram_steps, list) and len(diagram_steps) >= 2:
        diag_h = 112
        if y_cursor + diag_h < VIDEO_H - 180:
            _draw_diagram_pipeline(
                draw,
                diagram_steps,
                x_left=78,
                y_top=y_cursor,
                width=VIDEO_W - 156,
                height=diag_h,
            )
            y_cursor += diag_h + 18

    bullets = [str(b).strip() for b in slide.get("bullets", []) if str(b).strip()]
    visible_count = max(1, int(round(len(bullets) * reveal_ratio))) if bullets else 0
    for b_text in bullets[:visible_count]:
        if y_cursor > VIDEO_H - 96:
            break
        wrapped_b = _wrap_text(draw, b_text, bullet_font, VIDEO_W - 210)[:2]
        draw.ellipse([86, y_cursor + 9, 98, y_cursor + 21], fill=(52, 211, 153))
        for b_line in wrapped_b:
            draw.text((114, y_cursor), b_line, font=bullet_font, fill=(226, 232, 240))
            y_cursor += 30
        y_cursor += 8

    prog_w = int((VIDEO_W - 156) * (slide_idx / max(1, total_slides)))
    draw.rectangle([78, VIDEO_H - 58, VIDEO_W - 78, VIDEO_H - 52], fill=(30, 41, 59))
    draw.rectangle([78, VIDEO_H - 58, 78 + prog_w, VIDEO_H - 52], fill=(56, 189, 248))
    draw.text(
        (78, VIDEO_H - 38),
        "Smart Syllabus & Exam Prep Assistant  •  AI Video Teacher",
        font=footer_font,
        fill=(100, 116, 139),
    )

    return img


def _get_media_duration(ffmpeg_exe: str, media_path: str) -> float:
    """Probes audio duration in seconds via FFmpeg stderr output."""
    proc = subprocess.run(
        [ffmpeg_exe, "-i", media_path],
        capture_output=True,
        text=True,
        check=False,
    )
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", proc.stderr)
    if m:
        hrs, mins, secs = float(m.group(1)), float(m.group(2)), float(m.group(3))
        return max(2.0, hrs * 3600 + mins * 60 + secs)
    return 5.0


def _build_single_slide_segment(
    idx: int,
    total_slides: int,
    slide: dict,
    cache_dir: str,
    ffmpeg_exe: str,
    output_lang: str,
    elevenlabs_api_key: str,
    voice_id: str,
) -> tuple[int, str, float]:
    """Synthesizes TTS audio, renders progressive slide frames, and encodes one MP4 segment."""
    seg_mp4 = os.path.join(cache_dir, f"seg_{idx:03d}.mp4")
    audio_path = os.path.join(cache_dir, f"slide_{idx:03d}.mp3")

    if os.path.exists(seg_mp4) and os.path.getsize(seg_mp4) > 1024:
        return idx, seg_mp4, _get_media_duration(ffmpeg_exe, seg_mp4)

    narration = normalize_text_for_speech(
        str(slide.get("spoken_narration") or slide.get("title", "")),
        output_lang,
    )
    audio_bytes = synthesize_with_fallback(
        spoken_text=narration,
        output_lang=output_lang,
        elevenlabs_api_key=elevenlabs_api_key,
        voice_id=voice_id,
    )

    with open(audio_path, "wb") as af:
        af.write(audio_bytes)

    duration = _get_media_duration(ffmpeg_exe, audio_path) + 0.35

    stages = [0.40, 1.0]
    stage_dur = duration / len(stages)
    concat_txt = os.path.join(cache_dir, f"frames_{idx:03d}.txt")

    with open(concat_txt, "w", encoding="utf-8") as cf:
        for s_i, ratio in enumerate(stages):
            frame_path = os.path.join(cache_dir, f"slide_{idx:03d}_f{s_i}.png")
            frame_img = _draw_slide_image(slide, idx, total_slides, reveal_ratio=ratio)
            frame_img.save(frame_path, format="PNG")
            safe_frame = frame_path.replace("\\", "/")
            cf.write(f"file '{safe_frame}'\n")
            cf.write(f"duration {stage_dur:.3f}\n")
        last_safe = os.path.join(cache_dir, f"slide_{idx:03d}_f{len(stages)-1}.png").replace("\\", "/")
        cf.write(f"file '{last_safe}'\n")

    cmd_seg = [
        ffmpeg_exe,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_txt,
        "-i", audio_path,
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-tune", "stillimage",
        "-crf", "26",
        "-pix_fmt", "yuv420p",
        "-r", str(FPS),
        "-c:a", "aac",
        "-b:a", "112k",
        "-ar", "44100",
        "-ac", "2",
        "-shortest",
        seg_mp4,
    ]
    subprocess.run(cmd_seg, capture_output=True, check=True)
    return idx, seg_mp4, duration


def generate_animated_lecture_video(
    study_text: str,
    output_lang: str = "English",
    api_key: str = "",
    status_callback: Optional[Callable[[str], None]] = None,
    elevenlabs_api_key: str = "",
    voice_id: str = DEFAULT_ELEVENLABS_VOICE_ID,
    min_minutes: int = 30,
) -> str:
    """
    Generates a full 30+ minute 1280x720 HD animated video lecture in ~60–90 seconds
    using parallel Gemini batching, parallel TTS voice synthesis, and parallel ultrafast FFmpeg encoding.
    """
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

    lecture_hash = hashlib.sha256(
        f"{study_text[:6000]}|{output_lang}|{min_minutes}".encode("utf-8", errors="ignore")
    ).hexdigest()[:16]
    cache_dir = os.path.join(tempfile.gettempdir(), f"syllabus_vid_{lecture_hash}")
    os.makedirs(cache_dir, exist_ok=True)

    slides_json_path = os.path.join(cache_dir, "slides_plan.json")
    if os.path.exists(slides_json_path):
        with open(slides_json_path, "r", encoding="utf-8") as sf:
            slides = json.load(sf)
    else:
        if status_callback:
            status_callback(
                f"⚡ Planning full {min_minutes}+ minute masterclass in parallel (all concepts, points & diagrams)..."
                if min_minutes >= 30
                else "⚡ Planning quick video lecture slides..."
            )
        slides = _plan_comprehensive_lecture(study_text, output_lang, api_key, min_minutes=min_minutes)
        with open(slides_json_path, "w", encoding="utf-8") as sf:
            json.dump(slides, sf, ensure_ascii=False, indent=2)

    total_slides = len(slides)
    completed_segments: dict[int, str] = {}
    cumulative_secs = 0.0
    done_count = 0

    if status_callback:
        status_callback(
            f"🚀 Fast parallel rendering {total_slides} HD slides + AI Teacher voiceovers simultaneously..."
        )

    # Run 6 worker threads concurrently for TTS + PNG rendering + ultrafast FFmpeg encoding
    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = [
            executor.submit(
                _build_single_slide_segment,
                idx,
                total_slides,
                slide,
                cache_dir,
                ffmpeg_exe,
                output_lang,
                elevenlabs_api_key,
                voice_id,
            )
            for idx, slide in enumerate(slides, start=1)
        ]

        for fut in as_completed(futures):
            idx, seg_mp4, dur = fut.result()
            completed_segments[idx] = seg_mp4
            cumulative_secs += dur
            done_count += 1
            if status_callback:
                status_callback(
                    f"⚡ Fast Rendering: {done_count}/{total_slides} slides ready  "
                    f"({cumulative_secs / 60.0:.1f} min of lecture audio generated)..."
                )

    ordered_segments = [completed_segments[i] for i in sorted(completed_segments.keys())]

    if status_callback:
        status_callback(f"🎬 Merging {cumulative_secs / 60.0:.1f}-minute HD lecture MP4...")

    master_list = os.path.join(cache_dir, "all_segments.txt")
    with open(master_list, "w", encoding="utf-8") as mf:
        for sp in ordered_segments:
            mf.write(f"file '{sp.replace(chr(92), '/')}'\n")

    final_out = tempfile.NamedTemporaryFile(delete=False, suffix=".mp4")
    final_out_path = final_out.name
    final_out.close()

    cmd_merge = [
        ffmpeg_exe,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", master_list,
        "-c", "copy",
        "-movflags", "+faststart",
        final_out_path,
    ]
    subprocess.run(cmd_merge, capture_output=True, check=True)
    return final_out_path