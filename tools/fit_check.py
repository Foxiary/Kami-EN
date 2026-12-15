"""Kiểm tra độ dài bản dịch so với khung thoại (config.json -> layout).
Dùng:  python tools/fit_check.py --xlsx Translation_EN.xlsx [--config config.json] [--res source/Data/resources.assets]
Mặc định (layout.mode = "em"): đo theo CHIỀU RỘNG CHỮ THẬT của font game (textfit), cùng cách build_patch ngắt dòng:
  thoại 22 em x 3 dòng, độc thoại 26 em x 19 dòng. Dòng cần sang trang mới được tô cam.
layout.mode = "chars": quay về cách đếm ký tự cũ (dialogue_box, narration_max_lines)."""
import argparse, json, os, sys
import openpyxl
from build_patch import split_pages, visible_len, wrap_count


from openpyxl.styles import PatternFill
ORANGE = PatternFill('solid', fgColor='F8CBAD')
COLOR = True
NARR_MAX = 8


def em_fit(cfg, res):
    """Đối tượng textfit.Fit nếu bật chế độ em và đọc được font, ngược lại None."""
    lay = cfg.get('layout', {})
    if lay.get('mode', 'em') != 'em' or not os.path.exists(res):
        return None
    try:
        import textfit
        return textfit.Fit(textfit.FontMetrics.from_assets(res), lay)
    except Exception as e:
        print('không đọc được bảng độ rộng font, dùng cách đếm ký tự:', e)
        return None


def main():
    for st in (sys.stdout, sys.stderr):
        if hasattr(st, 'reconfigure'):
            st.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--res', default='source/Data/resources.assets')
    ap.add_argument('--off', action='store_true')
    a = ap.parse_args()
    if a.off:
        print('kiểm tra tràn dòng đang tắt trong config'); return
    cfg = json.load(open(a.config, encoding='utf-8'))
    box = cfg.get('dialogue_box', {'chars_per_line': 52, 'max_lines': 3})
    global NARR_MAX
    NARR_MAX = int(cfg.get('narration_max_lines', 8))
    name_max = cfg.get('name_max_chars', 16)
    fit = em_fit(cfg, a.res)
    print('chế độ đo:', 'chiều rộng chữ thật (em)' if fit else 'đếm ký tự')
    wb = openpyxl.load_workbook(a.xlsx)
    rows, n_ok, n_split = [], 0, 0
    for ws in wb.worksheets:
        if ws.title in ('TOC', 'Huong_dan', 'Trung_lap', 'XungHo_log', 'Fit_check') or ws.cell(1, 1).value != 'ID':
            continue
        for ri in range(2, ws.max_row + 1):
            uid, en, kind = ws.cell(ri, 1).value, ws.cell(ri, 3).value, ws.cell(ri, 4).value
            if not uid or not en:
                continue
            en = str(en)
            if str(uid).startswith(('Speaker|', 'Character|', 'UI|', 'SYS|')):
                continue                      # tên, UI không kiểm tra tràn dòng
            is_narr = (kind or '') != 'Thoại'
            if fit is not None:
                import textfit
                box = fit.box('narration' if is_narr else 'speech')
                flat = ' '.join(en.split())
                lines = textfit.wrap(flat, box['em'], fit.fm)
                pages = textfit.paginate(lines, int(box['max_lines']))
                if len(pages) > 1 and not is_narr:
                    ws.cell(ri, 3).fill = ORANGE
                    n_split += 1
                    rows.append((str(uid), 'thoại', len(lines), f'{len(lines)} dòng, sẽ tách thành {len(pages)} trang', en))
                elif len(pages) > 1:
                    ws.cell(ri, 3).fill = ORANGE
                    n_split += 1
                    rows.append((str(uid), 'lời dẫn', len(lines), f'{len(lines)} dòng > {box["max_lines"]}', en))
                else:
                    n_ok += 1
                continue
            n = visible_len(en)
            lines = wrap_count(en, box['chars_per_line'])
            limit = NARR_MAX if is_narr else box['max_lines']
            if lines > limit and COLOR:
                ws.cell(ri, 3).fill = ORANGE
            if lines > limit:
                pages = split_pages(en, box['chars_per_line'], box['max_lines'])
                n_split += 1
                rows.append((str(uid), 'thoại', n, f'{lines} dòng, sẽ tách thành {len(pages)} trang', en))
            else:
                n_ok += 1
    wb.save(a.xlsx)
    print(f'vừa khung: {n_ok} dòng; sẽ tách trang: {n_split} dòng; tên quá dài: {len(rows) - n_split}')


if __name__ == '__main__':
    main()
