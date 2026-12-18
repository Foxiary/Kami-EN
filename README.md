# Kami-sama: English patch

An English fan patch, and the tools that build it, for **Moshi, Kono Sekai ni Kami-sama ga Iru to Suru Naraba** on Nintendo Switch. It is made for the Japanese release (title id `0100B38021590000`); the files it replaces are byte-identical to the ones in the game's cartridge image.

You need your own copy of the game. This repository holds no game files.

## Playing

Download `KamiEN-v….zip` from [Releases](https://github.com/Foxiary/Kami-EN/releases). `INSTALL.txt` inside the zip has the steps for Ryujinx, Eden/yuzu and a real Switch. The zip holds a layered-romfs mod, so nothing in your game is overwritten; delete the folder to remove the patch.

## What the patch changes

- **Story:** the dialogue and monologue of all 113 scripts, and of the 74 replay copies of the chapters (`moshikami_x_xx.kaiso`, the ones the game loads when a chapter is played again). Lines are wrapped to the real width of the game's font, not to a character count, and a long monologue keeps the original click-to-continue pages.
- **Speaker names:** including the NPC names that carry the player's name (`%name%の母`, …). The protagonist's name in the script is Haruka Kurumi.
- **Choices:** the labels on the choice buttons.
- **Dictionary:** the terms and their explanations, with the highlighted words linked to them.
- **Omikuji:** the fortune text, and the artwork (title, syllables, ranks, "No.", digits).
- **Strings in `global-metadata.dat`:** menu, dialog and message text, about 765 strings (the dictionary and the long descriptions are moved to the end of the file), a few short labels (Load, Save, System data …) about 80 chapter and song titles and the 37 route headings ("Ace's Story 1" …) of the Flowchart. Two-line descriptions (Flowchart nodes, short dictionary entries) are wrapped at the width of their own Japanese lines (16–19 em) and a Flowchart node must fit in 3 lines (`logs/metadata_overflow.txt` lists any that do not); one-line sentences are wrapped the same way, because the game does not wrap them itself.
- **Images:** text painted into the UI textures, in 33 image bundles: title, menus, option, backlog, name entry, gallery, memory, status, dictionary, the character-profile labels, the footer buttons, and the Load/Save footer strip in `sharedassets0`.

## State

- **Tested only in Ryujinx 1.4.0 on Windows.** Not tried on a real Switch.
- **Not yet checked in game:** the replay copies of the chapters, the moved metadata strings (if the game does not start, set `metadata_relocate` to `dict` or `off` in `config.json` and rebuild), the omikuji artwork, the Flowchart titles and the numbered tabs of the dictionary (I – IX), the choice-screen heading, the character-profile labels, the Save/Load name labels, and converted saves.
- **Still Japanese:** the heading of the `adv_08` screen, the `keyhelp` and `caution` images, the answers on the character-profile screen, the group-chat name (image), and some short labels that could not be proven to be display text (a Flowchart title that is still Japanese in game can be added to `data/metadata_extra.json`).
- **Spelling not yet unified:** Kyo / Kyou, Shuri / Syuri, and Nanashina / Nanaka High School.

## Old saves

The game remembers where you stopped reading as an offset into the script. The patched script is longer than the Japanese one, so a save made with the Japanese game (or with an older build of this patch) opens on a different line. `save_convert.py` moves the pointer.

1. Put the game's original `resources.assets` in `source/Data/`.
2. Unzip the release and put its `resources.assets` in `dist/romfs/Data/`, and the `offset_map.json` from the same release in `dist/`.
3. Close the emulator. Run `SAVE_CONVERT.bat show <save folder>`, then `SAVE_CONVERT.bat convert <save folder> --apply`. The save folder is the numbered one that holds the copies `0` and `1` (Ryujinx: *File → Open Ryujinx Folder*, `bis/user/save/<number>`).

It copies the whole save folder to `save_backups/` first, changes four bytes per slot, rewrites the "Details" text of the slot, and refuses to run while an emulator is open. A save made with the patch is only right for that exact build: keep `offset_map.json` of the build you played, and convert with `--from <build id>` before you update.

## Building from the workbook (Windows)

1. Install Python 3 and the packages `openpyxl`, `numpy`, `Pillow`, `UnityPy` (1.25), `pycryptodome`, `lz4`, `texture2ddecoder` and `etcpak`.
2. Put the game's original `resources.assets`, `level0` and `global-metadata.dat` in `source/Data/`. The metadata file is in `Data/Managed/Metadata/` of the game's romfs.
3. Run, in this order:
   1. `BUILD_PATCH.bat`: writes the script, `level0` and the metadata to `dist/romfs`, and `dist/offset_map.json`.
   2. `META_FIX.bat apply`: the short labels. Run it after **every** `BUILD_PATCH`, which rebuilds the metadata from scratch.
   3. `UI_IMAGES.bat` and `python -I tools/omikuji_art.py build`: the image bundles. The first run extracts the images from the game's `.xci` (set it in `config.json`, block `ui_images`) with your own `prod.keys`; no key is printed or stored.
   4. `PACK_RELEASE.bat <version>`: the release zip, in `release/`. It refuses to pack a stale build.

The other batch files are for the translation workflow:

| Batch file | What it does |
|---|---|
| `FIND_UI`, `FIND_SYSTEM` | Find UI text and system text in the game data |
| `MAKE_WORKBOOK` | Build the workbook from the game's script |
| `TRANSLATE` | Machine-translate; needs a `.env` with an API key, see `.env.example` |
| `FIX_WORKBOOK`, `NAME`, `FIX_XUNGHO`, `DICT_LINK`, `FIT_CHECK` | Clean up and check the sheet: tags, speaker names, dictionary links, line width |

## Files

Run the batch files from the repository folder; they call the scripts in `tools/`.

| Path | Contents |
|---|---|
| `*.bat` | The entry points, one per step (see above) |
| `Translation_EN.xlsx` | The translation workbook: one sheet per script, plus Dictionary, Choices, Omikuji, Metadata_JP, speaker labels and more |
| `config.json` | Build targets and options |
| `tools/` | The Python scripts |
| `tools/build_patch.py`, `patch_metadata.py`, `textfit.py` | The script, metadata and line-fitting build |
| `tools/uitex.py`, `uidraw.py`, `unityfs.py`, `scenetex.py`, `xcifs.py`, `omikuji_art.py` | UI image tools and the `.xci` reader |
| `tools/save_convert.py` | Save pointer converter |
| `tools/PACK_RELEASE.py` | Builds the release zip |
| `data/ui_images.json` | Boxes and English text for the UI images |
| `data/metadata_extra.json` | The short labels written by `META_FIX` |
| `data/kami_xung_ho.csv`, `data/names_extra.csv` | Character names and spellings checked by `NAME` and `FIX_XUNGHO` |
| `docs/NOTES_vi.txt` | Working notes in Vietnamese: what each build changed and why (the "BẢN n" entries that script comments refer to as README) |
| `docs/IMAGE_UI_report.txt` | The UI image names that the game's layouts refer to |
