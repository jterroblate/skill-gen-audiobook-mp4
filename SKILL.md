# Skill: Audiobook → MP4 Subtitle Video Generator

Convert audiobook MP3 tracks + EPUB text → MP4 videos with synchronized subtitles.

## When to Use

- User has an audiobook (`.mp3` tracks + `.epub` ebook + cover image) and wants MP4 videos
- Target use: Bilibili upload or personal video archive
- Output: one MP4 per chapter, 16:9 1920×1080, hardcoded subtitles, no libass required

## 📥 Input Requirements

| Item | Required | Notes |
|------|----------|-------|
| MP3 tracks | ✅ | Named `{nnn} - {Title}.mp3` (bilibili convention) |
| EPUB file | ✅ | Single `.epub` containing chapter XHTML files |
| Cover image | Optional | Used as blurred video background |
| CUE sheet | Optional | Used for track→chapter mapping |

## 📤 Output

- `mp4/ch{nn}_{Title}.mp4` — one per chapter with hardcoded subtitles
- `tmp/` — working files (ASR transcripts, aligned data)

## 📋 Workflow

### Step 0: Prerequisites

Required tools:
```bash
which ffmpeg python3 pip3
pip3 install pillow lxml openai-whisper
# First whisper run downloads the model (~70 MB for tiny)
```

### Step 1: Organize project directory

Place all files in one directory:
```
{project}/
├── 001 - Chapter Title.mp3   # audio tracks
├── 002 - Chapter Title.mp3
├── ...
├── book.epub                 # ebook
├── cover.jpg                 # cover image
└── book.cue                  # CUE sheet (optional)
```

### Step 2: Run batch processor

```bash
cd skills/skill-gen-audiobook-mp4/
python3 scripts/mp4_batch.py /path/to/project
```

This runs all steps automatically:
1. Extract chapter text + titles from EPUB
2. Build track→chapter mapping
3. ASR transcription (Whisper, default: tiny model)
4. Align EPUB sentences to ASR timing
5. Render subtitles + create MP4 (with gap-filling)

### Step 3: Quality check

Check each MP4:
```bash
# Verify durations match
ffprobe mp4/ch*.mp4 2>&1 | grep "Duration"

# Check all expected files exist
ls mp4/
```

### Step 4: Delivery

MP4 files are ready for Bilibili upload. No further processing needed.

## ⚠️ Critical: Timeline Gap-Filling

**This is the most important fix.** ASR transcription produces non-continuous segments
(e.g., `[0-9s]` then `[11.4-17.1s]`). Without gap-filling, skipped gaps cause ALL
subsequent subtitles to appear EARLIER than the audio.

**MANDATORY**: Always insert blank frames for gaps between ASR segments:
```
BEFORE (broken): [0-9s 字幕] → skip gap → [11.4-17.1s 字幕]  ❌
AFTER  (fixed): [0-9s 字幕] → [9-11.4s 空白] → [11.4-17.1s 字幕]  ✅
```

This is automatically handled by `utils.build_video_segments()`. Never bypass it.

## 📛 Naming Convention

Output format:
```
{NN} {Title}.mp4
```
`NN` = 0-padded Arabic numeral (01, 02, ..., 23), converted from the EPUB chapter's Roman numeral.

**Examples:**
| EPUB Heading | Output |
|---|---|
| `III Found in an Abyss` | `03 Found in an Abyss.mp4` |
| `IV "Men Die; and They Are Not Happy."` | `04 Men Die; and They Are Not Happy.mp4` |
| `V Intuitions Are Narratives` | `05 Intuitions Are Narratives.mp4` |

Rules:
- Arabic numeral (two-digit 0-padded) from EPUB `<h1>/<h2>` Roman numeral
- Spaces in filenames (no underscores)
- Only unsafe chars removed: `\ / : * ? " < > |`

See `references/naming.md` for full details.

## 🔧 Configuration

| Parameter | Default | How to override |
|-----------|---------|-----------------|
| Whisper model | `tiny` | Env var: `WHISPER_MODEL=base.en` |
| Font size | `52` | CLI arg: `--font-size 48` |
| Output resolution | 1920×1080 | Modify `make_bg_image` in `utils.py` |

## 🧪 Testing

Test with a single chapter using the existing Chapter 6 data:
```bash
# Extract chapter text
python3 scripts/step1_extract_text.py \
  "/path/to/book.epub" \
  "/path/to/project/tmp"

# ASR one track
python3 scripts/step2_asr.py \
  "/path/to/006 - Title.mp3" \
  "/path/to/project/tmp"

# Process to MP4 (requires background image first)
python3 -c "
from PIL import Image
from scripts.utils import make_bg_image
make_bg_image('cover.jpg', 'mp4/bg.png')
python3 scripts/step3_process.py
"
```

## 🔒 Quality Gates (Auto, Per-Chapter)

Every chapter passes these checks automatically. **No manual review needed.**

| Gate | Check | Enforced At | If fails |
|------|-------|-------------|----------|
| **G1** | No subtitle > 300 chars (prevents screen-filling) | Pre-render | ❌ Chapter skipped |
| **G2** | Video duration ≈ audio duration (±0.1s) | Post-render | ❌ Deleted, chapter skipped |
| **G3** | ≥ 1 subtitle per 10s of audio (no dead silence) | Pre-render | ❌ Chapter skipped |
| **G4** | No empty subtitle entries | Pre-render | ❌ Chapter skipped |
| **G5** | ffprobe can parse output MP4 | Post-render | ❌ Deleted, chapter skipped |
| **G6** | Subtitle ≤ 4 lines at 52px/1600px (prevents stacking) | Pre-render | ❌ Chapter skipped |

Failures are reported in the batch summary. A failed chapter means something is wrong
with the ASR quality for that track — fix (try `WHISPER_MODEL=base.en`) and re-run.

## 🛠 Scripts Reference

| Script | Purpose |
|--------|---------|
| `mp4_batch.py` | Main entry: batch process all chapters |
| `step1_extract_text.py` | EPUB → chapter text + titles |
| `step2_asr.py` | MP3 → WAV → Whisper ASR |
| `step3_process.py` | Align + render → MP4 |
| `utils.py` | Shared utilities (time, text, video, image) |

## 📂 Skill Location

```
{workspace}/skills/skill-gen-audiobook-mp4/
├── SKILL.md
├── scripts/
│   ├── mp4_batch.py
│   ├── step1_extract_text.py
│   ├── step2_asr.py
│   ├── step3_process.py
│   └── utils.py
├── references/
│   ├── workflow.md
│   └── naming.md
└── tests/
    └── (future)
```

## 🚫 Common Pitfalls

1. **Skipping gap-filling** → subtitles desync (most common bug)
2. **Whisper tiny model** gives approximate timestamps → try `base.en` for precision
3. **No libass** in ffmpeg → must use PIL+concat approach, NOT `subtitles`/`ass` filters
4. **Short tracks** (< 60s) → auto-skipped (intro/credits)
5. **CUE sheet mismatch** → CUE chapter numbers ≠ EPUB chapter numbers; auto-mapped by position
