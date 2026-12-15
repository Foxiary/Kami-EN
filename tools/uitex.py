# -*- coding: utf-8 -*-
"""Translate the UI text that is painted INTO textures (buttons, footers, captions...).

The text-only pipeline (BUILD_PATCH) cannot reach it: in this game every menu/footer/caption
that is not a string lives inside a Texture2D, one AssetBundle per picture under
Data/StreamingAssets/TexAB/texture/ui/ (they are only in the RomFS of the XCI, not in
source/Data). This tool pulls those bundles out of the XCI, exports them as PNG, wipes the
Japanese in the places a sheet lists, draws the English there, and writes patched bundles
next to the build output.

    python -I tools/uitex.py extract            XCI -> source/xci_dump (only the picture bundles)
    python -I tools/uitex.py export             bundles -> PNG (source/xci_dump/png/...)
    python -I tools/uitex.py detect NAME        candidate text lines of one texture (to write boxes)
    python -I tools/uitex.py preview            sheet -> before/after crops, nothing written to dist
    python -I tools/uitex.py build              sheet -> dist/romfs/Data/StreamingAssets/TexAB/...
    python -I tools/uitex.py check              re-parse every patched bundle against the original
    python -I tools/uitex.py csv-export / csv-import     edit the English column in a spreadsheet

The sheet is data/ui_images.json (see README, entry BẢN 59). Options come from config.json ->
"ui_images" when present; every key has a default.

What a patched bundle changes: ONLY the bytes of the pixel stream (.resS node) at the place
where the texture already is. Same width, height, format (RGBA32 / RGB24), same byte length;
the serialized file, object table, asset path, CAB names and compression settings are carried
over untouched, so the game loads it exactly like the original. Verified in game (Ryujinx, the
user's screenshots): patched bundles load. Pixel-level rendering of each texture is checked only by
re-decoding, not in game.

A few pictures are not in a TexAB bundle but in the scene file Data/sharedassets0.assets (key
"sharedassets0/tip" in the sheet; see scenetex.py). For those only Data/sharedassets0.assets.resS is
rewritten, in the same size, and only the DXT5 blocks that contain a changed pixel.
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)        # appended, not inserted: stdlib / site-packages always win (python -I)
ROOT = os.path.dirname(HERE)          # project folder: config.json, data\, dist\, source\ live here

import numpy as np                      # noqa: E402
from PIL import Image, ImageDraw        # noqa: E402

import unityfs                          # noqa: E402
import uidraw                           # noqa: E402

TEX_ROOT = "Data/StreamingAssets/TexAB/texture"
FORMATS = {3: ("RGB24", 3), 4: ("RGBA32", 4)}
DEFAULTS = {
    "xci": "",
    "keys": "",
    "dump_dir": "source/xci_dump",
    "sheet": "data/ui_images.json",
    "out_dir": "",                                  # "" -> config.json out_dir (dist/romfs/Data)
    "categories": ["ui"],                           # texture/<category>/ folders to extract
    "backup_dir": "dist_backup_ui_images",
    "log_dir": "logs",
}


def utf8_stdout():
    if getattr(sys.stdout, "encoding", "").lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


# ----------------------------------------------------------------------------- config

def load_config():
    """config.json is read for out_dir and the optional "ui_images" block. .env is never touched."""
    cfg = {}
    p = os.path.join(ROOT, "config.json")
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as fh:
            cfg = json.load(fh)
    ui = dict(DEFAULTS)
    ui.update(cfg.get("ui_images") or {})
    if not ui["out_dir"]:
        ui["out_dir"] = cfg.get("out_dir") or "dist/romfs/Data"

    def path(v):
        return v if os.path.isabs(v) else os.path.join(ROOT, v)

    ui["dump_dir"] = path(ui["dump_dir"])
    ui["sheet"] = path(ui["sheet"])
    ui["out_dir"] = path(ui["out_dir"])
    ui["backup_dir"] = path(ui["backup_dir"])
    ui["log_dir"] = path(ui["log_dir"])
    return ui


def tex_dir(ui, category="ui"):
    return os.path.join(ui["dump_dir"], *(TEX_ROOT + "/" + category).split("/"))


def split_key(key):
    """'title_03' -> ('ui', 'title_03'); 'accessory/adv_02' -> ('accessory', 'adv_02')."""
    if "/" in key:
        cat, _, name = key.partition("/")
        return cat, name
    return "ui", key


def bundle_path(ui, key):
    cat, name = split_key(key)
    if any(x in ("", ".", "..") or ":" in x or "\\" in x for x in (cat, name)) or "/" in name:
        raise SystemExit("bad texture key %r" % key)
    return os.path.join(tex_dir(ui, cat), name)


def is_scene(key):
    """'sharedassets0/tip': a texture inside a scene asset file, not in a TexAB bundle (see scenetex.py)."""
    return split_key(key)[0].startswith("sharedassets")


def scene_assets_path(ui, cat):
    return os.path.join(ui["dump_dir"], "Data", cat + ".assets")


def out_path(ui, key):
    cat, name = split_key(key)
    if is_scene(key):                       # only the .resS changes; the .assets file is left alone
        return os.path.join(ui["out_dir"], cat + ".assets.resS")
    return os.path.join(ui["out_dir"], *"StreamingAssets/TexAB/texture".split("/"), cat, name)


# ----------------------------------------------------------------------------- textures

class Tex:
    """One bundle = one Texture2D. Knows where its pixels are and how to decode/encode them."""

    def __init__(self, path):
        self.path = path
        self.bundle = unityfs.read_bundle(path)
        info = texture_info(path)
        self.__dict__.update(info)
        self.node = next((n for n in self.bundle.nodes if n[0] == self.res_name), None)
        if self.node is None:
            raise SystemExit("%s: pixel stream node %s not found" % (path, self.res_name))
        if self.fmt not in FORMATS:
            raise SystemExit("%s: texture format %d is not RGBA32/RGB24 - not supported" % (path, self.fmt))
        self.bpp = FORMATS[self.fmt][1]
        want = self.w * self.h * self.bpp
        if self.mips != 1 or self.stream_size != want or self.stream_offset + want > len(self.node[2]):
            raise SystemExit("%s: unexpected pixel layout (mips %d, stream %d bytes, want %d)" %
                             (path, self.mips, self.stream_size, want))

    def raw(self):
        o = self.stream_offset
        return self.node[2][o:o + self.stream_size]

    def decode(self):
        """RGBA float array (H,W,4), top-down. Unity stores rows bottom-up."""
        a = np.frombuffer(self.raw(), np.uint8).reshape(self.h, self.w, self.bpp)[::-1]
        if self.bpp == 3:
            a = np.concatenate([a, np.full((self.h, self.w, 1), 255, np.uint8)], axis=2)
        return a.astype(np.float32)

    def encode(self, arr):
        a = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
        if self.bpp == 3:
            a = a[..., :3]
        return np.ascontiguousarray(a[::-1]).tobytes()

    def with_pixels(self, raw):
        if len(raw) != self.stream_size:
            raise SystemExit("internal: new pixel block is %d bytes, original %d" % (len(raw), self.stream_size))
        b = unityfs.Bundle()
        b.__dict__.update(self.bundle.__dict__)
        b.nodes = [list(n) for n in self.bundle.nodes]
        node = next(n for n in b.nodes if n[0] == self.res_name)
        o = self.stream_offset
        node[2] = node[2][:o] + raw + node[2][o + self.stream_size:]
        return unityfs.write_bundle(b)


def load_tex(ui, key):
    """Tex for a bundle texture, scenetex.SceneTex for a scene texture ('sharedassets0/tip')."""
    if is_scene(key):
        import scenetex
        cat, name = split_key(key)
        p = scene_assets_path(ui, cat)
        if not os.path.isfile(p) or not os.path.isfile(p + ".resS"):
            raise SystemExit("%s missing - run `extract` first" % p)
        return scenetex.SceneTex(p, name)
    return Tex(bundle_path(ui, key))


def texture_info(path):
    """Texture2D fields through UnityPy (read only; UnityPy never writes anything here)."""
    import UnityPy
    env = UnityPy.load(path)
    objs = list(env.objects)
    texs = [o for o in objs if o.type.name == "Texture2D"]
    if len(texs) != 1:
        raise SystemExit("%s: expected exactly one Texture2D, found %d" % (path, len(texs)))
    d = texs[0].read()
    sd = d.m_StreamData
    return {"name": d.m_Name, "w": int(d.m_Width), "h": int(d.m_Height), "fmt": int(d.m_TextureFormat),
            "mips": int(d.m_MipCount), "stream_path": sd.path, "stream_offset": int(sd.offset),
            "stream_size": int(sd.size), "res_name": (sd.path or "").split("/")[-1],
            "object_types": sorted((o.path_id, o.type.name) for o in objs)}


def over_gray(img, grey=(128, 128, 128)):
    bg = Image.new("RGBA", img.size, grey + (255,))
    bg.alpha_composite(img.convert("RGBA"))
    return bg.convert("RGB")


# ----------------------------------------------------------------------------- sheet

def load_sheet(ui):
    if not os.path.isfile(ui["sheet"]):
        raise SystemExit("sheet not found: %s" % ui["sheet"])
    with open(ui["sheet"], encoding="utf-8") as fh:
        sheet = json.load(fh)
    sheet.setdefault("defaults", {})
    sheet.setdefault("fonts", {})
    sheet.setdefault("textures", {})
    return sheet


def work_items(sheet, only=None):
    """{texture: [(item id, jobs)]} with one job per box; items without English are skipped."""
    out = {}
    for key, items in sheet["textures"].items():
        if only and key not in only and split_key(key)[1] not in only:
            continue
        jobs = []
        for n, it in enumerate(items):
            en = (it.get("en") or "").strip()
            if not en:
                continue
            opts = dict(sheet["defaults"])
            opts.update({k: v for k, v in it.items() if k not in ("id", "jp", "en", "box", "also", "note")})
            boxes = [it["box"]] + list(it.get("also") or [])
            for i, box in enumerate(boxes):
                jobs.append({"id": it.get("id") or "%s#%d" % (key, n + 1), "idx": i, "box": box, "en": en, "opts": opts,
                             "jp": it.get("jp", "")})
        if jobs:
            out[key] = jobs
    return out


def apply_job(arr, job, fonts):
    """Erase + draw one job on `arr` (in place). Returns a report dict."""
    o = job["opts"]
    x, y, w, h = [int(v) for v in job["box"]]
    pad = int(o.get("pad", 3))
    ebox = o.get("erase") or [x - pad, y - pad, w + 2 * pad, h + 2 * pad]
    info = uidraw.erase_region(arr, ebox, o.get("bg", "auto"), thr=o.get("thr", 24), grow=o.get("grow", 2))
    col = uidraw.sample_color(info)
    color = o.get("color", "auto")
    if color in (None, "auto"):
        if col is None:
            raise SystemExit("%s: no old text found in the box to take a colour from - give \"color\"" % job["id"])
        color = col["fill"]
    outline = o.get("outline", "auto")
    if outline == "auto":
        outline = [int(o.get("halo", 2)), col["edge"]] if col and col["edge"] else None
    elif not outline:
        outline = None
    used, overflow = uidraw.draw_text(
        arr, job["box"], job["en"], color, spec=o.get("font", "gothic_bold"), fonts=fonts,
        align=o.get("align", "left"), valign=o.get("valign", "cap"), size=o.get("size"),
        max_size=o.get("max_size"), min_size=o.get("min_size", 7), outline=outline,
        shadow=o.get("shadow"), ss=int(o.get("ss", 3)), spacing=o.get("spacing", 1.2),
        dx=o.get("dx", 0), dy=o.get("dy", 0), opacity=o.get("opacity", 1.0), bold=o.get("bold", 0.0))
    return {"size": used, "overflow": overflow, "color": color, "outline": outline,
            "erase": [int(v) for v in ebox], "found_ink": col is not None}


def render_texture(tex, jobs, fonts):
    arr = tex.decode()
    reports = []
    for job in jobs:
        reports.append(apply_job(arr, job, fonts))
    return arr, reports


# ----------------------------------------------------------------------------- commands

def cmd_extract(a, ui):
    import fnmatch
    import xcifs
    xci_path = a.xci or ui["xci"]
    if not xci_path:
        hits = []
        for d in (ROOT, os.path.dirname(ROOT)):
            if os.path.isdir(d):
                hits += [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".xci")]
        if len(hits) == 1:
            xci_path = hits[0]
    if not xci_path or not os.path.isfile(xci_path):
        raise SystemExit("XCI not found: put its path in config.json -> ui_images.xci or pass --xci")
    keys = xcifs.load_keys(a.keys or ui["keys"] or xcifs.default_keys())
    xci = xcifs.XCI(xci_path)
    nca, rom = xcifs.find_program_romfs(xci, keys)
    globs = ["%s/%s/*" % (TEX_ROOT, c) for c in ui["categories"]] + (a.match or [])
    globs.append("Data/sharedassets*.assets*")     # scene textures (footer "tip"): small, see scenetex.py
    ents = rom.entries()
    sel = [e for e in ents if any(fnmatch.fnmatchcase(e[0], g) for g in globs)]
    sel = [e for e in sel if not e[0].endswith(".manifest")]
    total = sum(e[2] for e in sel)
    print("%d picture bundles, %.1f MB, from %s" % (len(sel), total / 1e6, os.path.basename(xci_path)))
    os.makedirs(ui["dump_dir"], exist_ok=True)
    done = skipped = 0
    for rel, off, size in sel:
        dest = os.path.join(ui["dump_dir"], *rel.split("/"))
        if os.path.isfile(dest) and os.path.getsize(dest) == size and not a.force:
            skipped += 1
            continue
        _h, bad = rom.extract(rel, off, size, ui["dump_dir"], verify=True)
        if bad:
            raise SystemExit("%s failed the IVFC hash check (%d blocks): wrong keys or damaged XCI" % (rel, bad))
        done += 1
    print("extracted %d (IVFC hashes verified), %d already there -> %s" % (done, skipped, ui["dump_dir"]))


def list_bundles(ui, category="ui"):
    d = tex_dir(ui, category)
    if not os.path.isdir(d):
        raise SystemExit("%s missing - run `extract` first" % d)
    return sorted(f for f in os.listdir(d) if not f.endswith((".manifest", ".part")) and os.path.isfile(os.path.join(d, f)))


def cmd_export(a, ui):
    png_dir = os.path.join(ui["dump_dir"], "png")
    n = 0
    for cat in ui["categories"]:
        os.makedirs(os.path.join(png_dir, cat), exist_ok=True)
        for name in list_bundles(ui, cat):
            if a.only and name not in a.only:
                continue
            t = Tex(os.path.join(tex_dir(ui, cat), name))
            uidraw.from_array(t.decode()).save(os.path.join(png_dir, cat, name + ".png"))
            n += 1
    import glob
    import scenetex
    for ap in sorted(glob.glob(os.path.join(ui["dump_dir"], "Data", "sharedassets*.assets"))):
        asset = os.path.basename(ap)[:-len(".assets")]
        if not os.path.isfile(ap + ".resS"):
            continue
        os.makedirs(os.path.join(png_dir, asset), exist_ok=True)
        for name in scenetex.list_textures(ap):
            if a.only and name not in a.only and asset + "/" + name not in a.only:
                continue
            try:
                t = scenetex.SceneTex(ap, name)
            except SystemExit:                      # other formats are not needed for the sheet
                continue
            uidraw.from_array(t.decode()).save(os.path.join(png_dir, asset, name + ".png"))
            n += 1
    print("%d textures -> %s (boxes in the sheet use these PNGs' pixels, top-left origin)" % (n, png_dir))


def cmd_detect(a, ui):
    key = a.name
    t = load_tex(ui, key)
    img = uidraw.from_array(t.decode())
    roi = [int(v) for v in a.roi.split(",")] if a.roi else None
    lines = uidraw.detect_lines(img, roi, thr=a.thr, gap=a.gap, neutral=a.neutral)
    print("%s %dx%d: %d candidate lines" % (key, t.w, t.h, len(lines)))
    vis = over_gray(img, (255, 255, 255)) if a.white else over_gray(img)
    d = ImageDraw.Draw(vis)
    for i, ln in enumerate(lines):
        x, y, w, h = ln["box"]
        d.rectangle([x - 1, y - 1, x + w, y + h], outline=(255, 0, 80))
        d.text((x, max(0, y - 11)), str(i), fill=(255, 0, 80))
        print("%3d  %s" % (i, json.dumps(ln["box"])))
    os.makedirs(os.path.join(ui["log_dir"], "ui_detect"), exist_ok=True)
    p = os.path.join(ui["log_dir"], "ui_detect", split_key(key)[1] + ".png")
    if roi:
        x0, y0, x1, y1 = uidraw.clip_box(roi, (t.w, t.h), pad=12)
        vis = vis.crop((x0, y0, x1, y1))
    vis.save(p)
    print("annotated image:", p)


def crop_pair(before, after, box, pad=10, zoom=2):
    x, y, w, h = box
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(before.width, x + w + pad), min(before.height, y + h + pad)
    a = before.crop((x0, y0, x1, y1))
    b = after.crop((x0, y0, x1, y1))
    pair = Image.new("RGB", (a.width, a.height * 2 + 2), (255, 0, 80))
    pair.paste(a, (0, 0))
    pair.paste(b, (0, a.height + 2))
    return pair.resize((pair.width * zoom, pair.height * zoom), Image.NEAREST if zoom > 2 else Image.LANCZOS)


def run_sheet(a, ui, write):
    sheet = load_sheet(ui)
    work = work_items(sheet, a.only)
    if not work:
        raise SystemExit("no sheet item has English text yet (fill \"en\" in %s)" % os.path.basename(ui["sheet"]))
    results = {}
    log = []
    prev_dir = os.path.join(ui["log_dir"], "ui_preview")
    os.makedirs(prev_dir, exist_ok=True)
    for key, jobs in work.items():
        t = load_tex(ui, key)
        before = t.decode()
        arr, reports = render_texture(t, jobs, sheet["fonts"])
        results[key] = (t, before, arr, jobs, reports)
        img_b, img_a = over_gray(uidraw.from_array(before)), over_gray(uidraw.from_array(arr))
        crops = [crop_pair(img_b, img_a, j["box"]) for j in jobs]
        if crops:
            Wd = max(c.width for c in crops)
            sheet_img = Image.new("RGB", (Wd, sum(c.height + 6 for c in crops)), (40, 40, 40))
            yy = 0
            for c in crops:
                sheet_img.paste(c, (0, yy))
                yy += c.height + 6
            sheet_img.save(os.path.join(prev_dir, split_key(key)[1] + ".png"))
        for j, r in zip(jobs, reports):
            small = r["size"] < 0.62 * j["box"][3] and not j["opts"].get("size")
            flag = []
            if r["overflow"]:
                flag.append("OVERFLOWS the box")
            if small:
                flag.append("small (%.1f px in a %d px box): shorten the English" % (r["size"], j["box"][3]))
            log.append("%-34s %-5s %-40s %5.1fpx %s" % (key, j["id"] if j["idx"] == 0 else "  +%d" % j["idx"],
                                                          j["en"][:40], r["size"], "; ".join(flag)))
    return results, log


def cmd_preview(a, ui):
    results, log = run_sheet(a, ui, False)
    n = sum(len(v[3]) for v in results.values())
    print("\n".join(log))
    print("\n%d text boxes in %d textures; before/after crops in %s" % (n, len(results), os.path.join(ui["log_dir"], "ui_preview")))


def backup_existing(ui, paths, stamp):
    done = []
    for p in paths:
        if os.path.isfile(p):
            rel = os.path.relpath(p, ui["out_dir"])
            dest = os.path.join(ui["backup_dir"] + "_" + stamp, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copy2(p, dest)
            done.append(dest)
    return done


def cmd_build(a, ui):
    results, log = run_sheet(a, ui, True)
    print("\n".join(log))
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    outs = {k: out_path(ui, k) for k in results}
    if a.dry_run:
        print("\n--dry-run: nothing written (%d bundles would be)" % len(outs))
        return
    saved = backup_existing(ui, outs.values(), stamp)
    if saved:
        print("\nbacked up %d existing output file(s) to %s_%s" % (len(saved), ui["backup_dir"], stamp))
    scene = {}                                  # .resS path -> bytes being assembled (several textures can share one)
    for key, (t, before, arr, jobs, reports) in results.items():
        dest = outs[key]
        if is_scene(key):
            buf = scene.setdefault(dest, bytearray(t.res))
            raw = t.patched_stream(arr)
            buf[t.stream_offset:t.stream_offset + t.stream_size] = raw
            print("  %-28s %d DXT5 blocks re-encoded, the rest byte-identical" % (key, t.blocks_rewritten))
            continue
        data = t.with_pixels(t.encode(arr))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, dest)
    for dest, buf in scene.items():
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(bytes(buf))
        os.replace(tmp, dest)
    nb = len(outs) - sum(1 for k in outs if is_scene(k))
    print("\nwrote %d patched bundles -> %s" % (nb, os.path.join(ui["out_dir"], "StreamingAssets", "TexAB", "texture")))
    if scene:
        print("wrote %d scene resource file(s) -> %s" % (len(scene), ui["out_dir"]))
    problems = verify(ui, results)
    rep = os.path.join(ui["log_dir"], "ui_images_report.txt")
    os.makedirs(ui["log_dir"], exist_ok=True)
    with open(rep, "w", encoding="utf-8") as fh:
        fh.write("ui_images build %s\n\n" % datetime.datetime.now().isoformat(timespec="seconds"))
        fh.write("\n".join(log) + "\n\nverification:\n" + ("\n".join(problems) if problems else "all checks passed") + "\n")
    print("report:", rep)
    if problems:
        raise SystemExit("VERIFY FAILED:\n  " + "\n  ".join(problems))


def verify_scene(ui, asset, results=None):
    """Compare a patched <asset>.assets.resS with the original one. -> (problems, textures checked)."""
    import scenetex
    problems, checked = [], 0
    ap = scene_assets_path(ui, asset)
    newp = os.path.join(ui["out_dir"], asset + ".assets.resS")
    if not os.path.isfile(newp):
        return ["%s: patched .resS missing" % asset], 0
    old_res = open(ap + ".resS", "rb").read()
    new_res = open(newp, "rb").read()
    if len(old_res) != len(new_res):
        return ["%s.assets.resS: size changed (%d -> %d)" % (asset, len(old_res), len(new_res))], 0
    diff_at = np.nonzero(np.frombuffer(old_res, np.uint8) != np.frombuffer(new_res, np.uint8))[0]
    if diff_at.size == 0:
        return ["%s.assets.resS: identical to the original (nothing changed)" % asset], 0
    wanted = {split_key(k)[1] for k in (results or {}) if is_scene(k) and split_key(k)[0] == asset}
    covered = np.zeros(len(old_res), bool)
    for name in scenetex.list_textures(ap):
        try:
            o = scenetex.SceneTex(ap, name)
        except SystemExit:
            continue                            # a format we cannot edit: its bytes must simply not differ
        lo, hi = o.stream_offset, o.stream_offset + o.stream_size
        hit = bool(((diff_at >= lo) & (diff_at < hi)).any())
        if not hit and name not in wanted:
            continue
        covered[lo:hi] = True
        tag = "%s/%s" % (asset, name)
        try:
            n = scenetex.SceneTex(ap, name, res_path=newp)
            for attr in ("name", "w", "h", "fmt", "mips", "stream_offset", "stream_size", "res_name", "swizzled"):
                if getattr(o, attr) != getattr(n, attr):
                    problems.append("%s: texture field %s changed" % (tag, attr))
            theirs = scenetex.unitypy_pixels(ap, new_res, name)
            if not np.array_equal(theirs, n.decode()):
                problems.append("%s: UnityPy decodes different pixels than the tool wrote" % tag)
            diff = np.any(o.decode() != n.decode(), axis=2)
            if results and name in wanted:
                allowed = np.zeros_like(diff)
                for key, (_t, _b, _a, jobs, reports) in results.items():
                    if not (is_scene(key) and split_key(key) == (asset, name)):
                        continue
                    for j, r in zip(jobs, reports):
                        for box in (r["erase"], j["box"]):
                            x0, y0, x1, y1 = uidraw.clip_box(box, (n.w, n.h), pad=64)
                            allowed[y0:y1, x0:x1] = True
                stray = int((diff & ~allowed).sum())
                if stray:
                    problems.append("%s: %d pixels changed outside the listed boxes" % (tag, stray))
            changed = int(diff.sum())
            if changed == 0:
                problems.append("%s: nothing changed (file identical to original pixels)" % tag)
            checked += 1
            print("  ok  %-28s %4dx%-4d %-6s stream %9d B  %6d px changed" % (tag, n.w, n.h, "DXT5", n.stream_size, changed))
        except SystemExit as e:
            problems.append("%s: %s" % (tag, e))
        except Exception as e:             # noqa: BLE001 - report, do not hide
            problems.append("%s: %s: %s" % (tag, type(e).__name__, e))
    stray_bytes = int((~covered[diff_at]).sum())
    if stray_bytes:
        problems.append("%s.assets.resS: %d bytes changed outside the checked textures" % (asset, stray_bytes))
    return problems, checked


def verify(ui, results=None):
    """Re-parse every patched bundle in out_dir and compare it with its original. -> problems."""
    import glob
    import UnityPy
    base = os.path.join(ui["out_dir"], "StreamingAssets", "TexAB", "texture")
    keys = list(results) if results else []
    scene_assets = sorted({split_key(k)[0] for k in keys if is_scene(k)})
    keys = [k for k in keys if not is_scene(k)]
    if not results:
        for cat in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            for f in sorted(os.listdir(os.path.join(base, cat))):
                if not f.endswith((".tmp", ".manifest")):
                    keys.append(cat + "/" + f)
        scene_assets = sorted(os.path.basename(p)[:-len(".assets.resS")]
                              for p in glob.glob(os.path.join(ui["out_dir"], "sharedassets*.assets.resS")))
    problems = []
    checked = 0
    for asset in scene_assets:
        pr, n = verify_scene(ui, asset, results)
        problems += pr
        checked += n
    for key in keys:
        cat, name = split_key(key)
        new_p, old_p = out_path(ui, key), bundle_path(ui, key)
        if not os.path.isfile(new_p):
            problems.append("%s: patched bundle missing" % key)
            continue
        try:
            o, n = Tex(old_p), Tex(new_p)
            tag = key
            # 1. structure
            if o.object_types != n.object_types:
                problems.append("%s: object table changed" % tag)
            for attr in ("name", "w", "h", "fmt", "mips", "stream_path", "stream_offset", "stream_size", "res_name"):
                if getattr(o, attr) != getattr(n, attr):
                    problems.append("%s: texture field %s changed (%r -> %r)" % (tag, attr, getattr(o, attr), getattr(n, attr)))
            if (o.bundle.version, o.bundle.player, o.bundle.engine, o.bundle.flags) != \
                    (n.bundle.version, n.bundle.player, n.bundle.engine, n.bundle.flags):
                problems.append("%s: bundle header/flags changed" % tag)
            on, nn = [(x[0], x[1], len(x[2])) for x in o.bundle.nodes], [(x[0], x[1], len(x[2])) for x in n.bundle.nodes]
            if on != nn:
                problems.append("%s: node list/sizes changed" % tag)
            for x, y in zip(o.bundle.nodes, n.bundle.nodes):
                if x[0] != o.res_name and x[2] != y[2]:
                    problems.append("%s: node %s is not byte-identical" % (tag, x[0]))
            # 2. independent decode through UnityPy must equal our own decode
            d = UnityPy.load(new_p)
            tex = [obj for obj in d.objects if obj.type.name == "Texture2D"][0].read()
            theirs = np.asarray(tex.image.convert("RGBA"), dtype=np.float32)
            if theirs.shape[:2] != (n.h, n.w) or not np.array_equal(theirs, n.decode()):
                problems.append("%s: UnityPy decodes different pixels than the tool wrote" % tag)
            # 3. only the listed regions changed
            diff = np.any(o.decode() != n.decode(), axis=2)
            if results and key in results:
                allowed = np.zeros_like(diff)
                for j, r in zip(results[key][3], results[key][4]):
                    x0, y0, x1, y1 = uidraw.clip_box(r["erase"], (n.w, n.h), pad=64)
                    allowed[y0:y1, x0:x1] = True
                    bx0, by0, bx1, by1 = uidraw.clip_box(j["box"], (n.w, n.h), pad=64)
                    allowed[by0:by1, bx0:bx1] = True
                stray = int((diff & ~allowed).sum())
                if stray:
                    problems.append("%s: %d pixels changed outside the listed boxes" % (tag, stray))
            changed = int(diff.sum())
            if changed == 0:
                problems.append("%s: nothing changed (file identical to original pixels)" % tag)
            checked += 1
            print("  ok  %-28s %4dx%-4d %-6s stream %9d B  %6d px changed" % (key, n.w, n.h, FORMATS[n.fmt][0], n.stream_size, changed))
        except SystemExit as e:
            problems.append("%s: %s" % (key, e))
        except Exception as e:             # noqa: BLE001 - report, do not hide
            problems.append("%s: %s: %s" % (key, type(e).__name__, e))
    print("verified %d patched bundles: %s" % (checked, "OK" if not problems else "%d problem(s)" % len(problems)))
    return problems


def cmd_check(a, ui):
    problems = verify(ui)
    if problems:
        raise SystemExit("CHECK FAILED:\n  " + "\n  ".join(problems))
    # untouched bundles in the dump must still be present and parse (the build never edits them)
    print("check passed")


def cmd_csv_export(a, ui):
    sheet = load_sheet(ui)
    p = os.path.splitext(ui["sheet"])[0] + ".csv"
    with open(p, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["texture", "id", "box", "jp", "en", "note"])
        for key, items in sheet["textures"].items():
            for n, it in enumerate(items):
                w.writerow([key, it.get("id") or "%s#%d" % (key, n + 1), json.dumps(it["box"]), it.get("jp", ""),
                            it.get("en", ""), it.get("note", "")])
    print("wrote", p)


def cmd_csv_import(a, ui):
    p = a.file or os.path.splitext(ui["sheet"])[0] + ".csv"
    with open(ui["sheet"], encoding="utf-8") as fh:
        sheet = json.load(fh)
    new = {}
    with open(p, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            new[(row["texture"], row["id"])] = row["en"]
    n = 0
    for key, items in sheet["textures"].items():
        for i, it in enumerate(items):
            rid = it.get("id") or "%s#%d" % (key, i + 1)
            if (key, rid) in new and new[(key, rid)] != it.get("en", ""):
                it["en"] = new[(key, rid)]
                n += 1
    shutil.copy2(ui["sheet"], ui["sheet"] + ".bak")
    with open(ui["sheet"], "w", encoding="utf-8") as fh:
        json.dump(sheet, fh, ensure_ascii=False, indent=1)
    print("%d English cells updated in %s (previous copy: .bak)" % (n, os.path.basename(ui["sheet"])))


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("extract", help="XCI -> source/xci_dump (picture bundles only)")
    p.add_argument("--xci")
    p.add_argument("--keys")
    p.add_argument("--match", action="append", help="extra RomFS glob to extract")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("export", help="bundles -> PNG")
    p.add_argument("--only", nargs="*")
    p = sub.add_parser("detect", help="candidate text lines of one texture")
    p.add_argument("name")
    p.add_argument("--roi")
    p.add_argument("--thr", type=float, default=40)
    p.add_argument("--gap", type=int, default=9)
    p.add_argument("--white", action="store_true", help="composite over white instead of grey")
    p.add_argument("--neutral", action="store_true", help="only grey/black ink (skips coloured icons)")
    for name in ("preview", "build"):
        p = sub.add_parser(name)
        p.add_argument("--only", nargs="*", help="texture names to process")
        if name == "build":
            p.add_argument("--dry-run", action="store_true")
    sub.add_parser("check", help="re-parse the patched bundles against the originals")
    sub.add_parser("csv-export")
    p = sub.add_parser("csv-import")
    p.add_argument("file", nargs="?")
    a = ap.parse_args()
    ui = load_config()
    {"extract": cmd_extract, "export": cmd_export, "detect": cmd_detect, "preview": cmd_preview,
     "build": cmd_build, "check": cmd_check, "csv-export": cmd_csv_export,
     "csv-import": cmd_csv_import}[a.cmd](a, ui)


if __name__ == "__main__":
    main()
