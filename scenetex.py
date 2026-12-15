# -*- coding: utf-8 -*-
"""Textures that live inside a scene's asset file (sharedassets0.assets) instead of an AssetBundle.

uitex.py patches the picture bundles under TexAB/texture/ui. A few pictures are NOT there: they
are referenced straight from the scene (level0 -> sharedassets0.assets) and their pixels sit in
the neighbouring Data/sharedassets0.assets.resS. The Load/Save footer "選択 決定 戻る" (texture
"tip", 1920x64) is one of them.

Format: DXT5 (BC3) in the Nintendo Switch block-linear layout ("swizzled", 2 gobs per block for
'tip'). A scene texture is patched like this:

    1. de-swizzle the original stream and decode it (== what UnityPy shows),
    2. the caller edits the decoded RGBA picture,
    3. only the 4x4 blocks that contain an edited pixel are re-encoded; every other block keeps its
       ORIGINAL 16 bytes, so untouched art is bit-identical (no second lossy generation),
    4. swizzle again and write the same number of bytes at the same offset of the .resS.

Only the .resS is rewritten. sharedassets0.assets (the object table) is not touched at all.
In the game the file is read through the RomFS mod folder: <mod>/romfs/Data/sharedassets0.assets.resS.
"""
import os

import numpy as np

DXT5 = 12
SWITCH = 38


class SceneTex:
    def __init__(self, assets_path, name, res_path=None):
        import UnityPy
        from UnityPy.helpers import TextureSwizzler as sw
        self._sw = sw
        self.assets_path = assets_path
        env = UnityPy.load(assets_path)
        hits = [o for o in env.objects if o.type.name == "Texture2D"]
        hits = [(o, o.read()) for o in hits]
        hits = [(o, d) for o, d in hits if d.m_Name == name]
        if len(hits) != 1:
            raise SystemExit("%s: expected one Texture2D named %r, found %d" % (assets_path, name, len(hits)))
        obj, d = hits[0]
        sd = d.m_StreamData
        self.name = d.m_Name
        self.w, self.h = int(d.m_Width), int(d.m_Height)
        self.fmt, self.mips = int(d.m_TextureFormat), int(d.m_MipCount)
        self.stream_offset, self.stream_size = int(sd.offset), int(sd.size)
        self.res_name = (sd.path or "").split("/")[-1]
        self.asset = os.path.basename(assets_path)
        self.asset = self.asset[:-len(".assets")] if self.asset.endswith(".assets") else self.asset
        self.platform = int(obj.platform)
        self.blob = list(getattr(d, "m_PlatformBlob", None) or [])
        if self.fmt != DXT5:
            raise SystemExit("%s/%s: texture format %d is not DXT5 - not supported" % (self.asset, name, self.fmt))
        if self.mips != 1 or not self.res_name:
            raise SystemExit("%s/%s: expected one mip level in a .resS stream" % (self.asset, name))
        self.res_path = res_path or os.path.join(os.path.dirname(assets_path), self.res_name)
        with open(self.res_path, "rb") as fh:
            self.res = fh.read()
        if self.stream_offset + self.stream_size > len(self.res):
            raise SystemExit("%s: stream runs past the end of %s" % (name, self.res_name))
        self.swizzled = sw.is_switch_swizzled(self.platform, self.blob)
        if self.swizzled:
            self.gobs = sw.get_switch_gobs_per_block(self.blob)
            pw, ph = sw.get_padded_texture_size(self.w, self.h, 4, 4, self.gobs)
            if (pw, ph) != (self.w, self.h):
                raise SystemExit("%s: padded size %dx%d differs from %dx%d - not supported" % (name, pw, ph, self.w, self.h))
        if self.w % 4 or self.h % 4 or self.stream_size != self.w * self.h:     # DXT5: 1 byte per pixel
            raise SystemExit("%s: unexpected DXT5 stream size %d for %dx%d" % (name, self.stream_size, self.w, self.h))
        self._dec = None

    # -- layout helpers
    def raw(self):
        return self.res[self.stream_offset:self.stream_offset + self.stream_size]

    def _linear(self, raw):
        if not self.swizzled:
            return bytes(raw)
        return bytes(self._sw.deswizzle(raw, self.w, self.h, 4, 4, self.gobs))

    def _swizzle(self, lin):
        if not self.swizzled:
            return bytes(lin)
        return bytes(self._sw.swizzle(lin, self.w, self.h, 4, 4, self.gobs))

    # -- pixels
    def decode(self):
        """RGBA float array (H,W,4), top-down (Unity stores DXT rows bottom-up)."""
        import texture2ddecoder
        if self._dec is None:
            bgra = np.frombuffer(texture2ddecoder.decode_bc3(self._linear(self.raw()), self.w, self.h), np.uint8)
            bgra = bgra.reshape(self.h, self.w, 4)
            self._dec = np.ascontiguousarray(bgra[::-1][..., [2, 1, 0, 3]])
        return self._dec.astype(np.float32)

    def patched_stream(self, arr):
        """New stream bytes (same length) for the edited picture `arr`; unchanged 4x4 blocks stay byte-identical."""
        import etcpak
        self.decode()
        new = np.clip(np.rint(arr), 0, 255).astype(np.uint8)
        changed = np.any(new != self._dec, axis=2)[::-1]                 # storage orientation
        bh, bw = self.h // 4, self.w // 4
        blk = changed.reshape(bh, 4, bw, 4).any(axis=(1, 3))
        lin = bytearray(self._linear(self.raw()))
        enc = etcpak.compress_bc3(np.ascontiguousarray(new[::-1]).tobytes(), self.w, self.h)
        if len(enc) != len(lin):
            raise SystemExit("internal: encoder returned %d bytes, expected %d" % (len(enc), len(lin)))
        for by, bx in zip(*np.nonzero(blk)):
            o = (int(by) * bw + int(bx)) * 16
            lin[o:o + 16] = enc[o:o + 16]
        out = self._swizzle(lin)
        if len(out) != self.stream_size:
            raise SystemExit("internal: new pixel block is %d bytes, original %d" % (len(out), self.stream_size))
        self.blocks_rewritten = int(blk.sum())
        return out

    def with_stream(self, raw):
        """Whole .resS with this texture's stream replaced."""
        o = self.stream_offset
        return self.res[:o] + raw + self.res[o + self.stream_size:]


def list_textures(assets_path):
    import UnityPy
    env = UnityPy.load(assets_path)
    return sorted(o.read().m_Name for o in env.objects if o.type.name == "Texture2D")


def unitypy_pixels(assets_path, res_bytes, name):
    """Decode `name` the way UnityPy does, from `assets_path` plus a .resS given as bytes (checks our own decode)."""
    import gc
    import shutil
    import tempfile
    import UnityPy
    # Windows keeps UnityPy's file handles open a little: never fail the check over the temp folder
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
        a = os.path.join(td, os.path.basename(assets_path))
        shutil.copyfile(assets_path, a)
        res_name = os.path.basename(assets_path) + ".resS"
        with open(os.path.join(td, res_name), "wb") as fh:
            fh.write(res_bytes)
        env = UnityPy.load(a)
        d = [o.read() for o in env.objects if o.type.name == "Texture2D" and o.read().m_Name == name][0]
        out = np.asarray(d.image.convert("RGBA"), dtype=np.float32)
        del d, env
        gc.collect()
    return out
