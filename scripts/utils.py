#!/usr/bin/env python3
"""
utility functions for audiobook → MP4 conversion
"""
import re, os, subprocess, json
from PIL import Image, ImageDraw, ImageFont, ImageFilter

# ── time ────────────────────────────────────────────────────────────────────

def srt_ts(seconds: float) -> str:
    """00:00:00,000 format"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int((seconds % 1) * 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

def parse_ts(ts: str) -> float:
    """parse 00:00:00,000 → seconds"""
    h, m, s_ms = ts.split(":", 2)
    s = s_ms.replace(",", ".")
    return int(h) * 3600 + int(m) * 60 + float(s)

def parse_srt(path: str):
    """return [(start_sec, end_sec, text), ...]"""
    with open(path, encoding="utf-8") as f:
        content = f.read()
    entries = []
    for block in content.strip().split("\n\n"):
        lines = block.strip().split("\n")
        if len(lines) >= 3:
            parts = lines[1].split(" --> ")
            if len(parts) == 2:
                text = " ".join(lines[2:])
                entries.append((parse_ts(parts[0]), parse_ts(parts[1]), text.strip()))
    return entries

def write_srt(entries, path):
    """entries: [(start_sec, end_sec, text)]"""
    with open(path, "w", encoding="utf-8") as f:
        for i, (start, end, text) in enumerate(entries, 1):
            text = re.sub(r"\s+", " ", text).strip()
            f.write(f"{i}\n{srt_ts(start)} --> {srt_ts(end)}\n{text}\n\n")

def audio_duration(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(r.stdout.strip())

# ── text ────────────────────────────────────────────────────────────────────

def normalize(t: str) -> str:
    """lowercase, strip punctuation, collapse whitespace"""
    return re.sub(r"[^\w\s'']", "", t).lower().strip()

def split_sentences(text: str) -> list:
    """split into sentences on . ! ?"""
    sents = re.split(r"(?<=[.!?])\s+", text)
    return [s.strip() for s in sents if len(s.strip()) > 5]

def word_wrap(text: str, draw, font, max_width: int) -> list:
    """wrap text to fit max_width, return list of lines"""
    words = text.split()
    if not words:
        return []
    lines = [words[0]]
    for w in words[1:]:
        test = lines[-1] + " " + w
        bb = draw.textbbox((0, 0), test, font=font)
        if bb[2] - bb[0] <= max_width:
            lines[-1] = test
        else:
            lines.append(w)
    return lines

# ── render ──────────────────────────────────────────────────────────────────

DEFAULT_FONT_SIZE = 52
FONT_CACHE = {}

def get_font(size: int = DEFAULT_FONT_SIZE, path: str = "/System/Library/Fonts/Helvetica.ttc"):
    key = (path, size)
    if key not in FONT_CACHE:
        FONT_CACHE[key] = ImageFont.truetype(path, size)
    return FONT_CACHE[key]

def render_subtitle_frame(bg: Image.Image, text: str, font_size: int = DEFAULT_FONT_SIZE, max_lines: int = 5):
    """render a single video frame with or without subtitle text"""
    img = bg.copy()
    if not text:
        return img

    draw = ImageDraw.Draw(img)
    font = get_font(font_size)
    lines = word_wrap(text, draw, font, max_width=1600)
    if not lines:
        return img
    
    # Limit to max_lines to prevent screen-filling text
    if len(lines) > max_lines:
        lines = lines[:max_lines]

    line_h = font_size + 10
    total_h = len(lines) * line_h
    y_start = 1080 - 140 - total_h
    x_center = 960

    # measure max line width
    max_w = max(draw.textbbox((0, 0), l, font=font)[2] - draw.textbbox((0, 0), l, font=font)[0] for l in lines)

    box_pad = 30
    draw.rounded_rectangle(
        [(x_center - max_w // 2 - box_pad, y_start - box_pad),
         (x_center + max_w // 2 + box_pad, y_start + total_h + box_pad)],
        radius=16, fill=(0, 0, 0, 180)
    )

    for i, line in enumerate(lines):
        y = y_start + i * line_h
        bb = draw.textbbox((0, 0), line, font=font)
        x = x_center - (bb[2] - bb[0]) // 2
        draw.text((x + 2, y + 2), line, fill=(0, 0, 0, 200), font=font)
        draw.text((x, y), line, fill=(255, 255, 255), font=font)

    return img

# ── video ───────────────────────────────────────────────────────────────────

def build_video_segments(entries, total_duration):
    """
    entries: [(start, end, text)]
    return: [(duration_in_seconds, has_text, text)]  — fills gaps with blank frames
    """
    segments = []
    cursor = 0.0
    for start, end, text in sorted(entries, key=lambda x: x[0]):
        if start > cursor + 0.01:
            segments.append((start - cursor, False, ""))
            cursor = start
        d = end - start
        if d > 0:
            segments.append((d, True, text))
            cursor = end
    if total_duration > cursor + 0.01:
        segments.append((total_duration - cursor, False, ""))
    return segments

def make_mp4(video_segments, bg, output_path, audio_path, font_size=DEFAULT_FONT_SIZE, max_lines=5):
    """render frames + concat → mp4. Returns True on success."""
    import tempfile, shutil
    frames_dir = tempfile.mkdtemp()
    concat_path = os.path.join(frames_dir, "concat.txt")

    with open(concat_path, "w") as f:
        f.write("ffconcat version 1.0\n")
        n = len(video_segments)
        for idx, (duration, has_text, text) in enumerate(video_segments):
            if duration <= 0.001:
                continue
            frame = render_subtitle_frame(bg, text if has_text else "", font_size)
            fp = os.path.join(frames_dir, f"s{idx:04d}.png")
            frame.save(fp)
            # Don't specify duration on the LAST entry → prevents frame blending
            f.write(f"file {fp}\n")
            if idx < n - 1:
                f.write(f"duration {duration:.4f}\n")

    cmd = [
        "ffmpeg", "-y",
        "-fflags", "+genpts",
        "-f", "concat", "-safe", "0",
        "-i", concat_path,
        "-i", audio_path,
        "-c:v", "libx264", "-preset", "fast", "-crf", "23",
        "-vsync", "vfr",
        "-c:a", "aac", "-b:a", "128k",
        "-shortest", "-pix_fmt", "yuv420p",
        output_path
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    shutil.rmtree(frames_dir, ignore_errors=True)

    if r.returncode != 0:
        print(f"  ❌ ffmpeg error: {r.stderr[-300:]}")
        return False
    return True

def make_bg_image(cover_path: str, output_path: str, size=(1920, 1080)):
    """Create 16:9 background with clear book cover overlay.

    Composition:
      1. Mildly blurred cover fills the entire frame as backdrop (radius=4)
      2. Clear, crisp cover is overlaid centered (maintaining aspect ratio, ~70% video height)
      3. Gradient overlay at bottom ensures subtitle readability
    """
    cover = Image.open(cover_path).convert("RGB")
    cw, ch = cover.size
    target_w, target_h = size

    # ── Layer 1: Mildly blurred backdrop ──
    # Scale cover to fill the frame (maintaining aspect ratio, cropping edges)
    scale_bg = max(target_w / cw, target_h / ch)
    bg_cover = cover.resize((int(cw * scale_bg), int(ch * scale_bg)), Image.LANCZOS)
    # Center crop to target size
    left = (bg_cover.width - target_w) // 2
    top = (bg_cover.height - target_h) // 2
    bg = bg_cover.crop((left, top, left + target_w, top + target_h))
    # Very mild blur — keeps cover recognizable
    bg = bg.filter(ImageFilter.GaussianBlur(radius=4))

    # ── Layer 2: Clear cover overlay ──
    # Scale cover so it fits at ~70% of video height, centered
    overlay_height = int(target_h * 0.70)
    scale_ov = overlay_height / ch
    overlay_w = int(cw * scale_ov)
    if overlay_w > target_w * 0.80:
        # If too wide, constrain by width instead
        scale_ov = (target_w * 0.80) / cw
        overlay_w = int(cw * scale_ov)
        overlay_height = int(ch * scale_ov)
    cover_clear = cover.resize((overlay_w, overlay_height), Image.LANCZOS)

    # Position: centered, with slight shadow/drop effect
    ox = (target_w - overlay_w) // 2
    oy = (target_h - overlay_height) // 2
    bg.paste(cover_clear, (ox, oy))

    # ── Gradient overlay at bottom (for subtitle readability) ──
    draw = ImageDraw.Draw(bg)
    gradient_start = int(target_h * 0.70)
    for y in range(gradient_start, target_h):
        progress = (y - gradient_start) / (target_h - gradient_start)
        alpha = int(200 * progress)
        draw.rectangle([(0, y), (target_w, y + 1)], fill=(0, 0, 0, alpha))

    bg.save(output_path)
    return output_path
