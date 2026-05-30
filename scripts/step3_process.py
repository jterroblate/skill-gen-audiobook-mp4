#!/usr/bin/env python3
"""
Step 3: Process audio → MP4 with subtitles + quality gates.

Subtitles are generated from ASR text directly (not EPUB alignment).
This guarantees subtitles match what's actually spoken.

Quality gates (all auto-checked):
  G1: No single subtitle > MAX_CHARS chars
  G2: Video duration == audio duration (tolerance 0.1s)
  G3: At least 1 subtitle entry per 18s of audio
  G4: No empty subtitle text
  G5: ffprobe can parse the output MP4
  G6: No subtitle longer than MAX_LINES lines at 52px/1600px width
"""
import json, os, sys, re, subprocess

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from utils import *

MAX_LINES = 5
MAX_CHARS = 400
DURATION_TOLERANCE = 0.1


def make_subtitle_entries(asr_segments):
    """
    Create subtitle entries from ASR segments directly.
    
    Groups consecutive ASR segments (max 2) but UN-merges when
    the combined text would exceed MAX_CHARS.
    """
    from PIL import Image, ImageDraw
    
    segs = [s for s in asr_segments if s["text"].strip()]
    
    # Build entries: try grouping, but check text length
    entries = []
    i = 0
    font = get_font(DEFAULT_FONT_SIZE)
    dummy_draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    
    while i < len(segs):
        # Start with one segment
        start = segs[i]["start"]
        texts = [segs[i]["text"].strip()]
        end = segs[i]["end"]
        
        # Try adding the next segment if it exists
        if i + 1 < len(segs):
            next_text = segs[i + 1]["text"].strip()
            combined = " ".join(texts + [next_text])
            combined = re.sub(r'\s+', ' ', combined).strip()
            
            # Check if combined text fits in MAX_LINES lines
            lines = word_wrap(combined, dummy_draw, font, max_width=1600)
            if len(lines) <= MAX_LINES and len(combined) <= MAX_CHARS:
                texts.append(next_text)
                end = segs[i + 1]["end"]
                i += 1
        
        text = " ".join(texts)
        text = re.sub(r'\s+', ' ', text).strip()
        if text and text[0].islower():
            text = text[0].upper() + text[1:]
        if len(text) > MAX_CHARS:
            text = text[:MAX_CHARS].rsplit(" ", 1)[0] + "..."
        
        entries.append((start, end, text))
        i += 1
    
    return entries


def quality_check(sub_entries, audio_dur, video_segs, output_path):
    failures = []
    
    for s, e, t in sub_entries:
        if len(t) > MAX_CHARS:
            failures.append(f"G1: Entry [{s:.1f}s-{e:.1f}s] has {len(t)} chars (max {MAX_CHARS})")
    
    min_expected = max(1, int(audio_dur / 18))  # allow short tracks (title cards)
    if len(sub_entries) < min_expected:
        failures.append(f"G3: Only {len(sub_entries)} entries (expected >= {min_expected})")
    
    for s, e, t in sub_entries:
        if not t.strip():
            failures.append(f"G4: Empty text at [{s:.1f}s-{e:.1f}s]")
    
    from PIL import ImageDraw
    font = get_font(DEFAULT_FONT_SIZE)
    dummy_draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for s, e, t in sub_entries:
        lines = word_wrap(t, dummy_draw, font, max_width=1600)
        if len(lines) > MAX_LINES:
            failures.append(f"G6: Entry [{s:.1f}s-{e:.1f}s] wraps to {len(lines)} lines (max {MAX_LINES})")
    
    total_vid = sum(d for d, _, _ in video_segs)
    diff = abs(total_vid - audio_dur)
    if diff > DURATION_TOLERANCE:
        failures.append(f"G2: Video={total_vid:.1f}s Audio={audio_dur:.1f}s (diff={diff:.3f}s > {DURATION_TOLERANCE}s)")
    
    if output_path and os.path.exists(output_path):
        r = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                            "-of", "csv=p=0", output_path], capture_output=True, text=True)
        if not r.stdout.strip():
            failures.append(f"G5: ffprobe cannot parse {os.path.basename(output_path)}")
    
    return len(failures) == 0, failures


def process_one_chapter(ch_num, roman, title, audio_path, sentences_path, asr_path,
                        mp4_dir, bg, font_size=DEFAULT_FONT_SIZE):
    with open(asr_path) as f:
        asr = json.load(f)
    asr_segments = asr["segments"]
    audio_dur = audio_duration(audio_path)
    
    sub_entries = make_subtitle_entries(asr_segments)
    video_segs = build_video_segments(sub_entries, audio_dur)
    
    safe_title = re.sub(r'[\\/:*?"<>|]', '', title).strip()
    safe_title = re.sub(r'\s+', ' ', safe_title)
    safe_title = safe_title.rstrip('.')
    if roman and not safe_title.startswith(roman):
        safe_title = f"{roman} {safe_title}"
    output_name = f"{safe_title}.mp4"
    output_path = os.path.join(mp4_dir, output_name)
    
    pre_ok, pre_failures = quality_check(sub_entries, audio_dur, video_segs, None)
    for f in pre_failures:
        print(f"  {f}")
    if not pre_ok:
        print(f"  Pre-render quality gates FAILED \u2014 aborting")
        return False, output_name, pre_failures
    
    print(f"  Subtitle entries: {len(sub_entries)}  Video segments: {len(video_segs)}")
    print(f"  Rendering -> {output_name}")
    render_ok = make_mp4(video_segs, bg, output_path, audio_path, font_size)
    
    if not render_ok:
        print(f"  ffmpeg render failed")
        return False, output_name, ["ffmpeg render failed"]
    
    post_ok, post_failures = quality_check(sub_entries, audio_dur, video_segs, output_path)
    for f in post_failures:
        print(f"  {f}")
    if not post_ok:
        print(f"  Post-render quality gates FAILED")
        os.remove(output_path)
        return False, output_name, post_failures
    
    size = os.path.getsize(output_path)
    print(f"  {output_name}  ({size/1024/1024:.1f} MB)")
    return True, output_name, []
