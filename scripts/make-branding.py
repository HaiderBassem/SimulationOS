#!/usr/bin/env python3
"""Generate the SimulationOS ("SimOS") branding assets.

Everything SimOS-branded is drawn "in binary": the wordmark is a dot matrix
whose lit cells are 0/1 digits, and the caption is the ASCII encoding of the
name itself:

    S        i        m        O        S
    01010011 01101001 01101101 01001111 01010011

Outputs (all committed; re-run this script to regenerate them):

    airootfs/usr/share/pixmaps/simulationos.svg            (application icon)
    airootfs/usr/share/simulationos/fastfetch/logo.txt     (fastfetch logo)
    airootfs/usr/share/simulationos/calamares/branding/simulationos/{logo,welcome,icon}.png
    airootfs/usr/share/grub/themes/simulationos/{select,scroll,thumb,term}_*.png
                                                (boot menu highlight, scrollbar, editor panel)

Not generated here - committed artwork:

    airootfs/usr/share/backgrounds/simulationos/simos-cabin.png        (default)
    airootfs/usr/share/backgrounds/simulationos/simos-singularity.png
    syslinux/splash.png                         BIOS boot menu, 640x480, cut from
                                                the singularity wallpaper
    airootfs/usr/share/grub/themes/simulationos/ installed-system boot menu:
                                                background.jpg (same source),
                                                fira-*.pf2 (grub-mkfont, Fira Sans),
                                                mono-16.pf2 (the editor and command line):
                                                grub-mkfont -s 16 -r 0x20-0x7E,0xA0-0x17F,0x2010-0x2027,
                                                0x2190-0x21FF,0x2500-0x259F JetBrainsMono...Regular.ttf

Requires Pillow (a development-time dependency only; nothing here runs during
the ISO build). Output is deterministic: fixed seeds, no timestamps.
"""
import os
import random
import sys

from PIL import Image, ImageDraw, ImageFont

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "SimOS"
NAME_BITS = " ".join(f"{ord(c):08b}" for c in NAME)

# 5x7 dot-matrix glyphs for the wallpaper/logo wordmark.
GLYPHS_7 = {
    "S": [".###.", "#...#", "#....", ".###.", "....#", "#...#", ".###."],
    "i": [".#.", "...", "##.", ".#.", ".#.", ".#.", "###"],
    "m": [".......", ".......", "###.##.", "#..#..#", "#..#..#", "#..#..#", "#..#..#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
}
# 5-row glyphs for the terminal logo, where every cell is two characters wide.
GLYPHS_5 = {
    "S": [".###", "#...", ".##.", "...#", "###."],
    "i": ["#", ".", "#", "#", "#"],
    "m": [".....", "##.#.", "#.#.#", "#.#.#", "#.#.#"],
    "O": [".##.", "#..#", "#..#", "#..#", ".##."],
}

MONO_FONTS = [
    ("/System/Library/Fonts/Menlo.ttc", 1),
    ("/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf", 0),
    ("/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf", 0),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", 0),
]


def mono(size):
    for path, index in MONO_FONTS:
        if os.path.exists(path):
            return ImageFont.truetype(path, size, index=index)
    sys.exit("no monospace font found; add one to MONO_FONTS")


def wordmark(glyphs, gap=1):
    """Return the name as a list of equal-length rows of '#'/'.'."""
    rows = len(next(iter(glyphs.values())))
    out = [""] * rows
    for n, ch in enumerate(NAME):
        for r in range(rows):
            out[r] += ("." * gap if n else "") + glyphs[ch][r]
    return out


# --------------------------------------------------------------------- scenes
# Each scene paints an 8-bit intensity image; the palette turns intensity into
# colour. Shapes are drawn large and soft because the final picture is sampled
# once per digit cell.

def render_mark(rows, cell, bg, on, off, pad, caption=True, radius=0):
    """Dot-matrix `rows` drawn with digits: lit cells bright, unlit cells dim."""
    cols, nrows = len(rows[0]), len(rows)
    cw, ch = cell, int(cell * 1.6)
    width = cols * cw + pad * 2
    height = nrows * ch + pad * 2 + (ch * 2 if caption else 0)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, width - 1, height - 1], radius=radius, fill=bg)
    font = mono(int(cell * 1.45))
    for r, line in enumerate(rows):
        for c, chv in enumerate(line):
            x, y = pad + c * cw + cw * 0.08, pad + r * ch - ch * 0.08
            d.text((x, y), "1" if chv == "#" else "0", font=font, fill=on if chv == "#" else off)
    if caption:
        small = mono(max(8, int(cols * cw / len(NAME_BITS) * 1.55)))
        tw = d.textlength(NAME_BITS, font=small)
        d.text(((width - tw) / 2, pad + nrows * ch + ch * 0.45), NAME_BITS, font=small, fill=on)
    return img


def write_icon_svg(path):
    """Application icon: the 'S' of SimOS as a 5x7 matrix of binary digits."""
    rows = GLYPHS_7["S"]
    cw, ch, ox, oy = 36, 30, 38, 23
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="256" height="256">',
        '  <!-- SimulationOS icon: the S of "SimOS" as binary digits. Generated by scripts/make-branding.py -->',
        '  <defs>',
        '    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">',
        '      <stop offset="0" stop-color="#7fe3ff"/>',
        '      <stop offset="1" stop-color="#1793d1"/>',
        '    </linearGradient>',
        '  </defs>',
        '  <rect width="256" height="256" rx="48" fill="#0b0e13"/>',
        '  <g font-family="\'JetBrainsMono Nerd Font\', \'JetBrains Mono\', \'DejaVu Sans Mono\', monospace" '
        'font-weight="700" font-size="34" text-anchor="middle">',
    ]
    for r, line in enumerate(rows):
        for c, chv in enumerate(line):
            x, y = ox + c * cw + cw / 2, oy + r * ch + ch
            if chv == "#":
                parts.append(f'    <text x="{x:g}" y="{y:g}" fill="url(#g)">1</text>')
            else:
                parts.append(f'    <text x="{x:g}" y="{y:g}" fill="#1c2733">0</text>')
    parts += ["  </g>", "</svg>", ""]
    with open(path, "w") as fh:
        fh.write("\n".join(parts))


def write_fastfetch_logo(path):
    """Terminal logo: $1 = lit digits, $2 = unlit digits, $3 = caption."""
    rng = random.Random("simos-fastfetch")
    rows = wordmark(GLYPHS_5, gap=1)
    blank = "." * len(rows[0])
    lines = []
    for line in [blank] + rows + [blank]:
        out, colour = "", None
        for chv in line:
            want = "$1" if chv == "#" else "$2"
            if want != colour:
                out += want
                colour = want
            out += "11" if chv == "#" else rng.choice(["00", "01", "10", "00"])
        lines.append(out)
    lines.append("$3" + NAME_BITS)
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")


def save(img, rel, **kw):
    path = os.path.join(REPO, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path, optimize=True, **kw)
    print(f"wrote {rel} ({os.path.getsize(path) // 1024} KiB, {img.size[0]}x{img.size[1]})")


def nine_slice(rel_dir, prefix, size, radius, fill, edge=None, edge_w=0):
    """GRUB's styled box: a rounded rectangle cut into prefix_{nw,n,ne,w,c,e,sw,s,se}.png."""
    big = 4  # draw large, shrink: smooth corners
    w = h = size * big
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius * big, fill=fill,
                        outline=edge, width=edge_w * big if edge else 0)
    img = img.resize((size, size), Image.LANCZOS)
    r = radius
    boxes = {"nw": (0, 0, r, r), "n": (r, 0, size - r, r), "ne": (size - r, 0, size, r),
             "w": (0, r, r, size - r), "c": (r, r, size - r, size - r), "e": (size - r, r, size, size - r),
             "sw": (0, size - r, r, size), "s": (r, size - r, size - r, size), "se": (size - r, size - r, size, size)}
    for k, b in boxes.items():
        save(img.crop(b), f"{rel_dir}/{prefix}_{k}.png")


def main():
    bg, on, off = (11, 14, 19, 255), (96, 214, 255, 255), (30, 42, 56, 255)
    word = wordmark(GLYPHS_7, gap=2)
    brand = "airootfs/usr/share/simulationos/calamares/branding/simulationos"
    save(render_mark(word, 22, (0, 0, 0, 0), on, off, 18), f"{brand}/logo.png")
    # The installer's welcome page has a light background: darker "on" digits
    # and barely-there "off" digits keep the word readable there.
    save(render_mark(word, 22, (0, 0, 0, 0), (14, 108, 168, 255), (206, 214, 222, 255), 18), f"{brand}/welcome.png")
    save(render_mark(GLYPHS_7["S"], 30, bg, on, off, 34, caption=False, radius=44).resize((256, 256), Image.LANCZOS),
         f"{brand}/icon.png")

    # Boot menu (theme.txt): the selected entry is a rounded, lightly
    # accented pill; the scrollbar a slim track with an accent thumb.
    grub = "airootfs/usr/share/grub/themes/simulationos"
    nine_slice(grub, "select", 36, 12, (127, 220, 255, 38), edge=(127, 220, 255, 150), edge_w=1)
    nine_slice(grub, "scroll", 12, 4, (215, 227, 244, 26))
    nine_slice(grub, "thumb", 12, 4, (127, 220, 255, 170))
    # Behind the editor (e) and the command line (c).
    nine_slice(grub, "term", 36, 12, (13, 22, 38, 235), edge=(37, 52, 80, 255), edge_w=1)

    for rel, writer in (("airootfs/usr/share/pixmaps/simulationos.svg", write_icon_svg),
                        ("airootfs/usr/share/simulationos/fastfetch/logo.txt", write_fastfetch_logo)):
        path = os.path.join(REPO, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        writer(path)
        print(f"wrote {rel}")


if __name__ == "__main__":
    main()
