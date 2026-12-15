"""Tạo Translation_EN.xlsx từ kịch bản .kaiso trong resources.assets.
Dùng:  python tools/make_workbook.py --res /đường/dẫn/resources.assets --kami "kami_xưng_hô.csv" --out Translation_EN.xlsx
Ra thêm dialogue_map.json (ID -> vị trí dòng) để BUILD đọc lại đúng chỗ cần ghi."""
import argparse, collections, csv, json, re, struct, sys
import openpyxl
from openpyxl.styles import PatternFill, Font, Alignment
from serialized import SerializedFile
import kaiso

YELLOW = PatternFill('solid', fgColor='FFF2CC')
HEAD = PatternFill('solid', fgColor='1F4E78')
JP_RE = re.compile(r'[\u3040-\u30ff\u3400-\u9fff\uff00-\uffef]')


def load_scripts(res_path):
    s = SerializedFile(res_path)
    scripts = []
    for pid in s.objs:
        if s.class_id(pid) != 49:
            continue
        name, data, _ = kaiso.read_textasset(s.raw(pid))
        if kaiso.is_kaiso(data):
            text = data.decode('utf-16')[1:]          # bỏ BOM
            scripts.append((name, pid, text))
    scripts.sort(key=lambda x: x[0])
    return scripts


def load_names(path):
    """kami_xưng_hô.csv: cột JP, cột EN, cột giới tính (ô trống bị bỏ qua, file có dòng BOM/CRLF lạ)."""
    rows = []
    raw = open(path, encoding='utf-8-sig').read()
    for line in raw.splitlines():
        cells = [c.strip() for c in line.split('\t')]
        cells = [c for c in cells if c]
        if len(cells) < 2:
            continue
        jp = next((c for c in cells if JP_RE.search(c)), None)
        if not jp:
            continue
        i = cells.index(jp)
        en = cells[i + 1] if i + 1 < len(cells) and not JP_RE.search(cells[i + 1]) else ''
        gender = next((c for c in cells if c in ('Male', 'Female')), '')
        if en:
            rows.append((jp, en, gender))
    seen, out = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0]); out.append(r)
    return out


def sheet_name(fname):
    base = fname[:-len('.kaiso')] if fname.endswith('.kaiso') else fname
    return base[:31]


def header(ws, cols, widths):
    ws.append(cols)
    for c in ws[1]:
        c.fill, c.font = HEAD, Font(bold=True, color='FFFFFF')
    for i, w in enumerate(widths):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = w
    ws.freeze_panes = 'A2'


COLS = ['ID', 'Tiếng Nhật / gốc', 'Bản dịch tiếng Anh', 'Loại text', 'Ngữ cảnh', 'Ghi chú của người dịch']
WIDTHS = [30, 60, 60, 16, 40, 40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--res', required=True)
    ap.add_argument('--kami', required=True)
    ap.add_argument('--level0', default='')
    ap.add_argument('--variant', default='plain', choices=['both', 'plain', 'kaiso'])
    ap.add_argument('--out', default='Translation_EN.xlsx')
    ap.add_argument('--map', default='dialogue_map.json')
    a = ap.parse_args()

    all_scripts = load_scripts(a.res)
    keep = kaiso.select([x[0] for x in all_scripts], a.variant)
    scripts = [x for x in all_scripts if x[0] in keep]
    print('bản kịch bản dùng:', a.variant, '->', len(scripts), 'kịch bản')
    print('kịch bản:', len(scripts))
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    toc = wb.create_sheet('TOC')
    names = load_names(a.kami)
    ws_c = wb.create_sheet('Character_names')
    header(ws_c, COLS, WIDTHS)
    for jp, en, g in names:
        ws_c.append([f'Character|{jp}', jp, en, 'Tên nhân vật', f'Giới tính: {g or "?"}', ''])
        ws_c.cell(ws_c.max_row, 3).fill = YELLOW

    dmap = {}
    speakers = collections.Counter()
    ep_sheets = []
    total = merged = 0
    groups_in, first_of = kaiso.group_units([(n, t) for n, _, t in scripts])
    count_of = collections.Counter(first_of.values())
    dup_members = {}
    groups = kaiso.content_groups([(n, t) for n, _, t in scripts])
    for rep, mem, _ in groups:
        dup_members[rep] = mem
    skipped_sheets = []
    merged = 0
    for fname, pid, text in scripts:
        units = groups_in.get(fname, [])
        rows = [u for u in units if first_of[f'{fname}|{u["line"]}'] == f'{fname}|{u["line"]}']
        if not rows:
            skipped_sheets.append(fname)              # toàn bộ trùng với kịch bản khác
            continue
        sn = sheet_name(fname)
        ws = wb.create_sheet(sn)
        header(ws, COLS, WIDTHS)
        for u in rows:
            uid = f'{fname}|{u["line"]}'
            jp = '\n'.join(u['lines'])
            spk = u['speaker']
            if spk:
                speakers[spk] += 1
            kind = 'Thoại' if spk else 'Lời dẫn'
            ctx = f'{fname} / dòng {u["line"]}' + (f' / người nói: {spk}' if spk else '')
            dups = dup_members.get(uid, [])
            note = (f'Trùng nội dung ở {len(dups)} chỗ khác (không gộp): ' + ', '.join(dups[:5]) + (' ...' if len(dups) > 5 else '')) if dups else ''
            ws.append([uid, jp, '', kind, ctx, note])
            ws.cell(ws.max_row, 3).fill = YELLOW
            dmap[uid] = {'script': fname, 'start': u['line'], 'end': u['end'], 'speaker': spk}
            total += 1
        ep_sheets.append((sn, len(rows)))

    import ui
    ws_u = wb.create_sheet('UI_texts')
    header(ws_u, COLS, WIDTHS)
    ui_hits = ui.find_ui(a.level0) if a.level0 else []
    ui_seen = set()
    for pid, off, t in ui_hits:
        if t in ui_seen:
            continue                              # cùng chữ, chỉ cần dịch một lần
        ui_seen.add(t)
        n = sum(1 for _, _, x in ui_hits if x == t)
        ws_u.append([f'UI|{pid}|{off}', t, '', 'Giao diện', f'level0 / MonoBehaviour / {n} chỗ', ''])
        ws_u.cell(ws_u.max_row, 3).fill = YELLOW

    ws_t = wb.create_sheet('Trung_lap')
    header(ws_t, ['ID đại diện', 'Số lần xuất hiện', 'Người nói', 'Lời thoại (gốc)', 'Các ID trùng', 'Ghi chú'],
           [30, 14, 16, 60, 80, 20])
    dup_rows = [(rep, len(members) + 1, members) for rep, members in dup_members.items()]
    dup_rows = [r for r in dup_rows if r[1] > 1]
    lookup = {}
    for fname, pid, text in scripts:
        for u in groups_in.get(fname, []):
            lookup.setdefault(f'{fname}|{u["line"]}', (u['speaker'], '\n'.join(u['lines'])))
    dup_rows.sort(key=lambda r: -r[1])
    for rep, n_occ, members in dup_rows:
        sp, jp = lookup.get(rep, ('', ''))
        ws_t.append([rep, n_occ, sp, jp, ', '.join(members), 'Dùng chung 1 bản dịch'])
    ws_s = wb.create_sheet('Speaker_labels', 2)
    header(ws_s, COLS, WIDTHS)
    for spk, n in speakers.most_common():
        if spk == '%name%':
            continue                     # %name% đứng một mình là tên nhân vật chính, game tự thay
        # %name%の母, %name%？ ... là tên người nói KHÁC: phải có dòng dịch (trước đây bị bỏ nên build để nguyên tiếng Nhật)
        ws_s.append([f'Speaker|{spk}', spk, '', 'Người nói', f'{n} dòng thoại', ''])
        ws_s.cell(ws_s.max_row, 3).fill = YELLOW

    # TOC
    toc.append(['Sheet', 'Số dòng', 'Đã dịch', 'Hoàn thành'])
    toc.append(['Tổng (dòng duy nhất)', total, '', '', 'Dòng trùng đã gộp:', merged])
    for sn, n in ep_sheets:
        toc.append([sn, n])
    toc.append([])
    toc.append(['Kịch bản không có sheet riêng (toàn bộ trùng)'] + skipped_sheets)
    hd = wb.create_sheet('Huong_dan')
    for line in [
        ['Mục', 'Cách dùng'],
        ['Bản dịch', 'Chỉ điền cột C (ô vàng). Cột B là gốc tiếng Nhật, không sửa.'],
        ['ID', 'file.kaiso|số dòng trong kịch bản. BUILD dùng ID này để ghi lại đúng chỗ.'],
        ['Người nói', '%name% là tên nhân vật chính (game tự thay), giữ nguyên trong bản dịch.'],
        ['Lời dẫn', 'Dòng không có người nói (mô tả, không có ＠).'],
        ['Chỗ thiếu', 'UI (menu, nút) chưa tách ra; chữ trong ảnh và font chưa xử lý.'],
    ]:
        hd.append(line)
    hd.column_dimensions['A'].width = 18
    hd.column_dimensions['B'].width = 100

    wb.save(a.out)
    json.dump(dmap, open(a.map, 'w', encoding='utf-8'), ensure_ascii=False)
    print('dòng duy nhất:', total, '| dòng trùng đã gộp:', merged, '| kịch bản gộp hẳn:', len(skipped_sheets), '| sheet kịch bản:', len(ep_sheets), '| người nói:', len(speakers))
    print('đã ghi', a.out, 'và', a.map)


if __name__ == '__main__':
    main()
