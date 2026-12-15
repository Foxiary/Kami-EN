"""KIỂM TRA / SỬA TÊN: kiểm tra mọi bản dịch có dùng đúng tên tiếng Anh cho tên tiếng Nhật trong bảng.
Dùng:  python tools/name_check.py --xlsx Translation_EN.xlsx [--kami kami_xưng_hô.csv] [--extra names_extra.csv] [--fix]

Bảng tên gồm 2 nguồn:
  kami_xưng_hô.csv   bảng gốc (JP, EN, giới tính)
  names_extra.csv    bạn tự thêm: JP, EN, WRONG, giới tính
                     WRONG = các cách viết sai hay gặp, cách nhau bởi dấu |  (ví dụ: Kyo|Kiyo)
                     Nếu trùng JP với bảng gốc thì dòng trong names_extra ghi đè.

Kết quả:
  - Dòng có tên tiếng Nhật nhưng bản dịch không có tên tiếng Anh đúng -> sheet Ten_log (THIẾU TÊN).
  - Với --fix: nếu bản dịch có một cách viết sai trong WRONG thì thay bằng tên đúng (SỬA).
"""
import argparse, csv, re, difflib
import openpyxl

JP_RE = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')
from openpyxl.styles import PatternFill
RED = PatternFill('solid', fgColor='F4B6B6')
GREEN = PatternFill('solid', fgColor='B7E4B0')
SKIP = {'TOC', 'Huong_dan', 'Trung_lap', 'XungHo_log', 'Fit_check', 'Ten_log'}


def norm(s):
    return re.sub(r'\s+', '', s or '')


def load_base(path):
    out = {}
    for line in open(path, encoding='utf-8-sig').read().splitlines():
        cells = [c.strip() for c in line.split('\t') if c.strip()]
        if len(cells) < 2:
            continue
        jp = next((c for c in cells if JP_RE.search(c)), None)
        if not jp:
            continue
        i = cells.index(jp)
        en = cells[i + 1] if i + 1 < len(cells) and not JP_RE.search(cells[i + 1]) else ''
        if en:
            out[jp] = {'en': en, 'wrong': []}
    return out


def load_extra(path, table):
    try:
        rows = list(csv.reader(open(path, encoding='utf-8-sig')))
    except FileNotFoundError:
        return table, 0
    n = 0
    for r in rows[1:]:                          # bỏ dòng tiêu đề
        if len(r) < 2 or not r[0].strip() or not r[1].strip():
            continue
        jp, en = r[0].strip(), r[1].strip()
        wrong = [w.strip() for w in (r[2] if len(r) > 2 else '').split('|') if w.strip()]
        table[jp] = {'en': en, 'wrong': wrong}
        n += 1
    return table, n


def match_names(jp, table):
    """Tìm các tên trong câu tiếng Nhật, ưu tiên tên dài trước, mỗi vị trí chỉ được một tên.
    Ví dụ: '来実 ハルカ' khớp cả họ tên, không khớp riêng 'ハルカ' ở cùng vị trí."""
    nj = norm(jp)
    used = [False] * len(nj)
    matched = []
    for name_jp in sorted(table, key=lambda n: -len(norm(n))):
        nn = norm(name_jp)
        if not nn:
            continue
        start = 0
        while True:
            i = nj.find(nn, start)
            if i < 0:
                break
            if not any(used[i:i + len(nn)]):
                for k in range(i, i + len(nn)):
                    used[k] = True
                matched.append(name_jp)
            start = i + 1
    return matched


def has_phrase(en, phrase):
    return bool(re.search(rf'(?<![A-Za-z]){re.escape(phrase)}(?![A-Za-z])', en))



def fuzzy_fix(en, expected_tokens, jp_has_name):
    """Thay các từ Latin gần giống (độ giống >= 0.8) với một token tên đúng, chỉ khi JP có tên đó."""
    changes = []
    for tok in expected_tokens:
        if len(tok) < 4: continue
        for m in set(re.findall(r'\b[A-Z][a-z]{3,}\b', en)):
            if m == tok or m in expected_tokens: continue
            if difflib.SequenceMatcher(None, m.lower(), tok.lower()).ratio() >= 0.8:
                en = re.sub(rf'\b{re.escape(m)}\b', tok, en)
                changes.append(f'{m} -> {tok} (gần giống)')
    return en, changes

def check_row(jp, en, table, fix):
    """Trả về (bản mới, [lỗi thiếu tên], [các thay đổi]).
    - Tên cả họ tên thì bản dịch phải có cả họ tên; chỉ có tên thì chỉ được có tên; chỉ có họ thì chỉ có họ.
    - Bản dịch dùng họ tên (hoặc họ) khi tiếng Nhật chỉ có tên thì bị sửa về đúng dạng."""
    issues, changes = [], []
    matched = match_names(jp, table)
    expected = {table[n]['en'] for n in matched}
    for name_jp in matched:
        info = table[name_jp]
        full = info['en']
        if has_phrase(en, full):
            continue
        tokens = full.split()
        if all(re.search(rf'\b{re.escape(t)}\b', en) for t in tokens):
            continue
        fixed = False
        for w in info['wrong']:
            if has_phrase(en, w):
                if fix:
                    en = re.sub(rf'(?<![A-Za-z]){re.escape(w)}(?![A-Za-z])', full, en)
                changes.append(f'{w} -> {full}')
                fixed = True
        if not fixed or (fix and not all(re.search(rf'\b{re.escape(t)}\b', en) for t in tokens)):
            issues.append(f'{name_jp} (đúng: {full})')
    # dạng sai: tiếng Nhật không có họ, nhưng bản dịch lại có họ tên (hoặc ngược lại)
    for name_jp, info in table.items():
        if name_jp in matched or not info['en']:
            continue
        for m in matched:
            short = table[m]['en']
            if short == info['en'] or short not in info['en'].split() and short not in info['en']:
                continue
            if not (set(short.split()) < set(info['en'].split())):
                continue
            if has_phrase(en, info['en']):
                if fix:
                    en = re.sub(rf'(?<![A-Za-z]){re.escape(info["en"])}(?![A-Za-z])', short, en)
                changes.append(f'{info["en"]} -> {short} (tiếng Nhật chỉ có {table[m]["en"] and m})')
            break
    if fix:
        toks = {w for n in matched for w in table[n]['en'].split()}
        en, extra = fuzzy_fix(en, toks, bool(matched))
        changes += extra
    return en, issues, changes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--kami', default='data/kami_xung_ho.csv')
    ap.add_argument('--extra', default='data/names_extra.csv')
    ap.add_argument('--fix', action='store_true')
    ap.add_argument('--color', action='store_true', default=True)
    ap.add_argument('--no-color', dest='color', action='store_false')
    ap.add_argument('--off', action='store_true', help='tắt kiểm tra tên (config checks.name_check=false)')
    ap.add_argument('--on-missing', default='mark', choices=['mark', 'clear', 'none'],
                    help='mark: tô đỏ; clear: xóa bản dịch để TRANSLATE dịch lại; none: không làm gì')
    a = ap.parse_args()
    if a.off:
        print('kiểm tra tên đang tắt trong config'); return
    table, n_extra = load_extra(a.extra, load_base(a.kami))
    wb = openpyxl.load_workbook(a.xlsx)
    log, n_fix, n_issue, n_rows = [], 0, 0, 0
    cleared = []
    for ws in wb.worksheets:
        if ws.title in SKIP or ws.cell(1, 1).value != 'ID':
            continue
        for ri in range(2, ws.max_row + 1):
            uid, jp, en = ws.cell(ri, 1).value, ws.cell(ri, 2).value, ws.cell(ri, 3).value
            if not uid or not jp or not en:
                continue
            n_rows += 1
            new, issues, changes = check_row(str(jp), str(en), table, a.fix)
            if a.color and a.on_missing != 'none' and (changes or issues):
                ws.cell(ri, 3).fill = RED if issues else GREEN
            if changes:
                log.append((str(uid), str(jp), str(en), new if a.fix else '', 'SỬA: ' + '; '.join(changes)))
                n_fix += 1
                if a.fix and new != str(en):
                    ws.cell(ri, 3).value = new
            if issues and a.on_missing == 'clear':
                ws.cell(ri, 3).value = None      # xóa để TRANSLATE dịch lại dòng này
                ws.cell(ri, 3).fill = RED
                cleared.append(str(uid))
            if issues:
                log.append((str(uid), str(jp), str(en), '', 'THIẾU TÊN: ' + '; '.join(issues)))
                n_issue += 1
    import os as _os
    _os.makedirs('logs', exist_ok=True)
    open('logs/name_cleared.txt', 'w', encoding='utf-8').write('\n'.join(cleared))
    tmp = a.xlsx + '.tmp'
    wb.save(tmp)
    import os
    os.replace(tmp, a.xlsx)
    print(f'bảng tên: {len(table)} tên ({n_extra} tên thêm trong {a.extra}); kiểm tra {n_rows} dòng')
    print(f'sửa được: {n_fix} dòng' + (' (đã sửa tự động)' if a.fix else ' (chỉ báo, chưa sửa)'))
    print(f'thiếu tên: {n_issue} dòng (đã tô đỏ ô cột C; xem từng ô để sửa tay hoặc thêm cách viết vào names_extra.csv)')


if __name__ == '__main__':
    main()
