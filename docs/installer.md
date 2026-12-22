# Installer (`tools/install_ptbr.py`)

Applies the pack to a **copy** of the player's own BLUS30443 files and undoes it. Python 3 standard library only; no network.

```
install_ptbr.py install   --game GAMEDIR --out NEWDIR     copy GAMEDIR to NEWDIR (plain copy, no links), apply there
install_ptbr.py install   --game GAMEDIR --in-place       apply to GAMEDIR itself (only for a folder that is already a copy)
install_ptbr.py uninstall --game GAMEDIR [--force]        put the saved originals back
install_ptbr.py status    --game GAMEDIR
```
`GAMEDIR` is the folder that contains `PS3_GAME` (or `PS3_GAME/USRDIR`).

## What it does
1. Refuses anything that is not BLUS30443 (checked in `PS3_GAME/PARAM.SFO`) and refuses `--out` inside or around `--game`.
2. Decodes the player's own `font/na_english/{dsfont24,talkfont24}` and `msg/na_english/{item,menu}.msgbnd` (from their `.dcx`, or the plain file if that is all there is), derives the accented glyphs (`gen_ptbr_glyphs.py`), builds the Portuguese archives (`fmg_tool.py import`; ids missing from `text/` keep the game's own text) and checks that every character of the Portuguese text has a glyph in `dsfont24` (a symbol missing from `talkfont24` only gets a note).
3. Writes **six files** as `.dcx` (the game opens only the `.dcx` names): `font/na_english/{dsfont24,talkfont24}.{ccm,tpf}.dcx` and `msg/na_english/{item,menu}.msgbnd.dcx`. The plain twins are untouched.
4. Before overwriting, saves each original under `USRDIR/.ptbr-backup/` with a `manifest.json` (SHA-256 of the original and of the installed file).

`uninstall` restores the originals and removes the backup folder. It skips a file whose hash no longer matches the installed one (something else changed it) unless `--force`. Tested: uninstall gives six files byte-identical to the original dump, and installing again works.

## Interaction with Soulbrandt (public information only; unverified where marked)
- The runtime reads the game through `PS3_VFS_ROOT`, a folder holding `PS3_GAME`; the installer targets exactly such a folder. Verified: with the pack applied to a copy and `PS3_VFS_ROOT` pointing at it, the unmodified exe shows the Portuguese text.
- Soulbrandt's public README does not say whether its setup copies the game, re-verifies files or checks hashes. **Unknown.** If a setup step re-copies or re-imports the game, run the installer again afterwards. A hash check against the original dump would see six changed files; `manifest.json` lists the original hashes, and `uninstall` restores them.
- Its self-update replaces the program (it asks first and keeps saves and settings); it is not documented to touch the game folder, so the pack should survive updates. Unverified.
- Never run the installer on the dump you keep as the source: use `--out`.

## Soulbrandt: the game folder is never written (2026-11-10)
Soulbrandt's setup can use the game straight from RPCS3's library ("Import from RPCS3"); its `setup/ready.txt` then names RPCS3's own folder (`game=C:\...\rpcs3...\games\Demons Souls BLUS30443`). An earlier draft of `ptbr_soulbrandt.py` would have written there; it never did, because it stopped earlier on another error. Now the tool never writes to the folder ready.txt names. It builds `<setup's folder>/ptbr-game`: real copies of `PS3_GAME/USRDIR/{font,msg,menu}` (about 85 MB) and of the loose files (EBOOT.BIN, PARAM.SFO and the rest, about 35 MB), and directory junctions to every other folder. ready.txt's `game=` line is pointed there and the original path is kept in `ptbr-game/.ptbr-source.txt`; `desinstalar` points it back, removes the junctions as links only and deletes the folder. A failed install puts ready.txt back at once. Tested on a sandbox layout: install, reinstall, status and uninstall; the source folder's 213 files were byte-identical afterwards and ready.txt was restored byte for byte.

Also: when `setup-folder.txt` names a folder setup never built in, the tool uses the usual folder (`%LOCALAPPDATA%\DemonsSoulsRecomp`) if that one holds ready.txt.

## Soulbrandt 0.2 and later: the translation is a mod (pack 0.1.4, 2026-12-20)

On Soulbrandt 0.2.0+ (read from `setup/release-info.txt`), `ptbr_soulbrandt.py instalar` no longer builds the
`ptbr-game` folder of junctions. It builds the translated `font`, `msg` and `menu` files from the game folder setup
uses and writes them as one mod, `<data folder>/mods/Tradução PT-BR`, put at the top of `load_order.txt` and on
(Soulbrandt docs/143 section 2a). The mod also holds `LEIA-ME.txt` and `ptbr.json` (the pack version and font choice);
both are note kinds, so Soulbrandt counts the mod as look-only and online play stays on.

Why: Soulbrandt 0.2.2's Mods window indexes the game folder without following directory links, so with `ptbr-game`
every gameplay mod was listed as "No game files" (filed as Soulbrandt issue 1007). A mod also lets the player turn the
translation off in the game.

- Upgrading from the `ptbr-game` install: `ready.txt` is pointed back at the source folder and `ptbr-game` removed.
- Movie subtitles: the avcodec stand-in reads `movie_subs/ptbr-mod.txt` (order file, mod name, profile path). It shows
  subtitles only while the order file has the mod on; with a `soulbrandt.me3` profile present it always shows them
  (the profile decides the mods then). `make_movie_subs.py --mod` reads the accented font from the mod folder.
- A `soulbrandt.me3` profile overrides `load_order.txt`: the installer prints a note asking to add the folder to it.
- Uninstall removes the mod folder and its order line, and puts the official avcodec back.
- Soulbrandt 0.1.x (no mods) keeps the `ptbr-game` route.

Tested on a portable Soulbrandt 0.2.2: the Mods window listed "Tradução PT-BR" on top as look-only, the game showed
PT-BR text in the Nexus, subtitles loaded with the mod on and were skipped with it off (turned off by the mod manager),
and uninstall restored the official avcodec.

## Soulbrandt 0.2.1 and later: the new folders and FFmpeg (2026-12-20)
- **Setup's folder.** From 0.2.1 a new install keeps setup's build in the one data folder, `%LOCALAPPDATA%\Soulbrandt\setup-data`; the earlier `%LOCALAPPDATA%\DemonsSoulsRecomp` is still used when setup's work or a folder choice is in it. `find_data` now follows Soulbrandt's own rules (`port/ui/src/setup_folder.hpp`, v0.2.2): `DES_SETUP_DATA`, then the choice in `setup-folder.txt`, then the usual folder (portable `data\setup-data`, the earlier shared folder, or the one data folder; a portable install that chose nothing and was built in the shared folder keeps it, Soulbrandt issue #364). Before this, an install made fresh on 0.2.x was reported as "not prepared" (PT-BR issue #1). Reproduced on a sandbox layout (`LOCALAPPDATA` pointed at a scratch folder): the v0.1.2 tools answered `prepared: false`; the new ones find the build.
- **The mods folder** (`soulbrandt_mods.data_folder`) follows the same file: `DES_DATA_DIR`, portable `data`, the earlier `%APPDATA%\DemonsSoulsRecomp\DemonsSouls` when it holds anything, else `%LOCALAPPDATA%\Soulbrandt`.
- **Movie subtitles.** Soulbrandt 0.2 ships the full FFmpeg (`avformat-62.dll`, `swresample-6.dll`) and calls `avformat_open_input`; `avformat-62.dll` imports 66 functions from `avcodec-62.dll`. The v0.1.2 stand-in exported only the 13 the game called, so with it in place `avformat-62.dll` fails to load (`WinError 127`, checked with ctypes). The stand-in now exports all 157 names of avcodec 62 (`movie_subs/avcodec62_exports.txt`, the same in 0.2.1 and 0.2.2): 13 of its own, 144 forwarded by name (`make_def.py`). A forwarder names its module before the first dot, so the official file is kept as `avcodec-62-orig.dll` (a forwarder to `avcodec-62.orig` does not resolve, checked). Before installing, the installer compares the official file's export table with the stand-in's; if any name is missing it leaves the official file and installs no movie subtitles. Old `avcodec-62.orig.dll` copies (from a 0.1.x install, left behind when Soulbrandt's update put its own avcodec back) are removed. And the installer finds `Soulbrandt.exe` up to three folders above the pack, for the extra folder Windows' "Extract all" adds.

## Loading screens (`gen_ptbr_loading.py`)

`menu/00.tpf.dcx` ... `16.tpf.dcx` are the 17 loading screens: one 1024x1024 DXT1 texture each, full mip chain
(699064 bytes). The upper 1024x720 is the picture; the character's name is painted at the top left (dark
lettering that darkens the parchment) and NOW LOADING next to the emblem (gold lettering that lightens it).
NOW LOADING is in the same place on all 17 screens (x 305..501, cap top y 652); the name's position is found per
screen. The HD font mod (DeS_ButtonGlyphs) changes only the strip below y 720 of these files, so the tool works
on both.

On the player's PC, from the player's copy: the English letter pixels (found against an 11 px median of the paper)
are filled back by normalised blur plus the paper grain of the rows next to them; the Portuguese line is set in
EB Garamond semibold (SIL OFL, `tools/fonts/`) at the size and spacing fitted to the English lines
(name 33.5 px + 7.4, NOW LOADING 23.6 px + 4.3), coloured with the factor or offset measured from the original
letters. Only the changed 4x4 blocks of level 0 are replaced; mips down to 4x4 are rebuilt. Names that are the
same in both languages (Satsuki, Selen Vinland) keep the original lettering. About 1 s per screen.

## HD font mod: an explicit choice (`--fonts hd|original`)

Decided with the product owner (2026-11-10): the HD font mod (DeS_ButtonGlyphs 1.00 / SonofUgly's High Resolution
Font) is optional and most players will not have it. One installer covers both; the player chooses explicitly.

- `install_ptbr.font_mod(usr)` compares each font `.dcx` the game opens (from `.ptbr-backup` if installed) with
  the disc's plain twin: equal -> the game's own fonts; different with an identical CCM and a 4x atlas -> `hd`;
  anything else -> `other` (unknown mod: the original fonts are used, with a note).
- `ptbr_soulbrandt.py instalar` asks only when `hd` is found ("1 - Fontes HD do mod / 2 - Fontes originais");
  `--fontes hd|original` answers it on the command line.
- `--fonts original` builds on the plain twins (the HD mod is off while the translation is installed);
  `--fonts hd` builds on the mod's own `.dcx`.
- `gen_ptbr_glyphs.py` works at the atlas scale it finds (S = atlas / CCM size: 1 or 4). With S = 1 the output is
  byte-identical to the tested build. With S = 4 the accents are the font's own HD marks (`~` `^` `` ` `` and the
  rest; dsfont24's acute and diaeresis were left at the old resolution by the mod, so the acute is the mirrored
  grave and the diaeresis two periods), scaled to the room; letters' cells are cleaned of neighbours' ink that
  reaches into them (`drop_edge_specks`); the new CCM rects are written normalised to the 2048 atlas.
- Uninstall restores the mod's HD files byte for byte (tested).
- The HD mod also replaces `menu/menu.tpf.dcx` and the strip below y 720 of the loading screens; the banners and
  loading screens are built on whatever is there.

## Our own HD fonts (`gen_ptbr_hdfont.py`), replacing the HD-mod option (2026-11-10)

Decided with the product owner: the HD option must not need any mod, and nothing from the HD mod may ship (it would
be third-party work and a version of the game's fonts). `--fonts hd` now means:

1. decode the disc's own fonts (the plain twins, so any font mod is set aside);
2. `gen_ptbr_hdfont.py` enlarges each glyph 4x inside its own cell (bicubic, light Gaussian smoothing, then an edge
   curve: crisp outline with a thin anti-aliased rim). Smoothing per font: dsfont24 1.2 px (thin serif strokes),
   talkfont24 2.0 px; talkfont24's grey body is smoothed more (3.0 px, lower edge) to drop the PS3 compression grain
   from its bright core. Cells are processed separately because smoothing the whole atlas carried ink from the row
   below into each cell (the baseline then measured 103 instead of 76 and the cedilla fell off the cell).
   The letters texture becomes 2048x2048 DXT5 with its full mip chain, encoded with gen_ptbr_glyphs' font encoder
   (Pillow's BC1 speckled the grey body); the TPF is rebuilt with the new size; the CCM is unchanged (normalised UVs).
3. `gen_ptbr_glyphs.py` then adds the accented letters at that scale (S = 4), from the enlarged font's own marks.

About 15 s for both fonts; a whole HD install about 40 s. Movie subtitles read the 4x atlas (make_movie_subs).

## Choosing the Soulbrandt folder (pack 0.1.6, 2026-12-21)
A tester's install did not find his Soulbrandt folder and offered no way to point at it. Now:
- `ptbr_soulbrandt.program_candidates()` lists, in order, every folder that holds `Soulbrandt.exe` from: `DES_PROGRAM_DIR`;
  the folder the player chose (saved in `<PT-BR>/cache/soulbrandt-folder.txt`, override `DES_PTBR_CHOICE_FILE`); the PT-BR
  folder, its three parents and the current folder; the mod manager's `program_dir=` (read only); the direct children of
  the PT-BR folder's parents and of the folder next to the data folder `setup-folder.txt` names (a Soulbrandt unzipped
  beside its `DemonsSoulsRecomp`); usual places (`%LOCALAPPDATA%\Programs\Soulbrandt`, `C:\Soulbrandt`, Desktop, Downloads,
  Program Files). Never a recursive disk search. `locate_program()` takes the first.
- `check_program(folder)` explains in PT-BR what is wrong: missing folder, no `Soulbrandt.exe` (and where one is, when it is
  in a direct child), the game folder (`PS3_GAME`), the RPCS3 folder.
- Launcher: "Escolher a pasta do Soulbrandt..." on the not-found screen, the error screens and the "Mudar" screen (also
  when one was found: "Usar outra pasta do Soulbrandt..."). It opens the standard Windows folder dialog
  (`IFileOpenDialog`, `FOS_PICKFOLDERS`), then runs `launcher_backend.py set-program --folder X`, which validates and saves.
- Tests never open a dialog: `DES_PTBR_PICK_FOLDER` answers instead (a path = chosen, empty = cancelled);
  `--selftest FILE --test-pick` makes the launcher choose once on start and log each state it gets (window starts
  minimised). `tests/test_program_finder.py` covers the finder, the messages and `set-program`.
- Text: door prompt `menu/30_event_text` id 10010400 was "Aberto" (participle) for English "Open"; now "Abrir".
