"""Tìm chữ UI tiếng Nhật trong level0 (scene Unity). Chuỗi UTF-8 có độ dài đứng trước (int32)
nằm trong object MonoBehaviour (class 114). Tên GameObject (class 1) bỏ qua vì không hiện trong game."""
import re, struct
JP = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')


def find_ui(level0_path):
    from serialized import SerializedFile
    s = SerializedFile(level0_path)
    out = []
    for pid in sorted(s.objs):
        if s.class_id(pid) != 114:
            continue
        r = s.raw(pid)
        i = 0
        while i + 4 <= len(r):
            L = struct.unpack_from('<i', r, i)[0]
            if 1 <= L <= 400 and i + 4 + L <= len(r):
                try:
                    t = r[i + 4:i + 4 + L].decode('utf-8')
                except UnicodeDecodeError:
                    t = None
                if t and JP.search(t) and all(ch.isprintable() or ch in '　' for ch in t):
                    out.append((pid, i, t))
                    i += 4 + L
                    continue
            i += 1
    return out


def replace_ui(level0_path, replacements, out_path):
    """replacements: {(pid, offset): bản dịch}.
    Chuỗi trong object được đệm 0-3 byte để căn 4 byte. Thay cả trường (độ dài + chữ + đệm)
    rồi đệm lại theo quy tắc căn 4 byte, để các trường sau không bị lệch."""
    from serialized import SerializedFile
    s = SerializedFile(level0_path)
    by_obj = {}
    for (pid, off), new in replacements.items():
        by_obj.setdefault(pid, []).append((off, new))
    repl = {}
    for pid, items in by_obj.items():
        r = bytearray(s.raw(pid))
        for off, new in sorted(items, reverse=True):      # từ cuối lên để không lệch offset
            L = struct.unpack_from('<i', r, off)[0]
            old_field = 4 + L + ((-L) % 4)                 # trường gốc gồm cả phần đệm
            b = new.encode('utf-8')
            field = struct.pack('<i', len(b)) + b + bytes((-len(b)) % 4)
            r[off:off + old_field] = field
        repl[pid] = bytes(r)
    open(out_path, 'wb').write(s.rebuild(repl))
