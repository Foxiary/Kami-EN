"""LIÊN KẾT TỪ ĐIỂN: đọc sheet Dictionary (ID | Từ JP | Giải thích JP) và tạo sheet Dictionary_items
có cùng layout dịch (ID | Gốc | Bản dịch | Loại | Ngữ cảnh | Ghi chú). Chỉ liên kết khi chuỗi khớp CHÍNH XÁC
với một mục duy nhất trong bảng string literal của global-metadata.dat. Mục không khớp được ghi vào Ghi chú.
Dùng: python tools/dict_link.py --meta global-metadata.dat --xlsx Translation_EN.xlsx
Khi thêm từ điển mới: thêm dòng vào sheet Dictionary, chạy lại tool này, rồi chạy TRANSLATE và BUILD.
"""
import argparse, struct, collections, openpyxl
from openpyxl.styles import PatternFill, Font
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

LIT_OFF, LIT_BYTES, DATA_OFF = 256, 141344, 141600
YEL = PatternFill('solid', fgColor='FFF2CC')

def literals(path):
    b = open(path, 'rb').read()
    out = []
    for i in range(LIT_BYTES // 8):
        L, di = struct.unpack_from('<II', b, LIT_OFF + 8 * i)
        out.append(b[DATA_OFF + di: DATA_OFF + di + L].decode('utf-8', 'replace'))
    return out

def clean(t): return ILLEGAL_CHARACTERS_RE.sub('', str(t or ''))

def link(meta, xlsx, out_xlsx=None):
    lits = literals(meta)
    index = collections.defaultdict(list)
    for i, t in enumerate(lits):
        if t: index[clean(t)].append(i)
    wb = openpyxl.load_workbook(xlsx)
    d = wb['Dictionary']
    new = wb.create_sheet('Dictionary_items') if 'Dictionary_items' not in wb.sheetnames else wb['Dictionary_items']
    # Giữ bản dịch đã có (do TRANSLATE hoặc người dịch điền) trước khi dựng lại các dòng: trước đây chạy lại DICT_LINK
    # xóa hết bản dịch trong Dictionary_items nếu sheet Dictionary không có sẵn bản dịch đó.
    old_by_id, old_by_src, old_rows = {}, {}, {}
    for r in new.iter_rows(min_row=1, values_only=True):
        if r and r[0] and str(r[0]).startswith('DICT|'):
            old_rows[str(r[0])] = list(r[:6]) + [None] * (6 - len(r[:6]))
            if len(r) > 2 and r[2] and str(r[2]).strip():
                old_by_id[str(r[0])] = r[2]
                old_by_src.setdefault((str(r[0]).split('|')[2], str(r[1] or '')), r[2])
    gen_ids, gen_idx = set(), set()
    if new.max_row > 1: new.delete_rows(2, new.max_row)
    # Ghi tiêu đề bằng new.cell(1, j): dùng new['A1'] + append() làm tiêu đề rơi xuống hàng 2 (openpyxl coi hàng 1 đã dùng),
    # khi đó TRANSLATE không nhận ra sheet này.
    for j, h in enumerate(['ID', 'Tiếng Nhật / gốc', 'Bản dịch tiếng Anh', 'Loại text', 'Ngữ cảnh', 'Ghi chú của người dịch'], 1):
        new.cell(1, j).value = h
        new.cell(1, j).font = Font(bold=True)

    def old_tr(key, kind, src):
        return old_by_id.get(key) or old_by_src.get((kind, src))

    def add(key, kind, src, vn_kind, ctx, note):
        tr = old_tr(key, kind, src)
        gen_ids.add(key)
        if key.split('|')[-1].isdigit(): gen_idx.add(key.split('|')[-1])
        new.append([key, src, tr, vn_kind, ctx, note])
        if tr is None and note == '':
            new.cell(new.max_row, 3).fill = YEL
    stats = collections.Counter()
    for r in d.iter_rows(min_row=2, values_only=True):
        if not r or not r[0]: continue
        code, term, expl = str(r[0]), clean(r[1]), clean(r[2])
        # từ (tên mục)
        if term:
            idx = index.get(term, [])
            if len(idx) == 1:
                add(f'DICT|{code}|term|{idx[0]}', 'term', term, 'từ điển (tên mục)', f'chỉ số {idx[0]}', '')
                stats['từ: liên kết'] += 1
            else:
                add(f'DICT|{code}|term|', 'term', term, 'từ điển (tên mục)', '', f'không liên kết ({len(idx)} kết quả)')
                stats['từ: không liên kết'] += 1
        # giải thích
        if expl:
            idx = index.get(expl, [])
            if len(idx) == 1:
                add(f'DICT|{code}|def|{idx[0]}', 'def', expl, 'từ điển (giải thích)', f'chỉ số {idx[0]}', '')
                stats['giải thích: liên kết'] += 1
            else:
                add(f'DICT|{code}|def|', 'def', expl, 'từ điển (giải thích)', '', f'không liên kết ({len(idx)} kết quả)')
                stats['giải thích: không liên kết'] += 1
    # Dòng đã có từ trước mà sheet Dictionary không tạo lại được (ví dụ giải thích đã gắn tay): GIỮ LẠI, không làm mất bản dịch.
    kept = 0
    for key, row in old_rows.items():
        last = key.split('|')[-1]
        if key not in gen_ids and last.isdigit() and last not in gen_idx:
            new.append(row); kept += 1
    stats['giữ lại dòng cũ'] = kept
    for col, w in zip('ABCDEF', (30, 60, 50, 22, 20, 36)): new.column_dimensions[col].width = w
    tmp = (out_xlsx or xlsx) + '.tmp'
    wb.save(tmp)
    import os; os.replace(tmp, out_xlsx or xlsx)
    return dict(stats)

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--meta', required=True); ap.add_argument('--xlsx', required=True)
    import sys
    if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = ap.parse_args()
    print(link(a.meta, a.xlsx))
