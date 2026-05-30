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
| Cover image | Optional | Used as video background — see [Background Design](#background-design) |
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
2. **ASR-verified track→chapter mapping** (see below)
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

## 🖼️ Background Design

The background image is composited from the book cover in two layers:

1. **Backdrop layer:** Cover is scale-cropped to fill 1920×1080 (maintains aspect ratio, edges cropped), then mild Gaussian blur (radius=4) applied — keeps the cover **recognizable**
2. **Overlay layer:** The same cover is rendered **crisp and clear** at its natural aspect ratio, scaled to ~70% video height, centered on screen — this is what viewers see clearly
3. **Gradient overlay:** Semi-transparent black gradient (0→200 alpha) covers the bottom ~30% of the frame to ensure white subtitles remain readable against any cover

**Result:** Viewers can clearly identify the book cover while subtitles stay readable. The subtle blurred backdrop avoids a plain black background.

To adjust clarity, modify `radius` in `make_bg_image()` (higher = more blur).

## 🎬 Bilibili Cover Image

Generate a B站 16:9 cover thumbnail from the book cover using the included script:

```bash
python3 scripts/make_bilibili_cover.py /path/to/cover.jpg
```

Output: `bilibili_cover_1920x1080.jpg` (standard B站 video cover size, ~400 KB)

### Method

1. **Background:** Scale the cover to fill the full 1920 canvas width (maintaining aspect ratio), center-crop to 1080 height, apply heavy Gaussian blur (radius=30), dim to 55% brightness
2. **Foreground:** Scale the book cover to fit the 1080 height (maintaining aspect ratio, **no distortion**), center horizontally on the canvas and overlay crisply on top
3. **Result:** Viewers see a clear, undistorted book cover centered on a cohesive blurred-extension background — no black bars, no stretching

### Why this approach

| Aspect | Solution |
|--------|----------|
| Portrait book cover on 16:9 canvas | Extend background, don't letterbox with black bars |
| No distortion | Scale by height (fit vertically), not width |
| Background continuity | Use cover itself blurred — matches color/theme perfectly, not a generic solid color |
| Cover readability | Keep foreground crisp at full brightness, background dimmed |

### Customization

```bash
# Adjust blur and dimming
python3 scripts/make_bilibili_cover.py cover.jpg -o custom_cover.jpg --blur 20 --dim 0.6

# Different output resolution (e.g., YouTube 1920x1080 thumbnail)
python3 scripts/make_bilibili_cover.py cover.jpg --width 1920 --height 1080
```

### Parameters

| Argument | Default | Description |
|----------|---------|-------------|
| `cover` | (required) | Path to source cover image |
| `-o, --output` | `bilibili_cover_1920x1080.jpg` | Output file path |
| `--blur` | `30` | Gaussian blur radius for background |
| `--dim` | `0.55` | Background brightness dim factor |
| `--width` | `1920` | Output width (px) |
| `--height` | `1080` | Output height (px) |

### Standards

- **Aspect ratio:** 16:9 (1920×1080 recommended)
- **File size:** ~400 KB, well under B站 5 MB limit
- **No distortion:** Cover scaled by height, never stretched
- **No black edges:** Background always fills entire canvas via width-based scale-crop

## 🗺️ ASR-Verified Track Mapping (Critical)

**Never assume filename-based offsets are correct.** The old approach (`file_num - offset = chapter_index`) silently produces wrong subtitles if the audio publisher's chapter numbering doesn't match the EPUB's TOC order.

### How the verification works

For each MP3 track, the batch processor:

1. **ASRs the first 10 seconds** using Whisper tiny
2. **Matches ASR text against EPUB chapter titles** via keyword overlap scoring
3. **Maps each track to the best-matching chapter**
4. **Skips unidentifiable tracks** (front matter, backmatter, dividers)
5. **Skips duplicates** — merged chapters (e.g., Part intros embedded in the previous chapter's audio) produce no separate MP4; their content is naturally captured in the parent chapter's ASR

### What gets skipped automatically

| Track type | Detection | Action |
|------------|-----------|--------|
| Publisher front matter (001-003) | File number ≤ 3 | Skipped |
| Backmatter (reminders, glossary) | ASR text keywords | Skipped |
| Merged Part intros | ASR matches a chapter already mapped | Gracefully dropped |

### If mapping fails

Check the warnings printed during mapping. Common causes:
- Whisper tiny misrecognizes noisy tracks (front matter with music) — verify manually
- The specific audiobook splits chapters differently — the keyword matcher is designed to handle this
- A chapter has no audio at all (e.g., only a 10-second title card) — the parent chapter will include it

### Why this is non-negotiable

Without ASR verification, a single offset error (`file_num - 4` assumes every EPUB chapter has an audio track) cascades: **all subsequent MP4s get subtitles from the wrong audio**. The first run of this skill on *A Brief History of Intelligence* produced 20 silently incorrect MP4s because Breakthrough #1 had no separate audio track. The ASR-first-words check caught every mismatch.

## 🔬 Quality Gates Summary

| Gate | Auto | What it catches |
|------|------|-----------------|
| **G0** | ✅ | ASR-verified track mapping (wrong-chapter subtitles) |
| **G1** | ✅ | Single subtitle > 300 chars (screen-filling) |
| **G2** | ✅ | Video duration != audio duration |
| **G3** | ✅ | <1 subtitle per 10s of audio (dead silence) |
| **G4** | ✅ | Empty subtitle entries |
| **G5** | ✅ | ffprobe can't parse output MP4 |
| **G6** | ✅ | Subtitle wraps to >4 lines at 52px/1600px |

G0 (mapping verification) is the most important — without it, subtitles can be perfectly formatted but from the wrong chapter.

Yes, every quality gate is auto-checked, even G0. No manual review needed **assuming G0 passes without warnings**. If G0 reports warnings, inspect the mapping manually before delivery.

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
4. **Merged Part intros** (Breakthrough chapters with 10s title-card audio) → don't create a separate MP4; content is included in the parent chapter's subtitles
5. **Offset assumption** (`file_num - X = chapter_index`) → ALWAYS wrong; the ASR verification step catches this
6. **Poor ASR match for 001-003** → ignore; these are publisher front matter and auto-skipped
