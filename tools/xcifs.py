# -*- coding: utf-8 -*-
"""Read a Switch XCI (game card image) and pull files out of its RomFS - no hactool.

    python -I tools/xcifs.py info   <game.xci>
    python -I tools/xcifs.py list   <game.xci> [--match GLOB ...] [--tree]
    python -I tools/xcifs.py romfs  <game.xci> <out dir> --match GLOB [--match GLOB ...] [--verify]

Pure Python on pycryptodome (no extra packages beyond the ones the Kami tools use):

    XCI header ("HEAD") -> root HFS0 at the offset in the header
      root HFS0 : update / normal / secure / logo      (each a nested HFS0)
      secure    : *.nca  (Program, Control, Manual, Meta)
    NCA3        : 0xC00-byte header AES-XTS(header_key); key area AES-ECB(key_area_key_*);
                  sections AES-CTR(area key #2)
      section   : PFS0 (ExeFS / logo) or RomFS = IVFC, the last level holds the data

Cartridge NCAs carry no rights id, so no ticket is needed: the key area key
(key_area_key_application_XX from prod.keys, XX = master key revision of the NCA)
opens the section key directly.

ONLY what --match selects is written out. A 10 GB RomFS is never unpacked whole:
the directory tables are read, then each wanted file is decrypted block by block.
`--verify` re-hashes every extracted block against the IVFC hash level that covers
it, so a wrong key or a wrong counter is reported instead of producing plausible
garbage (the two classic traps are the XTS tweak, which is BIG-endian for NCAs, and
the CTR counter, which counts from the offset inside the NCA).

Keys come from prod.keys (default: Ryujinx's, %APPDATA%\\Ryujinx\\system\\prod.keys).
Key VALUES are never printed or written anywhere.

The XCI is treated as untrusted data: it is only read, every size/offset taken from
it is range-checked, and nothing in it is ever executed. Run with `python -I`.
"""
import argparse
import fnmatch
import hashlib
import io
import os
import struct
import sys

HFS0_ROOT_OFFSET_FIELD = 0x130      # u64 offset, u64 header size, in the XCI header
CONTENT = {0: "Program", 1: "Meta", 2: "Control", 3: "Manual", 4: "Data", 5: "PublicData"}
KAEK_KIND = {0: "application", 1: "ocean", 2: "system"}
CHUNK = 1 << 22


def utf8_stdout():
    if getattr(sys.stdout, "encoding", "").lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- keys

def default_keys():
    for base in (os.environ.get("APPDATA", ""), os.path.expanduser("~/.config")):
        p = os.path.join(base, "Ryujinx", "system", "prod.keys")
        if base and os.path.exists(p):
            return p
    p = os.path.expanduser("~/.switch/prod.keys")
    return p if os.path.exists(p) else None


def load_keys(path):
    if not path or not os.path.exists(path):
        raise SystemExit("prod.keys not found - pass --keys <path to prod.keys>")
    keys = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            k, sep, v = line.partition("=")
            if not sep:
                continue
            try:
                keys[k.strip().lower()] = bytes.fromhex(v.strip())
            except ValueError:
                pass
    if "header_key" not in keys:
        raise SystemExit("%s has no header_key" % path)
    return keys


# --------------------------------------------------------------------------- crypto

def _mul_alpha(t):
    carry = 0
    for i in range(16):
        b = t[i]
        t[i] = ((b << 1) & 0xFF) | carry
        carry = b >> 7
    if carry:
        t[0] ^= 0x87


def xts_decrypt(key, data, sector_size=0x200, sector=0):
    """AES-128-XTS with Nintendo's tweak (sector number big-endian)."""
    from Crypto.Cipher import AES
    crypt = AES.new(key[:16], AES.MODE_ECB)
    tweaker = AES.new(key[16:], AES.MODE_ECB)
    out = bytearray()
    for s in range(len(data) // sector_size):
        tweak = bytearray(tweaker.encrypt((sector + s).to_bytes(16, "big")))
        chunk = data[s * sector_size:(s + 1) * sector_size]
        for b in range(0, sector_size, 16):
            blk = bytes(x ^ y for x, y in zip(chunk[b:b + 16], tweak))
            dec = crypt.decrypt(blk)
            out += bytes(x ^ y for x, y in zip(dec, tweak))
            _mul_alpha(tweak)
    return bytes(out)


def ctr_read(f, file_base, nca_base, ctr8, offset, size, key):
    """`size` bytes at `offset` (relative to the section) of an AES-CTR section.

    The counter is the section's 8-byte nonce (reversed) followed by the big-endian
    16-byte block index counted from the START OF THE NCA; the read position is the
    offset in the XCI file. `file_base` / `nca_base` are the section start in each.
    """
    from Crypto.Cipher import AES
    aligned = offset & ~0xF
    pad = offset - aligned
    total = (pad + size + 0xF) & ~0xF
    counter = bytearray(16)
    counter[0:8] = ctr8[::-1]
    counter[8:16] = ((nca_base + aligned) >> 4).to_bytes(8, "big")
    f.seek(file_base + aligned)
    raw = f.read(total)
    if len(raw) != total:
        raise ValueError("short read: the XCI is truncated (wanted %d bytes, got %d)" % (total, len(raw)))
    cipher = AES.new(key, AES.MODE_CTR, nonce=b"", initial_value=bytes(counter))
    return cipher.decrypt(raw)[pad:pad + size]


# --------------------------------------------------------------------------- HFS0 / XCI

def parse_hfs0(f, base, limit=None):
    """[(name, absolute offset, size)] of the HFS0 container that starts at `base`."""
    f.seek(base)
    head = f.read(0x10)
    if head[:4] != b"HFS0":
        raise SystemExit("not an HFS0 container at 0x%X (%r)" % (base, head[:4]))
    n, str_size = struct.unpack_from("<II", head, 4)
    if n > 0x10000 or str_size > 0x100000:
        raise SystemExit("implausible HFS0 header (%d files, %d string bytes)" % (n, str_size))
    f.seek(base)
    blob = f.read(0x10 + n * 0x40 + str_size)
    strtab = blob[0x10 + n * 0x40:]
    data = base + 0x10 + n * 0x40 + str_size
    out = []
    for i in range(n):
        off, size, name_off, _hashed = struct.unpack_from("<QQII", blob, 0x10 + i * 0x40)
        end = strtab.find(b"\0", name_off)
        if end < 0:
            raise SystemExit("HFS0 string table is not terminated")
        name = strtab[name_off:end].decode("utf-8", "replace")
        if limit is not None and data + off + size > limit:
            raise SystemExit("HFS0 entry %s runs past the end of the file" % name)
        out.append((name, data + off, size))
    return out


class XCI:
    def __init__(self, path):
        if not os.path.isfile(path):
            raise SystemExit("not a file: %s" % path)
        self.path = path
        self.size = os.path.getsize(path)
        self.f = open(path, "rb")
        head = self.f.read(0x200)
        if head[0x100:0x104] != b"HEAD":
            raise SystemExit("%s is not an XCI (no HEAD magic at 0x100)" % path)
        root_off, _root_hdr = struct.unpack_from("<QQ", head, HFS0_ROOT_OFFSET_FIELD)
        if not 0x200 <= root_off < self.size:
            raise SystemExit("root HFS0 offset 0x%X is outside the file" % root_off)
        self.partitions = {}
        for name, off, _size in parse_hfs0(self.f, root_off, self.size):
            self.partitions[name] = parse_hfs0(self.f, off, self.size)

    def close(self):
        self.f.close()


class NCA:
    """One NCA inside the XCI: decrypted header, section keys, section readers."""

    def __init__(self, xci, name, offset, size, keys):
        self.xci, self.name, self.offset, self.size = xci, name, offset, size
        xci.f.seek(offset)
        hdr = xts_decrypt(keys["header_key"], xci.f.read(0xC00))
        if hdr[0x200:0x204] not in (b"NCA3", b"NCA2"):
            raise SystemExit("%s: header does not decrypt (%r) - wrong header_key?" % (name, hdr[0x200:0x204]))
        self.hdr = hdr
        self.content_type = hdr[0x205]
        self.title_id = struct.unpack_from("<Q", hdr, 0x210)[0]
        self.rights_id = hdr[0x230:0x240]
        gen = max(hdr[0x206], hdr[0x220])
        self.master_rev = gen - 1 if gen > 0 else 0
        self.area = None
        if any(self.rights_id):
            self.crypto_note = "rights id set: needs a ticket"
        else:
            kind = KAEK_KIND.get(hdr[0x207])
            kname = "key_area_key_%s_%02x" % (kind, self.master_rev)
            if kind is None or kname not in keys:
                raise SystemExit("prod.keys lacks %s (NCA master key revision %d) - "
                                 "the key file is older than this game" % (kname, self.master_rev))
            from Crypto.Cipher import AES
            self.area = AES.new(keys[kname], AES.MODE_ECB).decrypt(hdr[0x300:0x340])
            self.crypto_note = "key area key rev %d" % self.master_rev

    def sections(self):
        """Yield dicts: index, fs_type, hash_type, enc, nca_base, file_base, ctr8, fsh."""
        for i in range(4):
            start, end = struct.unpack_from("<II", self.hdr, 0x240 + i * 0x10)
            if start == end == 0:
                continue
            fsh = self.hdr[0x400 + i * 0x200:0x400 + (i + 1) * 0x200]
            yield {"index": i, "fs_type": fsh[0x02], "hash_type": fsh[0x03], "enc": fsh[0x04],
                   "nca_base": start * 0x200, "length": (end - start) * 0x200,
                   "file_base": self.offset + start * 0x200, "ctr8": fsh[0x140:0x148], "fsh": fsh}

    def section_reader(self, sec):
        """read(offset, size) over the DECRYPTED bytes of the section."""
        f = self.xci.f
        enc = sec["enc"]
        if enc == 1:
            def read(o, s):
                f.seek(sec["file_base"] + o)
                return f.read(s)
        elif enc == 3:
            if self.area is None:
                raise SystemExit("%s: section needs a title key (rights id set); not supported for XCI" % self.name)
            key = self.area[0x20:0x30]

            def read(o, s):
                return ctr_read(f, sec["file_base"], sec["nca_base"], sec["ctr8"], o, s, key)
        else:
            raise SystemExit("%s: section %d uses encryption type %d (not supported)"
                             % (self.name, sec["index"], enc))
        return read


def open_ncas(xci, keys, partition="secure"):
    for name, off, size in xci.partitions[partition]:
        if name.endswith(".nca"):
            yield NCA(xci, name, off, size, keys)


# --------------------------------------------------------------------------- RomFS (IVFC)

class RomFS:
    """The IVFC section of a Program/Data NCA with its file table."""

    def __init__(self, nca, sec):
        fsh = sec["fsh"]
        if fsh[0x08:0x0C] != b"IVFC":
            raise ValueError("section has no IVFC header")
        self.read = nca.section_reader(sec)
        n_levels = struct.unpack_from("<I", fsh, 0x14)[0]
        self.levels = []
        for k in range(max(0, n_levels - 1)):
            off, size, log2, _r = struct.unpack_from("<QQII", fsh, 0x18 + k * 0x18)
            self.levels.append((off, size, log2))
        if not self.levels:
            raise ValueError("IVFC with no levels")
        self.data_off, self.data_size, self.data_log2 = self.levels[-1]
        hdr = self.read(self.data_off, 0x50)
        vals = struct.unpack_from("<10Q", hdr, 0)
        if vals[0] != 0x50:
            raise ValueError("not a RomFS (header size %d)" % vals[0])
        (_h, _dh, _dm, self.dm_off, self.dm_size, _fh, _fm,
         self.fm_off, self.fm_size, self.fdata_off) = vals
        for off, size in ((self.dm_off, self.dm_size), (self.fm_off, self.fm_size)):
            if off + size > self.data_size:
                raise ValueError("RomFS table runs past the data level")
        self.dirs = self.rd(self.dm_off, self.dm_size)
        self.files = self.rd(self.fm_off, self.fm_size)

    def rd(self, o, s):
        """Bytes of the RomFS data level (offset relative to the level)."""
        return self.read(self.data_off + o, s)

    def entries(self):
        """[(relative path, absolute offset in the data level, size)] for every file."""
        out, dirs, files = [], self.dirs, self.files
        seen = set()

        def walk(doff, path, depth=0):
            if doff in seen or depth > 64:
                raise ValueError("RomFS directory table loops")
            seen.add(doff)
            _p, _s, child, first, _h, nlen = struct.unpack_from("<6I", dirs, doff)
            here = path + ("/" + dirs[doff + 0x18:doff + 0x18 + nlen].decode("utf-8", "replace") if nlen else "")
            foff = first
            while foff != 0xFFFFFFFF:
                _fp, sib, d_off, d_size, _fh, fnlen = struct.unpack_from("<IIQQII", files, foff)
                name = files[foff + 0x20:foff + 0x20 + fnlen].decode("utf-8", "replace")
                rel = (here + "/" + name).lstrip("/")
                if self.fdata_off + d_off + d_size > self.data_size:
                    raise ValueError("%s runs past the RomFS data level" % rel)
                out.append((rel, self.fdata_off + d_off, d_size))
                foff = sib
            c = child
            while c != 0xFFFFFFFF:
                walk(c, here, depth + 1)
                c = struct.unpack_from("<I", dirs, c + 4)[0]

        walk(0, "")
        return out

    def hash_block_ok(self, block):
        """Does data-level block `block` match the hash level that covers it?"""
        if len(self.levels) < 2:
            return True
        bs = 1 << self.data_log2
        h_off, h_size, _ = self.levels[-2]
        want = self.read(h_off + block * 0x20, 0x20)
        pos = block * bs
        raw = self.read(self.data_off + pos, min(bs, self.data_size - pos))
        for cand in (raw.ljust(bs, b"\0"), raw):        # padded block first, as the console does
            if hashlib.sha256(cand).digest() == want:
                return True
        return False

    def verify_range(self, off, size):
        """Count hash-level mismatches over [off, off+size) of the data level."""
        bs = 1 << self.data_log2
        bad = 0
        for blk in range(off // bs, (off + size + bs - 1) // bs):
            if not self.hash_block_ok(blk):
                bad += 1
        return bad

    def extract(self, rel, off, size, dest_root, verify=False):
        parts = rel.split("/")
        if any(x in ("", ".", "..") or ":" in x or "\\" in x for x in parts):
            raise SystemExit("refusing RomFS path that could leave the output folder: %r" % rel)
        p = os.path.join(dest_root, *parts)
        root = os.path.abspath(dest_root)
        if os.path.commonpath([root, os.path.abspath(p)]) != root:
            raise SystemExit("refusing RomFS path outside the output folder: %r" % rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".part"
        h = hashlib.sha256()
        with open(tmp, "wb") as w:
            pos = 0
            while pos < size:
                n = min(CHUNK, size - pos)
                blob = self.rd(off + pos, n)
                h.update(blob)
                w.write(blob)
                pos += n
        bad = self.verify_range(off, size) if verify else None
        os.replace(tmp, p)
        return h.hexdigest(), bad


def find_program_romfs(xci, keys, partition="secure"):
    """(NCA, RomFS) of the Program NCA that holds the game's RomFS."""
    for nca in open_ncas(xci, keys, partition):
        if nca.content_type not in (0, 4):
            continue
        for sec in nca.sections():
            if sec["fs_type"] == 0 and sec["hash_type"] == 3 and sec["enc"] in (1, 3):
                try:
                    return nca, RomFS(nca, sec)
                except ValueError:
                    continue
    raise SystemExit("no RomFS found in the %s partition" % partition)


# --------------------------------------------------------------------------- commands

def cmd_info(a):
    keys = load_keys(a.keys)
    xci = XCI(a.xci)
    print("XCI %s  (%.2f GB)" % (os.path.basename(a.xci), xci.size / 1e9))
    for part, items in xci.partitions.items():
        print("  partition %-7s %5d entries, %10.1f MB" % (part, len(items), sum(i[2] for i in items) / 1e6))
    for nca in open_ncas(xci, keys):
        print("  %s  %9.1f MB  %-8s title %016X  %s" % (
            nca.name, nca.size / 1e6, CONTENT.get(nca.content_type, nca.content_type), nca.title_id, nca.crypto_note))
        for sec in nca.sections():
            print("      section %d: %-5s hash %d enc %d  %10.1f MB" % (
                sec["index"], "RomFS" if sec["fs_type"] == 0 else "PFS0", sec["hash_type"], sec["enc"], sec["length"] / 1e6))


def cmd_list(a):
    keys = load_keys(a.keys)
    xci = XCI(a.xci)
    nca, rom = find_program_romfs(xci, keys)
    ents = rom.entries()
    sel = [e for e in ents if not a.match or any(fnmatch.fnmatchcase(e[0], g) for g in a.match)]
    print("RomFS of %s: %d files, %.2f MB; %d selected" % (
        nca.name, len(ents), sum(e[2] for e in ents) / 1e6, len(sel)))
    if a.tree:
        tops = {}
        for rel, _o, size in ents:
            top = rel.split("/")[0] if "/" in rel else "(root)"
            c, s = tops.get(top, (0, 0))
            tops[top] = (c + 1, s + size)
        for k, (c, s) in sorted(tops.items()):
            print("  %-28s %6d files %10.1f MB" % (k, c, s / 1e6))
        return
    for rel, _o, size in sel[:a.show]:
        print("  %12d  %s" % (size, rel))
    if len(sel) > a.show:
        print("  ... %d more (use --show N)" % (len(sel) - a.show))


def cmd_romfs(a):
    if not a.match:
        raise SystemExit("romfs needs at least one --match GLOB (a whole RomFS is 10 GB; refusing)")
    keys = load_keys(a.keys)
    xci = XCI(a.xci)
    nca, rom = find_program_romfs(xci, keys)
    ents = rom.entries()
    sel = [e for e in ents if any(fnmatch.fnmatchcase(e[0], g) for g in a.match)]
    total = sum(e[2] for e in sel)
    print("%d of %d RomFS files selected, %.1f MB -> %s" % (len(sel), len(ents), total / 1e6, a.out))
    os.makedirs(a.out, exist_ok=True)
    problems = 0
    for rel, off, size in sel:
        digest, bad = rom.extract(rel, off, size, a.out, a.verify)
        flag = "" if bad is None else ("  hash OK" if not bad else "  HASH MISMATCH in %d block(s)" % bad)
        problems += 1 if bad else 0
        print("  %12d  %s%s" % (size, rel, flag))
    if problems:
        raise SystemExit("%d file(s) failed the IVFC hash check" % problems)


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("info", "list", "romfs"):
        p = sub.add_parser(name)
        p.add_argument("xci")
        if name == "romfs":
            p.add_argument("out")
            p.add_argument("--verify", action="store_true", help="check every extracted block against the IVFC hash level")
        p.add_argument("--keys", default=default_keys(), help="prod.keys (default: Ryujinx's)")
        if name != "info":
            p.add_argument("--match", action="append", help="glob on the RomFS path, e.g. 'Data/sharedassets*' (repeatable)")
        if name == "list":
            p.add_argument("--tree", action="store_true", help="folder totals instead of file names")
            p.add_argument("--show", type=int, default=80)
    a = ap.parse_args()
    {"info": cmd_info, "list": cmd_list, "romfs": cmd_romfs}[a.cmd](a)


if __name__ == "__main__":
    main()
