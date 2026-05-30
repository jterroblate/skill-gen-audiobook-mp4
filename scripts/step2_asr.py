#!/usr/bin/env python3
"""
Step 2: ASR transcription with Whisper (word-level timestamps).

Input:  {audio_path}  (MP3)
Output: {tmpdir}/ch{nn}_asr.json
  { "full_text": "...", "segments": [{"start":..., "end":..., "text":"...", "words":[...]}] }
"""
import json, os, sys, subprocess

def get_device():
    import torch
    if torch.backends.mps.is_available():
        return "mps"
    return "cpu"

def transcribe(audio_path, model_name="tiny", language="en"):
    import whisper
    device = get_device()
    print(f"  Loading whisper model '{model_name}' (device={device})...")
    model = whisper.load_model(model_name, device=device)
    print(f"  Transcribing {os.path.basename(audio_path)}...")
    result = model.transcribe(audio_path, word_timestamps=True, language=language)

    segments = []
    for seg in result["segments"]:
        entry = {"start": seg["start"], "end": seg["end"], "text": seg["text"].strip()}
        if "words" in seg:
            entry["words"] = [
                {"word": w["word"].strip(), "start": w["start"], "end": w["end"]}
                for w in seg["words"]
            ]
        segments.append(entry)

    return {"full_text": result["text"], "segments": segments}

def convert_to_wav(mp3_path, wav_path):
    subprocess.run([
        "ffmpeg", "-y", "-i", mp3_path,
        "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le",
        wav_path
    ], capture_output=True)
    return wav_path

if __name__ == "__main__":
    audio = sys.argv[1] if len(sys.argv) > 1 else "/Users/xiaomi/Things in Nature Merely Grow/006 - Things in Nature Merely Grow.mp3"
    outdir = sys.argv[2] if len(sys.argv) > 2 else "/Users/xiaomi/Things in Nature Merely Grow/tmp"
    model = os.environ.get("WHISPER_MODEL", "tiny")

    os.makedirs(outdir, exist_ok=True)

    # Determine chapter number from filename
    basename = os.path.basename(audio)
    m = __import__("re").search(r"(\d+)", basename)
    ch = int(m.group(1)) if m else 0

    # Convert to WAV
    wav = os.path.join(outdir, f"ch{ch:02d}_audio.wav")
    print(f"  Converting {basename} → WAV...")
    convert_to_wav(audio, wav)

    # Transcribe
    result = transcribe(wav, model_name=model)

    outpath = os.path.join(outdir, f"ch{ch:02d}_asr.json")
    with open(outpath, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"  Saved {len(result['segments'])} segments → {outpath}")
    print(f"  Full text: {len(result['full_text'])} chars")
