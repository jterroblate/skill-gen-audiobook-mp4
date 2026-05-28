#!/usr/bin/env python3
"""
Batch processor: Run all steps for all chapters in a single invocation.

Usage:
  python3 mp4_batch.py /path/to/project

Directory structure expected:
  {project}/
    ├── *.mp3                    (audio tracks)
    ├── *.epub                   (ebook)
    ├── cover.jpg / cover.png    (cover image, optional)
    └── *.cue                    (CUE sheet, optional)
"""
import sys, os, json, re, glob

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from utils import *
from step1_extract_text import extract_chapters
from step2_asr import transcribe, convert_to_wav
from step3_process import process_one_chapter

from PIL import Image


def find_project_files(project_dir):
    mp3s = sorted(glob.glob(os.path.join(project_dir, "*.mp3")))
    epubs = sorted(glob.glob(os.path.join(project_dir, "*.epub"))) \
           + sorted(glob.glob(os.path.join(project_dir, "**", "*.epub"), recursive=True))
    # Deduplicate
    seen = set()
    epubs = [e for e in epubs if not (e in seen or seen.add(e))]
    cues = glob.glob(os.path.join(project_dir, "*.cue"))
    covers = glob.glob(os.path.join(project_dir, "cover.*")) \
           + glob.glob(os.path.join(project_dir, "Cover.*")) \
           + glob.glob(os.path.join(project_dir, "*.jpg")) \
           + glob.glob(os.path.join(project_dir, "*.png"))

    valid_mp3s = [m for m in mp3s if audio_duration(m) >= 60]

    cover = None
    for c in covers:
        bn = os.path.basename(c).lower()
        if "cover" in bn or "封面" in bn:
            cover = c; break
    if not cover and covers:
        cover = covers[0]

    print(f"\n  MP3 tracks: {len(mp3s)} ({len(valid_mp3s)} >= 60s, {len(mp3s)-len(valid_mp3s)} skipped)")
    print(f"  EPUB: {epubs[0] if epubs else 'NOT FOUND'}")
    print(f"  CUE:  {cues[0] if cues else 'not present'}")
    print(f"  Cover: {cover if cover else 'NOT FOUND'}")
    return valid_mp3s, epubs[0] if epubs else None, cues[0] if cues else None, cover


def build_chapter_map(mp3s, epub_chapters, cue_path=None):
    mapping = []
    for mp3_idx, mp3_path in enumerate(mp3s):
        if mp3_idx < len(epub_chapters):
            ch = epub_chapters[mp3_idx]
            mapping.append((mp3_idx + 1, mp3_path, ch["chapter_num"], ch["roman"], ch["title"]))
        else:
            mapping.append((mp3_idx + 1, mp3_path, mp3_idx + 1, "", f"Chapter {mp3_idx + 1}"))
    return mapping


ROMAN_MAP = {
    "I":1,"II":2,"III":3,"IV":4,"V":5,"VI":6,"VII":7,"VIII":8,"IX":9,"X":10,
    "XI":11,"XII":12,"XIII":13,"XIV":14,"XV":15,"XVI":16,"XVII":17,
    "XVIII":18,"XIX":19,"XX":20,"XXI":21,"XXII":22,"XXIII":23,
    "XXIV":24,"XXV":25,"XXVI":26,"XXVII":27,"XXVIII":28,"XXIX":29,"XXX":30
}

def arabic_prefix(roman):
    """Convert Roman numeral to 0-padded Arabic string: 'III' -> '03'"""
    n = ROMAN_MAP.get(roman, 0)
    return f"{n:02d}"

def safe_filename(roman, title):
    """Generate filename like '03 Found in an Abyss.mp4'"""
    s = re.sub(r'[\\/:*?"<>|]', '', title).strip()
    s = re.sub(r'\s+', ' ', s)
    s = s.rstrip('.')
    # Strip leading Roman numeral from title (e.g. "III Found in an Abyss" -> "Found in an Abyss")
    if roman and s.startswith(roman):
        s = s[len(roman):].strip()
        s = re.sub(r'^[""'"'"']', '', s).strip()
    prefix = arabic_prefix(roman) if roman else ""
    if prefix:
        s = f"{prefix} {s}"
    return f"{s}.mp4"


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 mp4_batch.py /path/to/project [--model tiny] [--font-size 52]")
        sys.exit(1)

    project_dir = sys.argv[1]
    model_name = os.environ.get("WHISPER_MODEL", "tiny")
    font_size = 52

    for i, arg in enumerate(sys.argv[2:], 2):
        if arg == "--model" and i + 1 < len(sys.argv):
            model_name = sys.argv[i + 1]
        elif arg == "--font-size" and i + 1 < len(sys.argv):
            font_size = int(sys.argv[i + 1])

    print(f"=" * 60)
    print(f"🎬 Audiobook → MP4 Batch Processor")
    print(f"   Project: {project_dir}")
    print(f"   Model: {model_name}")
    print(f"=" * 60)

    tmpdir = os.path.join(project_dir, "tmp")
    mp4dir = os.path.join(project_dir, "mp4")
    os.makedirs(tmpdir, exist_ok=True)
    os.makedirs(mp4dir, exist_ok=True)

    # ── Discover files ──
    print("\n📂 Discovering project files...")
    mp3s, epub_path, cue_path, cover_path = find_project_files(project_dir)
    if not epub_path:
        print("❌ No EPUB found."); sys.exit(1)
    if not mp3s:
        print("❌ No MP3 files >= 60s found."); sys.exit(1)

    # ── Step 1: Extract EPUB ──
    print("\n📖 Step 1: Extracting chapters from EPUB...")
    epub_chapters = extract_chapters(epub_path, tmpdir)

    # ── Build chapter map ──
    print("\n🗺️  Building track→chapter mapping...")
    chapter_map = build_chapter_map(mp3s, epub_chapters, cue_path)
    print(f"   {len(chapter_map)} chapters mapped")

    # ── Create background image ──
    print("\n🖼️  Creating background image...")
    bg_path = os.path.join(mp4dir, "bg.png")
    if cover_path:
        make_bg_image(cover_path, bg_path)
        print(f"   Background created from {os.path.basename(cover_path)}")
    else:
        Image.new("RGB", (1920, 1080), (30, 30, 30)).save(bg_path)
        print(f"   No cover, using dark background")
    bg = Image.open(bg_path)

    # ── Process each chapter ──
    print("\n🎬 Processing chapters...")
    results = []
    for track_num, mp3_path, ch_num, roman, title in chapter_map:
        print(f"\n{'─' * 50}")
        print(f"📀 Track {track_num:02d} → Chapter {ch_num:02d}  {roman} {title}")

        out_name = safe_filename(roman, title)
        expected_out = os.path.join(mp4dir, out_name)

        if os.path.exists(expected_out) and os.path.getsize(expected_out) > 1_000_000:
            print(f"   ✅ Already exists, skipping")
            results.append((True, out_name, []))
            continue

        # ── Step 2: ASR (skip if already done) ──
        asr_path = os.path.join(tmpdir, f"ch{ch_num:02d}_asr.json")
        if not os.path.exists(asr_path) or os.path.getsize(asr_path) < 1000:
            print(f"\n   🎙️  ASR transcription...")
            wav_path = os.path.join(tmpdir, f"ch{ch_num:02d}_audio.wav")
            convert_to_wav(mp3_path, wav_path)
            asr_result = transcribe(wav_path, model_name=model_name)
            with open(asr_path, "w", encoding="utf-8") as f:
                json.dump(asr_result, f, ensure_ascii=False, indent=2)
        else:
            print(f"   🎙️  ASR already exists, skipping")

        # ── Step 3: Process → MP4 with auto quality gates ──
        print(f"\n   🎬 Rendering MP4 (with auto QC)...")
        sent_path = os.path.join(tmpdir, f"ch{ch_num:02d}_sentences.json")
        ok, out_name, failures = process_one_chapter(
            ch_num=ch_num, roman=roman, title=title,
            audio_path=mp3_path, sentences_path=sent_path,
            asr_path=asr_path, mp4_dir=mp4dir, bg=bg, font_size=font_size
        )
        if failures and not ok:
            for f in failures:
                print(f"      🔴 {f}")
        results.append((ok, out_name, failures if failures else []))

    # ── Summary ──
    print(f"\n{'=' * 60}")
    passed = [r for r in results if r[0]]
    failed = [r for r in results if not r[0]]
    print(f"📊 Summary: {len(passed)} PASS / {len(failed)} FAIL (of {len(results)})")
    for ok, name, fails in results:
        flag = "✅" if ok else "🔴"
        print(f"   {flag} {name}")
        if fails:
            for f in fails:
                print(f"         {f}")
    print(f"\n   Output directory: {mp4dir}/")


if __name__ == "__main__":
    main()
