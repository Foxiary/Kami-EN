"""Thẻ liên kết từ điển trong lời thoại: <tips name="辞書014">ＣＲＯＷ</tips>.

Game dựa vào cặp thẻ này để tô sáng chữ và mở mục từ điển khi bấm vào. Máy dịch hay làm hỏng cặp thẻ:
    let's swap CROW<tips name="辞書014"></tips>.           thẻ rỗng, chữ CROW nằm ngoài  -> không còn liên kết
    a rare</tips> person ... someone like <tips ...>.       thẻ đóng đứng trước thẻ mở
    <tips name="辞書001"> and Izanami</tips><tips ...></tips>  thẻ bao nhầm chữ

repair() gỡ hết thẻ rồi đặt lại từng cặp quanh đúng từ đã dịch của mục đó (bản dịch từ ở sheet Dictionary và
các cách viết đã dùng trong những dòng còn nguyên vẹn). Không tìm thấy từ thì bỏ thẻ đó (chữ vẫn hiện, chỉ mất
liên kết) chứ không để lại thẻ hỏng.
"""
import collections
import re

OPEN_RE = re.compile(r'<tips name="([^"]+)">')
CLOSE = '</tips>'
ANY_TIPS = re.compile(r'<tips name="[^"]+">|</tips>')
PAIR_RE = re.compile(r'<tips name="([^"]+)">(.*?)</tips>', re.S)


def jp_codes(jp):
    """Mã từ điển theo thứ tự xuất hiện trong câu tiếng Nhật."""
    return [m.group(1) for m in OPEN_RE.finditer(jp or '')]


def strip(text):
    return ANY_TIPS.sub('', text or '')


def is_valid(en, jp=None):
    """Thẻ mở/đóng xen kẽ đúng, không rỗng, không lồng; nếu có jp thì đủ số cặp như câu gốc."""
    depth, body = 0, None
    n = 0
    for m in re.finditer(r'<tips name="[^"]+">|</tips>', en or ''):
        if m.group(0).startswith('<tips'):
            if depth:
                return False
            depth, start = 1, m.end()
        else:
            if not depth:
                return False
            if not (en[start:m.start()].strip()):
                return False
            depth = 0
            n += 1
    if depth:
        return False
    if jp is not None and n != len(jp_codes(jp)):
        return False
    return True


def collect_terms(pairs, dict_terms):
    """pairs: iterable (jp, en) của các dòng thoại; dict_terms: {mã: bản dịch từ ở sheet Dictionary}.
    Trả về {mã: [các cách viết, phổ biến nhất trước]} lấy từ những dòng thẻ còn nguyên vẹn + bản dịch từ điển."""
    seen = collections.defaultdict(collections.Counter)
    for jp, en in pairs:
        if '<tips' in (jp or '') and en and is_valid(en, jp):
            for code, body in PAIR_RE.findall(en):
                b = body.strip()
                if b:
                    seen[code][b] += 1
    out = {}
    for code in set(seen) | set(dict_terms):
        cand = [w for w, _ in seen[code].most_common()]
        d = (dict_terms.get(code) or '').strip()
        if d.endswith('.') and not d.endswith('..'):
            d = d[:-1]
        if d and d not in cand:
            cand.append(d)
        out[code] = cand
    return out


def _find(plain, cand, taken):
    """Vị trí đầu tiên của cand (không phân biệt hoa thường, nguyên từ) không chồng lên phần đã bọc."""
    pat = re.compile(r'(?<![A-Za-z0-9])' + re.escape(cand) + r"(?![A-Za-z0-9])", re.I)
    for m in pat.finditer(plain):
        if all(m.end() <= a or m.start() >= b for a, b in taken):
            return m.start(), m.end()
    return None


def repair(en, jp, terms, force=False):
    """Trả về (bản dịch đã sửa, trạng thái) với trạng thái 'ok' | 'fixed' | 'partial' | 'none'.
    'partial': một số mục không tìm thấy từ để bọc nên bị bỏ thẻ; 'none': không còn thẻ nào.
    force=True: dù thẻ đã hợp lệ vẫn đặt lại CHỈ quanh từ của mục (thu hẹp đoạn <tips> quá dài, không vừa một dòng)."""
    codes = jp_codes(jp)
    if not codes:
        return en, 'ok'
    if not force and is_valid(en, jp):
        return en, 'ok'
    plain = strip(en)
    spans = []
    for code in codes:
        for cand in terms.get(code, []):
            hit = _find(plain, cand, [(a, b) for a, b, _ in spans])
            if hit:
                spans.append((hit[0], hit[1], code))
                break
    if not spans:
        return plain, 'none'
    spans.sort()
    out, pos = [], 0
    for a, b, code in spans:
        out.append(plain[pos:a])
        out.append('<tips name="%s">%s</tips>' % (code, plain[a:b]))
        pos = b
    out.append(plain[pos:])
    return ''.join(out), ('fixed' if len(spans) == len(codes) else 'partial')


def selftest():
    jp = 'じゃあ<tips name="辞書014">ＣＲＯＷ</tips>交換しよう。'
    terms = {'辞書014': ['CROW'], '辞書001': ['Izanagi'], '辞書002': ['Izanami']}
    bad = 'Then let\'s swap CROW<tips name="辞書014"></tips>.'
    assert not is_valid(bad, jp)
    fixed, st = repair(bad, jp, terms)
    assert st == 'fixed' and fixed == 'Then let\'s swap <tips name="辞書014">CROW</tips>.', (fixed, st)
    ok = 'Then let\'s swap <tips name="辞書014">CROW</tips>.'
    assert repair(ok, jp, terms) == (ok, 'ok')
    jp2 = '<tips name="辞書001">イザナギ</tips>と<tips name="辞書002">イザナミ</tips>'
    bad2 = 'Izanagi<tips name="辞書001"> and Izanami</tips><tips name="辞書002"></tips>'
    f2, st2 = repair(bad2, jp2, terms)
    assert st2 == 'fixed' and f2 == '<tips name="辞書001">Izanagi</tips> and <tips name="辞書002">Izanami</tips>', f2
    f3, st3 = repair('Nothing here.', jp, terms)
    assert st3 == 'none' and f3 == 'Nothing here.'
    f4, st4 = repair('a rare</tips> person', '<tips name="辞書016">希有</tips>な人', {'辞書016': ['Rare']})
    assert st4 == 'fixed' and f4 == 'a <tips name="辞書016">rare</tips> person', f4
    print('tipsfix selftest ok')


if __name__ == '__main__':
    selftest()
