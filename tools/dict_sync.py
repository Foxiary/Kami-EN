"""ĐỒNG BỘ TỪ ĐIỂN: lấy bản dịch đã có ở các sheet khác (cùng chữ tiếng Nhật) điền vào sheet Dictionary,
rồi tạo Dictionary_items (qua dict_link) để build. Chạy bằng DICT_LINK.bat sau khi đã tìm được bản dịch.
Dùng: python tools/dict_sync.py --xlsx Translation_EN.xlsx --meta global-metadata.dat
"""
import argparse, os, openpyxl
import dict_link as DL

SKIP = {'TOC', 'Dictionary', 'Dictionary_items', 'Dict_unlinked', 'Huong_dan', 'Trung_lap', 'Ten_log', 'XungHo_log', 'Fit_check'}

def translations_by_source(wb):
    m = {}
    for ws in wb.worksheets:
        if ws.title in SKIP or ws.cell(1, 1).value != 'ID': continue
        for r in ws.iter_rows(min_row=2, values_only=True):
            if len(r) >= 3 and r[1] and r[2] and str(r[2]).strip():
                m.setdefault(str(r[1]).strip(), str(r[2]).strip())
    return m

def apply_unlinked(wb):
    """Dict_unlinked: nhập mã vào cột D -> đưa giải thích vào sheet Dictionary (để dict_link liên kết)."""
    if 'Dict_unlinked' not in wb.sheetnames: return 0
    d = wb['Dictionary']
    rows = {str(d.cell(r, 1).value): r for r in range(2, d.max_row + 1) if d.cell(r, 1).value}
    n = 0
    for r in wb['Dict_unlinked'].iter_rows(min_row=2, values_only=True):
        if not r or not r[3] or not r[1]: continue
        code = str(r[3]).strip(); jp = str(r[1]).strip()
        if code in rows:
            rr = rows[code]
            if not d.cell(rr, 3).value:
                d.cell(rr, 3).value = jp; n += 1
        else:
            d.append([code, None, jp, None, None, 'thêm từ Dict_unlinked'])
            rows[code] = d.max_row; n += 1
    return n

def fill_unlinked_translations(wb, src):
    if 'Dict_unlinked' not in wb.sheetnames: return 0
    ws = wb['Dict_unlinked']; n = 0
    for r in range(2, ws.max_row + 1):
        jp = str(ws.cell(r, 2).value or '').strip()
        if jp and not ws.cell(r, 3).value and jp in src:
            ws.cell(r, 3).value = src[jp]; n += 1
    return n

def sync(xlsx, meta):
    wb = openpyxl.load_workbook(xlsx)
    src = translations_by_source(wb)
    added = apply_unlinked(wb)
    unl_tr = fill_unlinked_translations(wb, src)
    d = wb['Dictionary']
    if d.cell(1, 4).value is None:
        d.cell(1, 4, 'Bản dịch từ'); d.cell(1, 5, 'Bản dịch giải thích')
    got_term = got_def = 0
    for ri in range(2, d.max_row + 1):
        term = str(d.cell(ri, 2).value or '').strip()
        expl = str(d.cell(ri, 3).value or '').strip()
        if term and term in src and not d.cell(ri, 4).value:
            d.cell(ri, 4).value = src[term]; got_term += 1
        if expl and expl in src and not d.cell(ri, 5).value:
            d.cell(ri, 5).value = src[expl]; got_def += 1
    tmp = xlsx + '.tmp'; wb.save(tmp); os.replace(tmp, xlsx)
    # đưa bản dịch vào Dictionary_items sau khi liên kết
    stats = DL.link(meta, xlsx)
    wb = openpyxl.load_workbook(xlsx)
    d = wb['Dictionary']; di = wb['Dictionary_items']
    tr = {}
    for r in d.iter_rows(min_row=2, values_only=True):
        if r and r[0]:
            tr[(str(r[0]), 'term')] = r[3]; tr[(str(r[0]), 'def')] = r[4]
    filled = 0
    for ri in range(2, di.max_row + 1):
        key = str(di.cell(ri, 1).value or '')
        if not key.startswith('DICT|'): continue
        parts = key.split('|')
        code, kind = parts[1], parts[2]
        v = tr.get((code, 'term' if kind == 'term' else 'def'))
        if v and not di.cell(ri, 3).value:
            di.cell(ri, 3).value = v; filled += 1
    tmp = xlsx + '.tmp'; wb.save(tmp); os.replace(tmp, xlsx)
    return dict(bản_dịch_từ=got_term, bản_dịch_giải_thích=got_def, dict_items_điền=filled, unlinked_đã_nhập=added, unlinked_có_bản_dịch=unl_tr, liên_kết=stats)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', required=True); ap.add_argument('--meta', required=True)
    import sys
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = ap.parse_args()
    print(sync(a.xlsx, a.meta))
