"""Luật làm sạch bản dịch (áp dụng sau khi máy dịch trả về, trước khi ghi vào Excel).
1  bỏ dấu " ở đầu/cuối câu, giữ (...)            "aaa"bb"aa" -> aaa"bb"aa
2  'term' -> "term" (bỏ qua it's, don't...)       aaa'b'a -> aaa"b"a
3  cuối câu chữ/số chưa có dấu kết thúc -> thêm .  (aaa) -> (aaa.)
4  gạch dài 2 dấu (--, ――) -> 1 dấu —, không thêm chấm sau gạch
5  các loại " khác (“ ” „ « » ‘ ’) xử lý như 1 và 2
6  ... / …… (từ 3 dấu chấm trở lên) -> ... (3 dấu lẻ)
"""
import re

OPEN_Q = '"“„«”'
CLOSE_Q = '"“”»„'
END_OK = set('?!.…~,;:]}"”’\'—-。！？、）」』')


def _strip_outer_quotes(t):
    if len(t) >= 2 and t[0] in '"“„«' and t[-1] in '"”»“':
        return t[1:-1]
    return t


def _terms(t):
    # 'b' đứng riêng hoặc giữa chữ (aaaa'b'a) -> "b". Không đụng it's / don't / Tom's.
    t = re.sub(r"(?<![A-Za-z])'([^'\s][^'\n]{0,30}?[^'\s])'(?![A-Za-z])", r'"\1"', t)
    return re.sub(r"(?<=[A-Za-z])'([A-Za-z]+)'(?=[A-Za-z])", r'"\1"', t)


def _dashes(t):
    t = re.sub(r'(?:--+|―+|‒+|—{2,}|－+)', '—', t)
    t = t.replace('―', '—')
    return t


def _ellipsis(t):
    return re.sub(r'(?:\.{3,}|…+)', '...', t)


def _final_period(t):
    """Câu kết thúc không có dấu -> thêm '.'. (aaa) -> (aaa.). aaa" -> aaa". ; gạch dài thì không thêm."""
    if not t or t.endswith('—'):
        return t
    if t.endswith(')'):
        inner = t[:-1]
        if inner and inner[-1] not in END_OK:
            return inner + '.)'
        return t
    if len(t) >= 2 and t[-1] in '"”' and t[-2] not in END_OK:
        return t + '.'                       # I said, "go" -> I said, "go".
    if t[-1] in END_OK:
        return t
    return t + '.'


JP_PAIRS = re.compile(r'[『「【［〔〈《\[]([^『「【［〔〈《\[\]』」】］〕〉》\n]+?)[』」】］〕〉》\]]')
JP_LEFTOVER = re.compile(r'[『』「」【】［］〔〕〈〉《》]')


def _jp_brackets(t):
    """『aa』 「aa」 【aa】 -> "aa" (dấu ngoặc giữa câu, bao quanh một đoạn chữ). Dấu lẻ bị bỏ."""
    t = JP_PAIRS.sub(lambda m: '"' + m.group(1).strip() + '"', t)
    return JP_LEFTOVER.sub('', t)


def _leftover_keys(t):
    """Xóa token nháp [[n]] nếu mô hình trả về (đã thay bằng thẻ gốc ở bước khác)."""
    return re.sub(r'\[\[n\]\]', '', t)


def _dash_period(t):
    """—. và —。 -> —  (gạch dài không kèm dấu chấm)"""
    return t.replace('—.', '—').replace('—。', '—')


NARR_TAG = re.compile(r'\s*[\(（]\s*(?:narration|narrator|speaker|lời dẫn)\.?\s*[\)）]\s*$', re.I)


def clean(text):
    t = NARR_TAG.sub('', text.strip())
    t = _leftover_keys(t)
    t = _dash_period(t)
    t = _jp_brackets(t)
    t = _strip_outer_quotes(t)
    t = _ellipsis(t)
    t = _terms(t)
    t = _dashes(t)
    t = _final_period(t)
    return t


if __name__ == '__main__':
    tests = [
        ('『aa』 nói', '"aa" nói.'),
        ('「Hello」', 'Hello.'),
        ('Wait—.', 'Wait—'),
        ('Ok[[n]]', 'Ok.'),
        ('（…）', '（...）'),
        ('"aaaaaa"', 'aaaaaa.'),
        ('"aaaa"bb"aa"', 'aaaa"bb"aa.'),
        ('(aaaaa)', '(aaaaa.)'),
        ("aaaa'b'a", 'aaaa"b"a.'),
        ("It's fine", "It's fine."),
        ("I don't know", "I don't know."),
        ('Wait……', 'Wait...'),
        ('Hm…?', 'Hm...?'),
        ('Hey--', 'Hey—'),
        ('Look――', 'Look—'),
        ('“Hello”', 'Hello.'),
        ('Ok!', 'Ok!'),
        ('Yes~', 'Yes~'),
        ('I said, "go"', 'I said, "go".'),
    ]
    bad = 0
    for src, exp in tests:
        got = clean(src)
        if got != exp:
            bad += 1
            print('FAIL', repr(src), '->', repr(got), 'expected', repr(exp))
    print('ok' if not bad else f'{bad} fail')


PH_RE = re.compile(r'\[\[\d+\]\]|⟦\d+⟧')
TAG_RE = re.compile(r'<[^>]+>|\{\d+\}|%name%|%family%')


def restore_ph(text, src):
    """Thay placeholder còn sót bằng thẻ gốc theo thứ tự trong câu tiếng Nhật."""
    tags = TAG_RE.findall(src or '')
    k = [0]
    def rep(m):
        i = k[0]; k[0] += 1
        return tags[i] if i < len(tags) else ''
    return PH_RE.sub(rep, text)


def has_ph(text):
    return bool(PH_RE.search(text or ''))


NUM_PREFIX = re.compile(r'^\s*\d{1,4}\s*[.)]\s+(?=\S)')
PLACEHOLDER_X = {'X', '\u00d7', '\u2715'}


def strip_numbering(en, src):
    """Model dịch trả về dòng đánh số ("3. You have..."); số thừa có thể lọt vào bản dịch.
    Bỏ số đó nếu bản gốc không bắt đầu bằng số."""
    if re.match(r'^\s*[\d\uff10-\uff19\u2460-\u2473]', src or ''):
        return en
    return NUM_PREFIX.sub('', en)


def is_placeholder_x(cell):
    """Ô chỉ có chữ X (người dịch gõ tạm khi test) coi như CHƯA dịch."""
    return cell is not None and str(cell).strip().upper() in PLACEHOLDER_X


def split_long(text, limit):
    """Cắt chuỗi dài thành các mảnh <= limit ký tự ở ranh giới câu/dòng (<br>, xuống dòng, 。！？…」).
    Thẻ <...>, {n}, %name% không bao giờ bị cắt giữa chừng."""
    if len(text) <= limit:
        return [text]
    parts, cur, last_break = [], '', 0
    for m in re.finditer(r'<[^>]+>|\{\d+\}|%name%|%family%|.', text, re.S):
        a = m.group(0)
        cur += a
        if a == '<br>' or a in '\n\u3002\uff01\uff1f\u2026\u300d\u300f':
            last_break = len(cur)
        if len(cur) >= limit:
            cut = last_break if last_break >= limit * 0.4 else len(cur)
            parts.append(cur[:cut]); cur = cur[cut:]; last_break = 0
    if cur.strip():
        parts.append(cur)
    elif parts:
        parts[-1] += cur
    return parts
