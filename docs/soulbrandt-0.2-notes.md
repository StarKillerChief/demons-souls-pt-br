# Soulbrandt 0.2.x: what the translation depends on (2026-12-21)

Evidence from a real install (read only) and the sandbox. Nothing here was sent to anyone.

## Why a mod-manager install had no movie subtitles (found 2026-12-21)

The Demon's Souls Mod Manager installs the translation as a *generated* mod: it downloads `PT-BR-Soulbrandt.zip` and runs
`install_ptbr.py install --game <USRDIR> --mod-out <folder> --fonts <x>`. That builds only the mod folder. The movie
subtitles need two more things in the *program* folder: the `avcodec-62.dll` stand-in and `movie_subs\`. Only
`ptbr_soulbrandt.py instalar` (the translation's own launcher) did that, so a manager install played the opening movie with
no subtitles, silently. Signs on the player's PC: mod folder with no `ptbr.json` note, manager `state.json` source kind
`generated`, `avcodec-62.dll` identical to Soulbrandt's own (654,848 bytes, 0.2.1), no `movie_subs\`.

Pack 0.1.5: `install_ptbr.py --mod-out` now also installs the subtitles when it can find the program folder
(`--program`, else `DES_PROGRAM_DIR`, else `program_dir=` in the manager's `settings.txt`, read only), writes the `ptbr.json`
note into the mod, and says in plain words when it could not. `ptbr_soulbrandt.py legendas` installs only the subtitles, and
`estado` says "Legendas: NAO instaladas (reason)". Subtitles are checked by `subs_status` (stand-in present, intro subtitle
file present, record points at the mods folder in use).

Request for the manager (des-mod-manager): pass `--program <Soulbrandt folder>` in `install_generated_unlocked`
(`src/core/manager_catalog.cpp`, the `spec.args` line), and show the generator's `AVISO` lines.

## The opening movie

`movie/ds_advertise.pam` (the "On the first day..." advert, plays after the auto-save notice; hash `09b3f685c620c92b`) is the
one movie in our subtitle set. The English words are burned into the video; our subtitle box sits below them. Soulbrandt's
`DES_SKIP_INTRO` (settings "skip logos") only skips the boot logos. `DES_SKIP_INTRO_MOVIE=1` skips this movie.
The movies for a new character are subtitled by the game's own subtitle FMG (`03_subtitles`).

## Soulbrandt's two update steps (from its docs/105 and the player's logs)

1. The start screen's "Update to X" (also asked when the exe starts): downloads the release, replaces the program files,
   restarts into setup.
2. Setup's own rebuild of the game for the new version (`setup/ready.txt` `app=` changes only then).

Half-updated signals: `setup/release-info.txt` `version=` (program files) against `ready.txt` `app=` (what built the game);
and `setup/update/feed.json` listing a newer release than the program's. `ptbr_soulbrandt.py` prints both as `AVISO`.
A Soulbrandt update also puts its own `avcodec-62.dll` back, so subtitles must be reinstalled after any update.

## Statue menu strings (Soulbrandt.exe only)

The statue menu texts are literals in `Soulbrandt.exe` (`des_respec.cpp`), not in a game FMG. Offsets are in the 0.2.2 exe
(`Soulbrandt.exe`, .rdata, around 19,671,100 to 19,672,100): "Respecialization", "Change Appearance", "Change Name",
"Change Body", "Change Tendency", "World Tendency", "Character Tendency", "Change to a female body?", "Change to a male body?",
"Worn armour made only for a male body / a female body", "comes off and stays in the inventory.", "Edit Appearance opens next.",
"Return to your class's starting stats?", "The souls of every level come back,", "and every spell must be remembered
again.", "Not now: with the souls back,", "you would hold more than 999,999,999.", "Keep these appearance changes?", "Keep this
appearance?", "The Nexus reloads with the new body either way.", "The Nexus reloads to show it." The title ("Statue") is a
short string elsewhere. We do not patch the exe. Already asked: JonathanDC64/Soulbrandt#404 (2026-11-12, let a data mod
supply them through reserved ids in the talk FMG, or a plain text file) and #1006 (a language file for all of
Soulbrandt's own text). Not in 0.2.0 or 0.2.2.

## Start menu "risca"

With the translation mod off the START menu bands show the same dark seams (rows near y=152, 207, 255 of a 1805x1015 shot) as
with it on; the margin pixels are identical. So the lines are not from our menu textures. See the report for shots.
