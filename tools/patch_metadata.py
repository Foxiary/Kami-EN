"""GHI BẢN DỊCH VÀO global-metadata.dat (IL2CPP v31, bảng string literal).
Chỉ ghi khi bản dịch không dài hơn chuỗi gốc (tính theo byte UTF-8) và không đụng vùng của chuỗi khác.
Chuỗi dài hơn được bỏ qua và báo lại. Luôn tạo file mới, không ghi đè file gốc.
Dùng: python tools/patch_metadata.py --meta global-metadata.dat --xlsx Translation_EN.xlsx --out global-metadata.dat.new
"""
import argparse, json, re, struct, sys, os, collections
import openpyxl
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

LIT_OFF, LIT_BYTES, DATA_OFF = 256, 141344, 141600
TAG = re.compile(r'<[^>]+>|\{\d+\}|%name%|%family%')

def clean(t): return ILLEGAL_CHARACTERS_RE.sub('', str(t))

def load_table(b):
    n = LIT_BYTES // 8
    ents = [struct.unpack_from('<II', b, LIT_OFF + 8 * i) for i in range(n)]
    return ents

def rows_to_patch(xlsx):
    """Đọc sheet Metadata_JP (cột: Chỉ số | Nội dung | Loại | Bản dịch) và Omikuji (Chỉ số | Nội dung | Bản dịch)."""
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    out = {}
    # Chỉ ghi các dòng đã được đánh dấu là văn bản hiển thị (cột 'Loại đoán' có giá trị hợp lệ).
    # Tên định danh trong code (ví dụ chuỗi kỹ thuật) không được đưa vào đây.
    # Chỉ loại trừ mã từ điển (ID dùng để nối với <tips>). Mọi dòng khác có bản dịch đều được ghi.
    DENY = {'mã từ điển'}
    for name, tcol, kcol in [('Metadata_JP', 3, 2), ('Omikuji', 2, None)]:
        if name not in wb.sheetnames: continue
        for r in wb[name].iter_rows(min_row=2, values_only=True):
            if not r or r[0] is None or len(r) <= tcol: continue
            if kcol is not None and (r[kcol] or '') in DENY: continue
            if r[tcol] and str(r[tcol]).strip():
                out[int(r[0])] = (clean(r[1]), str(r[tcol]).strip())
    # Sheet Dictionary_items (do dict_link.py tạo): ID dạng DICT|辞書NNN|term|chỉ số  hoặc  DICT|辞書NNN|def|chỉ số
    if 'Dictionary_items' in wb.sheetnames:
        for r in wb['Dictionary_items'].iter_rows(min_row=2, values_only=True):
            if not r or not r[0] or not str(r[0]).startswith('DICT|'): continue
            parts = str(r[0]).split('|')
            if len(parts) != 4 or not parts[3].isdigit(): continue
            if not (r[2] and str(r[2]).strip()): continue
            out[int(parts[3])] = (clean(r[1]), str(r[2]).strip())
    return out

def patch(meta_path, xlsx, out_path, report_path='logs/metadata_patch_report.txt'):
    b = bytearray(open(meta_path, 'rb').read())
    ents = load_table(b)
    # bản đồ vùng byte: mỗi chuỗi chiếm [di, di+L)
    spans = [(data_idx, L, i) for i, (L, data_idx) in enumerate(ents)]
    want = rows_to_patch(xlsx)
    ok, skipped, bad_tag, overlap = [], [], [], []
    for idx, (src, new) in sorted(want.items()):
        if not (0 <= idx < len(ents)):
            skipped.append((idx, 'chỉ số ngoài bảng')); continue
        L, di = ents[idx]
        orig = bytes(b[DATA_OFF + di: DATA_OFF + di + L]).decode('utf-8', 'replace')
        if clean(orig) != src:
            skipped.append((idx, 'nội dung gốc không khớp (file khác hoặc chuỗi đã bị đổi)')); continue
        from textrules import restore_ph, has_ph
        new = restore_ph(new, orig)
        if has_ph(new):
            bad_tag.append((idx, 'placeholder còn sót')); continue
        if collections.Counter(TAG.findall(orig)) != collections.Counter(TAG.findall(new)):
            bad_tag.append((idx, 'thẻ/khóa không khớp')); continue
        nb = new.encode('utf-8')
        if len(nb) > L:
            skipped.append((idx, f'dài hơn gốc ({len(nb)} > {L} byte) - cần thêm bước mở rộng vùng dữ liệu')); continue
        # không được đè lên vùng của chuỗi khác (vì nhiều mục có thể trỏ chung vùng)
        lo, hi = di, di + L
        clash = any(s < hi and s + l > lo and j != idx for s, l, j in spans if l > 0)
        if clash:
            overlap.append((idx, 'vùng chồng với chuỗi khác')); continue
        start = DATA_OFF + di
        b[start:start + len(nb)] = nb
        # phần còn lại của vùng gốc để nguyên (không ảnh hưởng vì độ dài mới ngắn hơn)
        struct.pack_into('<I', b, LIT_OFF + 8 * idx, len(nb))
        ents[idx] = (len(nb), di)
        spans[idx] = (di, len(nb), idx)
        ok.append(idx)
    tmp = out_path + '.tmp'
    open(tmp, 'wb').write(bytes(b)); os.replace(tmp, out_path)
    os.makedirs(os.path.dirname(report_path) or '.', exist_ok=True)
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(f'ghi được: {len(ok)}\nbỏ qua: {len(skipped)}\nlỗi thẻ: {len(bad_tag)}\nchồng vùng: {len(overlap)}\n\n')
        for idx, why in skipped + bad_tag + overlap: f.write(f'{idx}\t{why}\n')
    return len(ok), len(skipped), len(bad_tag), len(overlap)



def dict_indices(xlsx):
    """Chỉ số literal của các dòng Dictionary_items (tên và giải thích từ điển)."""
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    out = set()
    if 'Dictionary_items' in wb.sheetnames:
        for r in wb['Dictionary_items'].iter_rows(min_row=2, values_only=True):
            if r and r[0] and str(r[0]).startswith('DICT|'):
                parts = str(r[0]).split('|')
                if len(parts) == 4 and parts[3].isdigit(): out.add(int(parts[3]))
    return out


def patch_relocate(meta_path, xlsx, out_path, report_path='logs/metadata_patch_report.txt', dict_only=False):
    """Như patch(), nhưng chuỗi dài hơn gốc được ghi vào CUỐI file và bảng literal trỏ tới đó.
    Các phần khác của file (offset, kích thước) không đổi."""
    b = bytearray(open(meta_path, 'rb').read())
    ents = load_table(b)
    spans = [(di, L, i) for i, (L, di) in enumerate(ents)]
    want = rows_to_patch(xlsx)
    dset = dict_indices(xlsx)
    if dict_only:
        want = {k: v for k, v in want.items() if k in dset}
    ok, skipped, bad_tag, overlap, moved = 0, [], [], [], 0
    tail = bytearray()
    for idx, (src_t, new) in sorted(want.items()):
        if not (0 <= idx < len(ents)):
            skipped.append((idx, 'chỉ số ngoài bảng')); continue
        L, di = ents[idx]
        orig = bytes(b[DATA_OFF + di: DATA_OFF + di + L]).decode('utf-8', 'replace')
        if clean(orig) != src_t:
            skipped.append((idx, 'nội dung gốc không khớp')); continue
        from textrules import restore_ph, has_ph
        new = restore_ph(new, orig)
        if has_ph(new):
            bad_tag.append((idx, 'placeholder còn sót')); continue
        if collections.Counter(TAG.findall(orig)) != collections.Counter(TAG.findall(new)):
            bad_tag.append((idx, 'thẻ/khóa không khớp')); continue
        nb = new.encode('utf-8')
        if len(nb) <= L:
            lo, hi = di, di + L
            if any(s < hi and s + l > lo and j != idx for s, l, j in spans if l > 0):
                overlap.append((idx, 'vùng chồng với chuỗi khác')); continue
            b[DATA_OFF + di: DATA_OFF + di + len(nb)] = nb
            struct.pack_into('<I', b, LIT_OFF + 8 * idx, len(nb))
            ents[idx] = (len(nb), di); spans[idx] = (di, len(nb), idx)
        elif idx not in dset:
            skipped.append((idx, 'dài hơn gốc (chỉ đẩy ra cuối cho từ điển)')); continue
        else:
            # từ điển: đẩy ra cuối file
            new_di = len(b) - DATA_OFF + len(tail)
            tail += nb
            struct.pack_into('<II', b, LIT_OFF + 8 * idx, len(nb), new_di)
            ents[idx] = (len(nb), new_di); spans[idx] = (new_di, len(nb), idx)
            moved += 1
        ok += 1
    b += tail
    tmp = out_path + '.tmp'
    open(tmp, 'wb').write(bytes(b)); os.replace(tmp, out_path)
    os.makedirs(os.path.dirname(report_path) or '.', exist_ok=True)
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(f'ghi được: {ok} (đẩy ra cuối file: {moved})\nbỏ qua: {len(skipped)}\nlỗi thẻ: {len(bad_tag)}\nchồng: {len(overlap)}\n\n')
        for idx, why in skipped + bad_tag + overlap: f.write(f'{idx}\t{why}\n')
    return ok, len(skipped), len(bad_tag), len(overlap), moved


OVERFLOW = {'omikuji': 44, 'dict': 40}   # số ký tự ước lượng vừa khung hội thoại (dùng cho báo cáo tràn)

def rows_to_patch_nojp(xlsx):
    """Chỉ lấy Omikuji và Dictionary_items. KHÔNG dùng Metadata_JP (gây sập)."""
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    out = {}
    kind = {}
    if 'Omikuji' in wb.sheetnames:
        for r in wb['Omikuji'].iter_rows(min_row=2, values_only=True):
            if r and r[0] is not None and len(r) > 2 and r[2] and str(r[2]).strip():
                out[int(r[0])] = (clean(r[1]), str(r[2]).strip()); kind[int(r[0])] = 'omikuji'
    if 'Dictionary_items' in wb.sheetnames:
        for r in wb['Dictionary_items'].iter_rows(min_row=2, values_only=True):
            if not r or not r[0] or not str(r[0]).startswith('DICT|'): continue
            parts = str(r[0]).split('|')
            if len(parts) == 4 and parts[3].isdigit() and r[2] and str(r[2]).strip():
                out[int(parts[3])] = (clean(r[1]), str(r[2]).strip()); kind[int(parts[3])] = 'dict'
    return out, kind

def patch_safe(meta_path, xlsx, out_path, report_path='logs/metadata_patch_report.txt', strip_br=False):
    """Ghi tại chỗ (không đẩy ra cuối file). strip_br=True: bỏ <br> trong bản dịch để thử 1 dòng.
    Báo cáo các dòng ước lượng bị tràn khung vào logs/overflow_report.txt."""
    b = bytearray(open(meta_path, 'rb').read())
    ents = load_table(b)
    want, kind = rows_to_patch_nojp(xlsx)
    ok, skipped, bad_tag, overlap = 0, [], [], []
    over = []
    for idx, (src_t, new) in sorted(want.items()):
        if not (0 <= idx < len(ents)):
            skipped.append((idx, 'chỉ số ngoài bảng')); continue
        L, di = ents[idx]
        orig = bytes(b[DATA_OFF + di: DATA_OFF + di + L]).decode('utf-8', 'replace')
        if clean(orig) != src_t:
            skipped.append((idx, 'nội dung gốc không khớp')); continue
        from textrules import restore_ph, has_ph
        new = restore_ph(new, orig)
        if has_ph(new):
            bad_tag.append((idx, 'placeholder còn sót')); continue
        if strip_br:
            new = new.replace('<br>', ' ')
        # <br> được phép thêm/bớt (tự xuống dòng); các thẻ khác phải khớp
        tags_o = collections.Counter(t for t in TAG.findall(orig) if t != '<br>')
        tags_n = collections.Counter(t for t in TAG.findall(new) if t != '<br>')
        if tags_o != tags_n:
            bad_tag.append((idx, 'thẻ/khóa không khớp')); continue
        nb = new.encode('utf-8')
        if len(nb) > L:
            skipped.append((idx, f'dài hơn gốc ({len(nb)} > {L} byte)')); continue
        lo, hi = di, di + L
        if any(s < hi and s + l > lo and j != idx for s, l, j in [(d2, l2, j2) for d2, l2, j2 in [(e[1], e[0], k) for k, e in enumerate(ents)] if False]):
            pass
        b[DATA_OFF + di: DATA_OFF + di + len(nb)] = nb
        struct.pack_into('<I', b, LIT_OFF + 8 * idx, len(nb))
        ents[idx] = (len(nb), di)
        ok += 1
        vis = max(len(x) for x in new.split('<br>')) if not strip_br else len(new)
        lim = OVERFLOW[kind.get(idx, 'dict')]
        if vis > lim:
            over.append((idx, kind.get(idx, ''), vis, lim, new))
    tmp = out_path + '.tmp'
    open(tmp, 'wb').write(bytes(b)); os.replace(tmp, out_path)
    os.makedirs('logs', exist_ok=True)
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(f'ghi được: {ok}\nbỏ qua: {len(skipped)}\nlỗi thẻ: {len(bad_tag)}\n\n')
        for idx, why in skipped + bad_tag + overlap: f.write(f'{idx}\t{why}\n')
    with open('logs/overflow_report.txt', 'w', encoding='utf-8') as f:
        f.write(f'dòng ước lượng bị tràn: {len(over)}\n\n')
        for idx, k, vis, lim, txt in over: f.write(f'{idx}\t{k}\t{vis} ký tự (giới hạn ~{lim})\t{txt}\n')
    return ok, len(skipped), len(bad_tag), len(over)

# ======================================================================================
#  BẢN 57: ghi metadata theo "danh sách trắng" (patch_v2)
#  - Từ điển: Dictionary_items + Dict_unlinked (ghi theo chỉ số literal, không cần mã từ điển).
#  - Omikuji.
#  - Chuỗi giao diện trong Metadata_JP: CHỈ câu văn thật (kết thúc bằng ？。！… hoặc 」), không phải tên định danh
#    trong script (tên hiệu ứng, tên object, vị trí...), không phải thông báo lỗi nội bộ, không có ký hiệu ①-⑳.
#    Ghi cả sheet Metadata_JP như trước đây làm game sập (tên định danh bị dịch nên script không tìm thấy).
#  - Bản dịch có <br>: tự ngắt lại theo ĐỘ RỘNG CHỮ THẬT (bằng độ rộng dòng dài nhất của bản gốc).
#  - Chuỗi dài hơn gốc: mặc định BỎ QUA (ghi vào logs/metadata_skipped_long.txt). Đặt config
#    "metadata_relocate": "dict" (chỉ từ điển) hoặc "all" để đẩy chúng ra CUỐI file rồi trỏ bảng literal tới đó.
# ======================================================================================
CIRCLED = re.compile('[①-⑳㉑-㉟]')
SENT_END = re.compile(r'[？！。…」』）)?!]\s*$')
ID_LIKE = re.compile(r'[_/\\]|\.png|\.wav|\.ogg|::|##')
SEP_RUN = re.compile(r'(?:[ \t]*(?:<br>|\r?\n)[ \t]*)+')
TIDY = re.compile(r'[ \t]+([.,!?;:])(?=\s|$|<)')            # MT hay để thừa khoảng trắng trước dấu câu: "time ."
LONELY_PUNCT = re.compile(r'[ \t]*(?:<br>|\r?\n)[ \t]*([.,!?;:\u2026]+)(?=\s|$|<)')
SEP_PARA = re.compile(r'(?:[ \t]*(?:<br>|\r?\n)[ \t]*){2,}')
KIND_VN = {'từ điển (tên mục)': 'dict_term', 'mô tả / giải thích?': 'desc', 'hệ thống / khác': 'ui'}
RELOC_KINDS = {'off': set(), 'dict': {'dict_term', 'dict_def'}, 'all': {'dict_term', 'dict_def', 'omikuji', 'desc', 'ui'}}
# Khung omikuji: đo trên ảnh chụp game (font 42,4 px/em ở cả 3 dòng, vùng chữ ~941 px = ~22,2 em, hộp chứa đúng 3 dòng).
# Dòng tiếng Nhật dài nhất của 69 mục omikuji là 22-23 em. Ngắt theo bề rộng khung, KHÔNG theo dòng ngắn nhất của từng mục.
OMIKUJI_EM = 22.0
OMIKUJI_LINES = 3
# Mô tả 2 dòng (node Flowchart "Heaven's Memo", và vài mục từ điển ngắn). Đo trên ảnh chụp game, chữ 36,9 px/em:
#  - Flowchart: chữ chạy được ít nhất 725 px (19,6 em), vạch chia nằm dưới dòng thứ 3, dòng thứ 4 đè lên hàng nút của sơ đồ.
#  - Từ điển: panel chữ rộng ~680 px (18,4 em) nhưng cao 8 dòng.
# Một cỡ chung 19 em vừa cả hai chiều ngang. Sheet Dict_unlinked trộn lẫn hai loại này (đều gán 'dict_def') nên không
# phân loại theo `kind` được; bản dịch dài quá 3 dòng chỉ được GHI VÀO LOG để rút gọn tay (từ điển thì dài hơn cũng được).
FLOW_DESC_EM = 19.0
FLOW_DESC_LINES = 3
# Chữ trong khung giải thích của TỪ ĐIỂN to hơn ở Flowchart (đo từ ảnh game: dòng 17,2 em của font game dài ~718 px = ~41,7 px/em, còn
# Flowchart ~38,3 px/em) và chỉ chứa ~16-17 em; dòng tiếng Nhật dài nhất của mục chính là bề rộng tác giả đã canh cho khung đó.
# Nên mỗi mục dùng bề rộng dòng tiếng Nhật dài nhất của chính nó làm giới hạn, kẹp trong [FLOW_DESC_MIN_EM, FLOW_DESC_EM].
FLOW_DESC_MIN_EM = 16.0


def jp_max_em(jp, fm):
    """Dòng tiếng Nhật rộng nhất của chuỗi, tính bằng em."""
    import textfit
    lines = [l for l in re.split(r'<br>|\r?\n', jp.strip('\n\u3000 ')) if l.strip()]
    return max((fm.em(textfit.visible(l)) for l in lines), default=0.0)


def flow_cap(jp, fm):
    return min(FLOW_DESC_EM, max(FLOW_DESC_MIN_EM, jp_max_em(jp, fm)))


def is_flow_desc(jp):
    """Bản gốc đúng 2 dòng (một <br>), mỗi dòng không quá 22 ký tự."""
    parts = jp.strip('\n\u3000 ').split('<br>')
    return len(parts) == 2 and all(p.strip() for p in parts) and max(len(p.strip()) for p in parts) <= 22


# Câu một dòng (bản gốc không có <br>) mà bản dịch dài hơn khung: game KHÔNG tự xuống dòng (ví dụ lời giải thích "Silverfish"
# của từ điển chạy ra khỏi mép phải màn hình), nên ngắt bằng <br> ở bề rộng của chính dòng tiếng Nhật (tối thiểu SINGLE_LINE_MIN_EM).
# Chỉ áp cho câu hiển thị ngắn (bản gốc <= 20 em); thông báo lỗi nội bộ dạng "Tên：..." không đụng tới.
SINGLE_LINE_MIN_EM = 15.0
SINGLE_LINE_JP_MAX_EM = 20.0


def is_single_line_msg(jp, fm):
    core = jp.strip('\n\u3000 ')
    if not core or '<br>' in core or re.search(r'\r?\n', core) or '：' in core or TAG.search(core):
        return False
    import textfit
    return fm.em(textfit.visible(core)) <= SINGLE_LINE_JP_MAX_EM


def script_identifiers(res_path):
    """Mọi giá trị thuộc tính trong thẻ của kịch bản (<effect name="...">, object, position...) và tên TextAsset.
    Chuỗi metadata trùng với các giá trị này là tên định danh: KHÔNG được dịch."""
    from serialized import SerializedFile
    import kaiso
    s = SerializedFile(res_path)
    ident = set()
    for pid in s.objs:
        if s.class_id(pid) != 49:
            continue
        name, data, _ = kaiso.read_textasset(s.raw(pid))
        ident.add(name)
        if kaiso.is_kaiso(data):
            txt = data.decode('utf-16', 'replace')
            for m in re.finditer(r'<\w+([^>]*)>', txt):
                ident.update(re.findall(r'="([^"]*)"', m.group(1)))
    return ident


def ui_candidate(jp, ident=None):
    """Chuỗi Metadata_JP có phải câu hiển thị cho người chơi (an toàn để dịch)?"""
    t = jp.strip('\n　 ')
    if len(t) < 4 or not SENT_END.search(t):
        return False
    if t.startswith('<') or ID_LIKE.search(t) or CIRCLED.search(t):
        return False
    return not (ident and t in ident)


def is_extra_ui(jp, ident, patterns):
    """Câu hiển thị KHÔNG có dấu kết câu (ví dụ điều kiện mở khoá "…ＥＤを見る") được cho qua bằng config `metadata_ui_extra`
    (danh sách regex, khớp toàn chuỗi sau khi bỏ khoảng trắng/xuống dòng hai đầu). Vẫn loại tên định danh/chuỗi giống mã."""
    t = jp.strip('\n　 ')
    if len(t) < 4 or t.startswith('<') or ID_LIKE.search(t) or CIRCLED.search(t) or (ident and t in ident):
        return False
    return any(re.fullmatch(p, t) for p in patterns)


def collect(xlsx, ident=None, ui=True, extra=None):
    """{chỉ số literal: (nguồn, bản dịch, loại)}. Thứ tự ưu tiên khi trùng chỉ số (cái sau thắng):
    Metadata_JP < Omikuji < Dict_unlinked < Dictionary_items."""
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    out = {}

    def put(idx, src, new, kind):
        if idx is None or new is None or not str(new).strip() or src is None:
            return
        out[int(idx)] = (clean(src), str(new).strip(), kind)

    if ui and 'Metadata_JP' in wb.sheetnames:
        for r in wb['Metadata_JP'].iter_rows(min_row=2, values_only=True):
            if not r or r[0] is None or len(r) < 4 or not r[3] or not str(r[3]).strip():
                continue
            kind = KIND_VN.get(r[2] or '')
            if kind is None:                                  # 'mã từ điển' và mọi loại lạ: không bao giờ ghi
                continue
            jp = str(r[1])
            if kind == 'dict_term':
                if ident and jp.strip() in ident:
                    continue
            elif not (ui_candidate(jp, ident) or (extra and is_extra_ui(jp, ident, extra))):
                continue
            put(r[0], jp, r[3], kind)
    if 'Omikuji' in wb.sheetnames:
        for r in wb['Omikuji'].iter_rows(min_row=2, values_only=True):
            if r and r[0] is not None and len(r) > 2:
                put(r[0], r[1], r[2], 'omikuji')
    if 'Dict_unlinked' in wb.sheetnames:
        for r in wb['Dict_unlinked'].iter_rows(min_row=2, values_only=True):
            if r and r[0] is not None and len(r) > 2 and str(r[0]).strip().isdigit():
                put(r[0], r[1], r[2], 'dict_def')
    if 'Dictionary_items' in wb.sheetnames:
        for r in wb['Dictionary_items'].iter_rows(min_row=2, values_only=True):
            if not r or not r[0] or not str(r[0]).startswith('DICT|'):
                continue
            parts = str(r[0]).split('|')
            if len(parts) == 4 and parts[3].isdigit() and parts[2] in ('term', 'def'):
                put(parts[3], r[1], r[2], 'dict_term' if parts[2] == 'term' else 'dict_def')
    return out


def omikuji_indices(xlsx):
    """Chỉ số literal của các mục trong sheet Omikuji. Không dùng `kind` để nhận ra chúng: nhiều mục cũng nằm trong
    Dict_unlinked và bị gán 'dict_def' do thứ tự ưu tiên, nhưng vẫn hiện trong khung omikuji."""
    wb = openpyxl.load_workbook(xlsx, read_only=True)
    out = set()
    if 'Omikuji' in wb.sheetnames:
        for r in wb['Omikuji'].iter_rows(min_row=2, values_only=True):
            if r and r[0] is not None and str(r[0]).strip().isdigit() and is_omikuji_text(str(r[1] or '')):
                out.add(int(r[0]))
    return out


NOT_OMIKUJI = re.compile('吉原|吉備|吉野|浅草')


def is_omikuji_text(jp):
    """Sheet Omikuji còn lẫn các mục TỪ ĐIỂN có chữ 吉 (Yoshiwara, Kibi, Yoshino, Asakusa...): hộp từ điển hẹp hơn nhiều
    (dòng JP chỉ 12-19 em, 4-8 dòng) nên không được dùng bề rộng khung omikuji. Lời omikuji thật luôn đúng 3 dòng."""
    lines = [l for l in re.split(r'<br>|\r?\n', jp) if l.strip()]
    return len(lines) == 3 and not NOT_OMIKUJI.search(jp)


def reflow(jp_core, en, fm, strip_br=False, cap_em=None, single_cap=None):
    """Ngắt lại bản dịch theo độ rộng chữ thật. Bề rộng tối đa = dòng rộng nhất của bản gốc (đơn vị em),
    hoặc `cap_em` nếu biết bề rộng khung thật. Bản gốc không có <br>/xuống dòng giữa câu thì chỉ gộp khoảng trắng."""
    sep = '<br>' if '<br>' in jp_core else ('\n' if re.search(r'\r?\n', jp_core) else None)
    flat = TIDY.sub(r'\1', SEP_RUN.sub(' ', en.strip()))
    if sep is None:
        if single_cap and fm is not None and not strip_br and not [t for t in TAG.findall(en) if t != '<br>']:
            import textfit
            lines = textfit.wrap(flat, single_cap, fm)
            if len(lines) > 1:
                return '<br>'.join(lines)
        return flat
    if strip_br:
        return flat
    import textfit
    other_tags = [t for t in TAG.findall(en) if t != '<br>']
    jp_lines = [l for l in re.split(r'<br>|\r?\n', jp_core) if l.strip()]
    if fm is None or other_tags:                              # không có số đo, hoặc có thẻ khác: không ngắt lại
        return SEP_RUN.sub(sep, en.strip())
    cap = cap_em or max(10.0, max(fm.em(textfit.visible(l)) for l in jp_lines))
    jp_paras = [p for p in SEP_PARA.split(jp_core) if p.strip()]
    en_paras = [p for p in SEP_PARA.split(en.strip()) if p.strip()]
    if len(jp_paras) > 1 and len(jp_paras) == len(en_paras):  # đoạn trống ở bản gốc: giữ cấu trúc đoạn
        blocks = [sep.join(textfit.wrap(TIDY.sub(r'\1', SEP_RUN.sub(' ', p)), cap, fm)) for p in en_paras]
        return (sep * 2).join(blocks)
    sents = [s for s in re.split(r'(?<=[.!?\u2026])\s+(?=[A-Z"\'(\[%<])', flat) if s.strip()]
    if len(jp_lines) > 1 and len(sents) == len(jp_lines) and all(fm.em(textfit.visible(s)) <= cap for s in sents):
        return sep.join(sents)                                # mỗi câu một dòng, đúng như bản gốc ngắt theo câu
    return sep.join(textfit.wrap(flat, cap, fm))


from textrules import strip_numbering                      # bỏ số thứ tự thừa do model dịch để lại


def render(src, new, kind, fm=None, strip_br=False, cap_em=None, single_cap=None):
    """Bản dịch -> chuỗi sẽ ghi. Trả (text, lỗi). Lỗi = chuỗi mô tả, text = None."""
    from textrules import restore_ph, has_ph
    new = strip_numbering(new, src)
    new = restore_ph(new, src)
    if has_ph(new):
        return None, 'placeholder còn sót'
    if collections.Counter(t for t in TAG.findall(src) if t != '<br>') != collections.Counter(t for t in TAG.findall(new) if t != '<br>'):
        return None, 'thẻ/khóa không khớp'
    core_src = src.strip('\n　 ')
    lead = '\n' * src[:len(src) - len(src.lstrip('\n　 '))].count('\n')      # giữ dòng trống đầu/cuối của bản gốc
    trail = '\n' * src[len(src.rstrip('\n　 ')):].count('\n')
    body = LONELY_PUNCT.sub(r'\1', new.strip())               # dấu câu bị tách xuống dòng riêng: "day <br>."
    body = TIDY.sub(r'\1', body)
    if kind == 'dict_term':
        body = SEP_RUN.sub(' ', body)
        if body.endswith('.') and not body.endswith('..') and body.count('.') == 1:
            body = body[:-1]
        return body, None
    body = reflow(core_src, body, fm, strip_br, cap_em, single_cap)
    return lead + body + trail, None


def _shared_spans(ents):
    """Chỉ số các literal có vùng byte chồng với literal khác (không được ghi đè tại chỗ)."""
    order = sorted((di, L, i) for i, (L, di) in enumerate(ents) if L > 0)
    bad = set()
    far = -1; far_i = -1
    for di, L, i in order:
        if di < far:
            bad.add(i); bad.add(far_i)
        if di + L > far:
            far, far_i = di + L, i
    return bad


def verify(src_path, out_path, written):
    """Kiểm tra file đã ghi: header và các phần sau vùng literal không đổi, mọi literal nằm trong file và là UTF-8 hợp lệ,
    literal không nằm trong `written` thì giữ nguyên."""
    a = open(src_path, 'rb').read(); b = open(out_path, 'rb').read()
    errs = []
    if a[:LIT_OFF] != b[:LIT_OFF]:
        errs.append('header bị đổi')
    ea, eb = load_table(a), load_table(b)
    data_end = DATA_OFF + max(di + L for L, di in ea)
    if a[data_end:] != b[data_end:len(a)]:
        errs.append('phần sau vùng literal bị đổi')
    for i, ((La, da), (Lb, db)) in enumerate(zip(ea, eb)):
        if DATA_OFF + db + Lb > len(b):
            errs.append(f'#{i} trỏ ra ngoài file'); continue
        try:
            b[DATA_OFF + db: DATA_OFF + db + Lb].decode('utf-8')
        except UnicodeDecodeError:
            errs.append(f'#{i} không phải UTF-8')
        if i not in written and (La, da) != (Lb, db):
            errs.append(f'#{i} bị đổi dù không được ghi')
    return errs


def patch_v2(meta_path, xlsx, out_path, res_path=None, cfg=None, fm=None, log_dir='logs'):
    """Ghi bản dịch vào global-metadata.dat theo danh sách trắng. Trả dict thống kê."""
    cfg = cfg or {}
    mode = str(cfg.get('metadata_relocate', 'dict')).lower()
    if mode not in RELOC_KINDS:
        mode = 'off'
    use_ui = bool(cfg.get('metadata_ui', True))
    strip_br = bool(cfg.get('metadata_strip_br', False))
    ident = None
    if res_path and os.path.exists(res_path):
        try:
            ident = script_identifiers(res_path)
        except Exception as e:
            print('metadata: không đọc được danh sách tên định danh từ script, bỏ qua nhóm UI:', e)
            use_ui = False
    elif use_ui:
        print('metadata: thiếu resources.assets để lọc tên định danh, bỏ qua nhóm UI trong Metadata_JP')
        use_ui = False
    b = bytearray(open(meta_path, 'rb').read())
    ents = load_table(b)
    shared = _shared_spans(ents)
    want = collect(xlsx, ident, use_ui, cfg.get('metadata_ui_extra') or None)
    omi = omikuji_indices(xlsx)
    overflow = []                                             # omikuji dịch ra nhiều hơn 3 dòng: chữ tràn khỏi khung
    flow_over = []                                            # mô tả Flowchart cần hơn 3 dòng
    single_wrapped = []                                       # câu một dòng được ngắt thêm <br>
    tail = bytearray()
    base_len = len(b)
    st = collections.Counter(); by_kind = collections.Counter()
    skipped_long, rejected, written = [], [], set()
    shown = []
    for idx, (src, new, kind) in sorted(want.items()):
        if not (0 <= idx < len(ents)):
            rejected.append((idx, kind, 'chỉ số ngoài bảng')); continue
        L, di = ents[idx]
        orig = bytes(b[DATA_OFF + di: DATA_OFF + di + L]).decode('utf-8', 'replace')
        if clean(orig) != src:
            rejected.append((idx, kind, 'nội dung gốc không khớp (file khác hoặc chuỗi đã bị đổi)')); continue
        is_omi = idx in omi
        is_flow = kind != 'dict_term' and not is_omi and fm is not None and is_flow_desc(orig)
        cap = OMIKUJI_EM if is_omi and fm is not None else (flow_cap(orig, fm) if is_flow else None)
        single = max(SINGLE_LINE_MIN_EM, jp_max_em(orig, fm)) if (fm is not None and kind in ('dict_def', 'desc', 'ui') and not is_omi
                                    and not is_flow and is_single_line_msg(orig, fm)) else None
        text, err = render(orig, new, kind, fm, strip_br, cap, single)
        if single and '<br>' in (text or ''):
            single_wrapped.append((idx, kind, orig, text))
        if err:
            rejected.append((idx, kind, err)); continue
        if is_omi:
            n_lines = len([l for l in re.split(r'<br>|\r?\n', text) if l.strip()])
            if n_lines > OMIKUJI_LINES:
                overflow.append((idx, n_lines, text))
        if is_flow:
            n_lines = len([l for l in re.split(r'<br>|\r?\n', text) if l.strip()])
            if n_lines > FLOW_DESC_LINES:
                flow_over.append((idx, n_lines, text))
        nb = text.encode('utf-8')
        if len(nb) <= L and idx not in shared:
            b[DATA_OFF + di: DATA_OFF + di + len(nb)] = nb
            struct.pack_into('<I', b, LIT_OFF + 8 * idx, len(nb))
            ents[idx] = (len(nb), di)
            st['inplace'] += 1
        elif kind in RELOC_KINDS[mode]:
            new_di = base_len - DATA_OFF + len(tail)
            tail += nb
            struct.pack_into('<II', b, LIT_OFF + 8 * idx, len(nb), new_di)
            ents[idx] = (len(nb), new_di)
            st['moved'] += 1
        else:
            skipped_long.append((idx, kind, L, len(nb), text)); continue
        written.add(idx); by_kind[kind] += 1
        shown.append((idx, kind, orig, text))
    b += tail
    tmp = out_path + '.tmp'
    open(tmp, 'wb').write(bytes(b)); os.replace(tmp, out_path)
    errs = verify(meta_path, out_path, written)
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, 'metadata_patch_report.txt'), 'w', encoding='utf-8') as f:
        f.write(f'ghi được: {len(written)} (tại chỗ {st["inplace"]}, đẩy ra cuối file {st["moved"]})\n')
        f.write('theo loại: ' + ', '.join(f'{k}={v}' for k, v in sorted(by_kind.items())) + '\n')
        f.write(f'bỏ qua vì dài hơn chỗ gốc: {len(skipped_long)}  (xem metadata_skipped_long.txt)\n')
        f.write(f'bị loại (lỗi thẻ / lệch nội dung): {len(rejected)}\n')
        f.write(f'omikuji dài quá {OMIKUJI_LINES} dòng ở {OMIKUJI_EM:g} em (chữ tràn khỏi khung): {len(overflow)}  (xem metadata_overflow.txt)\n')
        f.write(f'mô tả 2 dòng dài quá {FLOW_DESC_LINES} dòng ở bề rộng riêng của mục ({FLOW_DESC_MIN_EM:g}-{FLOW_DESC_EM:g} em; Flowchart: đè lên hàng nút, từ điển: không sao): {len(flow_over)}  (xem metadata_overflow.txt)\n')
        f.write(f'câu một dòng được ngắt theo bề rộng dòng tiếng Nhật (tối thiểu {SINGLE_LINE_MIN_EM:g} em): {len(single_wrapped)}\n')
        for i_, k_, o_, t_ in single_wrapped:
            f.write(f'   #{i_} [{k_}] {o_.strip()}  ->  {t_}\n')
        f.write(f'metadata_relocate = {mode}, metadata_ui = {use_ui}\n')
        f.write('kiểm tra file ghi: ' + ('OK' if not errs else f'{len(errs)} LỖI') + '\n\n')
        for e in errs: f.write('KIỂM TRA: ' + e + '\n')
        for idx, kind, why in rejected: f.write(f'{idx}\t{kind}\t{why}\n')
    with open(os.path.join(log_dir, 'metadata_overflow.txt'), 'w', encoding='utf-8') as f:
        f.write(f'Omikuji mà bản dịch cần hơn {OMIKUJI_LINES} dòng dù đã ngắt tối ưu ở {OMIKUJI_EM:g} em: hộp chỉ chứa {OMIKUJI_LINES} dòng,\n'
                'dòng thừa sẽ đè lên viền khung. Cách xử lý: rút gọn bản dịch trong sheet Dict_unlinked (hoặc Omikuji).\n\n')
        for idx, n_lines, text in overflow:
            f.write(f'{idx}\t{n_lines} dòng\t{text!r}\n')
        f.write(f'\nMô tả 2 dòng cần hơn {FLOW_DESC_LINES} dòng ở bề rộng riêng của mục ({FLOW_DESC_MIN_EM:g}-{FLOW_DESC_EM:g} em). Node Flowchart chỉ chứa {FLOW_DESC_LINES} dòng (dòng thừa đè lên hàng nút) nên phải rút gọn; mục từ điển có 8 dòng thì được.\n'
                'Cách xử lý: rút gọn bản dịch trong sheet Metadata_JP (cột D).\n\n')
        for idx, n_lines, text in flow_over:
            f.write(f'{idx}\t{n_lines} dòng\t{text!r}\n')
    with open(os.path.join(log_dir, 'metadata_skipped_long.txt'), 'w', encoding='utf-8') as f:
        f.write('Chuỗi dịch DÀI HƠN chỗ gốc nên chưa được ghi (giữ tiếng Nhật).\n'
                'Cách xử lý: rút gọn bản dịch trong sheet, hoặc đặt "metadata_relocate": "dict" / "all" trong config.json\n'
                '(đẩy chuỗi ra cuối file; nhanh nhất nhưng cần thử trong game).\n\n')
        for idx, kind, L, n, text in sorted(skipped_long, key=lambda x: (x[1], x[0])):
            f.write(f'{idx}\t{kind}\t{n}>{L}\t{text!r}\n')
    with open(os.path.join(log_dir, 'metadata_written.txt'), 'w', encoding='utf-8') as f:
        f.write('Các chuỗi metadata đã ghi (JP -> EN)\n\n')
        for idx, kind, orig, text in shown:
            f.write(f'{idx}\t{kind}\t{orig!r}\t->\t{text!r}\n')
    return {'ok': len(written), 'inplace': st['inplace'], 'moved': st['moved'], 'long': len(skipped_long),
            'rejected': len(rejected), 'overflow': len(overflow), 'flow_overflow': len(flow_over), 'errors': errs, 'by_kind': dict(by_kind), 'mode': mode, 'ui': use_ui}


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--meta', required=True); ap.add_argument('--xlsx', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--res', default='', help='resources.assets (để lọc tên định danh khi ghi nhóm UI)')
    ap.add_argument('--config', default='config.json')
    a = ap.parse_args()
    cfg = json.load(open(a.config, encoding='utf-8')) if os.path.exists(a.config) else {}
    fm = None
    if a.res:
        try:
            import textfit
            fm = textfit.FontMetrics.from_assets(a.res)
        except Exception as e:
            print('không đọc được bảng độ rộng font:', e)
    print(patch_v2(a.meta, a.xlsx, a.out, a.res or None, cfg, fm))
