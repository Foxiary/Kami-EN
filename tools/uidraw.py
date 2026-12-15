# -*- coding: utf-8 -*-
"""Pixel work for the UI-image translator: find text, wipe it, draw English over it.

Everything here works on PIL images / numpy arrays and knows nothing about Unity.

  erase    - remove the old Japanese text. `auto` builds an ink mask (grey closing /
             opening against the local background, so dark-on-light AND light-on-dark
             text are both found) and fills it from the surrounding pixels; `box`
             fills the whole box; `fill:#rrggbb` paints a flat colour; `keep` does
             nothing. The fill is a diffusion (Laplace) inpaint, so a vertical
             gradient behind the text stays a gradient.
  draw     - render the English text with a TTF, fitted into the box (shrinks to fit,
             never grows past the box), with optional outline and drop shadow, and
             composite it over the wiped pixels with straight alpha.
  detect   - candidate text lines in a texture, to write the boxes of the sheet.

Boxes are [x, y, w, h] in the PNG's own pixels, top-left origin (what an image viewer
shows), NOT Unity's bottom-left origin.
"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_DIRS = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
             "/System/Library/Fonts", "/Library/Fonts", "/usr/share/fonts/truetype"]
# name -> candidate (file, ttc index); first one that exists wins
DEFAULT_FONTS = {
    "gothic":      [("YuGothM.ttc", 0), ("seguisb.ttf", 0), ("segoeui.ttf", 0), ("arial.ttf", 0)],
    "gothic_bold": [("YuGothB.ttc", 0), ("seguisb.ttf", 0), ("segoeuib.ttf", 0), ("arialbd.ttf", 0)],
    "gothic_light": [("YuGothL.ttc", 0), ("segoeuisl.ttf", 0), ("segoeui.ttf", 0)],
    "ui":          [("segoeui.ttf", 0), ("seguisb.ttf", 0), ("arial.ttf", 0)],
    "ui_semibold": [("seguisb.ttf", 0), ("segoeuib.ttf", 0), ("arialbd.ttf", 0)],
    "serif":       [("georgia.ttf", 0), ("times.ttf", 0), ("cambria.ttc", 0)],
    "tech":        [("bahnschrift.ttf", 0), ("seguisb.ttf", 0), ("arial.ttf", 0)],
}
_font_cache = {}


def find_font_file(name):
    if os.path.isabs(name) and os.path.exists(name):
        return name
    for d in FONT_DIRS + [os.path.dirname(os.path.abspath(__file__)), os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts"),
                                  os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")]:
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def load_font(spec, size, fonts=None):
    """spec: a key of `fonts`/DEFAULT_FONTS, or a TTF/TTC path (optionally 'path#index')."""
    key = (spec, round(size, 2))
    if key in _font_cache:
        return _font_cache[key]
    table = dict(DEFAULT_FONTS)
    for k, v in (fonts or {}).items():
        table[k] = [(x, 0) if isinstance(x, str) else tuple(x) for x in (v if isinstance(v, list) else [v])]
    cands = table.get(spec)
    if cands is None:
        path, _, idx = str(spec).partition("#")
        cands = [(path, int(idx or 0))]
    for fname, index in cands:
        p = find_font_file(fname)
        if p:
            f = ImageFont.truetype(p, max(1, int(round(size))), index=index)
            _font_cache[key] = f
            return f
    raise SystemExit("font %r not found (looked for %s) - give a TTF path in the sheet's \"fonts\"" %
                     (spec, ", ".join(c[0] for c in cands)))


# ------------------------------------------------------------------- arrays

def to_array(img):
    return np.asarray(img.convert("RGBA"), dtype=np.float32)


def from_array(arr):
    return Image.fromarray(np.clip(np.rint(arr), 0, 255).astype(np.uint8), "RGBA")


def luminance(arr):
    return arr[..., 0] * 0.299 + arr[..., 1] * 0.587 + arr[..., 2] * 0.114


def _filter(a, flt):
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L").filter(flt)
    return np.asarray(im, dtype=np.float32)


def ink_strength(arr, k):
    """How far each pixel is from the text-free background estimate (0-255).

    background = grey closing (removes thin DARK strokes) or opening (removes thin
    LIGHT strokes) with a k x k window; the larger deviation wins.
    """
    L = luminance(arr)
    # composite on mid grey so fully transparent pixels do not count as ink
    a = arr[..., 3] / 255.0
    L = L * a + 128.0 * (1.0 - a)
    mx = _filter(L, ImageFilter.MaxFilter(k))
    mn = _filter(L, ImageFilter.MinFilter(k))
    closing = _filter(mx, ImageFilter.MinFilter(k))
    opening = _filter(mn, ImageFilter.MaxFilter(k))
    dark_dev, light_dev = closing - L, L - opening
    return np.maximum(dark_dev, light_dev), L, dark_dev, light_dev


def dilate(mask, r):
    if r <= 0:
        return mask
    im = Image.fromarray((mask * 255).astype(np.uint8), "L").filter(ImageFilter.MaxFilter(2 * r + 1))
    return np.asarray(im) > 127


def dilate_h(mask, r):
    """Horizontal dilation by r pixels (used to join the glyphs of one line)."""
    W = mask.shape[1]
    c = np.cumsum(np.pad(mask.astype(np.int32), ((0, 0), (r + 1, r))), axis=1)
    return (c[:, 2 * r + 1:2 * r + 1 + W] - c[:, 0:W]) > 0


def odd(n):
    n = int(n)
    return n if n % 2 else n + 1


# ------------------------------------------------------------------- inpaint

def inpaint(arr, mask, relax=120):
    """Fill the masked pixels of `arr` (H,W,C float) from the unmasked ones."""
    h, w = mask.shape
    out = arr.copy()
    known = ~mask
    if not known.any():
        return out
    cur = known.copy()
    peel = 0
    while not cur.all() and peel < max(h, w):
        pad_v = np.pad(out * cur[..., None], ((1, 1), (1, 1), (0, 0)))
        pad_c = np.pad(cur.astype(np.float32), ((1, 1), (1, 1)))
        s = np.zeros_like(out)
        c = np.zeros((h, w), np.float32)
        for dy in (0, 1, 2):
            for dx in (0, 1, 2):
                if dy == 1 and dx == 1:
                    continue
                s += pad_v[dy:dy + h, dx:dx + w]
                c += pad_c[dy:dy + h, dx:dx + w]
        new = (~cur) & (c > 0)
        if not new.any():
            break
        out[new] = s[new] / c[new][:, None]
        cur |= new
        peel += 1
    m = mask[..., None]
    for _ in range(relax):
        p = np.pad(out, ((1, 1), (1, 1), (0, 0)), mode="edge")
        avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) * 0.25
        out = np.where(m, avg, out)
    return out


# ------------------------------------------------------------------- erase

def clip_box(box, size, pad=0):
    x, y, w, h = [int(round(v)) for v in box]
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(size[0], x + w + pad), min(size[1], y + h + pad)
    return x0, y0, x1, y1


def erase_region(arr, erase_box, mode="auto", thr=24, grow=2, ctx=8):
    """Wipe the old text inside `erase_box` of `arr` (modified in place).

    The background is rebuilt by diffusion from the pixels just OUTSIDE the box (a vertical
    gradient behind the text stays a gradient). `auto` then replaces only the pixels that
    differ from that estimate by more than `thr` (the strokes and their halo, grown by
    `grow` px), so any texture in the box survives; `box` replaces the whole box;
    `fill:#rrggbb[aa]` paints a flat colour; `keep` does nothing.

    Returns the measurements `sample_color` needs.
    """
    h, w = arr.shape[:2]
    x0, y0, x1, y1 = clip_box(erase_box, (w, h))
    info = {"ink": None}
    if mode == "keep" or x1 <= x0 or y1 <= y0:
        return info
    if mode.startswith("fill"):
        col = mode.partition(":")[2].lstrip("#")
        rgb = [int(col[i:i + 2], 16) for i in (0, 2, 4)] if len(col) >= 6 else [255, 255, 255]
        alpha = int(col[6:8], 16) if len(col) >= 8 else 255
        arr[y0:y1, x0:x1] = [rgb[0], rgb[1], rgb[2], alpha]
        return info
    cx0, cy0, cx1, cy1 = clip_box((x0, y0, x1 - x0, y1 - y0), (w, h), pad=ctx)
    before = arr[cy0:cy1, cx0:cx1].copy()
    mask = np.zeros(before.shape[:2], bool)
    mask[y0 - cy0:y1 - cy0, x0 - cx0:x1 - cx0] = True
    # Work on PREMULTIPLIED colour: the RGB of a transparent pixel is junk and must neither
    # count as "ink" nor leak into the estimate. For an opaque texture this is the plain RGB.
    a_b = before[..., 3] / 255.0
    pm = before.copy()
    pm[..., :3] *= a_b[..., None]
    est_pm = inpaint(pm, mask)
    est_s = inpaint(before, mask)
    a_e = est_pm[..., 3] / 255.0
    est = est_s.copy()
    solid = a_e > 0.03
    est[..., :3] = np.where(solid[..., None], est_pm[..., :3] / np.maximum(a_e, 0.03)[..., None], est_s[..., :3])
    est[..., 3] = est_pm[..., 3]
    est = np.clip(est, 0, 255)
    inner = (slice(y0 - cy0, y1 - cy0), slice(x0 - cx0, x1 - cx0))
    # deviation of the original from the text-free estimate, on composited luminance
    Lb = luminance(before) * a_b + 128.0 * (1 - a_b)
    Le = luminance(est) * a_e + 128.0 * (1 - a_e)
    dev = (Lb - Le)[inner]
    chan = np.abs(pm - est_pm).max(axis=-1)[inner]
    ink = dilate(chan > thr, grow)
    if mode == "box":
        take = np.ones_like(ink)
    else:
        take = ink
    region = arr[y0:y1, x0:x1]
    region[take] = est[inner][take]
    info.update(ink=chan > thr, dev=dev, origin=(x0, y0), thr=thr, before=before[inner])
    return info


def sample_color(info):
    """Colours of the ORIGINAL text: {"fill": rgb, "edge": rgb or None, "dark": bool} or None.

    Text body = the pole (darker / lighter than the background) with the larger total
    deviation; the other pole, when it is a sizeable part, is the halo or outline.
    """
    ink = info.get("ink")
    if ink is None or ink.sum() < 6:
        return None
    dev, rgb = info["dev"], info["before"][..., :3]
    groups = {}
    for name, sign in (("dark", -1), ("light", 1)):
        sel = ink & (dev * sign > info["thr"])
        if sel.sum() >= 6:
            groups[name] = (sel, float(np.percentile(np.abs(dev[sel]), 90)), int(sel.sum()))
    if not groups:
        return None
    main = max(groups, key=lambda k: groups[k][1])
    other = "light" if main == "dark" else "dark"

    def colour(name):
        sel = groups[name][0]
        d = np.abs(dev[sel])
        pick = np.zeros_like(sel)
        pick[sel] = d >= np.percentile(d, 50)
        return tuple(int(v) for v in np.median(rgb[pick], axis=0))

    edge = colour(other) if other in groups and groups[other][2] >= 0.25 * groups[main][2] else None
    return {"fill": colour(main), "edge": edge, "dark": main == "dark"}


# ------------------------------------------------------------------- text

def parse_color(c, default=(255, 255, 255)):
    if c is None:
        return default
    if isinstance(c, (list, tuple)):
        return tuple(int(v) for v in c[:3])
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def render_masks(text, font, ss, stroke, bold, spacing, align):
    """Draw `text` once and return everything needed to place it.

    Returns dict: fill (L image, ss-scaled), edge (L image with the outline, or the fill),
    crop (left, top, right, bottom of the ink in canvas coordinates), base_y (canvas y of
    the first baseline), cap (cap height, canvas px), step (line step, canvas px).
    The canvas origin is a multiple of `ss` so that the baseline lands on a whole output pixel.
    """
    lines = text.split("\n")
    asc, desc = font.getmetrics()
    step = int(round((asc + desc) * spacing))
    ink = []
    for ln in lines:
        l, t, r, b = font.getbbox(ln or " ", anchor="ls")
        ink.append((l, r))
    grow = (stroke + bold) * ss + 2 * ss
    wid = max(r - l for l, r in ink)
    pad = int(grow) + 2 * ss
    W = wid + 2 * pad
    base_y = -(-(pad + asc) // ss) * ss
    H = base_y + step * (len(lines) - 1) + desc + pad + ss
    fill = Image.new("L", (W, H), 0)
    edge = Image.new("L", (W, H), 0)
    df, de = ImageDraw.Draw(fill), ImageDraw.Draw(edge)
    for i, ln in enumerate(lines):
        l, r = ink[i]
        lw = r - l
        if align == "center":
            x = (W - lw) / 2 - l
        elif align == "right":
            x = W - pad - lw - l
        else:
            x = pad - l
        y = base_y + i * step
        df.text((x, y), ln, font=font, fill=255, anchor="ls", stroke_width=int(bold * ss), stroke_fill=255)
        de.text((x, y), ln, font=font, fill=255, anchor="ls", stroke_width=int((stroke + bold) * ss),
                stroke_fill=255)
    box = edge.getbbox()
    if box is None:
        return None
    l, t, r, b = box
    l, t = (l // ss) * ss, (t // ss) * ss
    r, b = -(-r // ss) * ss, -(-b // ss) * ss
    cap = -font.getbbox("H", anchor="ls")[1]
    return {"fill": fill, "edge": edge, "crop": (l, t, r, b), "base_y": base_y, "cap": cap, "step": step,
            "lines": len(lines)}


def _down(m, crop, ss):
    m = m.crop(crop)
    if ss > 1:
        m = m.resize((m.width // ss, m.height // ss), Image.BOX)
    return m


def measure(text, spec, size, fonts, ss, stroke, bold, spacing):
    font = load_font(spec, size * ss, fonts)
    r = render_masks(text, font, ss, stroke, bold, spacing, "left")
    if r is None:
        return None, None
    l, t, rr, b = r["crop"]
    return ((rr - l) / ss, (b - t) / ss), (font, r)


def draw_text(arr, box, text, color, spec="gothic", fonts=None, align="left", valign="cap",
              size=None, max_size=None, min_size=7, outline=None, shadow=None, ss=3,
              spacing=1.2, dx=0, dy=0, opacity=1.0, bold=0.0):
    """Composite `text` into `box` of `arr` (in place). Returns (size_used, overflowed)."""
    x, y, w, h = [float(v) for v in box]
    o_px, o_col = 0, None
    if outline:
        o_px = int(outline[0])
        o_col = parse_color(outline[1] if len(outline) > 1 else "#ffffff")
    if size:
        used = float(size)
    else:
        used = float(max_size or max(8.0, h * 1.1))
        while used > min_size:
            dims, _ = measure(text, spec, used, fonts, ss, o_px, bold, spacing)
            if dims is not None and dims[0] <= w and dims[1] <= h * 1.12:
                break
            used -= 0.5
        used = max(used, float(min_size))
    dims, packed = measure(text, spec, used, fonts, ss, o_px, bold, spacing)
    if packed is None:
        return used, False
    font, r = packed
    fill = _down(r["fill"], r["crop"], ss)
    edge = _down(r["edge"], r["crop"], ss)
    l, t, rr, b = r["crop"]
    ink_w, ink_h = (rr - l) / ss, (b - t) / ss
    cap, step = r["cap"] / ss, r["step"] / ss
    base_off = (r["base_y"] - t) / ss                     # baseline y inside the cropped mask
    if align == "center":
        px = x + (w - ink_w) / 2
    elif align == "right":
        px = x + w - ink_w
    else:
        px = x
    if valign == "ink":
        py = y + (h - ink_h) / 2
    else:                                                   # centre the cap band of the text block
        block = cap + step * (r["lines"] - 1)
        base = y + (h - block) / 2 + cap
        py = base - base_off
    ox, oy = int(round(px + dx)), int(round(py + dy))
    overflow = ink_w > w + 1.5 or ink_h > h * 1.15
    base = from_array(arr)

    def layer(mask, col, mult=1.0):
        lay = Image.new("RGBA", mask.size, tuple(col) + (0,))
        lay.putalpha(mask.point(lambda v: int(v * opacity * mult)))
        return lay

    if shadow:
        sdx, sdy = int(shadow[0]), int(shadow[1])
        scol = parse_color(shadow[2] if len(shadow) > 2 else "#000000")
        sa = float(shadow[3]) if len(shadow) > 3 else 0.5
        blur = float(shadow[4]) if len(shadow) > 4 else 0.0
        sm = edge
        off = 0
        if blur:
            off = int(blur * 3) + 1
            big = Image.new("L", (edge.width + 2 * off, edge.height + 2 * off), 0)
            big.paste(edge, (off, off))
            sm = big.filter(ImageFilter.GaussianBlur(blur))
        base.alpha_composite(layer(sm, scol, sa), (max(0, ox + sdx - off), max(0, oy + sdy - off)))
    if o_px:
        base.alpha_composite(layer(edge, o_col), (max(0, ox), max(0, oy)))
    base.alpha_composite(layer(fill, parse_color(color)), (max(0, ox), max(0, oy)))
    arr[...] = to_array(base)
    return used, overflow


# ------------------------------------------------------------------- detect

def _runs(row):
    d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
    return np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]


def components(mask):
    """Connected components (8-neighbour) of a boolean mask -> list of (x0,y0,x1,y1,pixels)."""
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    boxes = {}
    prev = []
    nid = 0
    for y in range(mask.shape[0]):
        s, e = _runs(mask[y])
        cur = []
        for a, b in zip(s, e):
            nid += 1
            parent[nid] = nid
            for pa, pb, pid in prev:
                if pa < b + 1 and a < pb + 1:
                    ra, rb = find(nid), find(pid)
                    if ra != rb:
                        parent[ra] = rb
            cur.append((a, b, nid))
            boxes[nid] = [a, y, b, y, b - a]
        prev = cur
    merged = {}
    for i, v in boxes.items():
        r = find(i)
        m = merged.get(r)
        if m is None:
            merged[r] = list(v)
        else:
            m[0], m[1] = min(m[0], v[0]), min(m[1], v[1])
            m[2], m[3] = max(m[2], v[2]), max(m[3], v[3])
            m[4] += v[4]
    return [tuple(v) for v in merged.values()]


def detect_lines(img, roi=None, thr=40, gap=9, min_h=7, max_h=60, min_w=14, kernel=9, neutral=False):
    """Candidate text lines: list of dicts {box, h, polarity, bg, ink}."""
    arr = to_array(img)
    H, W = arr.shape[:2]
    x0, y0, x1, y1 = clip_box(roi, (W, H)) if roi else (0, 0, W, H)
    crop = arr[y0:y1, x0:x1]
    strength, L, dark_dev, light_dev = ink_strength(crop, kernel)
    mask = strength > thr
    if neutral:                               # text is grey/black; button icons and labels are coloured
        chroma = crop[..., :3].max(axis=2) - crop[..., :3].min(axis=2)
        mask &= chroma < 70
    if roi:                                   # the filters misbehave on the outermost pixels of a crop
        mask[:3, :] = mask[-3:, :] = False
        mask[:, :3] = mask[:, -3:] = False
    # join glyphs of one line: horizontal gap fill, then 1px vertical
    if gap:
        mask = dilate_h(mask, gap)
    out = []
    for cx0, cy0, cx1, cy1, px in components(mask):
        bw, bh = cx1 - cx0 + 1, cy1 - cy0 + 1
        if bh < min_h or bh > max_h or bw < min_w or px < 12:
            continue
        # tighten to real ink (the gap fill widened it)
        sub = strength[cy0:cy1 + 1, cx0:cx1 + 1] > thr
        ys, xs = np.nonzero(sub)
        if len(xs) == 0:
            continue
        bx0, bx1 = cx0 + xs.min(), cx0 + xs.max()
        by0, by1 = cy0 + ys.min(), cy0 + ys.max()
        patch = crop[by0:by1 + 1, bx0:bx1 + 1]
        lum = L[by0:by1 + 1, bx0:bx1 + 1]
        dark = float(np.median(lum[sub[ys.min():ys.max() + 1, xs.min():xs.max() + 1]])) < float(np.median(lum))
        out.append({"box": [int(x0 + bx0), int(y0 + by0), int(bx1 - bx0 + 1), int(by1 - by0 + 1)],
                    "dark_text": bool(dark),
                    "bg": [int(v) for v in np.median(patch[..., :3].reshape(-1, 3), axis=0)]})
    out.sort(key=lambda d: (d["box"][1] // 12, d["box"][0]))
    return out
