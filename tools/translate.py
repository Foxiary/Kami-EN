"""DỊCH: điền cột C của Translation_EN.xlsx bằng Groq / Gemini / DeepL, chạy song song theo các slot trong config.
Dùng:  python tools/translate.py --xlsx Translation_EN.xlsx [--config config.json] [--limit 0] [--mock]
- Chỉ điền ô trống ở cột C; chạy lại sẽ tiếp tục chỗ còn trống.
- Thẻ <...>, {n}, %name% được thay bằng token [[n]] trước khi dịch rồi khôi phục sau.
- Khóa API đặt trong file .env: GROQ_API_KEY, GEMINI_API_KEY, DEEPL_API_KEY.
"""
import argparse, collections, json, os, queue, re, threading, time, urllib.request, urllib.error
import openpyxl
from textrules import clean, strip_numbering, is_placeholder_x, split_long

BROWSER_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36'
PROTECT = re.compile(r'<[^>]+>|\{\d+\}|%name%|%family%')
POLICY = {'max_wait_seconds': 120, 'disable_after_errors': 5, 'wait_on_error': False}
SKIP_SHEETS = {'TOC', 'Huong_dan', 'Trung_lap', 'Dictionary'}
SAVE_EVERY = 1                      # lưu Excel sau mỗi N lô (xem config save_every_batches)


TRC = {}                         # tên sheet -> cột bản dịch (1-based)
STOP = threading.Event()
DEADLINE = [None]
SKIP_META = [False]                # translate_skip_metadata_jp trong config

def join_t(t):
    """Chờ luồng; quá giờ tối đa thì đặt cờ dừng để lưu những gì đã có."""
    while t.is_alive():
        t.join(timeout=2)
        if DEADLINE[0] and time.time() > DEADLINE[0]:
            STOP.set()

def load_env(path='.env'):
    if os.path.exists(path):
        for line in open(path, encoding='utf-8'):
            if '=' in line and not line.strip().startswith('#'):
                k, v = line.split('=', 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"\'').strip())


def protect(text):
    toks = []
    def rep(m):
        toks.append(m.group(0))
        return f'⟦{len(toks) - 1}⟧'
    return PROTECT.sub(rep, text), toks


def restore(text, toks):
    for i, t in enumerate(toks):
        text = text.replace(f'⟦{i}⟧', t)
    return text


def http_json(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'User-Agent': BROWSER_UA, **headers})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode('utf-8'))


SYSTEM = ('You translate Japanese visual-novel lines into natural English for a fan patch. '
          'Keep every marker of the form ⟦digits⟧ exactly as written; they stand for game tags. '
          'Do not use Japanese brackets; quote words with straight double quotes. '
          'Return ONLY numbered lines in the form "0. translation", one per input line, same numbers and order, no other text.')


def build_prompt(items, glossary):
    lines = []
    for i, (jp, speaker, gender) in enumerate(items):
        who = f' (speaker: {speaker}, {gender or "unknown gender"})' if speaker else ' (narration)'
        lines.append(f'{i}. {jp}{who}')
    gl = '\n'.join(f'{jp} = {en}' for jp, en in glossary.items())
    return ('Glossary (use these English names):\n' + gl + '\n\nUse he/she pronouns for the speaker by gender '
            'when the Japanese implies them.\nLines:\n' + '\n'.join(lines))


def call_engine(slot, prompt, texts, key):
    eng = slot['engine']
    if eng == 'deepl':
        r = http_json('https://api-free.deepl.com/v2/translate', {'text': texts, 'source_lang': 'JA', 'target_lang': 'EN-US'},
                      {'Authorization': f'DeepL-Auth-Key {key}'})
        return [t['text'] for t in r['translations']]
    if eng == 'groq':
        r = http_json('https://api.groq.com/openai/v1/chat/completions',
                      {'model': slot['model'], 'temperature': 0.2,
                       'messages': [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': prompt}]},
                      {'Authorization': f'Bearer {key}'})
        out = r['choices'][0]['message']['content']
    elif eng == 'gemini':
        url = f'https://generativelanguage.googleapis.com/v1beta/models/{slot["model"]}:generateContent?key={key}'
        r = http_json(url, {'systemInstruction': {'parts': [{'text': SYSTEM}]},
                            'contents': [{'parts': [{'text': prompt}]}],
                            'generationConfig': {'temperature': 0.2, 'responseMimeType': 'application/json'}}, {})
        out = r['candidates'][0]['content']['parts'][0]['text']
    else:
        raise ValueError('engine không hỗ trợ: ' + eng)
    out = out.strip()
    res = parse_numbered(out, len(texts))
    if all(x is None for x in res):
        # dự phòng: nếu model vẫn trả JSON
        try:
            arr = json.loads(re.sub(r'^```(?:json)?|```$', '', out).strip())
            if isinstance(arr, list) and len(arr) == len(texts):
                return [str(x) for x in arr]
        except Exception:
            pass
        raise ValueError('không đọc được kết quả (sai định dạng)')
    return res


def parse_numbered(out, n):
    """Đọc kết quả của model: chấp nhận '0. ...', '1. ...', '**3.** ...', '[3] ...'.
    Nếu số bắt đầu từ 1 thì tự lùi về 0. Nếu không có số nhưng đủ số dòng thì lấy theo thứ tự."""
    rx = re.compile(r'^[\s\*`#>\-_]*\[?(\d+)\]?[\.\):\]]+[\*_`\s]*(.*\S)\s*$')
    found = []
    for line in out.splitlines():
        m = rx.match(line)
        if m:
            found.append((int(m.group(1)), m.group(2).strip()))
    res = [None] * n
    if found:
        nums = [k for k, _ in found]
        shift = 1 if (min(nums) >= 1 and 0 not in nums) else 0
        for k, v in found:
            i = k - shift
            if 0 <= i < n and res[i] is None:
                res[i] = v
        if sum(x is not None for x in res) >= max(1, n // 2):
            return res
    plain = [re.sub(r'^\d{1,4}\s*[.)]\s+', '', ln.strip().strip('*`_ ')) for ln in out.splitlines() if ln.strip()]
    if len(plain) == n:
        return plain
    return res


HINTS = {
    401: 'key sai hoac chua dung', 403: 'key bi tu choi: kiem tra API da bat cho project cua key, '
    'key khong bi gioi han IP/referrer, va model co quyen su dung',
    404: 'model khong ton tai: kiem tra ten model trong config.json',
}


class SlotDisabled(Exception):
    pass


def mock_engine(texts):
    return [f'EN {t}' for t in texts]


def main():
    import sys
    for st in (sys.stdout, sys.stderr):                 # console cp932/cp1252 không in được tiếng Việt: tránh UnicodeEncodeError
        if hasattr(st, 'reconfigure'):
            st.reconfigure(encoding='utf-8', errors='replace')
    ap = argparse.ArgumentParser()
    ap.add_argument('--xlsx', default='Translation_EN.xlsx')
    ap.add_argument('--config', default='config.json')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--mock', action='store_true', help='thử nghiệm: không gọi API')
    ap.add_argument('--only-ids', default='', help='chỉ dịch các ID trong file (mỗi dòng một ID)')
    a = ap.parse_args()
    load_env()
    cfg = json.load(open(a.config, encoding='utf-8'))
    POLICY.update(cfg.get('error_policy', {}))
    mm = float(cfg.get('max_run_minutes', 0) or 0)
    DEADLINE[0] = (time.time() + mm * 60) if mm > 0 else None
    SKIP_META[0] = bool(cfg.get('translate_skip_metadata_jp', False))
    slots = [s for s in cfg['slots']]
    global SAVE_EVERY
    SAVE_EVERY = int(cfg.get('save_every_batches', 5))
    wb = openpyxl.load_workbook(a.xlsx)

    glossary, gender = {}, {}
    if 'Character_names' in wb.sheetnames:
        for r in wb['Character_names'].iter_rows(min_row=2, values_only=True):
            if r[1] and r[2]:
                glossary[r[1]] = r[2]
                gender[r[1]] = (r[4] or '').replace('Giới tính: ', '').strip()

    rows = []  # (ws, row_index, uid, jp, speaker)
    TRC.clear()
    for ws in wb.worksheets:
        if ws.title in SKIP_SHEETS: continue
        if SKIP_META[0] and ws.title == 'Metadata_JP': continue
        hdr = [str(c or '') for c in next(ws.iter_rows(max_row=1, values_only=True), [])]
        if not hdr or not (hdr[0] == 'ID' or hdr[0].startswith('Chỉ số')): continue
        jp_i = next((i for i, h in enumerate(hdr) if h in ('Tiếng Nhật / gốc', 'Nội dung (JP)')), None)
        tr_i = next((i for i, h in enumerate(hdr) if h.startswith('Bản dịch')), None)
        if jp_i is None or tr_i is None: continue
        TRC[ws.title] = tr_i + 1
        for ri in range(2, ws.max_row + 1):
            raw_id = ws.cell(ri, 1).value
            jp = ws.cell(ri, jp_i + 1).value
            en = ws.cell(ri, tr_i + 1).value
            if raw_id is None or not jp:
                continue
            if en and str(en).strip() and not is_placeholder_x(en):     # ô chỉ có chữ X (gõ tạm lúc test) = chưa dịch
                continue
            uid = str(raw_id) if hdr[0] == 'ID' else f'{ws.title}|{raw_id}'
            ctx = str(ws.cell(ri, 5).value or '') if hdr[0] == 'ID' else ''
            m = re.search(r'người nói: (.+)$', ctx)
            spk = m.group(1).strip() if m else ''
            rows.append((ws, ri, uid, str(jp), spk))
    # Ưu tiên các sheet nhỏ, quan trọng trước; Metadata_JP (lớn) xử lý sau cùng,
    # để nếu hết giờ (max_run_minutes) thì Omikuji/UI/System text vẫn đã được dịch.
    PRIO = ['Omikuji', 'System_texts', 'UI_texts', 'Dictionary_items', 'Dict_unlinked']
    def _pri(r):
        t_ = r[0].title
        if t_ in PRIO: return PRIO.index(t_)
        if t_ == 'Metadata_JP': return 999
        return 100
    rows.sort(key=_pri)
    if a.only_ids:
        import os as _o
        keep = {x.strip() for x in open(a.only_ids, encoding='utf-8') if x.strip()} if _o.path.exists(a.only_ids) else set()
        rows = [r for r in rows if r[2] in keep]
    if a.limit:
        rows = rows[:a.limit]
    # tuỳ chọn: câu giống hệt (cùng người nói + cùng lời) chỉ dịch một lần rồi dùng lại
    alias = {}
    if cfg.get('reuse_identical_translation'):
        first = {}
        for ws, ri, uid, jp, spk in rows:
            k = (spk, jp)
            if k in first:
                alias[uid] = first[k]
            else:
                first[k] = uid
    print('dòng cần dịch:', len(rows))
    if not rows:
        return

    items = []
    chunks = {}                                       # uid dòng dài -> [uid mảnh, ...]
    MAXROW = int(cfg.get('max_row_chars', 800))       # dòng dài hơn thế được cắt thành mảnh rồi dịch từng mảnh
    for ws, ri, uid, jp, spk in rows:
        if uid in alias:
            continue
        flat = jp.replace('\n', ' ')
        pieces = split_long(flat, MAXROW) if MAXROW > 0 else [flat]
        if len(pieces) > 1:
            chunks[uid] = [f'{uid}#{k}' for k in range(len(pieces))]
        for k, piece in enumerate(pieces):
            p, toks = protect(piece)                  # thẻ đổi thành ⟦n⟧ rồi khôi phục sau khi dịch
            items.append({'uid': chunks[uid][k] if len(pieces) > 1 else uid, 'src': piece, 'prot': p, 'toks': toks,
                          'spk': spk, 'gender': gender.get(spk, '')})
    if chunks:
        print(f'{len(chunks)} dòng dài (> {MAXROW} ký tự) được cắt thành {sum(len(v) for v in chunks.values())} mảnh')
    results = {}
    lock = threading.Lock()
    todo = queue.Queue()
    # gom theo batch riêng cho từng slot
    # gom lô theo số dòng VÀ tổng số ký tự (max_batch_chars) để tránh lỗi payload quá lớn
    MAXN = max(1, max(int(s.get('batch', 10)) for s in slots))
    MAXCH = int(cfg.get('max_batch_chars', 12000))
    cur, cur_ch = [], 0
    for it in items:
        L = len(it['prot'])
        if cur and (len(cur) >= MAXN or cur_ch + L > MAXCH):
            todo.put((cur, 0)); cur, cur_ch = [], 0
        cur.append(it); cur_ch += L
    if cur: todo.put((cur, 0))

    state = {'batches': 0}
    written = set()
    stats = {'ok': 0, 'bad': 0}

    def write_back():
        """Ghi các bản dịch đã có vào Excel rồi lưu. Gọi trong lock."""
        for cu, parts in chunks.items():             # ghép các mảnh của dòng dài khi đã dịch đủ
            if cu not in results and all(p_ in results for p_ in parts):
                results[cu] = ' '.join(results[p_].strip() for p_ in parts)
        for ws, ri, uid, jp, spk in rows:
            if uid in written:
                continue
            src = uid if uid in results else alias.get(uid)
            if not src or src not in results:
                continue
            t_ = strip_numbering(clean(results[src]), jp)
            if collections.Counter(re.findall(r'<[^>]+>|\{\d+\}|%name%', jp)) != \
                    collections.Counter(re.findall(r'<[^>]+>|\{\d+\}|%name%', t_)):
                stats['bad'] += 1
                written.add(uid)
                continue
            tc = TRC.get(ws.title, 3)
            ws.cell(ri, tc).value = t_
            note = str(ws.cell(ri, tc + 3).value or '')
            ws.cell(ri, tc + 3).value = ('MT | ' + note) if note else 'MT'
            written.add(uid)
            stats['ok'] += 1
        tmp = a.xlsx + '.tmp'            # lưu vào file tạm rồi đổi tên: tránh hỏng file khi bị dừng giữa chừng
        wb.save(tmp)
        os.replace(tmp, a.xlsx)

    disabled = set()
    batch_bad = {}
    errs = {i: 0 for i in range(len(slots))}
    backoff = {i: 0 for i in range(len(slots))}

    def worker(slot, idx):
        if idx in disabled:
            return
        key = os.environ.get({'groq': 'GROQ_API_KEY', 'gemini': 'GEMINI_API_KEY', 'deepl': 'DEEPL_API_KEY'}.get(slot['engine'], ''), '')
        if not a.mock and not key:
            print(f'[slot {idx}] thiếu khóa API cho {slot["engine"]}, bỏ qua slot')
            return
        last = 0
        while True:
            if idx in disabled or STOP.is_set():
                return
            try:
                batch, tries = todo.get(timeout=3)
                if batch_bad.get(id(batch)) == idx and len(disabled) < len(slots) - 1:
                    todo.put((batch, tries))
                    time.sleep(1)
                    continue
            except queue.Empty:
                return
            wait = slot.get('interval', 1.0) - (time.time() - last)
            if wait > 0 and not a.mock:
                STOP.wait(wait)
            try:
                texts = [x['prot'] for x in batch]
                if a.mock:
                    out = mock_engine(texts)
                else:
                    out = call_engine(slot, build_prompt([(x['prot'], x['spk'], x['gender']) for x in batch], glossary),
                                      texts, key)
                last = time.time()
                with lock:
                    for x, t in zip(batch, out):
                        if t is None:
                            todo.put(([x], 0))
                            continue
                        results[x['uid']] = restore(t, x['toks'])
                    state['batches'] += 1
                    backoff[idx] = 0
                    errs[idx] = 0
                    print(f'[{slot["engine"]}/{slot["model"]}] xong {len(results)}/{len(items)}')
                    if state['batches'] % SAVE_EVERY == 0:
                        write_back()
                        print(f'  -> đã lưu Excel (sau {state["batches"]} lô)')
            except urllib.error.HTTPError as e:
                last = time.time()
                if e.code in HINTS or errs[idx] >= POLICY['disable_after_errors']:
                    msg = f'[{slot["engine"]}/{slot["model"]}] HTTP {e.code}: {HINTS[e.code]}. Tat slot nay.'
                    print(msg)
                    with lock:
                        disabled.add(idx)
                        todo.put((batch, tries))
                    if len(disabled) == len(slots):
                        print('Tat ca slot da bi loi, dung dich.')
                    return
                errs[idx] += 1
                if e.code in (429, 500, 502, 503, 504):
                    batch_bad[id(batch)] = idx
                    # 429 = qua nhieu request, 5xx = may chu qua tai (vd 503 model dang dong).
                    # Chi cho slot nay nghi, batch duoc tra lai hang doi (khong tinh la loi).
                    wait_s = min(POLICY['max_wait_seconds'], 15 * (2 ** min(backoff[idx], 3)))
                    if not POLICY['wait_on_error']:
                        wait_s = 0
                    backoff[idx] += 1
                    print(f'[{slot["engine"]}/{slot["model"]}] HTTP {e.code}: cho {wait_s}s roi thu lai')
                    STOP.wait(wait_s)
                    if tries + 1 < 6:
                        todo.put((batch, tries + 1))   # batch khac slot co the nhan
                    else:
                        with lock:
                            deferred.append(batch)
                    continue
                print(f'[{slot["engine"]}] HTTP {e.code}: {str(e)[:100]}')
                if tries + 1 < 4:
                    todo.put((batch, tries + 1))
                else:
                    with lock:
                        deferred.append(batch)
            except Exception as e:
                last = time.time()
                msg = str(e).lower()
                if len(batch) > 1 and ('payload' in msg or '413' in msg or 'too large' in msg or 'request too' in msg):
                    print(f'[{slot["engine"]}] lô quá lớn ({len(batch)}): tách đôi để gửi lại')
                    h = len(batch) // 2
                    todo.put((batch[:h], 0)); todo.put((batch[h:], 0))
                    continue
                if 'không khớp' in str(e) and len(batch) > 1:
                    # mô hình trả sai số dòng: tách thành từng dòng, không tính là lỗi batch
                    print(f'[{slot["engine"]}] lô lệch số dòng ({len(batch)}): tách từng dòng để dịch lại')
                    for x in batch: todo.put(([x], 0))
                    continue
                print(f'[{slot["engine"]}] loi: {str(e)[:120]}')
                if tries + 1 < 4:
                    todo.put((batch, tries + 1))
                else:
                    with lock:
                        deferred.append(batch)

    failed = []
    deferred = []
    batch_bad.clear()
    threads = [threading.Thread(target=worker, args=(s, i), daemon=True) for i, s in enumerate(slots)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            join_t(t)
        # Lượt 2: các batch lỗi được thử lại sau khi cả lượt đầu đã chạy xong
        for pas in range(max(1, int(cfg.get('translate_retry_passes', 3)))):
            if STOP.is_set() or (not deferred and todo.empty()):
                break
            retry = list(deferred); deferred.clear()
            print(f'Lượt {pas + 2}: thử lại {sum(len(b) for b in retry)} dòng lỗi, còn {todo.qsize()} lô trong hàng đợi')
            batch_bad.clear()
            for b in retry:
                todo.put((b, 0))
            threads = [threading.Thread(target=worker, args=(s, i), daemon=True) for i, s in enumerate(slots)]
            for t in threads:
                t.start()
            for t in threads:
                join_t(t)
        for b in deferred:
            failed.extend(x['uid'].split('#')[0] for x in b)
        deferred.clear()
    except KeyboardInterrupt:
        print('Dừng giữa chừng: lưu những bản dịch đã có...')
        with lock:
            write_back()
        raise

    with lock:
        write_back()
    failed_all = sorted(set(failed) | {u for u, s in alias.items() if s not in results and u not in results})
    os.makedirs('logs', exist_ok=True)
    open('logs/translate_failed.txt', 'w', encoding='utf-8').write('\n'.join(failed_all))
    print(f'đã điền {stats["ok"]} dòng; lỗi thẻ {stats["bad"]}; thất bại {len(failed_all)} (xem logs/translate_failed.txt)')


if __name__ == '__main__':
    main()
