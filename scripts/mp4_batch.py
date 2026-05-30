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
import sys, os, json, re, glob, tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

from utils import *
from step1_extract_text import extract_chapters
from step2_asr import transcribe, convert_to_wav
from step3_process import process_one_chapter

from PIL import Image

# ── ASR-based mapping verification ──

STOP_WORDS = {'the','and','for','are','but','not','you','all','can','had','her',
              'was','one','our','out','has','have','been','some','them','than',
              'that','this','from','they','with','what','when','where','which',
              'more','also','how'}


def _first_words_asr(mp3_path, seconds=10, model=None):
    """Transcribe the first `seconds` of an MP3 track using whisper tiny.
    
    If a model instance is passed, reuse it (avoids reloading).
    Returns (raw_text, duration_s)."""
    import whisper, subprocess
    dur = audio_duration(mp3_path)
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    try:
        sd = min(seconds, dur)
        subprocess.run(["ffmpeg", "-y", "-i", mp3_path, "-t", str(sd),
                        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", tmp],
                       capture_output=True)
        if model is None:
            device = "mps" if __import__("torch").backends.mps.is_available() else "cpu"
            model = whisper.load_model("tiny", device=device)
        result = model.transcribe(tmp, language="en")
        return result["text"].strip()[:150], dur
    finally:
        try: os.unlink(tmp)
        except: pass



def _match_asr_to_chapter(asr_text, epub_chapters):
    """Match ASR text to the best EPUB chapter using keyword overlap.
    
    Returns (ch_idx, chapter_dict) or (None, None)."""
    text = asr_text.strip().lower()
    if not text:
        return None, None

    # 1. Special-case keyword matches
    if text.startswith("introduction"):
        for i, ch in enumerate(epub_chapters):
            if ch["title"].lower().startswith("introduction"):
                return i, ch

    if text.startswith("conclusion"):
        for i, ch in enumerate(epub_chapters):
            if ch["title"].lower().startswith("conclusion"):
                return i, ch

    # Breakthrough number -> exact chapter match
    bt = re.search(r'breakthrough\s+(?:number\s+)?#?(\d+|one|two|three|four|five)', text)
    if bt:
        wm = {'one':1,'two':2,'three':3,'four':4,'five':5}
        bn = wm.get(bt.group(1), int(bt.group(1)) if bt.group(1).isdigit() else None)
        if bn:
            for i, ch in enumerate(epub_chapters):
                if f'breakthrough #{bn}' in ch["title"].lower():
                    return i, ch

    # 2. Extract significant words from ASR
    asr_words = set(w for w in re.findall(r'[a-zA-Z]{3,}', text) if w not in STOP_WORDS)

    best_idx, best_score = None, 0
    for i, ch in enumerate(epub_chapters):
        title_lower = ch["title"].lower()
        title_clean = re.sub(r'^\d+[:\.,]\s*', '', title_lower)
        title_words = set(w for w in re.findall(r'[a-zA-Z]{3,}', title_clean)
                          if w not in STOP_WORDS)
        if not title_words:
            continue
        overlap = len(asr_words & title_words)
        substr = sum(1 for w in title_words if len(w) >= 4 and w in text)
        score = overlap + substr * 3  # weight substring matches heavily
        if score > best_score:
            best_score, best_idx = score, i

    if best_idx is not None and best_score >= 2:
        return best_idx, epub_chapters[best_idx]

    # 3. Fallback: leading digit match "4. Associating..."
    m = re.match(r'^(\d+)[\.:]', text)
    if m:
        cn = int(m.group(1))
        for i, ch in enumerate(epub_chapters):
            if ch["chapter_num"] == cn:
                return i, ch

    return None, None


def verify_mapping_with_asr(mp3s, epub_chapters):
    """Build chapter->track mapping by ASR-verifying the first seconds of each track.
    
    For each MP3, ASRs the first 10 seconds, matches against EPUB chapter titles
    via keyword overlap, and builds the correct mapping.
    
    Auto-skip rules:
    - Tracks 001-003: publisher front matter
    - Very short tracks (< 30s) that don't match any chapter: skipped
    - Tracks matching backmatter content (reminder, figures, glossary): skipped
    
    Some EPUB chapters (e.g. Breakthrough intros merged into adjacent audio)
    naturally won't have their own track - that's handled gracefully.
    
    Returns: list of (file_num, mp3_path, chapter_num, roman, title)"""
    print(f"  Verifying {len(mp3s)} tracks against {len(epub_chapters)} EPUB chapters...")
    mapping, warnings, seen_ch = [], [], set()


    for mp3_path in mp3s:
        bn = os.path.basename(mp3_path)
        fn = int(re.search(r'(\d+)', bn).group(1)) if re.search(r'(\d+)', bn) else 0

        # Skip publisher front-matter tracks 001-003
        if fn <= 3:
            print(f"    Track {bn}: Front matter, skipping")
            continue

        print(f"    Track {bn}: ASR first 10s...", end=" ", flush=True)
        asr_text, dur = _first_words_asr(mp3_path, seconds=10)

        # Skip backmatter
        skip_keywords = [
            'one last reminder', "don't forget", 'visit our website',
            'download the', 'accompanying', 'for access to the',
            'figures', 'glossary', 'bibliography'
        ]
        if any(kw in asr_text.lower() for kw in skip_keywords):
            print(f"  Backmatter, skipping ({asr_text[:50]})")
            continue

        idx, ch = _match_asr_to_chapter(asr_text, epub_chapters)

        if idx is not None and ch is not None and idx not in seen_ch:
            seen_ch.add(idx)
            print(f"  {ch['title'][:50]}")
            mapping.append((fn, mp3_path, ch["chapter_num"], ch["roman"], ch["title"]))
        elif idx is not None:
            print(f"  Duplicate: {ch['title'][:40]}")
            warnings.append(f"Track {fn}: duplicate chapter {ch['chapter_num']}")
        else:
            print(f"  Skipping ({asr_text[:60]})")
            warnings.append(f"Track {fn}: skipped - {asr_text[:60]}")

    if warnings:
        print(f"\n  {len(warnings)} warnings:")
        for w in warnings:
            print(f"       {w}")
    return mapping


def find_project_files(project_dir):
    mp3s = sorted(glob.glob(os.path.join(project_dir, "*.mp3")),
                  key=lambda m: int(re.search(r'(\d+)', os.path.basename(m)).group(1)))
    epubs = sorted(glob.glob(os.path.join(project_dir, "*.epub"))) \
          + sorted(glob.glob(os.path.join(project_dir, "**", "*.epub"), recursive=True))
    seen_e = set()
    epubs = [e for e in epubs if not (e in seen_e or seen_e.add(e))]
    cues = glob.glob(os.path.join(project_dir, "*.cue"))
    covers = (glob.glob(os.path.join(project_dir, "cover.*"))
            + glob.glob(os.path.join(project_dir, "Cover.*"))
            + glob.glob(os.path.join(project_dir, "*.jpg"))
            + glob.glob(os.path.join(project_dir, "*.png")))
    cover = None
    for c in covers:
        bn = os.path.basename(c).lower()
        if "cover" in bn or "封面" in bn:
            cover = c; break
    if not cover and covers:
        cover = covers[0]
    print(f"\n  MP3 tracks: {len(mp3s)}")
    print(f"  EPUB: {epubs[0] if epubs else 'NOT FOUND'}")
    print(f"  CUE:  {cues[0] if cues else 'not present'}")
    print(f"  Cover: {cover if cover else 'NOT FOUND'}")
    return mp3s, epubs[0] if epubs else None, cues[0] if cues else None, cover


ROMAN_MAP = {"I":1,"II":2,"III":3,"IV":4,"V":5,"VI":6,"VII":7,"VIII":8,"IX":9,"X":10,
             "XI":11,"XII":12,"XIII":13,"XIV":14,"XV":15,"XVI":16,"XVII":17,
             "XVIII":18,"XIX":19,"XX":20,"XXI":21,"XXII":22,"XXIII":23,
             "XXIV":24,"XXV":25,"XXVI":26,"XXVII":27,"XXVIII":28,"XXIX":29,"XXX":30}

def arabic_prefix(roman):
    n = ROMAN_MAP.get(roman, 0)
    return f"{n:02d}"

def safe_filename(roman, title):
    s = re.sub(r'[\\/:*?"<>|]', '', title).strip()
    s = re.sub(r'\s+', ' ', s).rstrip('.')
    if roman and s.startswith(roman):
        s = s[len(roman):].strip().lstrip('\'"')
    prefix = arabic_prefix(roman) if roman else ""
    return f"{prefix + ' ' if prefix else ''}{s}.mp4"


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 mp4_batch.py /path/to/project [--model tiny] [--font-size 52]")
        sys.exit(1)
    project_dir = sys.argv[1]
    model_name = os.environ.get("WHISPER_MODEL", "tiny")
    font_size = 52
    for i, arg in enumerate(sys.argv[2:], 2):
        if arg == "--model" and i+1 < len(sys.argv):
            model_name = sys.argv[i+1]
        elif arg == "--font-size" and i+1 < len(sys.argv):
            font_size = int(sys.argv[i+1])
    print("="*60)
    print("🎬 Audiobook → MP4 Batch Processor")
    print(f"   Project: {project_dir}")
    print(f"   Model: {model_name}")
    print("="*60)

    tmpdir = os.path.join(project_dir, "tmp")
    mp4dir = os.path.join(project_dir, "mp4")
    os.makedirs(tmpdir, exist_ok=True)
    os.makedirs(mp4dir, exist_ok=True)

    print("\n📂 Discovering project files...")
    mp3s, epub_path, cue_path, cover_path = find_project_files(project_dir)
    if not epub_path: print("❌ No EPUB found."); sys.exit(1)
    if not mp3s: print("❌ No MP3 files found."); sys.exit(1)

    print("\n📖 Step 1: Extracting chapters from EPUB...")
    epub_chapters = extract_chapters(epub_path, tmpdir)
    if not epub_chapters: print("❌ No chapters extracted."); sys.exit(1)

    print("\n🗺️  Building track→chapter mapping (ASR-verified)...")
    chapter_map = verify_mapping_with_asr(mp3s, epub_chapters)
    if not chapter_map: print("❌ No chapters mapped."); sys.exit(1)
    print(f"   {len(chapter_map)} chapters mapped")

    print("\n🖼️  Creating background image...")
    bg_path = os.path.join(mp4dir, "bg.png")
    if cover_path:
        make_bg_image(cover_path, bg_path)
        print(f"   Background created from {os.path.basename(cover_path)}")
    else:
        Image.new("RGB", (1920, 1080), (30, 30, 30)).save(bg_path)
    bg = Image.open(bg_path)

    print("\n🎬 Processing chapters...")
    results = []
    for track_num, mp3_path, ch_num, roman, title in chapter_map:
        print(f"\n{'─'*50}")
        print(f"📀 Track {track_num:02d} → Chapter {ch_num:02d}  {roman} {title}")
        out_name = safe_filename(roman, title)
        expected_out = os.path.join(mp4dir, out_name)
        if os.path.exists(expected_out) and os.path.getsize(expected_out) > 1_000_000:
            print(f"   ✅ Already exists, skipping")
            results.append((True, out_name, []))
            continue
        asr_path = os.path.join(tmpdir, f"ch{ch_num:02d}_asr.json")
        if not os.path.exists(asr_path) or os.path.getsize(asr_path) < 1000:
            print(f"\n   🎙️  ASR transcription...")
            wav_path = os.path.join(tmpdir, f"ch{ch_num:02d}_audio.wav")
            convert_to_wav(mp3_path, wav_path)
            asr_result = transcribe(wav_path, model_name=model_name)
            with open(asr_path, "w") as f:
                json.dump(asr_result, f, ensure_ascii=False, indent=2)
        else:
            print(f"   🎙️  ASR exists, skipping")
        print(f"\n   🎬 Rendering MP4 (with auto QC)...")
        sent_path = os.path.join(tmpdir, f"ch{ch_num:02d}_sentences.json")
        ok, out_name, failures = process_one_chapter(
            ch_num=ch_num, roman=roman, title=title,
            audio_path=mp3_path, sentences_path=sent_path,
            asr_path=asr_path, mp4_dir=mp4dir, bg=bg, font_size=font_size)
        if failures and not ok:
            for f in failures:
                print(f"      🔴 {f}")
        results.append((ok, out_name, failures or []))

    print(f"\n{'='*60}")
    passed = [r for r in results if r[0]]
    failed = [r for r in results if not r[0]]
    print(f"📊 Summary: {len(passed)} PASS / {len(failed)} FAIL (of {len(results)})")
    for ok, name, fails in results:
        print(f"   {'✅' if ok else '🔴'} {name}")
        for f in fails:
            print(f"         {f}")
    print(f"\n   Output directory: {mp4dir}/")

if __name__ == "__main__":
    main()
