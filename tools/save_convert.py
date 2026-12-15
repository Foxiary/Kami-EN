# -*- coding: utf-8 -*-
"""Đổi con trỏ "đang đọc tới đâu" trong file save cho khớp bản mod hoặc bản gốc (README BẢN 60).

Game lưu vị trí đọc dở của kịch bản dưới dạng 2 x (chỉ số ký tự trong chuỗi script, đã bỏ BOM), tức là một OFFSET
trong file. Bản mod có chữ dài/ngắn khác bản gốc nên cùng một offset rơi vào đoạn thoại khác. Cùng ô save mở bằng
bản gốc và bằng mod sẽ ra hai đoạn thoại khác nhau. Công cụ này tính lại offset bằng bản đồ build ghi ra
(dist\\offset_map.json) và, khi đổi sang mod, thay luôn chữ "Details" của ô save (FileTime) bằng đoạn thoại mới.

    python tools/save_convert.py show    <thư mục save>
    python tools/save_convert.py convert <thư mục save> [--from auto|orig|mod|text|MAP.json] [--to mod|orig|MAP.json] [--apply]
    python tools/save_convert.py selftest

  convert không có --apply chỉ in kế hoạch (dry-run). Có --apply thì sao lưu cả thư mục save vào save_backups\\<giờ>\\
  rồi mới ghi (file save giữ nguyên độ dài, chỉ đổi 4 byte con trỏ). ĐÓNG giả lập (Ryujinx/Eden/yuzu) trước khi --apply.
  --from auto  : nhận ra save đang ở layout nào bằng cách so chữ "Details" với đoạn thoại tại con trỏ.
  --from text  : save tạo từ một bản mod cũ (không còn bản đồ): tìm đoạn thoại theo chữ "Details" trong bản gốc.
  --from MAP   : bản đồ cũ trong dist\\offset_maps\\<mã build>.json (save tạo từ build đó).
Chưa kiểm chứng trong game: đây là suy luận từ file save, hãy thử trên bản sao trước.
"""
import argparse
import bisect
import datetime
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.append(HERE)
ROOT = os.path.dirname(HERE)          # project folder: dist\, source\, save_backups\ live here
import kaiso                                    # noqa: E402
from serialized import SerializedFile           # noqa: E402

DIST = os.path.join(ROOT, 'dist')
MOD_RES = os.path.join(DIST, 'romfs', 'Data', 'resources.assets')
ORIG_RES = os.path.join(ROOT, 'source', 'Data', 'resources.assets')
MOD_MAP = os.path.join(DIST, 'offset_map.json')
SAVE_FILE_RE = re.compile(r'^MoshiPlaySaveData\d+$')
EMU_PROCS = ('ryujinx', 'eden', 'yuzu', 'suyu', 'citron', 'sudachi')


# --------------------------------------------------------------------------- layouts (orig / build)

class Layout:
    """Một cách bố trí kịch bản: 'orig' (bản gốc, không bản đồ) hoặc một build (bản đồ + tuỳ chọn resources.assets)."""

    def __init__(self, name, res=None, map_path=None):
        self.name, self.res, self.map_path = name, res, map_path
        self.scripts = {}
        self.build_id = ''
        self._bodies = None
        self._cache = {}
        self._arr = {}
        if map_path:
            with open(map_path, encoding='utf-8') as fh:
                payload = json.load(fh)
            self.scripts = payload['scripts']
            self.build_id = payload.get('build_id', '')

    @property
    def is_orig(self):
        return self.map_path is None

    def body(self, script):
        """Chuỗi script như game đọc (đã bỏ BOM), hoặc None nếu layout không có resources.assets."""
        if self.res is None or not os.path.isfile(self.res):
            return None
        if self._bodies is None:
            s = SerializedFile(self.res)
            self._bodies = {}
            for pid in s.objs:
                if s.class_id(pid) != 49:
                    continue
                name, data, _ = kaiso.read_textasset(s.raw(pid))
                if kaiso.is_kaiso(data):
                    self._bodies[name] = data.decode('utf-16')
        return self._bodies.get(script)

    def lines(self, script):
        if script not in self._cache:
            b = self.body(script)
            if b is None:
                self._cache[script] = None
            else:
                ls = b.split('\r\n')
                starts, a = [], 0
                for ln in ls:
                    starts.append(a)
                    a += len(ln) + 2
                self._cache[script] = (ls, starts, kaiso.parse(b))
        return self._cache[script]

    def _blocks(self, script):
        if script not in self._arr:
            bl = self.scripts.get(script, {}).get('blocks', [])
            self._arr[script] = (bl, [b[0] for b in bl], [b[2] for b in bl])
        return self._arr[script]

    def from_orig(self, script, p):
        """Vị trí trong bản gốc -> vị trí trong layout này."""
        if self.is_orig:
            return p
        bl, o0s, _ = self._blocks(script)
        i = bisect.bisect_right(o0s, p) - 1
        if i < 0:
            return p
        o0, o1, n0, n1 = bl[i]
        return n0 if p < o1 else n1 + (p - o1)

    def to_orig(self, script, q):
        """Vị trí trong layout này -> vị trí trong bản gốc (trong một khối bị thay: về đầu khối)."""
        if self.is_orig:
            return q
        bl, _, n0s = self._blocks(script)
        i = bisect.bisect_right(n0s, q) - 1
        if i < 0:
            return q
        o0, o1, n0, n1 = bl[i]
        return o0 if q < n1 else o1 + (q - n1)

    def unit_at(self, script, q):
        """Đoạn thoại đầu tiên tại/sau vị trí q: (chỉ số dòng đầu đoạn, các dòng chữ gốc, khoảng cách dòng) hay None."""
        lc = self.lines(script)
        if lc is None:
            return None
        ls, starts, units = lc
        k = bisect.bisect_right(starts, q) - 1
        for u in units:
            if u['idx'][-1] >= k:
                return u, ls, k
        return None

    def unit_lines(self, script, q):
        got = self.unit_at(script, q)
        if not got:
            return None
        u, ls, k = got
        return [ls[i] for i in u['idx']], max(0, u['idx'][0] - k)


# --------------------------------------------------------------------------- text helpers

def strip_tags(s):
    return re.sub(r'<[^>]*>', '', s)


def norm(s):
    """So khớp chữ bất kể dấu câu/khoảng trắng/thẻ (bản mod đổi … thành ..., 。 thành . v.v.)."""
    s = unicodedata.normalize('NFKC', strip_tags(s).replace('。', '.').replace('、', ','))
    return re.sub(r'[\W_]+', '', s)


def make_word(lines):
    return '\n'.join(strip_tags(ln) for ln in lines) + '\n'


def speaker_line_start(layout, script, u_first_line):
    """Đầu dòng ＠tên của đoạn thoại (con trỏ save trỏ vào đây); không có thì đầu dòng chữ đầu tiên."""
    ls, starts, _ = layout.lines(script)
    j = u_first_line - 1
    while j >= 0:
        s = ls[j].strip()
        if s.startswith('＠'):
            return starts[j]
        if s and not s.startswith(('<', '//')):
            break
        j -= 1
    return starts[u_first_line]


def relocate_by_text(orig, script, word):
    """Save từ một bản mod cũ: tìm đoạn thoại trong bản gốc theo chữ Details. Trả về (vị trí, ghi chú) hay (None, lý do)."""
    key = norm(word)
    if len(key) < 6:
        return None, 'chữ Details quá ngắn để nhận ra đoạn thoại'
    lc = orig.lines(script)
    if lc is None:
        return None, 'không đọc được kịch bản gốc'
    ls, starts, units = lc
    hits = [u for u in units if norm(''.join(ls[i] for i in u['idx'])) == key]
    if len(hits) != 1:
        return None, ('không có đoạn thoại nào khớp chữ Details' if not hits
                      else f'{len(hits)} đoạn thoại cùng chữ, không biết đoạn nào')
    return speaker_line_start(orig, script, hits[0]['idx'][0]), 'theo chữ Details'


# --------------------------------------------------------------------------- save file (BinaryFormatter)

def _read7(d, i):
    n = shift = 0
    while True:
        b = d[i]
        i += 1
        n |= (b & 0x7f) << shift
        if not b & 0x80:
            return n, i
        shift += 7


def _tokens(d, i, limit=48):
    out = []
    while len(out) < limit and i + 6 <= len(d):
        t = d[i]
        if t == 6:
            n, j = _read7(d, i + 5)
            out.append(('s', d[j:j + n].decode('utf-8', 'replace'), i, j + n))
            i = j + n
        elif t == 8 and d[i + 1] == 8:
            out.append(('i', struct.unpack_from('<i', d, i + 2)[0], i + 2, i + 6))
            i += 6
        else:
            break
    return out


def find_positions(d):
    """[{script, mode, pos (giá trị lưu), at (vị trí 4 byte trong file)}] của các dòng save kịch bản trong file."""
    found = []
    for m in re.finditer(rb'\x06.{4}([\x0c-\x20])((?:moshikami|adv|LT)[A-Za-z0-9_.]*)', d, re.S):
        if m.group(1)[0] != len(m.group(2)):
            continue
        toks = _tokens(d, m.start())
        k = next((n for n in range(3, len(toks)) if toks[n][0] == 's' and re.fullmatch(r'[a-z]+', toks[n][1])), None)
        if k is None or k + 2 >= len(toks) or toks[k + 1][0] != 'i' or toks[k + 2][0] != 'i':
            found.append({'script': m.group(2).decode(), 'error': 'không nhận ra cấu trúc dòng save'})
            continue
        found.append({'script': m.group(2).decode(), 'mode': toks[k][1], 'pos': toks[k + 2][1], 'at': toks[k + 2][2]})
    return found


class FileTime:
    """FileTime = JSON ghi tên/giờ/chữ 'Details' từng ô save, nằm cạnh các file MoshiPlaySaveData."""

    def __init__(self, path):
        self.path, self.ok, self.obj = path, False, None
        if not os.path.isfile(path):
            return
        raw = open(path, 'rb').read()
        try:
            txt = raw.decode('utf-8')
            self.obj = json.loads(txt)
            self.ok = json.dumps(self.obj, indent=2, ensure_ascii=False) == txt
        except Exception:
            self.ok = False

    def slot(self, save_name):
        if self.obj:
            for v in self.obj.values():
                if isinstance(v, dict) and v.get('SaveName') == save_name:
                    return v
        return None

    def save(self):
        with open(self.path, 'w', encoding='utf-8', newline='') as fh:
            fh.write(json.dumps(self.obj, indent=2, ensure_ascii=False))


# --------------------------------------------------------------------------- planning

class Ctx:
    def __init__(self, args):
        self.orig = Layout('orig', ORIG_RES)
        self.mod = Layout('mod', MOD_RES, MOD_MAP) if os.path.isfile(MOD_MAP) else None
        self.args = args

    def named(self, name):
        if name == 'orig':
            return self.orig
        if name == 'mod':
            if self.mod is None:
                raise SystemExit('chưa có dist\\offset_map.json: chạy lại build_patch.py trước')
            return self.mod
        if os.path.isfile(name):
            return Layout(os.path.basename(name), None, name)
        cand = os.path.join(DIST, 'offset_maps', name + '.json')
        if os.path.isfile(cand):
            return Layout(name, None, cand)
        raise SystemExit(f'không hiểu layout "{name}" (orig, mod, text, mã build hoặc đường dẫn file bản đồ)')


def detect_source(ctx, script, q, word):
    """Layout nào cho đoạn thoại khớp chữ Details tại con trỏ q? (layout, ghi chú) hay (None, lý do)."""
    key = norm(word)
    hits = []
    for lay in (ctx.orig, ctx.mod):
        if lay is None:
            continue
        got = lay.unit_lines(script, q)
        if got and key and norm(''.join(got[0])) == key and got[1] <= 40:
            hits.append((got[1], lay))
    if not hits:
        return None, 'chữ Details không khớp đoạn thoại nào ở con trỏ (save từ bản mod cũ?) -> thử --from text'
    hits.sort(key=lambda h: h[0])
    if len(hits) > 1 and hits[0][0] == hits[1][0]:
        return 'both', 'cả bản gốc và mod đều khớp'
    return hits[0][1], 'khớp chữ Details'


def plan_one(ctx, script, pos, word, src_name, dst_layout):
    """Trả về dict: ok, new_pos, src, note, word (chữ Details mới hoặc None)."""
    if pos % 2:
        return {'ok': False, 'note': f'con trỏ {pos} là số lẻ, không phải 2 x chỉ số ký tự'}
    q = pos // 2
    note = ''
    if src_name == 'text':
        p_orig, note = relocate_by_text(ctx.orig, script, word)
        if p_orig is None:
            return {'ok': False, 'note': note}
        src = 'text'
    else:
        if src_name == 'auto':
            lay, why = detect_source(ctx, script, q, word)
            if lay is None:
                p_orig, note = relocate_by_text(ctx.orig, script, word)
                if p_orig is None:
                    return {'ok': False, 'note': why + '; ' + note}
                src = 'text'
                lay = None
            elif lay == 'both':
                if dst_layout is ctx.mod and ctx.mod.from_orig(script, q) == q:
                    return {'ok': True, 'new_pos': pos, 'src': 'orig/mod', 'note': 'đã đúng', 'word': None}
                return {'ok': False, 'note': why + '; chỉ định --from orig hoặc --from mod'}
            else:
                src = lay.name
        else:
            lay = ctx.named(src_name)
            src = lay.name
        if src_name != 'auto' or lay is not None:
            p_orig = lay.to_orig(script, q)
    new_q = dst_layout.from_orig(script, p_orig)
    new_word = None
    got = dst_layout.unit_lines(script, new_q) if dst_layout.body(script) is not None else None
    if got:
        new_word = make_word(got[0])
    return {'ok': True, 'new_pos': new_q * 2, 'src': src, 'note': note, 'word': new_word}


def where(layout, script, q):
    """Con trỏ nằm ở đâu: đầu dòng nào (kèm chữ của dòng) hay giữa dòng."""
    lc = layout.lines(script) if layout and layout.body(script) is not None else None
    if not lc:
        return ''
    ls, starts, _ = lc
    k = bisect.bisect_right(starts, q) - 1
    return ('đầu dòng ' if starts[k] == q else f'giữa dòng (+{q - starts[k]}) ') + repr(ls[k][:16])


def snippet(layout, script, q):
    got = layout.unit_lines(script, q) if layout and layout.body(script) is not None else None
    return strip_tags(got[0][0]).strip()[:48] if got else '(không đọc được)'


# --------------------------------------------------------------------------- commands

def find_save_files(path):
    out = []
    for root, _, files in os.walk(path):
        for f in files:
            if SAVE_FILE_RE.match(f):
                out.append(os.path.join(root, f))
    return sorted(out)


def emulator_running():
    if sys.platform != 'win32':
        return []
    try:
        out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=20).stdout.lower()
    except Exception:
        return []
    return sorted({n for n in EMU_PROCS if f'"{n}' in out})


def cmd_show(ctx, args):
    files = find_save_files(args.path)
    if not files:
        raise SystemExit('không thấy file MoshiPlaySaveData* trong ' + args.path)
    for f in files:
        d = open(f, 'rb').read()
        ft = FileTime(os.path.join(os.path.dirname(f), 'FileTime'))
        slot = ft.slot(os.path.basename(f)) or {}
        print(f'\n{os.path.relpath(f, args.path)}   (Time {slot.get("Time", "?")})')
        print('  Details:', repr((slot.get('Word') or '')[:60]))
        for r in find_positions(d):
            if 'error' in r:
                print(f'  {r["script"]}: {r["error"]}')
                continue
            q = r['pos'] // 2
            print(f'  {r["script"]} chế độ "{r["mode"]}", con trỏ {r["pos"]} (ký tự {q}{" LẺ" if r["pos"] % 2 else ""})')
            print('     gốc :', snippet(ctx.orig, r['script'], q))
            if ctx.mod:
                print('     mod  :', snippet(ctx.mod, r['script'], q))
            lay, why = detect_source(ctx, r['script'], q, slot.get('Word') or '')
            print('     nhận ra:', lay if isinstance(lay, str) else (lay.name if lay else '?'), '-', why)


def cmd_convert(ctx, args):
    files = find_save_files(args.path)
    if not files:
        raise SystemExit('không thấy file MoshiPlaySaveData* trong ' + args.path)
    dst = ctx.named(args.to)
    changes = []
    ft_cache = {}                       # một FileTime cho mỗi thư mục: các ô save cùng thư mục phải sửa CHUNG một bản
    for f in files:
        d = open(f, 'rb').read()
        ft_path = os.path.join(os.path.dirname(f), 'FileTime')
        ft = ft_cache.setdefault(ft_path, FileTime(ft_path))
        slot = ft.slot(os.path.basename(f)) or {}
        word = slot.get('Word') or ''
        print(f'\n{os.path.relpath(f, args.path)}   (Time {slot.get("Time", "?")})')
        for r in find_positions(d):
            if 'error' in r:
                print(f'  {r["script"]}: {r["error"]} -> bỏ qua')
                continue
            p = plan_one(ctx, r['script'], r['pos'], word, args.src, dst)
            if not p['ok']:
                print(f'  {r["script"]}: BỎ QUA - {p["note"]}')
                continue
            tag = 'giữ nguyên' if p['new_pos'] == r['pos'] else 'ĐỔI'
            print(f'  {r["script"]}: {r["pos"]} -> {p["new_pos"]}  [{tag}; từ {p["src"]}{"; " + p["note"] if p["note"] else ""}]')
            print('     trước:', snippet(ctx.mod if p['src'] == 'mod' and ctx.mod else ctx.orig, r['script'], r['pos'] // 2))
            print('     sau  :', snippet(dst, r['script'], p['new_pos'] // 2), '|', where(dst, r['script'], p['new_pos'] // 2))
            if p['word'] and p['word'] != word:
                print('     Details mới:', repr(p['word'][:70]))
            if p['new_pos'] != r['pos'] or (p['word'] and p['word'] != word):
                changes.append((f, r, p, ft, slot))
    if not changes:
        print('\nkhông có gì cần đổi.')
        return
    if not args.apply:
        print(f'\n[dry-run] {len(changes)} chỗ sẽ đổi. Thêm --apply để ghi (có sao lưu trước).')
        return
    running = emulator_running()
    if running and not args.force:
        raise SystemExit('đang chạy: ' + ', '.join(running) + ' -> đóng giả lập rồi chạy lại (hoặc --force).')
    stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    bdir = os.path.join(ROOT, 'save_backups', stamp, os.path.basename(os.path.normpath(args.path)))
    shutil.copytree(args.path, bdir)
    print(f'\nđã sao lưu {args.path} -> {bdir}')
    by_file = {}
    for f, r, p, ft, slot in changes:
        by_file.setdefault(f, []).append((r, p, ft, slot))
    for f, items in by_file.items():
        d = bytearray(open(f, 'rb').read())
        for r, p, ft, slot in items:
            d[r['at']:r['at'] + 4] = struct.pack('<i', p['new_pos'])
        with open(f, 'wb') as fh:
            fh.write(d)
        for r, p, ft, slot in items:
            if p['word'] and ft.ok and slot:
                slot['Word'] = p['word']
        fts = {id(i[2]): i[2] for i in items}
        for ft in fts.values():
            if ft.ok:
                ft.save()
            else:
                print('  (FileTime không đọc/ghi lại nguyên dạng được, giữ nguyên chữ Details)')
        print('đã ghi', os.path.relpath(f, args.path))
    print('xong. Mở game bằng bản mod mới (đóng hẳn rồi mở lại) và thử nạp ô save.')


def cmd_selftest(ctx, args):
    if ctx.mod is None or ctx.mod.body('moshikami_0_02') is None:
        raise SystemExit('cần dist\\offset_map.json và dist\\romfs\\Data\\resources.assets')
    bad = scripts = runs = 0
    for script, m in ctx.mod.scripts.items():
        so, sn = ctx.orig.body(script), ctx.mod.body(script)
        if so is None or sn is None:
            print('thiếu script', script)
            bad += 1
            continue
        scripts += 1
        if m['orig_len'] != len(so) or m['new_len'] != len(sn):
            print(f'{script}: độ dài khai báo {m["orig_len"]}/{m["new_len"]} khác thực tế {len(so)}/{len(sn)}')
            bad += 1
            continue
        prev_o = prev_n = 0
        for o0, o1, n0, n1 in m['blocks'] + [[len(so) + 2, len(so) + 2, len(sn) + 2, len(sn) + 2]]:
            a, b = so[prev_o:o0], sn[prev_n:n0]
            runs += 1
            if a != b:
                print(f'{script}: đoạn không đổi [{prev_o},{o0}) khác bản mod [{prev_n},{n0})')
                bad += 1
                break
            for p in (prev_o, o0 - 1):
                if prev_o <= p < o0 and ctx.mod.to_orig(script, ctx.mod.from_orig(script, p)) != p:
                    print(f'{script}: đổi đi rồi đổi lại ở {p} không về chỗ cũ')
                    bad += 1
            prev_o, prev_n = o1, n1
    print(f'{scripts} kịch bản, {runs} đoạn không đổi kiểm tra: {"LỖI " + str(bad) if bad else "tất cả khớp"}')
    if bad:
        raise SystemExit(1)


def main():
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, 'reconfigure'):
            st.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('show')
    s.add_argument('path')
    c = sub.add_parser('convert')
    c.add_argument('path')
    c.add_argument('--from', dest='src', default='auto')
    c.add_argument('--to', default='mod')
    c.add_argument('--apply', action='store_true')
    c.add_argument('--force', action='store_true', help='ghi dù đang chạy giả lập (không nên)')
    sub.add_parser('selftest')
    args = ap.parse_args()
    ctx = Ctx(args)
    {'show': cmd_show, 'convert': cmd_convert, 'selftest': cmd_selftest}[args.cmd](ctx, args)


if __name__ == '__main__':
    main()
