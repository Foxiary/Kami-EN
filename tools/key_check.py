"""KEY_CHECK: kiểm tra thẻ và khóa giữa tiếng Nhật (cột B) và bản dịch (cột C).
Khóa gồm: thẻ <...>, {n}, %name%, %family%. Dòng sai khóa được tô tím ở cột C.
Dùng:  python tools/key_check.py --xlsx Translation_EN.xlsx [--clear] [--off]
  --clear : xóa bản dịch sai khóa để TRANSLATE dịch lại (chỉ khi config key_check.on_mismatch = clear)
"""
import argparse, collections, json, os, re
import openpyxl
from openpyxl.styles import PatternFill

KEY = re.compile(r'<[^>]+>|\{\d+\}|%name%|%family%')
PURPLE = PatternFill('solid', fgColor='D9B3FF')
SKIP = {'TOC', 'Huong_dan', 'Trung_lap'}


def keys(t):
    return collections.Counter(KEY.findall(t or ''))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--clear', action='store_true')
    ap.add_argument('--off', action='store_true')
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding='utf-8')) if os.path.exists(a.config) else {}
    kc = cfg.get('key_check', {})
    if a.off or not cfg.get('checks', {}).get('key_check', True):
        print('kiểm tra khóa đang tắt trong config'); return
    clear = a.clear or kc.get('on_mismatch') == 'clear'
    wb = openpyxl.load_workbook(a.xlsx)
    bad = checked = cleared = 0
    for ws in wb.worksheets:
        if ws.title in SKIP or ws.cell(1, 1).value != 'ID' or ws.cell(1, 3).value is None:
            continue
        for ri in range(2, ws.max_row + 1):
            jp, en = ws.cell(ri, 2).value, ws.cell(ri, 3).value
            if not jp or not en:
                continue
            checked += 1
            if keys(str(jp)) != keys(str(en)):
                bad += 1
                ws.cell(ri, 3).fill = PURPLE
                if clear:
                    ws.cell(ri, 3).value = None
                    cleared += 1
    tmp = a.xlsx + '.tmp'
    wb.save(tmp)
    os.replace(tmp, a.xlsx)
    print(f'kiểm tra {checked} dòng; sai khóa {bad} (tô tím)' + (f'; đã xóa {cleared} để dịch lại' if clear else ''))


if __name__ == '__main__':
    main()
