#!/usr/bin/env python3
"""
Generate a Bilibili 16:9 cover image from a book cover.

Usage:
    python3 make_bilibili_cover.py /path/to/cover.jpg [--output cover_1920x1080.jpg]

Method:
    - Target: 1920×1080 (B站 standard 16:9)
    - Book cover is scaled to fit height (no distortion), centered
    - Background: cover scaled to fill full canvas width, center-cropped,
      heavily blurred (radius=30), dimmed (0.55)
    - No black edges: background always covers entire canvas
"""

import argparse, os
from PIL import Image, ImageFilter, ImageEnhance


def make_bilibili_cover(cover_path: str, output_path: str = "bilibili_cover_1920x1080.jpg",
                        target_w: int = 1920, target_h: int = 1080,
                        blur_radius: int = 30, dim_factor: float = 0.55):
    """
    Generate a Bilibili 16:9 cover image from a book cover.

    Args:
        cover_path: Path to the source cover image
        output_path: Output file path
        target_w, target_h: Output dimensions (default 1920×1080)
        blur_radius: Gaussian blur radius for background (default 30)
        dim_factor: Background brightness dimming (default 0.55)
    """
    cover = Image.open(cover_path)

    # Foreground: scale cover to fit height (maintains aspect ratio, no distortion)
    scale = target_h / cover.height
    fit_w = int(cover.width * scale)
    cover_scaled = cover.resize((fit_w, target_h), Image.LANCZOS)

    # Background: scale cover to fill full canvas width, center-crop height
    bg_scale = target_w / cover.width
    bg_h = int(cover.height * bg_scale)
    bg_full = cover.resize((target_w, bg_h), Image.LANCZOS)
    top = (bg_h - target_h) // 2
    bg_cropped = bg_full.crop((0, top, target_w, top + target_h))

    # Blur + dim background
    bg_blurred = bg_cropped.filter(ImageFilter.GaussianBlur(radius=blur_radius))
    bg_blurred = ImageEnhance.Brightness(bg_blurred).enhance(dim_factor)

    # Composite: blurred background + crisp cover centered
    canvas = Image.new("RGB", (target_w, target_h), (0, 0, 0))
    canvas.paste(bg_blurred, (0, 0))
    offset_x = (target_w - fit_w) // 2
    canvas.paste(cover_scaled, (offset_x, 0))

    canvas.save(output_path, quality=95)
    print(f"✅ Saved: {output_path}  ({cover_scaled.width}×{cover_scaled.height} cover centered on {target_w}×{target_h})")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Bilibili 16:9 cover from book cover")
    parser.add_argument("cover", help="Path to source cover image")
    parser.add_argument("-o", "--output", default="bilibili_cover_1920x1080.jpg",
                        help="Output path (default: bilibili_cover_1920x1080.jpg)")
    parser.add_argument("--blur", type=int, default=30, help="Blur radius (default: 30)")
    parser.add_argument("--dim", type=float, default=0.55, help="Background dim factor (default: 0.55)")
    parser.add_argument("--width", type=int, default=1920, help="Output width (default: 1920)")
    parser.add_argument("--height", type=int, default=1080, help="Output height (default: 1080)")
    args = parser.parse_args()

    make_bilibili_cover(
        cover_path=args.cover,
        output_path=args.output,
        target_w=args.width,
        target_h=args.height,
        blur_radius=args.blur,
        dim_factor=args.dim,
    )
