"""FIX_XUNGHO: kiểm tra tên và đại từ he/she theo bảng xưng hô kami_xưng_hô.csv (không dùng bảng của game khác).
Dùng:  python tools/fix_xungho.py --xlsx Translation_EN.xlsx --kami "kami_xưng_hô.csv" [--dry-run]
- Tên: nếu tiếng Nhật có tên nhân vật trong bảng mà bản dịch không có họ/tên tiếng Anh tương ứng -> ghi KIỂM TRA TÊN.
- Đại từ: 彼女 trong nguồn mà bản dịch chỉ có he/him/his (hoặc ngược lại) và chỉ có một loại -> tự đổi.
  Có cả he lẫn she, hoặc đại từ không khớp với nguồn -> ghi KIỂM TRA ĐẠI TỪ, không tự sửa.
- Mọi dòng bị đổi hoặc bị kiểm tra đều vào sheet XungHo_log.
"""
import argparse, re
import openpyxl
from openpyxl.styles import PatternFill

HE = re.compile(r'\b(he|him|his|himself)\b', re.I)
SHE = re.compile(r'\b(she|her|hers|herself)\b', re.I)
JP_HE = re.compile(r'彼(?!女|ら)')
JP_SHE = re.compile(r'彼女')
TO_SHE = {'he': 'she', 'him': 'her', 'his': 'her', 'himself': 'herself'}
TO_HE = {'she': 'he', 'her': 'him', 'hers': 'his', 'herself': 'himself'}
JP_RE = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')


def load_table(path):
    """kami_xưng_hô.csv: cột JP, EN, giới tính. Trả về list (jp, [các từ tiếng Anh], giới tính)."""
    rows = []
    for line in open(path, encoding='utf-8-sig').read().splitlines():
        cells = [c.strip() for c in line.split('\t') if c.strip()]
        if len(cells) < 2:
            continue
        jp = next((c for c in cells if JP_RE.search(c)), None)
        if not jp:
            continue
        i = cells.index(jp)
        en = cells[i + 1] if i + 1 < len(cells) and not JP_RE.search(cells[i + 1]) else ''
        gender = next((c for c in cells if c in ('Male', 'Female')), '')
        if en:
            rows.append((jp, en.split(), gender))
    return rows


def swap(text, mapping):
    def rep(m):
        w = m.group(0)
        new = mapping.get(w.lower(), w)
        return new.capitalize() if w[0].isupper() else new
    return re.sub(r'\b(' + '|'.join(mapping) + r')\b', rep, text, flags=re.I)


def name_issues(jp, en, table):
    """Tên trong nguồn mà bản dịch thiếu từ tiếng Anh tương ứng."""
    bad = []
    nospace = re.sub(r'\s+', '', jp)
    for tjp, ten, _ in table:
        if re.sub(r'\s+', '', tjp) in nospace and not any(re.search(rf'\b{re.escape(w)}\b', en) for w in ten):
            bad.append(tjp)
    return bad


def fix_pronouns(jp, en):
    """Trả về (bản mới, lý do, cần_kiểm_tra)."""
    he_src, she_src = bool(JP_HE.search(jp)), bool(JP_SHE.search(jp))
    he_en, she_en = bool(HE.search(en)), bool(SHE.search(en))
    if she_src and not he_src and he_en and not she_en:
        return swap(en, TO_SHE), 'he -> she (theo 彼女)', False
    if he_src and not she_src and she_en and not he_en:
        return swap(en, TO_HE), 'she -> he (theo 彼)', False
    if (she_src or he_src) and (he_en or she_en) and (
            (she_src and not she_en) or (he_src and not he_en) or (she_en and he_en)):
        return en, 'đại từ không khớp hoặc có cả he lẫn she', True
    return en, '', False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--kami', default='data/kami_xung_ho.csv')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--off', action='store_true')
    a = ap.parse_args()
    if a.off:
        print('kiểm tra xưng hô đang tắt trong config'); return
    table = load_table(a.kami)
    wb = openpyxl.load_workbook(a.xlsx)
    log, changed, checked = [], 0, 0
    for ws in wb.worksheets:
        if ws.title in ('TOC', 'Huong_dan', 'Trung_lap', 'XungHo_log', 'Character_names', 'Speaker_labels', 'UI_texts') or ws.cell(1, 1).value != 'ID':
            continue
        for ri in range(2, ws.max_row + 1):
            uid, jp, en = ws.cell(ri, 1).value, ws.cell(ri, 2).value, ws.cell(ri, 3).value
            if not uid or not jp or not en:
                continue
            checked += 1
            jp, en = str(jp), str(en)
            notes = []
            miss = name_issues(jp, en, table)
            if miss:
                log.append((str(uid), jp, en, '', 'KIỂM TRA TÊN: ' + ', '.join(miss)))
                if not a.dry_run: ws.cell(ri, 3).fill = PatternFill('solid', fgColor='FFE699')
            new, why, check = fix_pronouns(jp, en)
            if check:
                log.append((str(uid), jp, en, '', 'KIỂM TRA ĐẠI TỪ: ' + why))
                if not a.dry_run: ws.cell(ri, 3).fill = PatternFill('solid', fgColor='F8CBAD')
            elif new != en:
                log.append((str(uid), jp, en, new, why))
                changed += 1
                if not a.dry_run:
                    ws.cell(ri, 3).value = new
                    note = str(ws.cell(ri, 6).value or '')
                    ws.cell(ri, 6).value = (note + ' | XH').strip(' |')
    if not a.dry_run:
        tmp = a.xlsx + '.tmp'
        wb.save(tmp)
        import os
        os.replace(tmp, a.xlsx)
    print(f'kiểm tra {checked} dòng, tự sửa {changed}, ghi log {len(log)}' + (' (dry-run)' if a.dry_run else ''))


if __name__ == '__main__':
    main()
