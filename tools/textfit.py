"""Chia dòng / chia trang theo CHIỀU RỘNG CHỮ THẬT của font trong game, không đếm số ký tự.

Font của game (FOT-TSUKUBMDMINSTD-E) là font bitmap nằm trong resources.assets (Font, class 128).
Mỗi ký tự có sẵn độ rộng (advance) tính theo cỡ chữ nướng sẵn (22 px): chữ Nhật = 22 px = 1 em,
chữ Latin chỉ 6-23 px. Nên 52 ký tự/dòng có thể rộng 21 em hoặc 26 em tùy chữ, và tràn khung.

Khung thoại đo từ chính kịch bản tiếng Nhật (tác giả ngắt dòng tay cho vừa khung):
    thoại có tên người nói (＠Tên) và thoại không tên (＠ + khoảng trắng): tối đa 22 em x 3 dòng
    lời dẫn không có dòng ＠ (khung độc thoại toàn màn):                    tối đa 26 em x 19 dòng
                                                                         (kể cả dòng trống giữa các đoạn)
(99,9% dòng tiếng Nhật không vượt 22,0 / 26,0 em; 99,4% trang độc thoại không quá 19 dòng.)

Dùng:  python tools/textfit.py --res source/Data/resources.assets --text "Praying doesn't change ..."
"""
import re
import struct

TAG_RE = re.compile(r'<[^>]*>')
KEY_RE = re.compile(r'\{\d+\}')
NAME_PROBE = 'Haruka'                 # %name% chưa thay: đo như một cái tên điển hình

DEFAULT_LAYOUT = {
    'speech': {'em': 22.0, 'max_lines': 3},
    'blank': {'em': 22.0, 'max_lines': 3},
    'narration': {'em': 26.0, 'max_lines': 19},
}


class FontMetrics:
    """Độ rộng từng ký tự (px ở cỡ nướng `size`) đọc từ object Font trong resources.assets."""

    def __init__(self, adv, size):
        self.adv = adv
        self.size = float(size)
        self._cache = {}

    @classmethod
    def from_assets(cls, res_path):
        from serialized import SerializedFile
        s = SerializedFile(res_path)
        best = None
        for pid in s.objs:
            if s.class_id(pid) != 128:
                continue
            m = cls._parse_font(s.raw(pid))
            if m and (best is None or len(m.adv) > len(best.adv)):
                best = m
        if best is None:
            raise ValueError('không thấy font bitmap (class 128) trong %s' % res_path)
        return best

    @classmethod
    def _parse_font(cls, r):
        n = struct.unpack_from('<i', r, 0)[0]
        off = 4 + n + ((-n) % 4)
        # lineSpacing f, material PPtr(12), fontSize f, texture PPtr(12), asciiStart i, tracking f,
        # padding i, spacing i, convertCase i, rects[count]
        size = struct.unpack_from('<f', r, off + 4 + 12)[0]
        count = struct.unpack_from('<i', r, off + 4 + 12 + 4 + 12 + 4 + 4 + 4 + 4 + 4)[0]
        p = off + 4 + 12 + 4 + 12 + 4 + 4 + 4 + 4 + 4 + 4
        if not (0 < count < 200000) or size <= 0 or p + 44 * count > len(r):
            return None
        adv = {}
        for _ in range(count):
            idx = struct.unpack_from('<i', r, p)[0]
            adv[idx] = struct.unpack_from('<f', r, p + 40 - 4)[0]
            p += 44
        return cls(adv, size)

    def char_em(self, ch):
        v = self.adv.get(ord(ch))
        return (v / self.size) if v else 1.0          # ký tự lạ: coi là rộng 1 em (an toàn)

    def em(self, text):
        t = self._cache.get(text)
        if t is None:
            t = sum(self.char_em(c) for c in text)
            if len(self._cache) < 200000:
                self._cache[text] = t
        return t


def visible(text):
    """Chữ thật sự hiện ra: bỏ thẻ <...> và khóa {n}; %name%/%family% đo như một tên."""
    t = TAG_RE.sub('', text)
    t = KEY_RE.sub('', t)
    return t.replace('%name%', NAME_PROBE).replace('%family%', NAME_PROBE)


NBSP = '\x00'                                           # thay tạm cho khoảng trắng KHÔNG được ngắt dòng
TIPS_SPAN_RE = re.compile(r'<tips\b[^>]*>.*?</tips>', re.S)


def protect_spaces(text):
    """Khoảng trắng trong một thẻ (<wait key="true">, <tips name="...">) và trong cả đoạn <tips>...</tips>
    không được trở thành chỗ ngắt dòng: thẻ bị chẻ đôi qua hai dòng làm game không nhận ra thẻ (từ điển mất liên kết)."""
    text = TIPS_SPAN_RE.sub(lambda m: m.group(0).replace(' ', NBSP), text)
    return TAG_RE.sub(lambda m: m.group(0).replace(' ', NBSP), text)


def wrap(text, cap_em, fm):
    """Ngắt theo từ thành các dòng, mỗi dòng rộng <= cap_em (từ dài hơn một dòng thì bẻ theo ký tự).
    Thẻ <...> và đoạn <tips>...</tips> không bao giờ bị ngắt giữa chừng."""
    lines = _wrap(protect_spaces(text), cap_em, fm)
    return [ln.replace(NBSP, ' ') for ln in lines]


def _wrap(text, cap_em, fm):
    lines, cur, cur_w = [], '', 0.0
    space = fm.em(' ')
    for word in text.split(' '):
        if word == '':
            continue
        w = fm.em(visible(word.replace(NBSP, ' ')))
        if w > cap_em:                                    # một từ dài hơn cả dòng: bẻ ở ký tự
            if cur:
                lines.append(cur); cur, cur_w = '', 0.0
            piece, pw = '', 0.0
            for ch in word:
                cw = fm.char_em(' ' if ch == NBSP else ch) if ch not in '<>' else 0
                if piece and pw + cw > cap_em and not piece.endswith('<'):
                    lines.append(piece); piece, pw = '', 0.0
                piece += ch; pw += cw
            cur, cur_w = piece, pw
            continue
        if not cur:
            cur, cur_w = word, w
        elif cur_w + space + w <= cap_em:
            cur += ' ' + word
            cur_w += space + w
        else:
            lines.append(cur)
            cur, cur_w = word, w
    if cur:
        lines.append(cur)
    return lines or ['']


def paginate(lines, max_lines):
    """Chia dòng thành các trang <= max_lines dòng, số dòng các trang gần bằng nhau
    (không để trang cuối chỉ còn một dòng lẻ)."""
    n = len(lines)
    if n <= max_lines:
        return [lines]
    pages = -(-n // max_lines)
    base, extra = divmod(n, pages)
    out, i = [], 0
    for k in range(pages):
        c = base + (1 if k < extra else 0)
        out.append(lines[i:i + c])
        i += c
    return out


JP_SENT_END = re.compile(r'[。！？!?]+[」』）)]*')
EN_SENT_SPLIT = re.compile(r'(?<=[.!?])(?:["”’)\]]+)?\s+(?=["“‘(\[<—A-Z0-9])')


def jp_sentence_count(text):
    t = re.sub(r'<[^>]*>', '', text)
    pieces = [x for x in JP_SENT_END.split(t) if x.strip('\u3000 \n「」『』（）()…・―ー')]
    return max(1, len(pieces))


def split_paragraphs(en, jp_parts):
    """Chia bản dịch của cả trang độc thoại thành len(jp_parts) đoạn, khớp với các đoạn tiếng Nhật
    (mỗi đoạn hiện ra sau một lần bấm <wait key="true">).
    Ưu tiên khớp theo số câu; không khớp thì chia theo độ dài chữ Nhật, cắt ở chỗ hết câu gần nhất.
    Trả về (list đoạn, cách chia 'count' | 'length' | 'words')."""
    n = len(jp_parts)
    flat = re.sub(r'\s*(?:\r\n|\n|\\n)\s*', ' ', en).strip()
    if n <= 1:
        return [flat], 'count'
    sents = EN_SENT_SPLIT.split(flat)
    sents = [s for s in sents if s.strip()]
    counts = [jp_sentence_count(p) for p in jp_parts]
    if len(sents) == sum(counts):
        out, i = [], 0
        for c in counts:
            out.append(' '.join(sents[i:i + c]))
            i += c
        return out, 'count'
    weights = [max(1, len(re.sub(r'<[^>]*>|\s', '', p))) for p in jp_parts]
    total_w = float(sum(weights))
    if len(sents) >= n:
        lens = [len(s) + 1 for s in sents]
        total = float(sum(lens))
        out, i, acc = [], 0, 0.0
        cum_w = 0.0
        for k in range(n):
            cum_w += weights[k]
            target = total * cum_w / total_w
            j = i
            acc_j = acc
            # lấy ít nhất 1 câu, chừa đủ câu cho các đoạn sau, dừng ở chỗ gần mốc nhất
            while j < len(sents) - (n - 1 - k) and (j == i or abs(acc_j + lens[j] - target) < abs(acc_j - target)):
                acc_j += lens[j]
                j += 1
            if k == n - 1:
                j = len(sents)
            out.append(' '.join(sents[i:j]))
            i, acc = j, acc_j
        return out, 'length'
    words = flat.split(' ')                                 # ít câu hơn số đoạn: cắt theo từ
    out, i, acc = [], 0, 0.0
    cum_w = 0.0
    for k in range(n):
        cum_w += weights[k]
        j = len(words) if k == n - 1 else max(i + 1, min(len(words) - (n - 1 - k), int(round(len(words) * cum_w / total_w))))
        out.append(' '.join(words[i:j]))
        i = j
    return out, 'words'


class Fit:
    def __init__(self, fm, layout=None, pb='<pb>'):
        self.fm = fm
        self.layout = {k: dict(v) for k, v in DEFAULT_LAYOUT.items()}
        for k, v in (layout or {}).items():
            if k in self.layout and isinstance(v, dict):
                self.layout[k].update(v)
        self.pb = pb

    def box(self, kind):
        return self.layout['speech' if kind == 'speech' else 'blank' if kind == 'blank' else 'narration']

    def layout_text(self, text, kind):
        """text -> (chuỗi đã ngắt dòng + <pb> giữa các trang, số dòng, số trang)."""
        b = self.box(kind)
        flat = re.sub(r'\s*(?:\r\n|\n|\\n)\s*', ' ', text).strip()
        lines = wrap(flat, b['em'], self.fm)
        pages = paginate(lines, int(b['max_lines']))
        out = ('\r\n' + self.pb + '\r\n').join('\r\n'.join(p) for p in pages)
        return out, len(lines), len(pages)

    def place(self, u, en, lines):
        """Đặt bản dịch `en` vào đơn vị thoại `u` (từ kaiso.parse) của một file có danh sách dòng `lines`.
        Trả về (repl, info): repl = {chỉ số dòng: chữ mới | None (xóa dòng)}.
        Độc thoại gồm nhiều đoạn (cách nhau bởi <wait key="true">) được chia lại thành từng đoạn tương ứng,
        để mỗi lần bấm phím vẫn hiện thêm một đoạn như bản gốc thay vì dồn cả trang thành một cục."""
        kind, idx, pb = u['kind'], u['idx'], self.pb
        b = self.box(kind)
        segs = u.get('segs') or [{'pos': list(range(len(idx))), 'wait': [], 'blanks': 0}]
        suffix = pb if u.get('pb_suffix') else ''
        plain_jp = all(not re.search(r'<(?!/?tips\b)[^>]*>', l) for l in u['lines'])
        repl, info = {}, {'segs': 1, 'how': '', 'flips': 0, 'pages': 1}
        if kind == 'narr' and len(segs) > 1 and plain_jp:
            jp_parts = [' '.join(u['lines'][p] for p in sg['pos']) for sg in segs]
            parts, how = split_paragraphs(en, jp_parts)
            maxl = int(b['max_lines'])
            running, pages_total = 0, 1
            for si, sg in enumerate(segs):
                tl = wrap(parts[si], b['em'], self.fm)
                gap = sg['blanks'] if si else 0
                prefix = ''
                if si and running + gap + len(tl) > maxl:        # hết chỗ trong khung: sang trang mới
                    if sg['wait']:
                        repl[sg['wait'][0]] = pb                   # đổi lần chờ phím thành ngắt trang
                    else:
                        prefix = pb + '\r\n'
                    running, gap = 0, 0
                    info['flips'] += 1
                    pages_total += 1
                pg = paginate(tl, maxl) if len(tl) > maxl else [tl]
                txt = prefix + ('\r\n' + pb + '\r\n').join('\r\n'.join(x) for x in pg)
                pages_total += len(pg) - 1
                running = (running + gap + len(pg[0])) if len(pg) == 1 else len(pg[-1])
                if si == len(segs) - 1:
                    txt += suffix
                repl[idx[sg['pos'][0]]] = txt
                for q in sg['pos'][1:]:
                    repl[idx[q]] = None
            info.update(segs=len(segs), how=how, pages=pages_total)
            return repl, info
        text, nl, npg = self.layout_text(en, kind)
        repl[idx[0]] = text + suffix
        for q in idx[1:]:
            repl[q] = None
        for sg in segs[1:]:                                    # cả trang đã dồn vào dòng đầu: bỏ các lần chờ phím không còn gì để hiện
            for w in sg['wait']:
                repl[w] = None
        info.update(pages=npg, segs=len(segs), how='lump' if len(segs) > 1 else '')
        return repl, info

    def widest(self, text):
        return max((self.fm.em(visible(l)) for l in text.split('\n')), default=0.0)


def selftest():
    fm_adv = {ord(c): 11.0 for c in 'abcdefghijklmnopqrstuvwxyz'}
    fm_adv[ord(' ')] = 8.0
    fm = FontMetrics(fm_adv, 22.0)
    assert abs(fm.em('ab') - 1.0) < 1e-9
    assert abs(fm.em('あ') - 1.0) < 1e-9                       # ký tự lạ = 1 em
    ls = wrap('aaaa bbbb cccc dddd', 2.0, fm)                  # mỗi từ 2 em: mỗi dòng một từ
    assert ls == ['aaaa', 'bbbb', 'cccc', 'dddd'], ls
    assert wrap('aa bb', 2.0, fm) == ['aa', 'bb'], wrap('aa bb', 2.0, fm)  # 1 + .36 + 1 = 2.36 > 2
    assert wrap('aa bb', 2.4, fm) == ['aa bb'], wrap('aa bb', 2.4, fm)
    # thẻ và đoạn <tips> không bị ngắt giữa chừng dù có khoảng trắng bên trong
    tl = wrap('aa <tips name="x">bb cc</tips> dd <wait key="true"> ee', 3.0, fm)
    joined = '\n'.join(tl)
    assert '<tips name="x">bb cc</tips>' in joined and '<wait key="true">' in joined, tl
    assert all(l.count('<') == l.count('>') for l in tl), tl
    assert [len(p) for p in paginate(list('abcdefg'), 3)] == [3, 2, 2]
    assert [len(p) for p in paginate(list('abcd'), 3)] == [2, 2]
    f = Fit(fm, {'speech': {'em': 2.0, 'max_lines': 2}})
    text, nl, npg = f.layout_text('aa bb cc dd', 'speech')
    assert npg == 2 and nl == 4 and '<pb>' in text, (text, nl, npg)
    assert visible('<tips name="x">ab</tips> {0}') == 'ab '
    en = 'One two. Three four. Five six.'
    parts, how = split_paragraphs(en, ['a。', 'b。', 'c。'])
    assert parts == ['One two.', 'Three four.', 'Five six.'] and how == 'count', (parts, how)
    parts, how = split_paragraphs('One two. Three four. Five six. Seven eight.', ['aaaa', 'bb'])
    assert len(parts) == 2 and all(parts) and how == 'length', (parts, how)
    parts, how = split_paragraphs('one two three four five six', ['aa', 'bb', 'cc'])
    assert len(parts) == 3 and all(parts) and how == 'words', (parts, how)
    u = {'kind': 'narr', 'idx': [3, 4, 8], 'lines': ['a', 'b', 'c'], 'pb_suffix': False,
         'segs': [{'pos': [0, 1], 'wait': [], 'blanks': 0}, {'pos': [2], 'wait': [6], 'blanks': 1}]}
    f2 = Fit(fm, {'narration': {'em': 50.0, 'max_lines': 19}})
    rp, info = f2.place(u, 'Aa bb. Cc dd.', ['x'] * 12)
    assert rp[3] == 'Aa bb.' and rp[4] is None and rp[8] == 'Cc dd.' and info['how'] == 'count', (rp, info)
    f3 = Fit(fm, {'narration': {'em': 50.0, 'max_lines': 2}})
    rp, info = f3.place(u, 'Aa bb. Cc dd.', ['x'] * 12)
    assert rp[6] == '<pb>' and info['flips'] == 1, (rp, info)          # 1 dòng + 1 trống + 1 dòng > 2
    print('textfit selftest ok')


if __name__ == '__main__':
    import argparse
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--res', default='')
    ap.add_argument('--text', default='')
    ap.add_argument('--kind', default='speech', choices=['speech', 'blank', 'narr'])
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest or not a.res:
        selftest()
    if a.res and a.text:
        f = Fit(FontMetrics.from_assets(a.res))
        t, nl, npg = f.layout_text(a.text, a.kind)
        print(t.replace('\r\n', '\n'))
        print('--- %d dòng, %d trang, dòng rộng nhất %.2f em' % (nl, npg, f.widest(t.replace('\r\n', '\n'))))
