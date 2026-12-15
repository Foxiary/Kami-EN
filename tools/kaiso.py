"""Đọc kịch bản .kaiso (TextAsset Unity trong resources.assets, UTF-16LE có BOM).
Mỗi khối thoại: dòng '＠Tên' (tên người nói) rồi các dòng chữ đến '<pb>'.
Dòng '//' là ghi chú, bỏ qua. Dòng bắt đầu bằng '<' là lệnh, bỏ qua (giữ nguyên trong file)."""
import re, struct

SPEAKER = '＠'
PB = '<pb>'
CMD_RE = re.compile(r'^\s*<')
# dòng lệnh bị mất dấu '<' trong file gốc, ví dụ: value name = "..." value = "+3">
CMD_NOTAG_RE = re.compile(r'^[A-Za-z_]+(\s+[A-Za-z_]+)*\s*=\s*"[^"]*"')


def read_textasset(raw):
    """(name, data_bytes, offset_of_data_len) từ bytes của object TextAsset (class 49)."""
    n = struct.unpack_from('<i', raw, 0)[0]
    name = raw[4:4 + n].decode('utf-8', 'replace')
    off = (4 + n + 3) & ~3
    ln = struct.unpack_from('<i', raw, off)[0]
    return name, raw[off + 4:off + 4 + ln], off


def write_textasset(raw, new_data):
    """Thay phần dữ liệu của object TextAsset, giữ nguyên tên. TextAsset (Unity 2022) chỉ gồm
    tên + mảng byte, nên object mới = tên (đệm 4) + độ dài mới + dữ liệu mới (đệm 4)."""
    _, _, off = read_textasset(raw)
    body = struct.pack('<i', len(new_data)) + bytes(new_data)
    body += b'\0' * ((-len(body)) % 4)
    return raw[:off] + body


def is_kaiso(data):
    return data[:2] == b'\xff\xfe' and (SPEAKER.encode('utf-16le') in data or PB.encode('utf-16le') in data)


def parse(text):
    """Trả về danh sách đơn vị thoại: dict(line, end, speaker, lines, idx, pb_suffix).
    idx = chỉ số dòng (0-based trong danh sách dòng của file) của từng dòng chữ;
    pb_suffix = dòng cuối có dính '<pb>' ở đuôi (để build giữ lại)."""
    units = []
    speaker = None
    cur = None

    def flush(end_line):
        nonlocal cur
        if cur and cur['lines']:
            cur['end'] = end_line
            units.append(cur)
        cur = None

    lines = text.split('\r\n')
    for i, raw in enumerate(lines):
        s = raw.strip()
        if not s or s.startswith('//'):
            continue
        if s.startswith(SPEAKER):
            flush(i + 1)
            speaker = s[len(SPEAKER):].strip()
            continue
        if s.startswith(PB) or s.endswith(PB):
            body = s[:-len(PB)] if s.endswith(PB) else ''
            if body and not CMD_RE.match(body):
                cur = cur or {'line': i + 1, 'speaker': speaker or '', 'at': speaker is not None,
                              'lines': [], 'idx': []}
                cur['lines'].append(body); cur['idx'].append(i); cur['pb_suffix'] = True
            flush(i + 1)
            speaker = None
            continue
        _vis = re.sub(r'<[^>]*>', '', s).strip()
        is_tips_text = s.startswith(('<tips', '<wait', '<clear')) and _vis != '' and not _vis.startswith('//')
        if (CMD_RE.match(s) and not is_tips_text) or CMD_NOTAG_RE.match(s):
            continue
        cur = cur or {'line': i + 1, 'speaker': speaker or '', 'at': speaker is not None,
                      'lines': [], 'idx': []}
        cur['lines'].append(s); cur['idx'].append(i)
    flush(len(lines))
    for u in units:
        u.setdefault('pb_suffix', False)
        # loại khung hiển thị: speech = ＠Tên, blank = ＠ + khoảng trắng (thoại không tên),
        # narr = không có dòng ＠ (khung độc thoại toàn màn, các đoạn hiện lần lượt theo <wait key="true">)
        u['kind'] = 'speech' if u['speaker'] else ('blank' if u['at'] else 'narr')
        u['segs'] = segments(u, lines)
    return units


WAIT_RE = re.compile(r'^\s*<wait\b')


def segments(u, lines):
    """Chia một đơn vị thoại thành các ĐOẠN hiện ra lần lượt.
    Hai dòng chữ cách nhau bởi một dòng lệnh (<wait key="true">, <clear ...>, <se ...>) thuộc hai đoạn khác nhau:
    game hiện đoạn đầu, chờ bấm phím rồi mới hiện đoạn sau. Dòng trống (khoảng trắng全角) và chú thích // không tách đoạn.
    Trả về list dict(pos=[vị trí trong u['lines']], wait=[chỉ số dòng <wait> trước đoạn], blanks=số dòng trống trước đoạn)."""
    idx = u['idx']
    segs = [{'pos': [0], 'wait': [], 'blanks': 0}]
    for k in range(1, len(idx)):
        a, b = idx[k - 1], idx[k]
        gap = [lines[j] for j in range(a + 1, b)]
        cmds = [g for g in gap if g.strip().startswith('<')]
        blanks = sum(1 for g in gap if g.strip() == '' and g != '')
        if cmds:
            waits = [a + 1 + n for n, g in enumerate(gap) if WAIT_RE.match(g)]
            segs.append({'pos': [k], 'wait': waits, 'blanks': blanks})
        else:
            segs[-1]['pos'].append(k)
            segs[-1]['blanks'] = segs[-1].get('blanks', 0)
    return segs


SKIP_SCRIPTS = {'LTStart'}          # bảng menu test của game, không phải nội dung chơi


def select(names, variant='both'):
    """Chọn bản kịch bản theo variant.
    both  : giữ tất cả
    plain : giữ bản không có đuôi .kaiso
    kaiso : với 74 cặp trùng, giữ bản .kaiso; kịch bản không có cặp giữ nguyên"""
    names = [n for n in names if n not in SKIP_SCRIPTS]
    if variant == 'both':
        return set(names)
    if variant == 'plain':
        return {n for n in names if not n.endswith('.kaiso')}
    if variant == 'kaiso':
        ks = {n for n in names if n.endswith('.kaiso')}
        return {n for n in names if n.endswith('.kaiso') or n + '.kaiso' not in ks}
    raise ValueError(variant)


def group_units(scripts):
    """Không gộp dòng trùng: mỗi dòng là một hàng và một bản dịch riêng.
    Trả về (units_by_script, first_of) với first_of[uid] = uid."""
    units_by_script, first_of = {}, {}
    for name, text in scripts:
        us = parse(text)
        units_by_script[name] = us
        for u in us:
            uid = f'{name}|{u["line"]}'
            first_of[uid] = uid
    return units_by_script, first_of


def content_groups(scripts):
    """Chỉ để báo cáo (sheet Trung_lap): các dòng có cùng người nói + cùng lời.
    Trả về list (uid_đầu, [uid trùng khác], số_lần)."""
    seen, members = {}, {}
    for name, text in scripts:
        for u in parse(text):
            uid = f'{name}|{u["line"]}'
            key = (u['speaker'], tuple(u['lines']))
            if key in seen:
                members.setdefault(seen[key], []).append(uid)
            else:
                seen[key] = uid
    return [(rep, mem, len(mem) + 1) for rep, mem in members.items()]
