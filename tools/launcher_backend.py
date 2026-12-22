#!/usr/bin/env python3
"""Back end of the PT-BR launcher (PT-BR.exe). The launcher draws the window; everything that touches files is here.

Every command prints one JSON object per line. Progress lines start with '@@' (see install_ptbr.step); the last line
of every command is '@@{"step": "done", ...}' or '@@{"step": "error", "code": ..., "message": ...}'.

    launcher_backend.py state
    launcher_backend.py validate  --game FOLDER
    launcher_backend.py install   --target soulbrandt|rpcs3 --fonts original|hd [--game FOLDER]
    launcher_backend.py uninstall --target soulbrandt|rpcs3 [--game FOLDER]
    launcher_backend.py art       --out DIR [--target soulbrandt|rpcs3] [--game FOLDER] [--translated]
    launcher_backend.py check-update
    launcher_backend.py update

state     what the launcher shows first: Soulbrandt found / prepared / running / translated (fonts, version), and
          RPCS3 folders holding BLUS30443 that could be found without searching the disk (the folder Soulbrandt
          imported from, and the games list of RPCS3 installs in a few usual places).
validate  is FOLDER (the game folder, PS3_GAME or USRDIR) Demon's Souls BLUS30443?
art       the white logo and the 17 loading-screen paintings, as PNG files, from the player's own copy (never
          shipped): logo.png, NN.png (the picture part, 1024x720); --translated reads the installed files.
check-update  is there a newer pack on GitHub? Compares the build stamp of this pack (pack/build.json) with the
          latest release's update-info.json, so a release replaced under the same version number is seen too.
          Offline or any error: answers "not available" quietly.
update    downloads the latest PT-BR-Soulbrandt.zip from the GitHub release, checks its SHA-256 against
          update-info.json and puts its files over this PT-BR folder (cache/ is left alone; files in use, like the
          launcher itself, are renamed to *.old-update first and removed at the next start). It does not
          reinstall the translation: the launcher does that next, with the new tools.
"""
import argparse
import contextlib
import glob
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('PTBR_PROGRESS', '1')
import install_ptbr as pack  # noqa: E402
import ptbr_soulbrandt as sb  # noqa: E402

TEXT = os.path.join(HERE, '..', 'text')
ROOT = os.path.dirname(os.path.dirname(HERE))            # the PT-BR folder
REPO = 'StarKillerChief/demons-souls-pt-br'
LATEST = 'https://github.com/%s/releases/latest/download/' % REPO
ZIP_NAME, INFO_NAME = 'PT-BR-Soulbrandt.zip', 'update-info.json'   # listed after the zip on the release page
OLD = '.old-update'


def emit(**kv):
    print('@@' + json.dumps(kv, ensure_ascii=False), flush=True)


class Fail(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


# ----------------------------------------------------------------------------- finding things
def find_program():
    """Soulbrandt.exe's folder: the one the player chose, else the places ptbr_soulbrandt.program_candidates tries."""
    return sb.locate_program()


def usrdir_of(folder):
    """USRDIR for a game folder given as the game root, PS3_GAME or USRDIR itself (None if it is not a game)."""
    if not folder:
        return None
    folder = os.path.normpath(folder)
    for c in (os.path.join(folder, 'PS3_GAME', 'USRDIR'), os.path.join(folder, 'USRDIR'), folder):
        if os.path.isdir(os.path.join(c, 'font')) and os.path.isdir(os.path.join(c, 'msg')):
            return c
    return None


def check_game(folder):
    usr = usrdir_of(folder)
    if not usr:
        raise Fail('not_game', 'Esta pasta não parece ser a do Demon\'s Souls. Escolha a pasta do jogo '
                               '(a que tem PS3_GAME), a PS3_GAME ou a USRDIR.')
    sfo = os.path.join(os.path.dirname(usr), 'PARAM.SFO')
    if not os.path.isfile(sfo):
        raise Fail('not_game', 'Não encontrei o PARAM.SFO do jogo nesta pasta.')
    if b'BLUS30443' not in open(sfo, 'rb').read():
        raise Fail('wrong_version', 'Esta é outra versão do Demon\'s Souls. Por enquanto a tradução funciona só '
                                    'na versão americana (BLUS30443).')
    return usr


def is_rpcs3_folder(folder):
    """True when a game folder lives inside an RPCS3 install (its games list or dev_hdd0), not in a copy of its own."""
    if not folder:
        return False
    p = os.path.normpath(folder)
    if 'dev_hdd0' in p.lower().split(os.sep):
        return True
    for _ in range(5):
        p = os.path.dirname(p)
        if os.path.isfile(os.path.join(p, 'rpcs3.exe')):
            return True
    return False


# Portuguese spellings that never appear in the US disc's English text (our own words, no game text)
PT_MARKERS = [w.encode('utf-16-be') for w in ('ção', 'ções', 'você', 'Você', 'não ')]


def other_translation(usr):
    """Does this copy's own text (before our pack, from the backup when we are installed) hold another translation?"""
    if not usr:
        return False
    dcx = pack.load('dcx_tool')
    rel = 'msg/%s/menu.msgbnd.dcx' % pack.LANG
    src = os.path.join(usr, pack.BACKUP, rel)
    if not os.path.isfile(src):
        src = os.path.join(usr, rel)
    try:
        data = dcx.decode(open(src, 'rb').read())
    except Exception:                 # noqa: BLE001  (unreadable: say nothing here; the install reports it)
        return False
    return sum(data.count(m) for m in PT_MARKERS) >= 20


def changed_files(usr):
    """Files in font/, msg/ and menu/ that differ from the US disc (from our backup for the ones we replaced).
    Another translation or mod changed them; ours rebuilds only some, so the rest can still break menus."""
    if not usr:
        return []
    import hashlib
    try:
        table = json.load(open(os.path.join(HERE, 'us_disc_sha256.json'), encoding='utf-8'))['files']
    except (OSError, ValueError, KeyError):
        return []
    cpath = os.path.join(ROOT, 'cache', 'hashes.json')
    try:
        cache = json.load(open(cpath, encoding='utf-8'))
    except (OSError, ValueError):
        cache = {}
    out, dirty = [], False
    for rel, want in table.items():
        p = os.path.join(usr, pack.BACKUP, rel)
        if not os.path.isfile(p):
            p = os.path.join(usr, rel)
        try:
            st = os.stat(p)
        except OSError:
            continue                  # not in this copy: nothing another translation did, so nothing to report
        key = '%s|%d|%d' % (os.path.normcase(p), st.st_size, st.st_mtime_ns)
        got = cache.get(key)
        if got is None:
            got = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            cache[key] = got
            dirty = True
        if got != want:
            out.append(rel)
    if dirty:
        try:
            os.makedirs(os.path.dirname(cpath), exist_ok=True)
            json.dump(cache, open(cpath, 'w', encoding='utf-8'))
        except OSError:
            pass
    return out


def game_info(folder):
    usr = usrdir_of(folder)
    ch = changed_files(usr)
    return {'rpcs3_folder': is_rpcs3_folder(folder), 'other_translation': other_translation(usr),
            'changed': len(ch), 'changed_files': ch[:12]}


def installed_info(usr):
    man = pack.read_manifest(usr) if usr else None
    if not man:
        return {'installed': False}
    return {'installed': True, 'fonts': man.get('fonts', 'original'), 'version': man.get('version', '0.1')}


RPCS3_PLACES = ['C:\\', 'D:\\', 'E:\\', os.path.expanduser('~'), os.path.join(os.path.expanduser('~'), 'Desktop'),
                os.path.join(os.path.expanduser('~'), 'Downloads'), os.path.join(os.path.expanduser('~'), 'Documents'),
                os.environ.get('ProgramFiles', 'C:\\Program Files'), os.environ.get('LOCALAPPDATA', '')]


def rpcs3_candidates(extra=()):
    """BLUS30443 folders known to RPCS3 installs in the usual places (one folder level only: no disk search)."""
    found = []

    def add(p):
        p = os.path.normpath(p)
        if usrdir_of(p) and p not in found:
            try:
                check_game(p)
                found.append(p)
            except Fail:
                pass
    for p in extra:
        if p and 'rpcs3' in p.lower():
            add(p)
    for place in RPCS3_PLACES:
        if not place or not os.path.isdir(place):
            continue
        for root in glob.glob(os.path.join(place, '[Rr][Pp][Cc][Ss]3*')):
            for yml in (os.path.join(root, 'config', 'games.yml'), os.path.join(root, 'games.yml')):
                try:
                    for line in open(yml, encoding='utf-8', errors='replace'):
                        if line.strip().startswith('BLUS30443:'):
                            add(line.split(':', 1)[1].strip().strip('"\''))
                except OSError:
                    pass
            for g in glob.glob(os.path.join(root, 'games', '*')):
                if 'BLUS30443' in os.path.basename(g).upper():
                    add(g)
    return found


# ----------------------------------------------------------------------------- commands
def cmd_state(a):
    clean_old()
    out = {'version': pack.VERSION, 'build': local_build().get('build', ''), 'soulbrandt': {'found': False},
           'rpcs3': {}}
    prog = find_program()
    extra = []
    if prog:
        data = sb.find_data(prog)
        s = {'found': True, 'program': prog, 'how': sb.program_candidates()[0][1], 'prepared': sb.has_ready(data), 'running': sb.game_running()}
        if s['prepared']:
            try:
                game = sb.find_game(data)
                ov = sb.overlay_of(data)
                on = os.path.normcase(game) == os.path.normcase(ov)
                src = sb.overlay_source(ov) if on else game
                s['game'] = src
                s.update(game_info(src))
                extra.append(src)
                mod = sb.mod_info(prog) if sb.mods_supported(prog) else None
                if mod:      # Soulbrandt 0.2+: the translation is a mod in its mods folder (pack 0.1.4 and later)
                    s.update({'installed': True, 'fonts': mod.get('fonts', 'original'),
                              'version': mod.get('version', pack.VERSION), 'as_mod': True,
                              'mod_on': sb.mod_enabled(prog)})
                else:
                    s.update(installed_info(usrdir_of(ov)) if on else {'installed': False})
                s['subs'] = bool(on or mod) and sb.subs_status(prog)[0] == 'ok' if sb.mods_supported(prog) \
                    else bool(on) and sb.is_ours(os.path.join(prog, sb.DLL))
                warns = sb.health(prog, data)
                if warns:
                    s['warning'] = warns[0][0].upper() + warns[0][1:]
                s['other_copies'] = sb.other_copies(prog)
            except SystemExit:
                s['prepared'] = False
        out['soulbrandt'] = s
    cands = rpcs3_candidates(extra)
    out['rpcs3'] = {'candidates': [dict(game=c, **installed_info(usrdir_of(c)), **game_info(c)) for c in cands]}
    print(json.dumps(out, ensure_ascii=False))


def soulbrandt_game_usrdirs():
    """USRDIRs of the game the Soulbrandt next to this pack reads (its ready.txt folder, and the source our own folder
    was copied from). The RPCS3 route writes in its game folder, so it must never be pointed at these."""
    out = set()
    prog = find_program()
    if not prog:
        return out
    try:
        data = sb.find_data(prog)
        if not sb.has_ready(data):
            return out
        game = sb.find_game(data)
    except SystemExit:
        return out
    for g in (game, sb.overlay_source(sb.overlay_of(data))):
        u = usrdir_of(g) if g else None
        if u:
            out.add(os.path.normcase(os.path.realpath(u)))
    return out


def check_not_soulbrandt_game(folder):
    u = usrdir_of(folder)
    if u and os.path.normcase(os.path.realpath(u)) in soulbrandt_game_usrdirs():
        raise Fail('soulbrandt_folder', 'Esta é a pasta do jogo que o Soulbrandt usa. Para jogar no Soulbrandt, '
                                        'clique em "Mudar" e escolha o Soulbrandt: a tradução fica numa pasta '
                                        'própria e esta pasta não é alterada.')


def cmd_set_program(a):
    """The player's "Escolher pasta": check the folder and, when it holds Soulbrandt.exe, remember it."""
    ok, why = sb.check_program(os.path.abspath(a.folder) if a.folder else '')
    if not ok:
        raise Fail('bad_program', why)
    folder = os.path.abspath(a.folder)
    sb.save_program(folder)
    log('Pasta do Soulbrandt escolhida: ' + folder)
    emit(step='done', program=folder)


def cmd_validate(a):
    usr = check_game(a.game)
    check_not_soulbrandt_game(a.game)
    emit(step='done', usrdir=usr, **installed_info(usr), **game_info(a.game))


def run_quiet(fn, *args):
    """Run an installer function; its plain prints go to stderr, so stdout carries only the JSON lines."""
    with contextlib.redirect_stdout(_Router()):
        return fn(*args)


class _Router(io.TextIOBase):
    """'@@' lines to the real stdout, the rest to stderr (kept for the log)."""

    buf = ''

    def write(self, s):
        # print() writes the text and its newline separately: keep whole lines together before routing them
        self.buf += s
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            (sys.__stdout__ if line.startswith('@@') else sys.__stderr__).write(line + '\n')
        sys.__stdout__.flush()
        sys.__stderr__.flush()
        return len(s)


def soulbrandt_args(cmd, fonts=None):
    prog = find_program()
    if not prog:
        raise Fail('no_soulbrandt', 'Não encontrei o Soulbrandt.exe. Coloque a pasta PT-BR dentro da pasta do '
                                    'Soulbrandt e abra de novo.')
    if not sb.has_ready(sb.find_data(prog)):
        raise Fail('not_prepared', 'O Soulbrandt ainda não foi preparado. Abra o Soulbrandt.exe uma vez, deixe ele '
                                   'preparar o jogo até o fim e feche.')
    if sb.game_running():
        raise Fail('running', 'O Soulbrandt está aberto. Feche o jogo e tente de novo.')
    argv = ['ptbr_soulbrandt', cmd, '--program', prog]
    if fonts:
        argv += ['--fontes', fonts]
    return argv


def log(line):
    """A line for the player's log only (stderr is the log file; stdout carries the launcher's JSON)."""
    sys.__stderr__.write(line + '\n')
    sys.__stderr__.flush()


def cmd_install(a):
    log('Pacote:     v%s (build %s), fontes: %s, destino: %s' % (pack.VERSION, local_build().get('build', '?'),
                                                               a.fonts, a.target))
    emit(step='prepare', target=a.target, fonts=a.fonts)
    if a.target == 'soulbrandt':
        sys.argv = soulbrandt_args('instalar', a.fonts)
        run_quiet(sb.main)
        prog = find_program()
        if prog and sb.mods_supported(prog):    # say it when the movie subtitles did not go in, instead of "Pronto"
            subs = sb.subs_status(prog)
            if subs[0] != 'ok':
                log('Legendas dos filmes NAO instaladas: ' + subs[1])
            emit(step='done', target=a.target, fonts=a.fonts, subs=subs[0] == 'ok',
                 warning=('As legendas dos filmes nao foram instaladas: %s.' % subs[1]) if subs[0] != 'ok' else '')
            return
    else:
        usr = check_game(a.game)
        check_not_soulbrandt_game(a.game)
        run_quiet(pack.install, usr, TEXT, a.fonts)
    emit(step='done', target=a.target, fonts=a.fonts)


def cmd_uninstall(a):
    emit(step='prepare', target=a.target)
    if a.target == 'soulbrandt':
        sys.argv = soulbrandt_args('desinstalar')
        run_quiet(sb.main)
    else:
        usr = check_game(a.game)
        if not run_quiet(pack.uninstall, usr):
            raise Fail('uninstall', 'Alguns arquivos mudaram depois da instalação e não foram restaurados. '
                                    'Veja o registro para os detalhes.')
    emit(step='done', target=a.target)


# ----------------------------------------------------------------------------- updates
def local_build():
    try:
        return json.load(open(os.path.join(ROOT, 'pack', 'build.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {'version': pack.VERSION, 'build': ''}


def fetch(url, timeout=15):
    import urllib.request
    req = urllib.request.Request(url, headers={'User-Agent': 'demons-souls-ptbr-launcher'})
    return urllib.request.urlopen(req, timeout=timeout)


def latest_info():
    info = json.loads(fetch(LATEST + INFO_NAME).read().decode('utf-8'))
    if not info.get('build') or not info.get('sha256'):
        raise ValueError('update-info.json without build/sha256')
    return info


def clean_old():
    """Remove the files an earlier update had to rename because they were in use."""
    for dirpath, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d != 'cache']
        for f in files:
            if f.endswith(OLD):
                try:
                    os.remove(os.path.join(dirpath, f))
                except OSError:
                    pass


def cmd_check_update(a):
    mine = local_build()
    try:
        info = latest_info()
    except Exception as x:          # noqa: BLE001  (no internet, GitHub down, an older release without update-info.json)
        print('check-update: %s' % x, file=sys.stderr)
        emit(step='done', available=False, offline=True)
        return
    newer = info['build'] > (mine.get('build') or '')
    emit(step='done', available=newer, version=info.get('version', ''), build=info['build'],
         size=info.get('size', 0), current=mine.get('version', ''))


def cmd_update(a):
    import hashlib
    import shutil
    import zipfile
    emit(step='prepare')
    try:
        info = latest_info()
    except Exception as x:          # noqa: BLE001
        raise Fail('offline', 'Não consegui falar com o GitHub (%s). Confira a internet e tente de novo.' % x)
    work = os.path.join(ROOT, 'cache', 'update')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    zpath = os.path.join(work, ZIP_NAME)
    h = hashlib.sha256()
    try:
        r = fetch(LATEST + ZIP_NAME, timeout=30)
        total = int(r.headers.get('Content-Length') or info.get('size') or 0)
        got, last = 0, -1
        with open(zpath, 'wb') as out:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                out.write(chunk)
                h.update(chunk)
                got += len(chunk)
                pct = got * 100 // total if total else 0
                if pct != last:
                    emit(step='download', pct=pct, got=got, total=total)
                    last = pct
    except Exception as x:          # noqa: BLE001
        raise Fail('offline', 'O download parou (%s). Confira a internet e tente de novo.' % x)
    if h.hexdigest() != info['sha256'].lower():
        raise Fail('bad_download', 'O arquivo baixado veio diferente do publicado (o SHA-256 não confere). '
                                   'Nada foi alterado. Tente de novo.')
    emit(step='verify')
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.startswith('PT-BR/') and not n.endswith('/')]
        if 'PT-BR/pack/tools/launcher_backend.py' not in names:
            raise Fail('bad_download', 'O pacote baixado não parece a tradução. Nada foi alterado.')
        for n in names:                                   # every path must stay inside PT-BR, never in cache/
            rel = os.path.normpath(n[len('PT-BR/'):])
            if rel.startswith('..') or os.path.isabs(rel) or rel.split(os.sep)[0] == 'cache':
                raise Fail('bad_download', 'O pacote baixado tem um caminho inesperado (%s). Nada foi alterado.' % n)
        emit(step='apply')
        new = set()
        for n in names:
            rel = os.path.normpath(n[len('PT-BR/'):])
            new.add(os.path.normcase(rel))
            dest = os.path.join(ROOT, rel)
            data = z.read(n)
            if os.path.isfile(dest) and open(dest, 'rb').read() == data:
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest + '.new', 'wb').write(data)
            try:
                os.replace(dest + '.new', dest)
            except PermissionError:                       # in use (the launcher, python.exe): move it aside first
                if os.path.exists(dest + OLD):
                    os.remove(dest + OLD)
                os.replace(dest, dest + OLD)
                os.replace(dest + '.new', dest)
    # files of the old pack that the new one no longer has (tools, texts): only under pack/
    for dirpath, dirs, files in os.walk(os.path.join(ROOT, 'pack')):
        for f in files:
            full = os.path.join(dirpath, f)
            rel = os.path.normcase(os.path.relpath(full, ROOT))
            if rel not in new and not f.endswith(OLD) and not f.endswith('.pyc'):
                try:
                    os.remove(full)
                except OSError:
                    pass
    shutil.rmtree(work, ignore_errors=True)
    emit(step='done', version=info.get('version', ''), build=info['build'])


def cmd_art(a):
    """Logo + paintings from the player's copy into a.out (PNG)."""
    from PIL import Image
    import gen_ptbr_glyphs as g
    import gen_ptbr_loading as L
    dcx = pack.load('dcx_tool')
    if a.target == 'rpcs3':
        usr = check_game(a.game)
    else:
        prog = find_program()
        if not prog:
            raise Fail('no_soulbrandt', 'Soulbrandt não encontrado.')
        data = sb.find_data(prog)
        game = sb.find_game(data)
        usr = usrdir_of(game)
        if not a.translated:
            ov = sb.overlay_of(data)
            if os.path.normcase(game) == os.path.normcase(ov):
                usr = usrdir_of(sb.overlay_source(ov)) or usr      # the originals, before the translation
    if not usr:
        raise Fail('not_game', 'Jogo não encontrado.')
    os.makedirs(a.out, exist_ok=True)

    def read(rel):
        p = os.path.join(usr, rel)
        if not a.translated and os.path.isfile(os.path.join(usr, pack.BACKUP, rel)):
            p = os.path.join(usr, pack.BACKUP, rel)                # installed in place (RPCS3): the saved original
        return dcx.decode(open(p, 'rb').read())
    # logo: texture Title of menu/menu.tpf; its right part is stored rotated in the strip under the main block
    menu = read('menu/menu.tpf.dcx')
    e = next(x for x in g.tpf_entries(menu) if x['name'] == 'Title')
    img = L.decode(menu[e['off']:e['off'] + e['size']])
    canvas = Image.new('RGB', (1024 + 256, 720), (0, 0, 0))
    canvas.paste(img.crop((0, 0, 1024, 720)), (0, 0))
    # (one row in from each edge of the strip: its outer rows hold the border colour, which drew a seam)
    canvas.paste(img.crop((0, 729, 720, 983)).rotate(90, expand=True), (1025, 0))
    canvas.crop((120, 60, 1170, 510)).convert('L').save(os.path.join(a.out, 'logo.png'))
    n = 0
    for key in L.SCREENS:
        try:
            d = read('menu/%s.tpf.dcx' % key)
        except OSError:
            continue
        e = g.tpf_entries(d)[0]
        img = L.decode(d[e['off']:e['off'] + e['size']])
        if a.translated:
            img = img.crop((0, 0, 1024, L.PIC_H))
        else:
            try:
                # the window shows the painting alone: the name and NOW LOADING painted over with the parchment
                img = L.clean(img, L.SCREENS[key][0])
            except ValueError:
                img = img.crop((0, 0, 1024, L.PIC_H))
        img.save(os.path.join(a.out, key + '.png'))
        n += 1
    emit(step='done', out=a.out, paintings=n, translated=bool(a.translated))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['state', 'set-program', 'validate', 'install', 'uninstall', 'art', 'check-update', 'update'])
    ap.add_argument('--target', choices=['soulbrandt', 'rpcs3'], default='soulbrandt')
    ap.add_argument('--fonts', choices=['original', 'hd', 'novas'], default='original')
    ap.add_argument('--game')
    ap.add_argument('--folder')
    ap.add_argument('--out')
    ap.add_argument('--translated', action='store_true')
    a = ap.parse_args()
    if a.target == 'rpcs3' and a.cmd in ('install', 'uninstall') and not a.game:
        ap.error('--game is needed for rpcs3')
    try:
        {'state': cmd_state, 'set-program': cmd_set_program, 'validate': cmd_validate, 'install': cmd_install, 'uninstall': cmd_uninstall,
         'art': cmd_art, 'check-update': cmd_check_update, 'update': cmd_update}[a.cmd](a)
    except Fail as f:
        log('ERRO (%s): %s' % (f.code, f.message))
        emit(step='error', code=f.code, message=f.message)
        sys.exit(2)
    except SystemExit as x:
        if x.code in (0, None):
            raise
        msg = str(x.code).strip()
        log('ERRO: ' + msg)
        emit(step='error', code='failed', message=msg.replace('Nao deu certo: ', ''))
        sys.exit(1)
    except Exception as x:          # noqa: BLE001  (shown to the player in plain words, details in the log)
        emit(step='error', code='crash', message='Algo deu errado: %s' % x)
        raise


if __name__ == '__main__':
    main()
