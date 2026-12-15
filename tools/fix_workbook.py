"""SỬA SHEET (chạy bằng FIX_WORKBOOK.bat, an toàn chạy lại nhiều lần; tự sao lưu file trước khi ghi):

1. Speaker_labels: thêm tên người nói còn thiếu. Tên có %name% (ví dụ %name%の母 = mẹ của nhân vật chính) trước đây
   bị make_workbook bỏ qua nên không có dòng nào, build không tìm thấy ID và để nguyên tiếng Nhật.
   Tên nhóm 異形の者Ａ..Ｆ được thống nhất thành "Aberrant Being A..F".
2. Dictionary_items: dòng tiêu đề nằm ở hàng 2 (hàng 1 trống) nên TRANSLATE không nhận sheet này -> dời lên hàng 1.
3. Thẻ liên kết từ điển <tips> bị máy dịch làm hỏng (thẻ rỗng, thẻ đóng trước thẻ mở...) -> đặt lại quanh đúng từ.
4. Tên mục từ điển (Dictionary cột D, Dictionary_items) bỏ dấu chấm cuối do máy dịch thêm vào ("Fate." -> "Fate").
5. Số thứ tự thừa đầu bản dịch ("3. You have become...") do model dịch để lại ở Metadata_JP, Dict_unlinked, System_texts.

Dùng:  python tools/fix_workbook.py [--xlsx Translation_EN.xlsx] [--dry]
"""
import argparse
import os
import re
import shutil
import sys
import time

import openpyxl
from openpyxl.styles import PatternFill

import tipsfix
from textrules import strip_numbering

YEL = PatternFill('solid', fgColor='FFF2CC')
HDR = ['ID', 'Tiếng Nhật / gốc', 'Bản dịch tiếng Anh', 'Loại text', 'Ngữ cảnh', 'Ghi chú của người dịch']

# Tên người nói không có trong bảng. %name% = tên nhân vật chính (build thay bằng tên Latin hoặc để game thay).
SPEAKER_FIX = {
    '%name%の母': "%name%'s Mother",
    '%name%の義父': "%name%'s Stepfather",
    '%name%？': '%name%?',
    '%name%。': '%name%.',
    '異形の者Ａ': 'Aberrant Being A',
    '異形の者Ｂ': 'Aberrant Being B',
    '異形の者Ｃ': 'Aberrant Being C',
    '異形の者Ｄ': 'Aberrant Being D',
    '異形の者Ｅ': 'Aberrant Being E',
    '異形の者Ｆ': 'Aberrant Being F',
}


def find_speakers(res, variant='plain'):
    """Mọi tên đứng sau ＠ trong kịch bản (kèm số dòng thoại)."""
    import collections
    import kaiso
    from serialized import SerializedFile
    s = SerializedFile(res)
    scripts = {}
    for pid in s.objs:
        if s.class_id(pid) != 49:
            continue
        name, data, _ = kaiso.read_textasset(s.raw(pid))
        if kaiso.is_kaiso(data):
            scripts[name] = data.decode('utf-16')[1:]
    keep = kaiso.select(scripts.keys(), variant)
    cnt = collections.Counter()
    for n in keep:
        for u in kaiso.parse(scripts[n]):
            if u['speaker']:
                cnt[u['speaker']] += 1
    return cnt


def fix_speakers(wb, res, report):
    ws = wb['Speaker_labels']
    have = {}
    for ri in range(2, ws.max_row + 1):
        jp = ws.cell(ri, 2).value
        if jp:
            have[str(jp)] = ri
    spk = find_speakers(res) if res and os.path.exists(res) else {}
    added = changed = 0
    for jp, en in SPEAKER_FIX.items():
        if jp in have:
            ri = have[jp]
            if str(ws.cell(ri, 3).value or '') != en and jp.startswith('異形'):
                ws.cell(ri, 3).value = en
                changed += 1
            elif not ws.cell(ri, 3).value:
                ws.cell(ri, 3).value = en
                changed += 1
            continue
        if spk and jp not in spk:
            continue                                  # tên này không có trong kịch bản đang dùng
        ws.append([f'Speaker|{jp}', jp, en, 'Người nói', f'{spk.get(jp, "?")} dòng thoại', 'thêm bởi fix_workbook'])
        ws.cell(ws.max_row, 3).fill = YEL
        added += 1
    # tên còn thiếu bản dịch (không có luật sẵn): thêm dòng trống để dịch tay
    todo = []
    for jp, n in spk.items():
        if jp == '%name%' or jp in have or jp in SPEAKER_FIX:
            continue
        ws.append([f'Speaker|{jp}', jp, '', 'Người nói', f'{n} dòng thoại', 'thêm bởi fix_workbook: chưa có bản dịch'])
        ws.cell(ws.max_row, 3).fill = YEL
        todo.append(jp)
    report.append(f'Speaker_labels: thêm {added} tên, sửa {changed}, còn thiếu bản dịch {len(todo)} {todo}')


def fix_dictionary_items(wb, report):
    if 'Dictionary_items' not in wb.sheetnames:
        return
    ws = wb['Dictionary_items']
    if ws.cell(1, 1).value is None and ws.cell(2, 1).value == 'ID':
        ws.delete_rows(1, 1)
        report.append('Dictionary_items: tiêu đề dời từ hàng 2 lên hàng 1 (TRANSLATE nhận lại sheet này)')


def dict_terms(wb):
    out = {}
    if 'Dictionary' in wb.sheetnames:
        for r in wb['Dictionary'].iter_rows(min_row=2, values_only=True):
            if r and r[0] and len(r) > 3 and r[3] and str(r[3]).strip():
                out[str(r[0]).strip()] = str(r[3]).strip()
    return out


def strip_term_period(s, jp):
    s = str(s or '')
    if s.endswith('.') and not s.endswith('..') and not str(jp or '').rstrip().endswith('。') and '. ' not in s:
        return s[:-1]
    return s


def fix_terms(wb, report):
    n = 0
    if 'Dictionary' in wb.sheetnames:
        ws = wb['Dictionary']
        for ri in range(2, ws.max_row + 1):
            v = ws.cell(ri, 4).value
            if v:
                nv = strip_term_period(v, ws.cell(ri, 2).value)
                if nv != v:
                    ws.cell(ri, 4).value = nv
                    n += 1
    if 'Dictionary_items' in wb.sheetnames:
        ws = wb['Dictionary_items']
        for ri in range(2, ws.max_row + 1):
            rid = str(ws.cell(ri, 1).value or '')
            v = ws.cell(ri, 3).value
            if v and rid.startswith('DICT|') and '|term|' in rid:
                nv = strip_term_period(v, ws.cell(ri, 2).value)
                if nv != v:
                    ws.cell(ri, 3).value = nv
                    n += 1
    report.append(f'Tên mục từ điển: bỏ dấu chấm cuối ở {n} ô')


def dialogue_sheets(wb):
    for ws in wb.worksheets:
        if ws.title.startswith('moshikami') or ws.title == 'Missing_tips':
            yield ws


def fix_tips(wb, report):
    pairs = []
    for ws in dialogue_sheets(wb):
        for ri in range(2, ws.max_row + 1):
            jp, en = ws.cell(ri, 2).value, ws.cell(ri, 3).value
            if jp and en and '<tips' in str(jp):
                pairs.append((str(jp), str(en)))
    terms = tipsfix.collect_terms(pairs, dict_terms(wb))
    ok = fixed = partial = none = 0
    for ws in dialogue_sheets(wb):
        for ri in range(2, ws.max_row + 1):
            jp, en = ws.cell(ri, 2).value, ws.cell(ri, 3).value
            if not jp or not en or '<tips' not in str(jp):
                continue
            new, st = tipsfix.repair(str(en), str(jp), terms)
            if st == 'ok':
                ok += 1
                continue
            ws.cell(ri, 3).value = new
            note = str(ws.cell(ri, 6).value or '')
            tag = {'fixed': 'thẻ <tips> đã đặt lại', 'partial': 'thẻ <tips>: chỉ đặt lại được một phần, kiểm tra',
                   'none': 'thẻ <tips> bị bỏ (không tìm thấy từ), kiểm tra'}[st]
            ws.cell(ri, 6).value = (note + ' | ' if note else '') + tag
            if st == 'fixed':
                fixed += 1
            elif st == 'partial':
                partial += 1
            else:
                none += 1
    report.append(f'Thẻ <tips>: nguyên vẹn {ok}, đã sửa {fixed}, sửa một phần {partial}, bỏ thẻ {none}')


def fix_numbering(wb, report):
    """Bỏ số thứ tự đầu bản dịch ở mọi sheet có cột 'Bản dịch' (chỉ khi bản gốc không bắt đầu bằng số)."""
    per = {}
    for ws in wb.worksheets:
        if ws.title in ('TOC', 'Huong_dan', 'Trung_lap', 'Dictionary'):
            continue
        hdr = [str(c or '') for c in next(ws.iter_rows(max_row=1, values_only=True), [])]
        jp_i = next((i for i, h in enumerate(hdr) if h in ('Tiếng Nhật / gốc', 'Nội dung (JP)')), None)
        tr_i = next((i for i, h in enumerate(hdr) if h.startswith('Bản dịch')), None)
        if jp_i is None or tr_i is None:
            continue
        for ri in range(2, ws.max_row + 1):
            jp, en = ws.cell(ri, jp_i + 1).value, ws.cell(ri, tr_i + 1).value
            if not jp or not en or not isinstance(en, str):
                continue
            new = strip_numbering(en, str(jp))
            if new != en:
                ws.cell(ri, tr_i + 1).value = new
                per[ws.title] = per.get(ws.title, 0) + 1
    report.append(f'Số thứ tự thừa đầu bản dịch: bỏ ở {sum(per.values())} ô {per}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--res', default='source/Data/resources.assets')
    ap.add_argument('--dry', action='store_true', help='chỉ báo cáo, không ghi file')
    a = ap.parse_args()
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    wb = openpyxl.load_workbook(a.xlsx)
    report = []
    fix_speakers(wb, a.res, report)
    fix_dictionary_items(wb, report)
    fix_terms(wb, report)
    fix_tips(wb, report)
    fix_numbering(wb, report)
    print('\n'.join(report))
    if a.dry:
        print('(chạy thử, chưa ghi file)')
        return
    bak = a.xlsx.replace('.xlsx', '') + time.strftime('.backup_%Y%m%d_%H%M%S.xlsx')
    shutil.copy2(a.xlsx, bak)
    tmp = a.xlsx + '.tmp'
    wb.save(tmp)
    os.replace(tmp, a.xlsx)
    print('đã ghi', a.xlsx, '(bản sao lưu:', bak + ')')


if __name__ == '__main__':
    main()
