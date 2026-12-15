# -*- coding: utf-8 -*-
"""Translate a few SHORT UI strings in global-metadata.dat that patch_metadata.py leaves alone.

patch_metadata.py only writes whole sentences (ending in ？。！…): the game crashed when identifier-like
strings were translated. That leaves noun-phrase labels in Japanese, e.g. the Load screen heading
"ロード" and the dialog "システムデータの読込" + "を\\n完了しました。" (-> "システムデータの読込Completed.").

This tool is a SEPARATE, optional step that runs after BUILD_PATCH (nothing in the old scripts changes):

    python -I tools/metafix.py                       dry run on dist/romfs/Data/global-metadata.dat (shows what would change)
    python -I tools/metafix.py --apply               patch that file in place (a copy goes to dist_backup_metafix_<time>)
    python -I tools/metafix.py --apply --target X    patch another copy too, e.g. the file in the emulator's mod folder

The list lives in data/metadata_extra.json: literal INDEX, the original Japanese (must match the XCI's own
metadata at that index, so a wrong index or another game version is refused), the English, and why it is
safe. A literal is written only when its current text is the Japanese, one of the listed "was" texts (what
the sentence pipeline already put there) or the English (already done: nothing to do).

How it writes (IL2CPP v31 string-literal table): the 8-byte table row (length, data offset) is updated and
the bytes are written over the old string when they fit and the old bytes are not shared with another
literal; otherwise the string is appended at the end of the file (same trick patch_metadata uses). Header,
every other table row and every other byte stay identical; that is re-checked after writing.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)          # project folder: config.json, data\, dist\, source\ live here
SANITY = 0xFAB11BAF
DEFAULTS = {
    "src": "source/xci_dump/Data/Managed/Metadata/global-metadata.dat",     # straight from the XCI (IVFC-verified)
    "target": "dist/romfs/Data/global-metadata.dat",
    "sheet": "data/metadata_extra.json",
    "backup_dir": "dist_backup_metafix",
    "log_dir": "logs",
}


def utf8_stdout():
    if getattr(sys.stdout, "encoding", "").lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


def path(p):
    return p if os.path.isabs(p) else os.path.join(ROOT, p)


class Meta:
    """The string-literal table of one global-metadata.dat."""

    def __init__(self, data, label):
        self.label = label
        self.b = bytearray(data)
        if len(self.b) < 24:
            raise SystemExit("%s: too small to be global-metadata.dat" % label)
        sanity, ver, lo, ls, do, ds = struct.unpack_from("<IiIiIi", self.b, 0)
        if sanity != SANITY or ver != 31:
            raise SystemExit("%s: not an IL2CPP metadata v31 file (sanity %#x, version %d)" % (label, sanity, ver))
        if ls % 8 or lo + ls > len(self.b) or do + ds > len(self.b):
            raise SystemExit("%s: literal table lies outside the file" % label)
        self.lo, self.ls, self.do, self.ds = lo, ls, do, ds
        self.n = ls // 8
        self.ents = [struct.unpack_from("<II", self.b, lo + 8 * i) for i in range(self.n)]

    def text(self, i):
        L, di = self.ents[i]
        return bytes(self.b[self.do + di:self.do + di + L]).decode("utf-8", "replace")

    def shared(self):
        """Literals whose bytes overlap another literal's (never overwritten in place)."""
        order = sorted((di, L, i) for i, (L, di) in enumerate(self.ents) if L > 0)
        bad, far, far_i = set(), -1, -1
        for di, L, i in order:
            if di < far:
                bad.add(i)
                bad.add(far_i)
            if di + L > far:
                far, far_i = di + L, i
        return bad


def load_sheet(p):
    with open(p, encoding="utf-8") as fh:
        sheet = json.load(fh)
    seen = set()
    for it in sheet["literals"]:
        for k in ("index", "jp", "en"):
            if k not in it:
                raise SystemExit("%s: an entry lacks %r: %r" % (p, k, it))
        if it["index"] in seen:
            raise SystemExit("%s: index %d listed twice" % (p, it["index"]))
        seen.add(it["index"])
        if not it["en"].strip():
            raise SystemExit("%s: index %d has no English" % (p, it["index"]))
    return sheet


def make_plan(src, cur, sheet):
    """One dict per sheet entry: action write | done | skip, with the reason."""
    out = []
    shared_src = src.shared()
    shared_cur = cur.shared()
    for it in sheet["literals"]:
        i = int(it["index"])
        row = {"index": i, "jp": it["jp"], "en": it["en"], "why": it.get("why", "")}
        if not (0 <= i < cur.n) or i >= src.n:
            row.update(action="skip", reason="index outside the table")
            out.append(row)
            continue
        if src.text(i) != it["jp"]:
            row.update(action="skip", reason="the XCI metadata has %r at this index, not the listed Japanese" % src.text(i))
            out.append(row)
            continue
        now = cur.text(i)
        row["now"] = now
        if now == it["en"]:
            row.update(action="done", reason="already English")
        elif now == it["jp"] or now in it.get("was", []):
            Ls, ds = src.ents[i]
            Lc, dc = cur.ents[i]
            in_place_home = dc == ds                       # not moved to the file's tail by patch_metadata
            cap = Ls if in_place_home else Lc
            nb = it["en"].encode("utf-8")
            if len(nb) <= cap and i not in shared_src and i not in shared_cur:
                row.update(action="write", how="in place", cap=cap, reason="was %r" % now)
            else:
                row.update(action="write", how="appended at the end of the file", reason="was %r" % now)
        else:
            row.update(action="skip", reason="current text %r is neither the Japanese nor a listed 'was' text" % now)
        out.append(row)
    return out


def apply_plan(cur, plan):
    """Patch `cur` (a Meta) according to the plan. Returns the new bytes."""
    b = bytearray(cur.b)
    base_len = len(b)
    tail = bytearray()
    for row in plan:
        if row["action"] != "write":
            continue
        i = row["index"]
        nb = row["en"].encode("utf-8")
        L, di = cur.ents[i]
        if row["how"] == "in place":
            Ls, ds = struct.unpack_from("<II", b, cur.lo + 8 * i)       # current row
            b[cur.do + di:cur.do + di + len(nb)] = nb
            struct.pack_into("<I", b, cur.lo + 8 * i, len(nb))
        else:
            new_di = base_len - cur.do + len(tail)
            tail += nb
            struct.pack_into("<II", b, cur.lo + 8 * i, len(nb), new_di)
    return bytes(b + tail)


def verify_result(before, after_bytes, plan):
    """Everything outside the touched literals is unchanged and every literal is valid UTF-8 inside the file."""
    problems = []
    after = Meta(after_bytes, "result")
    if bytes(before.b[:before.lo]) != after_bytes[:before.lo]:
        problems.append("header changed")
    touched = {r["index"] for r in plan if r["action"] == "write"}
    for i in range(before.n):
        if i in touched:
            continue
        if before.ents[i] != after.ents[i]:
            problems.append("table row %d changed although it was not listed" % i)
    for r in plan:
        if r["action"] == "write" and after.text(r["index"]) != r["en"]:
            problems.append("literal %d reads %r after writing, expected %r" % (r["index"], after.text(r["index"]), r["en"]))
    for i in range(after.n):
        L, di = after.ents[i]
        if after.do + di + L > len(after_bytes):
            problems.append("literal %d points outside the file" % i)
            continue
        try:
            bytes(after_bytes[after.do + di:after.do + di + L]).decode("utf-8")
        except UnicodeDecodeError:
            problems.append("literal %d is not valid UTF-8" % i)
    # byte-level: only the touched table rows, the touched strings (old or new place) and an appended tail may differ
    allowed = bytearray(len(before.b))
    cap = {r["index"]: r.get("cap", 0) for r in plan if r["action"] == "write"}
    for i in touched:
        allowed[before.lo + 8 * i:before.lo + 8 * i + 8] = b"\x01" * 8
        L, di = before.ents[i]
        L = max(L, cap[i])                       # the slot's real size: the pipeline may have left a shorter string in it
        allowed[before.do + di:before.do + di + L] = b"\x01" * L
    stray = sum(1 for k in range(len(before.b)) if before.b[k] != after_bytes[k] and not allowed[k])
    if stray:
        problems.append("%d bytes changed outside the touched literals" % stray)
    if len(after_bytes) < len(before.b) or bytes(after_bytes[:len(before.b)]) == bytes(before.b) and not touched:
        pass
    return problems


def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def main():
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="write the changes (default: only show them)")
    ap.add_argument("--target", action="append", help="file to patch (repeatable). Default: dist/romfs/Data/global-metadata.dat")
    ap.add_argument("--overwrite", action="store_true",
                    help="if a target cannot be replaced because a program has it open, write over its bytes instead "
                         "(only when the new file has the same length)")
    ap.add_argument("--src", default=DEFAULTS["src"], help="the game's own metadata, to validate the indexes")
    ap.add_argument("--sheet", default=DEFAULTS["sheet"])
    a = ap.parse_args()

    sheet = load_sheet(path(a.sheet))
    sp = path(a.src)
    if not os.path.isfile(sp):
        raise SystemExit("original metadata not found: %s (run `python -I tools/uitex.py extract --match 'Data/Managed/Metadata/*'`)" % sp)
    src = Meta(open(sp, "rb").read(), "XCI metadata")
    targets = [path(t) for t in (a.target or [DEFAULTS["target"]])]
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log = []
    failed = False
    for n, tp in enumerate(targets):
        if not os.path.isfile(tp):
            print("target missing: %s" % tp)
            failed = True
            continue
        raw = open(tp, "rb").read()
        cur = Meta(raw, tp)
        if cur.n != src.n:
            print("%s: %d literals, the XCI metadata has %d - not the same game build, skipped" % (tp, cur.n, src.n))
            failed = True
            continue
        plan = make_plan(src, cur, sheet)
        print("\n%s  (%d B, sha256 %s...)" % (tp, len(raw), sha(raw)))
        for r in plan:
            mark = {"write": "WRITE", "done": "ok   ", "skip": "SKIP "}[r["action"]]
            extra = " [%s]" % r["how"] if r["action"] == "write" else ""
            print("  %s #%-6d %-22r -> %-24r%s  %s" % (mark, r["index"], r["jp"], r["en"], extra, r.get("reason", "")))
            log.append("%s\t%s\t#%d\t%r\t%r\t%s" % (tp, r["action"], r["index"], r["jp"], r["en"], r.get("reason", "")))
        todo = [r for r in plan if r["action"] == "write"]
        if any(r["action"] == "skip" for r in plan):
            failed = True
        if not a.apply:
            print("  dry run: %d to write, nothing changed (add --apply)" % len(todo))
            continue
        if not todo:
            print("  nothing to write")
            continue
        out = apply_plan(cur, plan)
        problems = verify_result(cur, out, plan)
        if problems:
            print("  VERIFY FAILED, file left untouched:\n    " + "\n    ".join(problems[:10]))
            failed = True
            continue
        bdir = os.path.join(path(DEFAULTS["backup_dir"] + "_" + stamp))
        os.makedirs(bdir, exist_ok=True)
        bp = os.path.join(bdir, "%d_%s" % (n, os.path.basename(tp)))
        shutil.copy2(tp, bp)
        tmp = tp + ".metafix.tmp"
        try:
            with open(tmp, "wb") as fh:
                fh.write(out)
            os.replace(tmp, tp)
        except PermissionError as e:
            # an emulator that has the file open does not let it be replaced; the new bytes are the same length
            # as the old file when everything was patched in place, so they can be written over the old ones
            if os.path.exists(tmp):
                os.remove(tmp)
            if not a.overwrite or len(out) != len(raw):
                print("  NOT WRITTEN: %s is locked (%s). Close the emulator, or run again with --overwrite "
                      "(same-size files only)." % (tp, e.strerror or e))
                failed = True
                continue
            with open(tp, "r+b") as fh:
                fh.write(out)
        again = Meta(open(tp, "rb").read(), tp)
        ok = all(again.text(r["index"]) == r["en"] for r in todo)
        print("  wrote %d literal(s); %s; previous copy: %s" % (len(todo), "re-read OK" if ok else "RE-READ MISMATCH", bp))
        failed = failed or not ok
    os.makedirs(path(DEFAULTS["log_dir"]), exist_ok=True)
    with open(os.path.join(path(DEFAULTS["log_dir"]), "metafix_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("metafix %s apply=%s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), a.apply))
        fh.write("\n".join(log) + "\n")
    if failed:
        raise SystemExit("metafix: finished with problems (see above)")


if __name__ == "__main__":
    main()
