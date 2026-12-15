"""TÌM CHỮ UI / SYSTEM và ẢNH UI.
Dùng:  python tools/find_system_text.py --res resources.assets --level0 level0 --meta global-metadata.dat [--out System_texts.xlsx]
Ra:
  System_texts.xlsx    danh sách chữ tiếng Nhật ngoài kịch bản (cùng layout ID | gốc | bản dịch) để dịch
  IMAGE_UI_report.txt  tên ảnh (.png) mà các layout UI tham chiếu: nút, menu, omikuji, ... (đây là ảnh, không phải chữ)
Nguồn chữ:
  level0          chuỗi UTF-8 trong object MonoBehaviour (UI scene)
  global-metadata IL2CPP: chuỗi trong code (hộp thoại hệ thống, mô tả hồi tưởng/gallery)
"""
import argparse, re, collections, struct, os
import openpyxl
from openpyxl.styles import PatternFill, Font
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
import ui
from serialized import SerializedFile
import kaiso

JP = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')
PATH = re.compile(r'Effect/|\.png|\.ltobj|\{\d|/$')
YEL = PatternFill('solid', fgColor='FFF2CC')
IMG_KW = re.compile(r'menu|auto|skip|log|save|load|title|btn|button|back|omikuji|omi|option|qload|gallery|memory|dictionary|bp|buttonset|monologue|adv_', re.I)


def level0_texts(path):
    return sorted({t for _, _, t in ui.find_ui(path)})


def metadata_texts(path):
    b = open(path, 'rb').read()
    out = set()
    for m in re.finditer(rb'[\x20-\x7e\x80-\xff]{2,}', b):
        try:
            t = m.group(0).decode('utf-8')
        except UnicodeDecodeError:
            continue
        if re.search('[\ufffe\uffff\ud800-\udfff]', t):
            continue                 # chuỗi rác nhị phân trong metadata
        t = re.sub(r'[\x00-\x08\x0b-\x1f\x7f-\x9f]', '', t).strip()
        if JP.search(t) and len(t) >= 2:
            out.add(t)
    return sorted(out)


def png_refs(res_path):
    s = SerializedFile(res_path)
    refs = collections.defaultdict(set)
    for p in s.objs:
        if s.class_id(p) != 49:
            continue
        n, d, _ = kaiso.read_textasset(s.raw(p))
        if kaiso.is_kaiso(d):
            continue
        for f in re.findall(rb'([A-Za-z0-9_\-]+\.png)', d):
            refs[f.decode()].add(n)
    return refs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--res', default='resources.assets')
    ap.add_argument('--level0', default='level0')
    ap.add_argument('--meta', default='global-metadata.dat')
    ap.add_argument('--out', default='System_texts.xlsx')
    a = ap.parse_args()

    rows = []
    for t in level0_texts(a.level0):
        rows.append(('level0', t))
    game_strings = []
    for t in metadata_texts(a.meta):
        if PATH.search(t):
            continue
        game_strings.append(t)
    for t in game_strings:
        rows.append(('global-metadata', t))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'System_texts'
    ws.append(['ID', 'Tiếng Nhật / gốc', 'Bản dịch tiếng Anh', 'Loại text', 'Nguồn', 'Ghi chú'])
    for c in ws[1]:
        c.font = Font(bold=True)
    for i, (src, t) in enumerate(rows, 1):
        kind = 'Hộp thoại hệ thống' if re.search(r'か？|ですか|しますか|ますか|\u3000', t) else \
               ('Mô tả hồi tưởng/gallery' if len(t) >= 20 else 'Giao diện')
        note = 'chuỗi nối nhiều mục, kiểm tra trước khi dịch' if re.search(r'[\u3040-\u30ff]{2,}.*[\u3040-\u30ff]{2,}.*[\u3040-\u30ff]{2,}', t) and len(t) > 40 and '<br>' not in t else ''
        t = ILLEGAL_CHARACTERS_RE.sub('', t)
        ws.append([f'SYS|{src}|{i}', t, '', kind, src, note])
        ws.cell(ws.max_row, 3).fill = YEL
    for col, w in zip('ABCDEF', (22, 60, 60, 24, 16, 40)):
        ws.column_dimensions[col].width = w
    tmp = a.out + '.tmp'
    wb.save(tmp)
    os.replace(tmp, a.out)

    refs = png_refs(a.res)
    ui_refs = {k: v for k, v in refs.items() if IMG_KW.search(k)}
    lines = ['ẢNH UI (tên file .png được layout tham chiếu). Đây là ẢNH, không phải chữ đọc được:', '']
    groups = collections.defaultdict(list)
    for k in sorted(ui_refs):
        groups[re.sub(r'[_\-\d].*$', '', k)].append(k)
    for g, ks in sorted(groups.items()):
        lines.append(f'[{g}]')
        for k in ks:
            lines.append(f'  {k}   <- layout: {", ".join(sorted(ui_refs[k])[:4])}')
        lines.append('')
    lines.append('Các ảnh khác được tham chiếu: ' + ', '.join(sorted(k for k in refs if k not in ui_refs)))
    os.makedirs('docs', exist_ok=True)
    open('docs/IMAGE_UI_report.txt', 'w', encoding='utf-8').write('\n'.join(lines))
    print(f'chữ hệ thống: {len(rows)} ({len(game_strings)} trong global-metadata, level0 {len(rows) - len(game_strings)})')
    print(f'ảnh UI được tham chiếu: {len(ui_refs)} file (xem docs/IMAGE_UI_report.txt)')
    print('đã ghi', a.out)


if __name__ == '__main__':
    main()
