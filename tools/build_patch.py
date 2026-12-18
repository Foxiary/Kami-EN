"""BUILD PATCH: đọc Translation_EN.xlsx (cột C) -> ghi lại resources.assets (và level0 nếu có UI)
vào thư mục out.  Dùng:
  python tools/build_patch.py --res resources.assets --level0 level0 --xlsx Translation_EN.xlsx --out dist/romfs/Data
Dòng nào lỗi thẻ thì giữ tiếng Nhật và ghi vào logs/build_errors.txt."""
import argparse, collections, difflib, os, re
import openpyxl
from serialized import SerializedFile
import kaiso
import tipsfix
import textfit
import ui
from textrules import clean, restore_ph, has_ph

SPEAKER_PREFIX = kaiso.SPEAKER
TAG = re.compile(r'</?[A-Za-z]+(?:=[^>]*)?>|\{\d+\}')
CASE = re.compile(r'<case\s+value\s*=\s*"(.*?)"\s+block\s*=\s*"(.*?)"\s*>')


def tags(t):
    return collections.Counter(m for m in TAG.findall(t) if not re.match(r'</?ruby\b', m))


def visible_len(t):
    """Số ký tự hiển thị (bỏ thẻ <...> và các khóa)."""
    return len(re.sub(r'<[^>]+>|\{\d+\}', '', t))


def wrap_count(text, cap):
    """Số dòng khi xuống dòng theo từ, mỗi dòng tối đa cap ký tự hiển thị."""
    lines, cur = 1, 0
    for w in text.split(' '):
        n = visible_len(w)
        if cur == 0:
            cur = n
        elif cur + 1 + n <= cap:
            cur += 1 + n
        else:
            lines += 1
            cur = n
        while cur > cap:            # từ dài hơn một dòng: tính thêm dòng
            lines += 1
            cur -= cap
    return lines


def split_pages(text, cap, max_lines):
    """Chia lời thoại dài thành nhiều trang (<pb>) để vừa khung theo kiểu xuống dòng từng từ.
    Không đổi cỡ chữ. Trả về list trang."""
    pages, cur = [], ''
    for w in text.split(' '):
        cand = (cur + ' ' + w) if cur else w
        if wrap_count(cand, cap) <= max_lines or not cur:
            cur = cand
        else:
            pages.append(cur)
            cur = w
    if cur:
        pages.append(cur)
    return pages


KEEP = {}
CHECK = {}
NARR_MAX = 5
AUTO_REPAIR = True
MC = {'mode': 'placeholder', 'to': '', 'family_to': ''}
DIALOGUE_BOX = None
SPLIT = [0]
LAYOUT = [0]
FIT = [None]                     # textfit.Fit: chia dòng theo chiều rộng chữ thật của font (None = đếm ký tự)
DICT_TERMS = {}                   # mã -> bản dịch từ ở sheet Dictionary
TERMS = {}                        # mã từ điển -> các cách viết bản dịch của từ (để sửa thẻ <tips>)
STATS = collections.Counter()


def wanted(name, variant):
    return name in KEEP.get(variant, set())


def marker_units(text, tag):
    out = []
    for k, u in enumerate(kaiso.parse(text)[:2], 1):
        out.append((u['idx'][0], f'[{tag}] TEST LINE {k}'))
    return out


def wrap_lines(text, cap):
    """Ngắt theo từ thành các dòng, mỗi dòng <= cap ký tự hiển thị (từ quá dài thì giữ nguyên)."""
    out, cur = [], ''
    for w in text.split(' '):
        cand = (cur + ' ' + w) if cur else w
        if visible_len(cand) <= cap or not cur:
            cur = cand
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def layout_dialogue(text, box, maxl=None):
    """Ngắt thành dòng thật (box['chars_per_line']) rồi chia trang mỗi maxl dòng bằng <pb>."""
    cap = box['chars_per_line']
    maxl = maxl or box['max_lines']
    lines = wrap_lines(text, cap)
    pages = [lines[i:i + maxl] for i in range(0, len(lines), maxl)]
    return ('\r\n' + kaiso.PB + '\r\n').join('\r\n'.join(p) for p in pages)


def drop_extra_keys(src, text):
    """Xóa các khóa (thẻ <...>, {n}, %name%, %family%) mà bản dịch có nhiều hơn gốc.
    Xóa từ cuối lên, giữ lần xuất hiện đầu tiên. Khóa thiếu thì không tự thêm."""
    pat = re.compile(r'<(?!/?tips\b)[^>]+>|\{\d+\}|%name%|%family%')     # thẻ <tips> do tipsfix lo
    want = collections.Counter(pat.findall(src))
    have = collections.Counter(pat.findall(text))
    for key, n in have.items():
        extra = n - want.get(key, 0)
        if extra <= 0:
            continue
        spots = [m for m in pat.finditer(text) if m.group(0) == key]
        for m in reversed(spots[len(spots) - extra:]):
            text = text[:m.start()] + text[m.end():]
    return text


def keys_of(t):
    """Các khóa phải giữ nguyên: thẻ <...>, {n}, %name%. Thẻ <tips> kiểm riêng (tipsfix), không tính ở đây."""
    return collections.Counter(re.findall(r'<(?!/?tips\b)[^>]+>|\{\d+\}|%name%', t))


def read_dictionary_terms(xlsx):
    """Sheet Dictionary (ID | Từ JP | Giải thích JP | Bản dịch từ ...): mã -> bản dịch của từ, dùng để đặt lại cặp thẻ <tips>."""
    out = {}
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    if 'Dictionary' in wb.sheetnames:
        for r in wb['Dictionary'].iter_rows(min_row=2, values_only=True):
            if r and r[0] and len(r) > 3 and r[3] and str(r[3]).strip():
                out[str(r[0]).strip()] = str(r[3]).strip()
    return out


def read_translations(xlsx):
    """ID -> bản dịch (cột C). Chỉ đọc sheet có đúng layout dịch: ID | Tiếng Nhật / gốc | Bản dịch...
    (các sheet báo cáo như Fit_check, Ten_log có cột C là số hoặc dữ liệu khác nên bị bỏ qua)."""
    out = {}
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    for ws in wb.worksheets:
        it = ws.iter_rows(values_only=True)
        hdr = next(it, None)
        if not hdr or len(hdr) < 3 or hdr[0] != 'ID' or hdr[1] != 'Tiếng Nhật / gốc' \
                or not str(hdr[2]).startswith('Bản dịch'):
            continue
        for row in it:
            if not row or not row[0] or len(row) < 3:
                continue
            v = row[2]
            if isinstance(v, (int, float)):          # số không bao giờ là bản dịch
                continue
            if v is not None and str(v).strip():
                out[str(row[0])] = str(v).strip()
    return out


def jp_src_of(u):
    return '\n'.join(u['lines'])


def tips_split(repl):
    """Có dòng nào mở/đóng <tips> không cân (đoạn bị chia qua hai dòng)?"""
    for v in repl.values():
        if not v:
            continue
        for ln in v.split('\r\n'):
            if ln.count('<tips ') != ln.count('</tips>'):
                return True
    return False


OFFSET_MAP = {}


def layout_blocks(lines, repl, head_len):
    """Bản đồ vị trí gốc -> mod của một kịch bản, dùng để đổi con trỏ trong file save (save_convert.py).
    Game lưu vị trí đọc dở dưới dạng 2 x (chỉ số ký tự trong chuỗi script đã bỏ BOM). Dòng nào build không đổi thì
    dài bằng bản gốc; chỉ các cụm dòng bị thay/xoá (thoại, tên người nói, lựa chọn) đổi độ dài.
    Mỗi khối = [gốc_từ, gốc_đến, mod_từ, mod_đến) tính bằng ký tự, gồm cả CRLF cuối dòng; ngoài khối thì
    vị trí mod = vị trí gốc + hằng số (độ lệch cộng dồn)."""
    blocks, cur = [], None
    o = n = head_len
    for i, ln in enumerate(lines):
        o_len = len(ln) + 2
        if i in repl:
            new = repl[i]
            n_len = 0 if new is None else len(new) + 2
            if cur is not None and ln.lstrip().startswith('＠'):
                blocks.append(cur)          # đầu một đoạn thoại mới: tách khối, con trỏ đầu đoạn luôn đổi chính xác
                cur = None
            if cur is None:
                cur = [o, o + o_len, n, n + n_len]
            else:
                cur[1] += o_len
                cur[3] += n_len
        else:
            n_len = o_len
            if cur is not None:
                blocks.append(cur)
                cur = None
        o += o_len
        n += n_len
    if cur is not None:
        blocks.append(cur)
    return {'orig_len': o - 2, 'new_len': n - 2, 'blocks': blocks}


def write_offset_map(out_res, out_dir):
    """dist/offset_map.json (+ bản lưu theo mã build trong dist/offset_maps/) từ OFFSET_MAP của lần build này."""
    import hashlib, json
    h = hashlib.sha1()
    with open(out_res, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    build_id = h.hexdigest()[:12]
    base = os.path.normpath(os.path.join(os.path.dirname(os.path.normpath(out_dir)), '..'))
    payload = {'format': 1, 'build_id': build_id, 'unit': 'utf16 chars of the script string without BOM',
               'scripts': OFFSET_MAP}
    txt = json.dumps(payload, ensure_ascii=False, separators=(',', ':'))
    os.makedirs(os.path.join(base, 'offset_maps'), exist_ok=True)
    for dest in (os.path.join(base, 'offset_map.json'), os.path.join(base, 'offset_maps', build_id + '.json')):
        open(dest, 'w', encoding='utf-8').write(txt)
    nb = sum(len(v['blocks']) for v in OFFSET_MAP.values())
    print(f'bản đồ offset (đổi file save): {len(OFFSET_MAP)} kịch bản, {nb} khối, mã build {build_id} -> '
          f'{os.path.join(base, "offset_map.json")}')


def patch_scripts(res, tr, errors, variant='both', marker_tag=''):
    """Trả về {pid: bytes mới} cho các object kịch bản (đã gộp trùng)."""
    OFFSET_MAP.clear()
    s = SerializedFile(res)
    all_by_name = {}
    for pid in s.objs:
        if s.class_id(pid) != 49:
            continue
        name, data, _ = kaiso.read_textasset(s.raw(pid))
        if kaiso.is_kaiso(data):
            all_by_name[name] = (pid, data)
    KEEP[variant] = kaiso.select(all_by_name.keys(), variant)
    by_name = {n: v for n, v in all_by_name.items() if n in KEEP[variant]}
    texts = {n: d.decode('utf-16')[1:] for n, (p, d) in by_name.items()}
    # ký tự đầu tiên sau BOM (ở bản gốc là '\r' của dòng trống đầu file) bị bỏ khỏi `texts` để đánh số dòng như cũ;
    # khi ghi lại PHẢI trả nó về, nếu không mọi offset trong file mod lệch 1 ký tự so với bản gốc (xem README BẢN 60)
    heads = {n: d.decode('utf-16')[:1] for n, (p, d) in by_name.items()}
    units_by_script, first_of = kaiso.group_units(sorted(texts.items()))
    # Bản "X.kaiso" là cùng truyện với "X" (dùng khi chơi lại từng chương: cuối file thay <jump> bằng <scenarioend>, <asksave> bị
    # chú thích) nên bản dịch trong sheet (ID dạng X|dòng) dùng chung. Ghép từng đơn vị thoại của X.kaiso với đơn vị cùng người nói
    # + cùng chữ gốc của X (theo thứ tự, kể cả khi hai bản lệch nhau vài dòng).
    ALIAS = {}
    for fn in sorted(units_by_script):
        if not fn.endswith('.kaiso') or fn[:-len('.kaiso')] not in units_by_script:
            continue
        pu, ku = units_by_script[fn[:-len('.kaiso')]], units_by_script[fn]
        sm = difflib.SequenceMatcher(None, [(u['speaker'], jp_src_of(u)) for u in pu],
                                     [(u['speaker'], jp_src_of(u)) for u in ku], autojunk=False)
        n_match = 0
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                ALIAS[f'{fn}|{ku[b + k]["line"]}'] = f'{fn[:-len(".kaiso")]}|{pu[a + k]["line"]}'
            n_match += n
        STATS['kaiso_units'] += len(ku)
        STATS['kaiso_unmatched'] += len(ku) - n_match
    spk_map = {k.split('|', 1)[1]: v for k, v in tr.items() if k.startswith(('Speaker|', 'Character|')) and v}
    # lựa chọn <case value="..." block="..."> (sheet Choices, ID = Choice|<gốc>): chữ hiện ở màn chọn nằm trong thuộc tính value
    choice_map = {k[len('Choice|'):]: v for k, v in tr.items() if k.startswith('Choice|') and v}
    # cách viết bản dịch của từng mục từ điển: từ những dòng thẻ còn nguyên + sheet Dictionary
    pairs = [(jp_src_of(u), tr.get(first_of[f'{fn}|{u["line"]}']))
             for fn in units_by_script if not fn.endswith('.kaiso') for u in units_by_script[fn] if '<tips' in jp_src_of(u)]
    TERMS.clear()
    TERMS.update(tipsfix.collect_terms(pairs, DICT_TERMS))

    def speaker_text(who):
        """Bản dịch tên người nói. %name%/%family% trong tên (ví dụ %name%の母) được thay như trong thoại."""
        if who == '%name%':
            return MC['to'] if (MC['mode'] == 'latin' and MC.get('to')) else None
        en = spk_map.get(who)
        if not en:
            return None
        if MC['mode'] == 'latin' and MC.get('to'):
            en = en.replace('%name%', MC['to']).replace('%family%', MC.get('family_to') or MC['to'])
        return en

    replacements, changed = {}, 0
    for fname, (pid, data) in sorted(by_name.items()):
        lines = texts[fname].split('\r\n')
        repl = {}
        for u in units_by_script[fname]:
            uid = f'{fname}|{u["line"]}'
            key = ALIAS.get(uid, uid)            # X.kaiso|dòng -> X|dòng (xem ALIAS ở trên)
            new = tr.get(first_of.get(key, key))  # trùng hoàn toàn -> dùng bản dịch của dòng đại diện
            if not new:
                continue
            jp = '\n'.join(u['lines'])
            new = clean(restore_ph(new, jp_src_of(u)))
            if has_ph(new):
                errors.append(f'{uid}: placeholder còn sót, bỏ qua dòng này (giữ tiếng Nhật)')
                continue
            if '<tips' in jp or '<tips' in new:
                new, st = tipsfix.repair(new, jp, TERMS)      # thẻ liên kết từ điển hỏng -> đặt lại quanh đúng từ
                STATS['tips_' + st] += 1
                if st in ('partial', 'none'):
                    errors.append(f'{uid}: thẻ từ điển <tips> không đặt lại được hết ({st}); chữ vẫn hiện nhưng mất liên kết')
            if MC['mode'] == 'latin' and MC.get('to'):
                # chấp nhận bản dịch viết thẳng tên Latin thay cho %name%/%family% khi bật chế độ Latin
                new_for_keys = new.replace(MC['to'], '%name%')
                if MC.get('family_to'):
                    new_for_keys = new_for_keys.replace(MC['family_to'], '%family%')
            else:
                new_for_keys = new
            if AUTO_REPAIR:
                new = drop_extra_keys(jp, new)
                new_for_keys = drop_extra_keys(jp, new_for_keys)
            if keys_of(jp) != keys_of(new_for_keys):
                errors.append(f'{uid}: lỗi khóa | gốc {dict(keys_of(jp))} | bản dịch {dict(keys_of(new_for_keys))}')
                continue
            if MC['mode'] == 'latin' and MC['to']:
                new = new.replace('%name%', MC['to']).replace('%family%', MC.get('family_to') or MC['to'])
            layout_on = CHECK.get('layout_dialogue', True) and (u['kind'] == 'speech' or CHECK.get('layout_narration', True))
            if FIT[0] and layout_on:
                ur, info = FIT[0].place(u, new, lines)        # chia dòng theo chiều rộng chữ thật + chia đoạn độc thoại
                if '<tips' in new and tips_split(ur):
                    # đoạn <tips> dài hơn một dòng bị chia qua hai dòng: bản gốc không bao giờ làm vậy, game có thể không nhận
                    # thẻ. Thu hẹp thẻ về đúng từ của mục; vẫn không được thì bỏ thẻ (chữ giữ nguyên, mất liên kết).
                    n2, _ = tipsfix.repair(new, jp, TERMS, force=True)
                    ur, info = FIT[0].place(u, n2, lines)
                    if tips_split(ur):
                        ur, info = FIT[0].place(u, tipsfix.strip(n2), lines)
                        STATS['tips_dropped_long'] += 1
                        errors.append(f'{uid}: đoạn <tips> quá dài không vừa một dòng, đã bỏ thẻ (chữ vẫn hiện, mất liên kết từ điển)')
                    else:
                        STATS['tips_narrowed'] += 1
                repl.update(ur)
                LAYOUT[0] += 1
                STATS['kind_' + u['kind']] += 1
                if info['pages'] > 1:
                    SPLIT[0] += 1
                if info['segs'] > 1:
                    STATS['segmented_' + (info['how'] or '?')] += 1
                STATS['page_flips'] += info['flips']
            else:
                is_narr = not u['speaker']
                if DIALOGUE_BOX and layout_on:
                    maxl = NARR_MAX if is_narr else DIALOGUE_BOX['max_lines']
                    if len(wrap_lines(new, DIALOGUE_BOX['chars_per_line'])) > maxl:
                        SPLIT[0] += 1                  # chỉ đếm khi thật sự phải sang trang
                    new = layout_dialogue(new, DIALOGUE_BOX, NARR_MAX if is_narr else None)
                    LAYOUT[0] += 1
                repl[u['idx'][0]] = new + (kaiso.PB if u['pb_suffix'] else '')
                for i in u['idx'][1:]:
                    repl[i] = None
            changed += 1
        for i, ln in enumerate(lines):
            st = ln.strip()
            if st.startswith(SPEAKER_PREFIX):
                who = st[len(SPEAKER_PREFIX):].strip()
                en = speaker_text(who) if who else None
                if en:
                    repl[i] = SPEAKER_PREFIX + en
        if choice_map:
            for i, ln in enumerate(lines):
                if '<case' not in ln or i in repl:
                    continue
                m = CASE.search(ln)
                en = choice_map.get(m.group(1)) if m else None
                if not en:
                    continue
                if re.search(r'["<>]', en):
                    errors.append(f'{fname}|{i}: lựa chọn "{m.group(1)}" có ký tự cấm (" < >), giữ tiếng Nhật')
                    continue
                repl[i] = ln[:m.start(1)] + en + ln[m.end(1):]
                STATS['choices'] += 1
        if marker_tag and fname.split('.')[0] == 'moshikami_0_01' and wanted(fname, variant):
            for idx, txt in marker_units(texts[fname], marker_tag):
                repl[idx] = txt
            for u in units_by_script[fname][:2]:
                for i in u['idx'][1:]:
                    repl[i] = None
        if not repl:
            continue
        out_lines = [repl[i] if i in repl else ln for i, ln in enumerate(lines)
                     if not (i in repl and repl[i] is None)]
        new_text = '\ufeff' + heads[fname] + '\r\n'.join(out_lines)
        OFFSET_MAP[fname] = layout_blocks(lines, repl, len(heads[fname]))
        replacements[pid] = kaiso.write_textasset(s.raw(pid), new_text.encode('utf-16le'))
    if (FIT[0] or DIALOGUE_BOX) and CHECK.get('layout_dialogue', True):
        how = 'theo chiều rộng chữ thật của font' if FIT[0] else 'đếm ký tự'
        print(f'ngắt dòng: BẬT ({how}); {LAYOUT[0]} thoại đã xuống dòng; {SPLIT[0]} thoại thật sự phải sang trang')
        if FIT[0]:
            lay = FIT[0].layout
            for k, label in (('speech', 'thoại có tên'), ('blank', 'thoại không tên'), ('narration', 'độc thoại')):
                print(f'  {label}: {STATS["kind_" + ("narr" if k == "narration" else k)]} đơn vị, khung {lay[k]["em"]} em x {lay[k]["max_lines"]} dòng')
            seg = {k[len('segmented_'):]: v for k, v in STATS.items() if k.startswith('segmented_')}
            print(f'  độc thoại nhiều đoạn (mỗi lần bấm hiện một đoạn như bản gốc): {sum(seg.values())} đơn vị {seg}; '
                  f'{STATS["page_flips"]} chỗ phải sang trang mới')
    else:
        print('ngắt dòng: TẮT (giữ nguyên bản dịch, không tách trang)')
    if STATS['tips_ok'] or STATS['tips_fixed'] or STATS['tips_partial'] or STATS['tips_none']:
        print(f'thẻ từ điển <tips>: nguyên vẹn {STATS["tips_ok"]}, đã sửa {STATS["tips_fixed"]}, '
              f'sửa một phần {STATS["tips_partial"]}, bỏ thẻ {STATS["tips_none"]}; '
              f'thu hẹp vì quá dài {STATS["tips_narrowed"]}, bỏ thẻ vì quá dài {STATS["tips_dropped_long"]}')
    print(f'kịch bản: đã dịch {changed} đoạn thoại; lựa chọn (value của <case>): {STATS["choices"]} dòng')
    if STATS['kaiso_units']:
        print(f'  bản chơi lại từng chương (*.kaiso): {STATS["kaiso_units"]} đơn vị thoại, ghép được với bản thường '
              f'{STATS["kaiso_units"] - STATS["kaiso_unmatched"]}, không ghép được {STATS["kaiso_unmatched"]} (giữ tiếng Nhật)')
    return s, replacements


def patch_ui(level0, tr, errors):
    hits = ui.find_ui(level0)
    first_uid = {}
    for pid, off, t in hits:
        first_uid.setdefault(t, f'UI|{pid}|{off}')
    repl = {}
    for pid, off, t in hits:
        new = tr.get(first_uid[t])
        if not new:
            continue
        if tags(t) != tags(new):
            errors.append(f'{first_uid[t]}: lỗi thẻ UI')
            continue
        repl[(pid, off)] = new
    return repl


def main():
    import sys
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, 'reconfigure'):
            st.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    ap.add_argument('--res', required=True)
    ap.add_argument('--level0', default='')
    ap.add_argument('--meta', default='', help='global-metadata.dat gốc: ghi bản dịch chuỗi metadata vào out')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--xlsx', default='')
    ap.add_argument('--variant', default='plain', choices=['both', 'plain', 'kaiso'])
    ap.add_argument('--marker', default='', help='test: ghi nhãn [TAG] vào 2 câu đầu game')
    ap.add_argument('--out', default='dist/romfs/Data')
    a = ap.parse_args()

    global DIALOGUE_BOX
    cfg = {}
    if os.path.exists(a.config):
        import json
        cfg = json.load(open(a.config, encoding='utf-8'))
        DIALOGUE_BOX = cfg.get('dialogue_box')
        CHECK.update(cfg.get('checks', {}))
        global NARR_MAX, AUTO_REPAIR
        NARR_MAX = int(cfg.get('narration_max_lines', 5))
        AUTO_REPAIR = bool(cfg.get('key_check', {}).get('auto_repair', True))
        MC.update(cfg.get('mc_name', {}))
        MC['mode'] = 'latin' if MC.get('enabled') else 'placeholder'
    tr = read_translations(a.xlsx) if a.xlsx else {}
    DICT_TERMS.clear()
    if a.xlsx:
        DICT_TERMS.update(read_dictionary_terms(a.xlsx))
    lay = cfg.get('layout', {}) if os.path.exists(a.config) else {}
    if lay.get('mode', 'em') == 'em':
        try:
            FIT[0] = textfit.Fit(textfit.FontMetrics.from_assets(a.res), lay)
        except Exception as e:                      # không đọc được font: quay về đếm ký tự
            print('không đọc được bảng độ rộng font, dùng cách đếm ký tự:', e)
    errors = []
    os.makedirs(a.out, exist_ok=True)
    s, replacements = patch_scripts(a.res, tr, errors, a.variant, a.marker)
    out_res = os.path.join(a.out, os.path.basename(a.res))
    open(out_res, 'wb').write(s.rebuild(replacements))
    print('ghi', out_res)
    write_offset_map(out_res, a.out)

    if a.level0:
        ui_repl = patch_ui(a.level0, tr, errors)
        # level0 là scene nằm ở gốc romfs (cùng vị trí với level1 của tool mẫu): dist\romfs\level0
        out_l0 = os.path.join(os.path.dirname(os.path.normpath(a.out)), 'level0')   # game tìm đúng tên 'level0'
        ui.replace_ui(a.level0, ui_repl, out_l0)
        print(f'UI level0: {len(ui_repl)} chỗ -> {out_l0}')

    if a.meta and os.path.exists(a.meta):
        import patch_metadata as PM
        out_meta = os.path.join(a.out, 'global-metadata.dat')
        res = PM.patch_v2(a.meta, a.xlsx, out_meta + '.tmp', a.res, cfg, FIT[0].fm if FIT[0] else None)
        if res['errors']:
            print('metadata: KIỂM TRA file ghi báo lỗi, KHÔNG dùng file này:', res['errors'][:5])
            if os.path.exists(out_meta + '.tmp'): os.remove(out_meta + '.tmp')
        elif res['ok'] > 0:
            os.replace(out_meta + '.tmp', out_meta)
            print(f'metadata: ghi {res["ok"]} chuỗi -> {out_meta} (tại chỗ {res["inplace"]}, đẩy ra cuối file {res["moved"]}; '
                  f'bỏ qua vì dài hơn gốc {res["long"]}, bị loại {res["rejected"]})')
            print('  theo loại:', res['by_kind'], '| metadata_relocate =', res['mode'], '| metadata_ui =', res['ui'])
            if res['long']:
                print('  ', res['long'], 'chuỗi dịch dài hơn chỗ gốc, còn tiếng Nhật: xem logs/metadata_skipped_long.txt')
        else:
            if os.path.exists(out_meta + '.tmp'): os.remove(out_meta + '.tmp')
            print('metadata: không có chuỗi nào để ghi; xem logs/metadata_patch_report.txt')
    os.makedirs('logs', exist_ok=True)
    open('logs/build_errors.txt', 'w', encoding='utf-8').write('\n'.join(errors))
    print(f'{len(errors)} dòng lỗi thẻ (giữ tiếng Nhật), xem logs/build_errors.txt')


if __name__ == '__main__':
    main()
