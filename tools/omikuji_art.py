# -*- coding: utf-8 -*-
"""Omikuji screen art: the Japanese that is painted into three picture bundles (README BAN 60).

    sp_omikuji_00   title "おみくじ" (top right)              -> "Omikuji"
    sp_omikuji_01   vertical strip, one kana per diamond      -> O / Mi / Ku / Ji
    sp_omikuji_03   sprite sheet: 8 rank words (大吉 中吉 末吉 吉 凶 大凶),
                    the frame "第 番" and the digits 〇一二…九  -> "No." + 0..9, rank words in English

    python -I tools/omikuji_art.py preview     before/after pictures in logs\\omikuji_preview (writes no game file)
    python -I tools/omikuji_art.py build       writes the 3 bundles into dist\\romfs\\Data\\StreamingAssets\\TexAB\\texture\\ui
                                         (existing files are copied to dist_backup_ui_images_<time> first), then re-reads them

Only pixel bytes change (same size/format, same bundle layout), like uitex.py. Boxes were measured on the
PNG export of the original bundles (python -I tools/uitex.py export). In-game rendering is NOT verified here.
"""
import datetime
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)            # appended: stdlib / site-packages win under python -I

import numpy as np                                   # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont   # noqa: E402

import uidraw                                        # noqa: E402
import uitex                                         # noqa: E402

FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
SCRIPT = "cambriaz.ttf"      # Cambria Bold Italic: for the title and the strip syllables
SERIF = "cambriab.ttf"       # Cambria Bold: lining figures, bold serif for rank words and digits

# ----- sprite sheet geometry (PNG pixels, top-left origin) -----
RANK_W, RANK_H = 272, 136
# (row, col) -> English lines. Colours/gradients are taken from the old sprite itself.
RANKS = {
    (0, 0): ("Great", "Fortune"),        # 大吉 (cyan -> green)
    (0, 1): ("Medium", "Fortune"),       # 中吉 (orange)
    (0, 2): ("Minor", "Fortune"),        # 末吉 (blue)
    (0, 3): ("Great", "Misfortune"),     # 大凶 (purple / teal)
    (1, 0): ("Great", "Fortune"),        # 大吉 (orange -> red)
    (1, 1): ("Fortune",),                # 吉   (green)
    (1, 2): ("Misfortune",),             # 凶   (purple)
    (1, 3): ("Great", "Misfortune"),     # 大凶 (pink / purple)
}
FRAME_CLEAR = [(424, 294, 60, 62), (632, 296, 64, 60)]        # 第 and 番 inside the frame
NO_CENTRE = (454, 325)                                        # where 第 was
DIGIT_X0, DIGIT_Y0, DIGIT_W, DIGIT_H = 384, 384, 64, 64        # ten 64x64 cells: 〇 一 … 九
DIGIT_CY = 409
NAVY = np.array([3, 51, 91], np.float32)
SKY = np.array([150, 215, 255], np.float32)
BLEED = (70, 199, 254)                                        # RGB kept under transparent pixels of the sheet

# ----- strip geometry (sp_omikuji_01) -----
DIAMONDS = [(115, 205), (115, 308), (115, 414), (114, 516)]
STRIP_TEXT = ["O", "Mi", "Ku", "Ji"]
STRIP_BLUE = np.array([45, 150, 250], np.float32)

# ----- title geometry (sp_omikuji_00) -----
TITLE_ERASE = [232, 60, 282, 94]      # down to y=153: the old glyphs sit ON the thin line, so the line is rebuilt too
TITLE_CX, TITLE_BOTTOM, TITLE_W = 369, 146, 248
LINE_ROWS = (150, 152)                                         # the 2-px dark line under the title: restored on top
INK = np.array([37, 41, 43], np.float32)


def font_path(name):
    p = os.path.join(FONT_DIR, name)
    if not os.path.isfile(p):
        raise SystemExit("font %s not found in %s" % (name, FONT_DIR))
    return p


# --------------------------------------------------------------------------- drawing helpers

def render_text(lines, fontfile, size, strokes=(0,), ss=4, spacing=1.1):
    """Masks (float 0..1, final resolution) of `lines`, one per stroke width, plus ink box and baseline."""
    font = ImageFont.truetype(font_path(fontfile), int(round(size * ss)))
    asc, desc = font.getmetrics()
    step = int(round(size * ss * spacing))
    wids = [font.getlength(ln) for ln in lines]
    pad = (int(max(strokes)) + 8) * ss
    base = pad + asc
    base += (-base) % ss
    W = int(max(wids)) + 2 * pad
    W += (-W) % ss
    H = base + step * (len(lines) - 1) + desc + pad
    H += (-H) % ss
    masks = []
    for s in strokes:
        im = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(im)
        for i, ln in enumerate(lines):
            d.text(((W - wids[i]) / 2, base + i * step), ln, font=font, fill=255, anchor="ls",
                   stroke_width=int(round(s * ss)), stroke_fill=255)
        im = im.resize((W // ss, H // ss), Image.BOX)
        masks.append(np.asarray(im, np.float32) / 255.0)
    ys, xs = np.nonzero(masks[0] > 0.3)
    ink = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    return {"masks": masks, "ink": ink, "base": base / ss, "ink_w": ink[2] - ink[0], "ink_h": ink[3] - ink[1]}


def fit_text(lines, fontfile, max_w, max_h, max_size, min_size=12, strokes=(0,), spacing=1.1, ss=4, budget=None):
    """Largest size (<= max_size) whose ink fits max_w x max_h (or budget(w,h) <= 0)."""
    size = float(max_size)
    while size >= min_size:
        r = render_text(lines, fontfile, size, strokes, ss, spacing)
        ok = (r["ink_w"] <= max_w and r["ink_h"] <= max_h) if budget is None else budget(r["ink_w"], r["ink_h"]) <= 0
        if ok:
            return r, size
        size -= 1.0
    return render_text(lines, fontfile, min_size, strokes, ss, spacing), min_size


def over(arr, mask, ox, oy, rgb, alpha=1.0):
    """Composite a colour through `mask` onto arr (H,W,4 float, straight alpha) at (ox, oy)."""
    h, w = mask.shape
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = max(0, ox), max(0, oy), min(W, ox + w), min(H, oy + h)
    if x1 <= x0 or y1 <= y0:
        return
    m = mask[y0 - oy:y1 - oy, x0 - ox:x1 - ox] * alpha
    dst = arr[y0:y1, x0:x1]
    col = rgb if np.ndim(rgb) == 1 else rgb[y0 - oy:y1 - oy, x0 - ox:x1 - ox]
    col = np.broadcast_to(col, dst[..., :3].shape).astype(np.float32)
    da = dst[..., 3:4] / 255.0
    sa = m[..., None]
    oa = sa + da * (1 - sa)
    new = (col * sa + dst[..., :3] * da * (1 - sa)) / np.maximum(oa, 1e-6)
    dst[..., :3] = np.where(oa > 1e-6, new, col)
    dst[..., 3] = oa[..., 0] * 255.0


def blur(mask, sigma):
    im = Image.fromarray(np.clip(mask * 255, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(sigma))
    return np.asarray(im, np.float32) / 255.0


def place(R, cx, cy=None, base=None):
    l, t, r, b = R["ink"]
    ox = int(round(cx - (l + r) / 2.0))
    oy = int(round(base - R["base"])) if base is not None else int(round(cy - (t + b) / 2.0))
    return ox, oy


def clear_rect(arr, x, y, w, h, rgb=BLEED):
    arr[y:y + h, x:x + w] = [rgb[0], rgb[1], rgb[2], 0]


def fit_gradient(cell):
    """Least-squares colour plane rgb = c0 + c1*u + c2*v over the saturated opaque pixels of the old sprite."""
    a, rgb = cell[..., 3], cell[..., :3]
    sat = rgb.max(axis=2) - rgb.min(axis=2)
    sel = (a >= 200) & (sat >= 100)
    if sel.sum() < 60:
        sel = (a >= 150) & (sat >= 60)
    if sel.sum() < 60:
        sel = a >= 100
    ys, xs = np.nonzero(sel)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    u = (xs - x0) / max(1.0, x1 - x0) - 0.5
    v = (ys - y0) / max(1.0, y1 - y0) - 0.5
    A = np.stack([np.ones_like(u), u, v], axis=1)
    coef = np.linalg.lstsq(A, rgb[ys, xs].astype(np.float64), rcond=None)[0]
    return coef, (int(x0), int(y0), int(x1), int(y1))


def gradient_rgb(coef, shape, ink):
    h, w = shape
    l, t, r, b = ink
    X, Y = np.meshgrid(np.arange(w), np.arange(h))
    u = (X - l) / max(1.0, r - l) - 0.5
    v = (Y - t) / max(1.0, b - t) - 0.5
    col = coef[0][None, None, :] + coef[1][None, None, :] * u[..., None] + coef[2][None, None, :] * v[..., None]
    return np.clip(col, 0, 255).astype(np.float32)


# --------------------------------------------------------------------------- the three textures

def do_sheet(arr):
    """sp_omikuji_03: rank words, number frame, digits."""
    old = arr.copy()
    report = []
    # ---- rank words
    for (row, col), lines in RANKS.items():
        x0, y0 = col * RANK_W, row * RANK_H
        coef, _ = fit_gradient(old[y0:y0 + RANK_H, x0:x0 + RANK_W])
        clear_rect(arr, x0, y0, RANK_W, RANK_H)
        R, size = fit_text(lines, SERIF, RANK_W - 22, RANK_H - 22, 64, strokes=(0, 2, 6), spacing=1.08)
        ox, oy = place(R, x0 + RANK_W / 2.0, y0 + RANK_H / 2.0)
        fill, outline, glow = R["masks"]
        g = np.clip(blur(glow, 2.2) * 1.0, 0, 1)
        over(arr, g, ox, oy, np.array([150, 215, 255], np.float32), 0.75)
        over(arr, outline, ox, oy, np.array([250, 253, 255], np.float32), 0.97)
        over(arr, fill, ox, oy, gradient_rgb(coef, fill.shape, R["ink"]), 0.94)
        report.append("rank r%d c%d %-18s size %2d ink %dx%d" % (row, col, " ".join(lines), size, R["ink_w"], R["ink_h"]))
    # ---- frame: wipe 第 and 番, write "No." where 第 was
    for (x, y, w, h) in FRAME_CLEAR:
        clear_rect(arr, x, y, w, h, (145, 211, 255))
    R, size = fit_text(["No."], SERIF, 66, 40, 46, strokes=(0, 3))
    ox, oy = place(R, NO_CENTRE[0], NO_CENTRE[1])
    fill, outline = R["masks"]
    over(arr, blur(outline, 0.7), ox, oy, SKY, 0.9)
    over(arr, fill, ox, oy, NAVY, 1.0)
    report.append('frame "No." size %d ink %dx%d' % (size, R["ink_w"], R["ink_h"]))
    # ---- digits 0..9 in the ten 64x64 cells
    for i in range(10):
        x0 = DIGIT_X0 + DIGIT_W * i
        clear_rect(arr, x0, DIGIT_Y0, DIGIT_W, DIGIT_H)
        R = render_text([str(i)], SERIF, 70, strokes=(0, 3))
        ox, oy = place(R, x0 + DIGIT_W / 2.0, DIGIT_CY)
        fill, outline = R["masks"]
        over(arr, blur(outline, 0.7), ox, oy, SKY, 0.9)
        over(arr, fill, ox, oy, NAVY, 1.0)
        if R["ink_w"] > DIGIT_W - 6 or R["ink_h"] > DIGIT_H:
            report.append("WARNING digit %d does not fit its cell (%dx%d)" % (i, R["ink_w"], R["ink_h"]))
    report.append("digits 0-9 size 70")
    return report


def do_strip(arr):
    """sp_omikuji_01: one syllable per diamond."""
    report = []
    H, W = arr.shape[:2]
    yy, xx = np.mgrid[0:H, 0:W]
    for (cx, cy), text in zip(DIAMONDS, STRIP_TEXT):
        dist = np.abs(xx - cx) + np.abs(yy - cy)
        inner = dist <= 52
        white = arr[..., :3].min(axis=2) >= 228
        ink = inner & ~white
        ink = uidraw.dilate(ink, 2) & (dist <= 54)
        wh = np.median(arr[inner & white][:, :3], axis=0)
        arr[ink] = [wh[0], wh[1], wh[2], 255]
        R, size = fit_text([text], SCRIPT, 88, 70, 62, min_size=20, strokes=(0,),
                           budget=lambda w, h: (w + h) - 90)
        ox, oy = place(R, cx, cy + 2)
        over(arr, R["masks"][0], ox, oy, STRIP_BLUE, 1.0)
        report.append("strip %-3s size %2d ink %dx%d" % (text, size, R["ink_w"], R["ink_h"]))
    return report


def do_title(arr):
    """sp_omikuji_00: Omikuji (brush-like), sitting on the thin line."""
    keep = arr[LINE_ROWS[0]:LINE_ROWS[1], :].copy()
    uidraw.erase_region(arr, TITLE_ERASE, "auto", thr=40, grow=6)
    R, size = fit_text(["Omikuji"], SCRIPT, TITLE_W, 90, 84, min_size=30, strokes=(0, 3, 8))
    ox, _ = place(R, TITLE_CX, 0)
    oy = TITLE_BOTTOM - R["ink"][3]              # lowest ink (the tail of the j) ends just above the thin line
    fill, outline, glow = R["masks"]
    over(arr, blur(glow, 3.0), ox, oy, np.array([255, 255, 255], np.float32), 0.65)
    over(arr, outline, ox, oy, np.array([255, 255, 255], np.float32), 0.95)
    over(arr, fill, ox, oy, INK, 1.0)
    arr[LINE_ROWS[0]:LINE_ROWS[1], :] = keep          # the original thin line stays continuous, on top
    return ["title Omikuji size %d ink %dx%d" % (size, R["ink_w"], R["ink_h"])]


JOBS = {"sp_omikuji_00": do_title, "sp_omikuji_01": do_strip, "sp_omikuji_03": do_sheet}


# --------------------------------------------------------------------------- commands

def run(ui):
    out = {}
    for key, fn in JOBS.items():
        t = uitex.Tex(uitex.bundle_path(ui, key))
        before = t.decode()
        arr = before.copy()
        rep = fn(arr)
        out[key] = (t, before, arr, rep)
    return out


def previews(ui, results):
    d = os.path.join(ui["log_dir"], "omikuji_preview")
    os.makedirs(d, exist_ok=True)
    crops = {"sp_omikuji_00": (160, 20, 560, 240), "sp_omikuji_01": (30, 80, 200, 640), "sp_omikuji_03": (0, 0, 1088, 464)}
    for key, (t, before, arr, rep) in results.items():
        for nm, bg in (("white", (255, 255, 255)), ("dark", (40, 50, 70))):
            pair = []
            for a in (before, arr):
                im = uidraw.from_array(a)
                b = Image.new("RGBA", im.size, bg + (255,))
                b.alpha_composite(im)
                pair.append(b.convert("RGB").crop(crops[key]))
            w, h = pair[0].size
            horiz = key in ("sp_omikuji_01",)
            sheet = Image.new("RGB", (w * 2 + 6, h) if horiz else (w, h * 2 + 6), (255, 0, 80))
            sheet.paste(pair[0], (0, 0))
            sheet.paste(pair[1], (w + 6, 0) if horiz else (0, h + 6))
            sheet.save(os.path.join(d, "%s_%s.png" % (key, nm)))
    print("preview pictures in", d)


def main():
    uitex.utf8_stdout()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "preview"
    if cmd not in ("preview", "build"):
        raise SystemExit(__doc__)
    ui = uitex.load_config()
    results = run(ui)
    for key, (t, before, arr, rep) in results.items():
        print(key)
        for ln in rep:
            print("   ", ln)
    previews(ui, results)
    if cmd == "preview":
        return
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    outs = {k: uitex.out_path(ui, k) for k in results}
    saved = uitex.backup_existing(ui, outs.values(), stamp)
    if saved:
        print("backed up %d existing file(s) to %s_%s" % (len(saved), ui["backup_dir"], stamp))
    for key, (t, before, arr, rep) in results.items():
        data = t.with_pixels(t.encode(arr))
        dest = outs[key]
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, dest)
        print("wrote", dest)
    problems = uitex.verify(ui)
    if problems:
        raise SystemExit("VERIFY FAILED:\n  " + "\n  ".join(problems))


if __name__ == "__main__":
    main()
