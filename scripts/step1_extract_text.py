#!/usr/bin/env python3
"""
Step 1: Extract chapter text & titles from EPUB.

Output per chapter: {tmpdir}/ch{nn}_sentences.json
  { "chapter_num": "III", "title": "Found in an Abyss",
    "full_text": "...", "sentences": ["...", ...] }
"""
import re, json, os, zipfile
from lxml import etree

def extract_chapters(epub_path, tmpdir):
    os.makedirs(tmpdir, exist_ok=True)

    with zipfile.ZipFile(epub_path) as z:
        # find all chapter files, sorted by chapter number (not filename)
        chapter_files = sorted(
            (n for n in z.namelist() if re.search(r'chapter\d+', n) and n.endswith('.xhtml')),
            key=lambda n: int(re.search(r'chapter(\d+)', n).group(1))
        )

        chapters = []
        for fname in chapter_files:
            with z.open(fname) as f:
                html = f.read().decode("utf-8")

            tree = etree.HTML(html)

            # extract title from h1/h2
            title = ""
            for tag in ["{http://www.w3.org/1999/xhtml}h1", "h1",
                        "{http://www.w3.org/1999/xhtml}h2", "h2"]:
                for el in tree.iter(tag):
                    t = " ".join(el.itertext()).strip()
                    t = re.sub(r'\s+', ' ', t)
                    if t:
                        title = t
                        break
                if title:
                    break

            # extract chapter number
            ch_num_m = re.search(r'chapter(\d+)', fname)
            ch_idx = int(ch_num_m.group(1)) if ch_num_m else 0

            # extract body paragraphs
            paras = []
            for tag in ["{http://www.w3.org/1999/xhtml}p", "p"]:
                for el in tree.iter(tag):
                    t = "".join(el.itertext()).strip()
                    if t and len(t) > 15:
                        paras.append(t)

            # extract Roman numeral from title or h1
            roman_m = re.match(r'^([IVXLCDM]+)\b', title)
            roman = roman_m.group(1) if roman_m else ""

            full_text = re.sub(r'\s+', ' ', " ".join(paras)).strip()
            sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', full_text) if len(s.strip()) > 10]

            chapters.append({
                "file": fname,
                "chapter_num": ch_idx,
                "roman": roman,
                "title": title,
                "full_text": full_text,
                "sentences": sentences
            })

            # save individual chapter file
            out = {
                "chapter_num": roman or str(ch_idx),
                "title": title,
                "full_text": full_text,
                "sentences": sentences
            }
            with open(os.path.join(tmpdir, f"ch{ch_idx:02d}_sentences.json"), "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)

            print(f"  ch{ch_idx:02d} {roman:>5s}  {title[:50]:50s}  {len(sentences):3d} sents  {len(full_text):5d} chars")

    # save combined index
    with open(os.path.join(tmpdir, "_chapters_index.json"), "w", encoding="utf-8") as f:
        json.dump(chapters, f, ensure_ascii=False, indent=2)

    print(f"\n  Total: {len(chapters)} chapters extracted → {tmpdir}/")
    return chapters

if __name__ == "__main__":
    import sys
    epub = sys.argv[1] if len(sys.argv) > 1 else "/Users/xiaomi/Things in Nature Merely Grow/Things in Nature Merely Grow (2169)/Things in Nature Merely Grow - Yiyun Li.epub"
    tmpdir = sys.argv[2] if len(sys.argv) > 2 else "/Users/xiaomi/Things in Nature Merely Grow/tmp"
    extract_chapters(epub, tmpdir)
