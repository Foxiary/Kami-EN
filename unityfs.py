# -*- coding: utf-8 -*-
"""Minimal UnityFS (AssetBundle) reader/writer used by the UI-image tool.

Why not just UnityPy's save(): that rewrites the serialized file inside the bundle
(8-byte instead of Unity's 16-byte object alignment, new CAB name), so every object
changes. Here a bundle is treated as a list of opaque nodes; the tool replaces the
bytes of ONE node (the .resS that holds the pixels) with a block of the same length
and everything else - serialized file, CAB names, node order, header strings,
format version, compression flags, block size - is carried over unchanged.

Layout (format 7, Unity 2019.4):

    "UnityFS\\0"  u32be version  cstr player  cstr engine
    i64be total size   u32be blockinfo compressed size   u32be blockinfo size   u32be flags
    <pad to 16>
    blockinfo (compressed with flags & 0x3F): 16-byte hash, i32 nblocks,
        [u32 usize, u32 csize, u16 flags] * n, i32 nnodes, [i64 off, i64 size, u32 flags, cstr name] * n
    data blocks, each compressed with its own flags & 0x3F

All integers are big-endian. Compression 2 and 3 are both LZ4 block format (3 = the
high-compression encoder, which Unity uses and which decodes identically).
"""
import struct

import lz4.block


class Bundle:
    def __init__(self):
        self.signature = "UnityFS"
        self.version = 7
        self.player = ""
        self.engine = ""
        self.flags = 0x43
        self.aligned = True
        self.block_size = 0x20000
        self.block_flags = 0x3
        self.nodes = []          # [[name, flags, bytes]]


def _cstr(d, pos):
    e = d.index(b"\0", pos)
    return d[pos:e].decode("utf-8"), e + 1


def _decompress(data, usize, flags):
    kind = flags & 0x3F
    if kind == 0:
        return bytes(data)
    if kind in (2, 3):
        return lz4.block.decompress(bytes(data), uncompressed_size=usize)
    raise ValueError("compression type %d is not supported (only none/LZ4/LZ4HC)" % kind)


def _compress(data, kind):
    if kind == 0:
        return bytes(data)
    if kind in (2, 3):
        return lz4.block.compress(bytes(data), mode="high_compression", compression=12, store_size=False)
    raise ValueError("compression type %d is not supported" % kind)


def read_bundle(path):
    with open(path, "rb") as fh:
        d = fh.read()
    if d[:7] != b"UnityFS":
        raise ValueError("%s is not a UnityFS bundle (%r)" % (path, d[:8]))
    b = Bundle()
    pos = 8
    b.version = struct.unpack_from(">I", d, pos)[0]
    pos += 4
    b.player, pos = _cstr(d, pos)
    b.engine, pos = _cstr(d, pos)
    total, csize, usize, flags = struct.unpack_from(">qIII", d, pos)
    pos += 20
    if total != len(d):
        raise ValueError("bundle size field %d != file size %d" % (total, len(d)))
    b.flags = flags
    if flags & 0x80:
        raise ValueError("block info at the end of the file is not supported")
    if flags & 0x100:
        raise ValueError("encrypted bundles are not supported")
    b.aligned = b.version >= 7
    if b.aligned:
        pos = (pos + 15) & ~15
    info = _decompress(d[pos:pos + csize], usize, flags)
    pos += csize
    if flags & 0x200:
        pos = (pos + 15) & ~15
    n = struct.unpack_from(">i", info, 16)[0]
    blocks, o = [], 20
    for _ in range(n):
        blocks.append(struct.unpack_from(">IIH", info, o))
        o += 10
    nn = struct.unpack_from(">i", info, o)[0]
    o += 4
    entries = []
    for _ in range(nn):
        off, size, nflags = struct.unpack_from(">qqI", info, o)
        o += 20
        e = info.index(b"\0", o)
        entries.append((info[o:e].decode("utf-8"), off, size, nflags))
        o = e + 1
    out = bytearray()
    for usz, csz, bflags in blocks:
        out += _decompress(d[pos:pos + csz], usz, bflags)
        pos += csz
    if blocks:
        b.block_size = max(u for u, _c, _f in blocks)
        b.block_flags = blocks[0][2]
    for name, off, size, nflags in entries:
        if off + size > len(out):
            raise ValueError("node %s runs past the data" % name)
        b.nodes.append([name, nflags, bytes(out[off:off + size])])
    return b


def write_bundle(b):
    data = b"".join(n[2] for n in b.nodes)
    blocks, parts = [], []
    for i in range(0, len(data), b.block_size):
        chunk = data[i:i + b.block_size]
        kind = b.block_flags & 0x3F
        comp = _compress(chunk, kind)
        flags = b.block_flags
        if len(comp) >= len(chunk):                # Unity stores incompressible blocks raw
            comp, flags = chunk, b.block_flags & ~0x3F
        blocks.append((len(chunk), len(comp), flags))
        parts.append(comp)
    info = bytearray(16)
    info += struct.pack(">i", len(blocks))
    for u, c, f in blocks:
        info += struct.pack(">IIH", u, c, f)
    info += struct.pack(">i", len(b.nodes))
    off = 0
    for name, nflags, blob in b.nodes:
        info += struct.pack(">qqI", off, len(blob), nflags) + name.encode("utf-8") + b"\0"
        off += len(blob)
    cinfo = _compress(info, b.flags & 0x3F)
    head = bytearray(b.signature.encode() + b"\0")
    head += struct.pack(">I", b.version)
    head += b.player.encode() + b"\0" + b.engine.encode() + b"\0"
    size_pos = len(head)
    head += struct.pack(">qIII", 0, len(cinfo), len(info), b.flags)
    if b.aligned:
        head += b"\0" * (-len(head) % 16)
    body = bytes(head) + cinfo
    if b.flags & 0x200:
        body += b"\0" * (-len(body) % 16)
    body += b"".join(parts)
    out = bytearray(body)
    struct.pack_into(">q", out, size_pos, len(out))
    return bytes(out)
