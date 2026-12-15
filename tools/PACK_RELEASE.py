# -*- coding: utf-8 -*-
"""PACK_RELEASE: pack dist\\romfs into the mod zip for a GitHub release.

    python tools/PACK_RELEASE.py --version 0.1.0-test [--out release]

Writes, into <out> (default: release\\):
    KamiEN-v<version>.zip   KamiEN\\romfs\\Data\\...  +  INSTALL.txt
    SHA256SUMS              checksum of the zip
    offset_map.json         dist\\offset_map.json, for save_convert.py (old saves)

dist\\romfs keeps level0 at its root and the metadata at Data\\global-metadata.dat. The game reads them
from Data\\level0 and Data\\Managed\\Metadata\\global-metadata.dat (the layout verified in Ryujinx), so this
script maps them. Only the files named below are packed: dist\\romfs\\Data\\resources.resource is an old
leftover copy and is not part of the patch.

It refuses to pack when
  - a file is missing,
  - META_FIX has not been applied since the last BUILD_PATCH (BUILD_PATCH rebuilds the metadata from
    scratch and puts the short labels back to Japanese),
  - dist\\offset_map.json belongs to a different resources.assets (a save converted with it would be off).
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
ROMFS = os.path.join(ROOT, 'dist', 'romfs')
MOD_NAME = 'KamiEN'

# dist\romfs path -> path inside the mod's romfs
FIXED = {
    'Data/resources.assets': 'Data/resources.assets',
    'Data/sharedassets0.assets.resS': 'Data/sharedassets0.assets.resS',
    'level0': 'Data/level0',
    'Data/global-metadata.dat': 'Data/Managed/Metadata/global-metadata.dat',
}
BUNDLE_DIR = 'Data/StreamingAssets/TexAB/texture/ui'

INSTALL = """\
Moshi, Kono Sekai ni Kami-sama ga Iru to Suru Naraba - English patch v{version}
Nintendo Switch, Japanese release, title id 0100B38021590000.
You need your own copy of the game. This zip holds only the files the patch replaces.

The folder {mod} is a layered-romfs mod: the game reads its files instead of the originals,
and nothing in your game is overwritten. To remove the patch, delete the folder.
After installing or changing it, close the game completely and start it again.

Ryujinx
  1. Right-click the game in the list, choose Open Mods Directory.
  2. Copy the folder {mod} into it, so that this file exists:
       ...\\0100b38021590000\\{mod}\\romfs\\Data\\resources.assets
  3. Start the game. If the mod is listed in Manage Mods, make sure it is ticked.

Eden / yuzu
  1. Right-click the game, choose Open Mod Data Location.
  2. Copy the folder {mod} into it.

Nintendo Switch with Atmosphere (not tried on a real console)
  Copy the CONTENTS of {mod}\\romfs (the folder Data) to
       sd:/atmosphere/contents/0100B38021590000/romfs/
  so that sd:/atmosphere/contents/0100B38021590000/romfs/Data/resources.assets exists.

Old saves
  A save made with the Japanese game, or with an older build of this patch, remembers its place as
  an offset in the script. The patched script is longer, so such a save opens on another line.
  Convert it with save_convert.py; steps are in README.md of the repository.
  A save made with this patch is only right for this exact build (offset_map.json).

Report problems with a screenshot and the line of text near it:
  https://github.com/Foxiary/Kami-EN/issues
"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    return h.hexdigest()


def collect():
    """[(path on disk, path inside the mod's romfs)] for everything that goes into the zip."""
    items, missing = [], []
    for src, dest in FIXED.items():
        p = os.path.join(ROMFS, *src.split('/'))
        if os.path.isfile(p):
            items.append((p, dest))
        else:
            missing.append(p)
    bdir = os.path.join(ROMFS, *BUNDLE_DIR.split('/'))
    bundles = sorted(os.listdir(bdir)) if os.path.isdir(bdir) else []
    if not bundles:
        missing.append(bdir)
    for name in bundles:
        p = os.path.join(bdir, name)
        if os.path.isfile(p):
            items.append((p, BUNDLE_DIR + '/' + name))
    if missing:
        raise SystemExit('missing in dist\\romfs (run BUILD_PATCH and UI_IMAGES first):\n  ' + '\n  '.join(missing))
    return items


def check_metafix():
    r = subprocess.run([sys.executable, '-I', '-X', 'utf8', os.path.join(HERE, 'metafix.py')], cwd=ROOT,
                       capture_output=True, text=True, encoding='utf-8')
    m = re.search(r'dry run: (\d+) to write', r.stdout)
    if not m:
        raise SystemExit('could not read the result of metafix.py:\n' + (r.stdout + r.stderr)[-600:])
    if int(m.group(1)):
        raise SystemExit(f'META_FIX has {m.group(1)} label(s) still to write: run META_FIX.bat apply, then pack again.')


def check_offset_map():
    path = os.path.join(ROOT, 'dist', 'offset_map.json')
    if not os.path.isfile(path):
        raise SystemExit('dist\\offset_map.json is missing: run BUILD_PATCH')
    with open(path, encoding='utf-8') as f:
        build_id = json.load(f)['build_id']
    h = hashlib.sha1()
    with open(os.path.join(ROMFS, 'Data', 'resources.assets'), 'rb') as f:
        for block in iter(lambda: f.read(1 << 22), b''):
            h.update(block)
    if h.hexdigest()[:12] != build_id:
        raise SystemExit(f'dist\\offset_map.json is for build {build_id}, resources.assets is {h.hexdigest()[:12]}: run BUILD_PATCH again')
    return path, build_id


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--version', required=True, help='for example 0.1.0-test')
    ap.add_argument('--out', default='release')
    a = ap.parse_args()
    if not re.fullmatch(r'\d+\.\d+\.\d+(-[A-Za-z0-9.]+)?', a.version):
        raise SystemExit('--version must look like 1.2.3 or 1.2.3-test')

    items = collect()
    check_metafix()
    map_path, build_id = check_offset_map()

    out = os.path.join(ROOT, a.out)
    os.makedirs(out, exist_ok=True)
    zip_name = f'{MOD_NAME}-v{a.version}.zip'
    zip_path = os.path.join(out, zip_name)
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        z.writestr('INSTALL.txt', INSTALL.format(version=a.version, mod=MOD_NAME).replace('\n', '\r\n'))
        for src, dest in items:
            z.write(src, f'{MOD_NAME}/romfs/{dest}')

    # read the zip back: every entry must equal its source file byte for byte
    with zipfile.ZipFile(zip_path) as z:
        bad = z.testzip()
        if bad:
            raise SystemExit('zip is damaged at ' + bad)
        names = set(z.namelist())
        for src, dest in items:
            entry = f'{MOD_NAME}/romfs/{dest}'
            if entry not in names:
                raise SystemExit('missing in zip: ' + entry)
            h = hashlib.sha256()
            with z.open(entry) as f:
                for block in iter(lambda: f.read(1 << 22), b''):
                    h.update(block)
            if h.hexdigest() != sha256(src):
                raise SystemExit('zip entry differs from its source: ' + entry)

    digest = sha256(zip_path)
    with open(os.path.join(out, 'SHA256SUMS'), 'w', encoding='ascii', newline='\n') as f:
        f.write(f'{digest}  {zip_name}\n')
    with open(map_path, 'rb') as f, open(os.path.join(out, 'offset_map.json'), 'wb') as g:
        g.write(f.read())

    print(f'{len(items)} files packed, build {build_id}')
    print(f'{zip_path}  {os.path.getsize(zip_path):,} B')
    print(f'sha256 {digest}')


if __name__ == '__main__':
    main()
