"""Minimal reader/writer for Unity SerializedFile v22 (Unity 2022, little-endian metadata,
no type tree - the normal case for release builds). Lets us replace the raw bytes of
individual objects and rebuild the whole .assets file without UnityPy."""
import struct


class SerializedFile:
    def __init__(self, path):
        self.path = path
        d = self.d = open(path, 'rb').read()
        version = struct.unpack('>I', d[8:12])[0]
        if version < 22:
            raise ValueError('only SerializedFile v22+ is supported (got %d)' % version)
        self.file_size = struct.unpack('>Q', d[24:32])[0]
        self.data_off = struct.unpack('>Q', d[32:40])[0]
        p = 48
        e = d.index(b'\0', p)
        self.unity = d[p:e].decode()
        p = e + 1
        self.platform = struct.unpack('<I', d[p:p + 4])[0]
        p += 4
        if d[p]:
            raise NotImplementedError('type tree present - not supported by this tool')
        p += 1
        n = struct.unpack('<i', d[p:p + 4])[0]
        p += 4
        self.types = []                      # class id per type index
        for _ in range(n):
            cid = struct.unpack('<i', d[p:p + 4])[0]
            p += 4 + 1 + 2                   # class id, is_stripped, script type index
            if cid == 114:
                p += 16                      # script hash
            p += 16                          # type hash
            self.types.append(cid)
        cnt = struct.unpack('<i', d[p:p + 4])[0]
        p += 4
        self.objs = {}                       # path_id -> [byte_start, size, type_idx, table_pos]
        for _ in range(cnt):
            p = (p + 3) & ~3
            pid, bs, sz, tid = struct.unpack('<qqIi', d[p:p + 24])
            self.objs[pid] = [bs, sz, tid, p]
            p += 24
        starts = [v[0] for v in self.objs.values()]
        self.align = 16 if all(s % 16 == 0 for s in starts) else 8

    def class_id(self, pid):
        return self.types[self.objs[pid][2]]

    def raw(self, pid):
        bs, sz = self.objs[pid][:2]
        return self.d[self.data_off + bs: self.data_off + bs + sz]

    def mono_info(self, pid):
        """(script_file_id, script_path_id, name) of a MonoBehaviour object."""
        r = self.raw(pid)
        sf, sp = struct.unpack_from('<iq', r, 16)
        n = struct.unpack_from('<i', r, 28)[0]
        return sf, sp, r[32:32 + n].decode('utf-8', 'replace')

    def rebuild(self, replacements=None):
        """Return new file bytes with objects in `replacements` ({path_id: bytes}) swapped."""
        replacements = replacements or {}
        d = self.d
        order = sorted(self.objs.items(), key=lambda kv: kv[1][0])
        out = bytearray(d[:self.data_off])
        pos = 0
        for pid, (bs, sz, tid, tp) in order:
            pad = (-pos) % self.align
            out += b'\0' * pad
            pos += pad
            raw = replacements[pid] if pid in replacements else d[self.data_off + bs:self.data_off + bs + sz]
            struct.pack_into('<qqIi', out, tp, pid, pos, len(raw), tid)
            out += raw
            pos += len(raw)
        last_end = max(v[0] + v[1] for v in self.objs.values())
        out += d[self.data_off + last_end:]
        struct.pack_into('>Q', out, 24, len(out))
        return bytes(out)
