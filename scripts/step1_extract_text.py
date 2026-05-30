#!/usr/bin/env python3
"""
Step 1: Extract chapter text & titles from EPUB.

Uses nav.xhtml for content ordering and proper display titles.
Output per chapter: {tmpdir}/ch{nn}_sentences.json
  { "chapter_num": "II" or "1", "title": "The World Before Brains",
    "full_text": "...", "sentences": ["...", ...] }
"""
import re, json, os, zipfile
from lxml import etree

# Content files to include (from nav TOC, exclude front/back matter)
CONTENT_PATTERNS = re.compile(
    r'(Chapter_\d+|Introduction|Part_\d+|Conclusion)\b', re.IGNORECASE
)

# Files to exclude even if matched by CONTENT_PATTERNS
EXCLUDE = re.compile(r'(Contents|Cover|Titlepage|Dedication|Epigraph|Frontmatter_'
                     r'|Acknowledg|Glossary|Bibliography|Notes|Index'
                     r'|About_the_|Praise|Copyright)', re.IGNORECASE)


def _get_nav_content(z):
    """Parse nav.xhtml, return list of (href_filename, display_title).
    Only collects entries from the TOC nav (epub:type="toc")."""
    nav_path = None
    for name in z.namelist():
        if name.endswith("nav.xhtml"):
            nav_path = name
            break
    if not nav_path:
        return []

    with z.open(nav_path) as f:
        html_bytes = f.read()

    # etree.HTML() strips namespaces, so search with plain tag names
    tree = etree.HTML(html_bytes)
    entries = []
    seen = set()

    def extract_text(el):
        return re.sub(r'\s+', ' ', "".join(el.itertext())).strip()

    # Find TOC nav by epub:type attribute
    toc_nav = None
    for nav_el in tree.iter("nav"):
        if nav_el.get("epub:type") == "toc":
            toc_nav = nav_el
            break
    if toc_nav is None:
        return []

    for a_el in toc_nav.iter("a"):
        href = a_el.get("href", "")
        if not href:
            continue
        title = extract_text(a_el)
        if not title:
            continue
        fname = href.split("#")[0]
        if fname not in seen:
            seen.add(fname)
            entries.append((fname, title))

    return entries


def _is_content(href_file):
    """Check if this nav entry is main content (not front/back matter)."""
    basename = href_file.rsplit("/", 1)[-1] if "/" in href_file else href_file
    return bool(CONTENT_PATTERNS.search(basename)) and not bool(EXCLUDE.search(basename))


def _extract_body_text(tree):
    """Extract body paragraphs (p tags) from HTML tree."""
    paras = []
    # After etree.HTML(), elements have no namespace prefix
    body = tree.find(".//body")
    if body is None:
        return ""
    for p_el in body.iter("p"):
        t = "".join(p_el.itertext()).strip()
        if len(t) > 15:
            paras.append(t)
    full_text = re.sub(r'\s+', ' ', " ".join(paras)).strip()
    return full_text


def _split_sentences(text):
    """Split text into sentences on . ! ?"""
    sents = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sents if len(s.strip()) > 10]


def extract_chapters(epub_path, tmpdir):
    os.makedirs(tmpdir, exist_ok=True)

    with zipfile.ZipFile(epub_path) as z:
        # Get ordered content from nav.xhtml
        nav_entries = _get_nav_content(z)
        content_entries = [(f, t) for f, t in nav_entries if _is_content(f)]

        if not content_entries:
            print(f"  ⚠️  No content entries found from nav.xhtml")
            return []

        chapters = []
        for idx, (href_file, display_title) in enumerate(content_entries, 1):
            # Find the file in the zip (might have ISBN prefix)
            basename = href_file.rsplit("/", 1)[-1] if "/" in href_file else href_file
            matched = [n for n in z.namelist() if n.endswith(basename)]
            if not matched:
                print(f"  ⚠️  File not found: {href_file}")
                continue
            fname = matched[0]

            with z.open(fname) as f:
                html_bytes = f.read()

            tree = etree.HTML(html_bytes)

            # Extract full_text from body paragraphs
            full_text = _extract_body_text(tree)
            if not full_text:
                print(f"  ⚠️  No body text in {basename}")
                continue

            sentences = _split_sentences(full_text)

            # Determine clean title
            # Strip numbering prefix like "1: " from display title
            clean_title = re.sub(r'^\d+:\s*', '', display_title).strip()

            # Extract Roman numeral from title (if present)
            roman_m = re.match(r'^([IVXLCDM]+)\b', clean_title)
            roman = roman_m.group(1) if roman_m else ""

            chapter = {
                "file": fname,
                "chapter_num": idx,
                "roman": roman,
                "title": clean_title,
                "full_text": full_text,
                "sentences": sentences
            }
            chapters.append(chapter)

            # Save individual chapter file
            out = {
                "chapter_num": roman or str(idx),
                "title": clean_title,
                "full_text": full_text,
                "sentences": sentences
            }
            out_path = os.path.join(tmpdir, f"ch{idx:02d}_sentences.json")
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(out, f, ensure_ascii=False, indent=2)

            print(f"  ch{idx:02d}  {clean_title[:55]:55s}  {len(sentences):3d} sents  {len(full_text):5d} chars")

        # Save combined index
        with open(os.path.join(tmpdir, "_chapters_index.json"), "w", encoding="utf-8") as f:
            json.dump(chapters, f, ensure_ascii=False, indent=2)

        print(f"\n  Total: {len(chapters)} content sections extracted → {tmpdir}/")
        return chapters


if __name__ == "__main__":
    import sys
    epub = sys.argv[1] if len(sys.argv) > 1 else "/Users/xiaomi/A Brief History of Intelligence Evolution....Our Brains/book.epub"
    tmpdir = sys.argv[2] if len(sys.argv) > 2 else "/Users/xiaomi/A Brief History of Intelligence Evolution....Our Brains/tmp"
    extract_chapters(epub, tmpdir)
