#!/usr/bin/env python3
"""Install or remove the PT-BR pack on an official Soulbrandt install (0.1.1 and later, US version only).

    ptbr_soulbrandt.py instalar    [--program FOLDER] [--data FOLDER]
    ptbr_soulbrandt.py desinstalar [--program FOLDER] [--data FOLDER]
    ptbr_soulbrandt.py estado      [--program FOLDER] [--data FOLDER]

--program  the folder with Soulbrandt.exe. Default: the folder holding the pack's PT-BR folder.
--data     setup's folder. Default: found the way Soulbrandt finds it (below).

Setup's folder, found as Soulbrandt's setup_folder.hpp finds it (0.2.1 and later; docs/164):
- DES_SETUP_DATA when set;
- else the "usual" folder: data/setup-data beside the program in a portable install (portable.txt beside it); else
  the earlier versions' %LOCALAPPDATA%/DemonsSoulsRecomp when setup's work (setup/ready.txt, setup/journal.json) or a
  choice (setup-folder.txt) is in it; else the one data folder's %LOCALAPPDATA%/Soulbrandt/setup-data. A portable
  install that chose nothing and was built in that shared folder before keeps using it (Soulbrandt issue #364);
- the folder named by setup-folder.txt in the usual folder wins, when there is one.
setup/ready.txt there names the game folder, in full or relative to setup's folder.

What it changes, all undone by `desinstalar`:
- nothing in the game folder setup uses (it may be RPCS3's own library folder or the player's disc copy): the
  translation goes into a folder of its own, <setup's folder>/ptbr-game, and ready.txt's game= line points there
  (see build_overlay below); `desinstalar` points it back and deletes that folder;
- avcodec-62.dll in the program folder: the official file is kept as avcodec-62-orig.dll, and movie_subs/ is added
  (only when the stand-in exports every function the official file does: Soulbrandt 0.2's avformat-62.dll imports many
  of them through the same name, so a missing one would stop movies; then the official file stays and movies play
  without subtitles). Packs before 0.2 kept it as avcodec-62.orig.dll; both names are cleaned up;
- setup's game cache (hdd1/cache) is emptied, because the game copies files there and would keep showing old ones.
  The game fills it again by itself. Saves and settings are not touched.

A Soulbrandt update puts its own avcodec-62.dll back and asks for its setup to run again. The translation stays;
movie subtitles return when `instalar` runs again. If anything here is missing, movies simply play with no subtitles.
"""
import argparse
import json
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DLL, ORIG = 'avcodec-62.dll', 'avcodec-62-orig.dll'
OLD_ORIG = 'avcodec-62.orig.dll'                      # packs before 0.2
OUR_MARKS = (ORIG.encode(), OLD_ORIG.encode())        # the official FFmpeg file names neither


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fail(msg):
    raise SystemExit('\nNao deu certo: ' + msg)


def has_ready(data):
    return os.path.isfile(os.path.join(data, 'setup', 'ready.txt'))


def holds_setup(folder):
    return has_ready(folder) or os.path.isfile(os.path.join(folder, 'setup', 'journal.json'))


def chosen_folder(usual):
    """The folder <usual>/setup-folder.txt names (its first line that is not empty or a comment), or None."""
    try:
        for line in open(os.path.join(usual, 'setup-folder.txt'), encoding='utf-8-sig', errors='replace'):
            line = line.strip()
            if line and not line.startswith('#'):
                return os.path.normpath(line if os.path.isabs(line) else os.path.join(usual, line))
    except OSError:
        pass
    return None


def shared_folder():
    base = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
    old = os.path.join(base, 'DemonsSoulsRecomp')          # Soulbrandt 0.2.0 and earlier
    if holds_setup(old) or os.path.isfile(os.path.join(old, 'setup-folder.txt')):
        return old
    return os.path.join(base, 'Soulbrandt', 'setup-data')   # the one data folder (0.2.1 and later)


def find_data(program):
    given = os.environ.get('DES_SETUP_DATA')
    if given:
        return os.path.normpath(given)
    shared = shared_folder()
    usual = shared
    if os.path.isfile(os.path.join(program, 'portable.txt')):
        usual = os.path.join(program, 'data', 'setup-data')
        if not chosen_folder(usual) and not holds_setup(usual) and holds_setup(shared):
            usual = shared                                  # Soulbrandt issue #364
    named = chosen_folder(usual)
    if named:
        # a folder chosen on setup's screens but never built in: the build is in the usual place
        return named if has_ready(named) or not has_ready(usual) else usual
    return usual


# --- Finding the Soulbrandt folder ----------------------------------------------------------------------------
# Order: DES_PROGRAM_DIR, the folder the player chose with "Escolher pasta" (saved), the folders around this pack, the
# mod manager's program_dir, the folder next to the data folder setup-folder.txt names, a few usual places. Only
# reads, never searches a disk: every place below is one fixed folder or one folder's direct children.
PACK_ROOT = os.path.dirname(os.path.dirname(HERE))              # the PT-BR folder
CHOICE_NAME = 'soulbrandt-folder.txt'


def choice_file():
    return os.environ.get('DES_PTBR_CHOICE_FILE') or os.path.join(PACK_ROOT, 'cache', CHOICE_NAME)


def is_program(folder):
    return bool(folder) and os.path.isfile(os.path.join(folder, 'Soulbrandt.exe'))


def check_program(folder):
    """(True, '') when `folder` holds Soulbrandt.exe, else (False, plain-words reason and what to do)."""
    if not folder or not os.path.isdir(folder):
        return False, 'Esta pasta não existe. Escolha a pasta onde está o Soulbrandt.exe.'
    if is_program(folder):
        return True, ''
    kids = children_with_program(folder)
    if kids:
        return False, ('O Soulbrandt.exe não está direto nesta pasta, mas achei em "%s". Escolha essa pasta.'
                       % os.path.basename(kids[0]))
    if os.path.isdir(os.path.join(folder, 'PS3_GAME')) or os.path.isdir(os.path.join(folder, 'USRDIR')):
        return False, ('Esta é a pasta do jogo (o Demon\'s Souls), não a do Soulbrandt. Escolha a pasta onde está o '
                       'Soulbrandt.exe.')
    if os.path.isfile(os.path.join(folder, 'rpcs3.exe')):
        return False, ('Esta é a pasta do RPCS3. Para usar o RPCS3, clique em "Mudar" e escolha RPCS3; aqui escolha '
                       'a pasta onde está o Soulbrandt.exe.')
    return False, ('Não encontrei o Soulbrandt.exe nesta pasta. Escolha a pasta onde ele está (é a mesma onde fica '
                   'o arquivo Soulbrandt.exe, ao lado de recomplauncher.json).')


def children_with_program(folder, limit=60):
    out = []
    try:
        for name in sorted(os.listdir(folder))[:400]:
            c = os.path.join(folder, name)
            if len(out) < limit and os.path.isdir(c) and is_program(c):
                out.append(c)
    except OSError:
        pass
    return out


def saved_program():
    try:
        for line in open(choice_file(), encoding='utf-8-sig'):
            if line.strip():
                return line.strip()
    except OSError:
        pass
    return None


def save_program(folder):
    p = choice_file()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(folder + '\n')


def manager_program():
    appdata = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Roaming')
    try:
        for line in open(os.path.join(appdata, 'DemonsSoulsModManager', 'settings.txt'), encoding='utf-8-sig'):
            if line.startswith('program_dir='):
                return line[12:].strip()
    except OSError:
        pass
    return None


def program_candidates():
    """[(folder, how)] in the order they are tried; only folders that hold Soulbrandt.exe."""
    out = []

    def add(folder, how):
        if is_program(folder):
            folder = os.path.abspath(folder)
            if all(os.path.normcase(folder) != os.path.normcase(f) for f, _ in out):
                out.append((folder, how))
    add(os.environ.get('DES_PROGRAM_DIR'), 'DES_PROGRAM_DIR')
    add(saved_program(), 'chosen')
    chain = [PACK_ROOT]
    cand = os.path.dirname(PACK_ROOT)
    for _ in range(3):
        chain.append(cand)
        cand = os.path.dirname(cand)
    for c in chain:
        add(c, 'pack')
    add(os.getcwd(), 'cwd')
    add(manager_program(), 'manager')
    near = []                                   # the pack's neighbours: its parent folders' direct children
    for c in chain[1:]:
        near += children_with_program(c)
    data_parents = []
    for base in (os.environ.get('DES_SETUP_DATA'), chosen_folder(shared_folder())):
        if base:
            data_parents.append(os.path.dirname(os.path.normpath(base)))
    for c in data_parents:
        add(c, 'data-neighbour')
        near += children_with_program(c)
    for c in sorted(near, key=lambda f: -os.path.getmtime(os.path.join(f, 'Soulbrandt.exe'))):
        add(c, 'neighbour')
    home = os.path.expanduser('~')
    local = os.environ.get('LOCALAPPDATA') or os.path.join(home, 'AppData', 'Local')
    drive = (os.environ.get('SystemDrive') or 'C:') + os.sep
    usual = [os.path.join(local, 'Programs', 'Soulbrandt'), os.path.join(local, 'Soulbrandt'), drive + 'Soulbrandt',
             os.path.join(home, 'Soulbrandt'), os.path.join(home, 'Desktop', 'Soulbrandt'),
             os.path.join(home, 'Downloads', 'Soulbrandt')]
    for env in ('ProgramFiles', 'ProgramFiles(x86)'):
        if os.environ.get(env):
            usual.append(os.path.join(os.environ[env], 'Soulbrandt'))
    for u in usual:
        add(u, 'usual')
    for u in (os.path.join(home, 'Desktop'), os.path.join(home, 'Downloads'), drive + 'Soulbrandt'):
        for c in children_with_program(u):
            if os.path.basename(c).lower().startswith('soulbrandt'):
                add(c, 'usual')
    return out


def locate_program():
    """The Soulbrandt folder to use (first candidate), or None."""
    c = program_candidates()
    return c[0][0] if c else None



def ready_path(data):
    return os.path.join(data, 'setup', 'ready.txt')


def find_game(data):
    try:
        lines = open(ready_path(data), encoding='utf-8-sig', errors='replace').read().splitlines()
    except OSError:
        fail('o Soulbrandt ainda nao foi preparado neste PC. Abra o Soulbrandt.exe, termine a instalacao dele e rode '
             'este instalador de novo.')
    for line in lines:
        if line.startswith('game='):
            game = line[5:].strip()
            return os.path.normpath(game if os.path.isabs(game) else os.path.join(data, game))
    fail('nao encontrei a pasta do jogo em ' + ready_path(data))


def set_ready_game(data, game):
    """Point setup/ready.txt's game= line at `game`, keeping every other line as it is."""
    p = ready_path(data)
    raw = open(p, 'rb').read().decode('utf-8-sig')
    nl = '\r\n' if '\r\n' in raw else '\n'
    lines = [('game=' + game) if ln.startswith('game=') else ln for ln in raw.splitlines()]
    with open(p + '.tmp', 'w', encoding='utf-8', newline='') as f:
        f.write(nl.join(lines) + nl)
    os.replace(p + '.tmp', p)


# --- The translated game folder -------------------------------------------------------------------------------
# Setup can use the game straight from RPCS3's library (its "Import from RPCS3" route), so the folder ready.txt names
# may belong to RPCS3, or be the player's own disc copy. This tool NEVER writes there. It builds its own folder inside
# setup's folder: real copies of the three folders it changes (font, msg, menu, about 85 MB) and of the loose files,
# and directory junctions (read-only use) to everything else. ready.txt is pointed at it; `desinstalar` points it back.
OVERLAY = 'ptbr-game'
SOURCE_NOTE = '.ptbr-source.txt'
CHANGED = {'ps3_game': {'usrdir': {'font': 'copy', 'msg': 'copy', 'menu': 'copy'}}}


def overlay_of(data):
    return os.path.join(data, OVERLAY)


def overlay_source(ov):
    try:
        return open(os.path.join(ov, SOURCE_NOTE), encoding='utf-8').read().strip()
    except OSError:
        return None


def junction(link, target):
    import _winapi
    _winapi.CreateJunction(target, link)
    if not os.path.isdir(link):
        raise OSError('could not link %s' % link)


def build_overlay(src, ov):
    if not os.path.isdir(os.path.join(src, 'PS3_GAME')):
        fail('a pasta do jogo nao tem PS3_GAME: ' + src)
    os.makedirs(ov)

    def mirror(s, d, spec):
        for name in os.listdir(s):
            sp, dp = os.path.join(s, name), os.path.join(d, name)
            sub = spec.get(name.lower())
            if os.path.isdir(sp):
                if sub == 'copy':
                    shutil.copytree(sp, dp)
                elif sub:
                    os.mkdir(dp)
                    mirror(sp, dp, sub)
                else:
                    junction(dp, sp)
            else:
                shutil.copy2(sp, dp)
    mirror(src, ov, CHANGED)
    with open(os.path.join(ov, SOURCE_NOTE), 'w', encoding='utf-8') as f:
        f.write(src)


def remove_overlay(ov):
    """Delete our folder. Junctions are removed as links only: what they point to is never entered."""
    def rm(d):
        for e in os.scandir(d):
            if e.is_junction() or e.is_symlink():
                os.rmdir(e.path) if e.is_dir() or e.is_junction() else os.remove(e.path)
            elif e.is_dir(follow_symlinks=False):
                rm(e.path)
            else:
                os.chmod(e.path, 0o666)
                os.remove(e.path)
        os.rmdir(d)
    if os.path.isdir(ov):
        rm(ov)


def is_ours(path):
    try:
        data = open(path, 'rb').read()
        return any(m in data for m in OUR_MARKS)
    except OSError:
        return False


def game_running():
    # bytes, not text: tasklist answers in the console's code page (UTF-8 under the .bat, the OEM page when run
    # from the launcher), and its Portuguese "INFORMACOES" line does not decode as UTF-8
    r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Soulbrandt.exe', '/NH'], capture_output=True,
                       stdin=subprocess.DEVNULL)
    return b'Soulbrandt.exe' in (r.stdout or b'')


# --- Soulbrandt 0.2 and later: the translation as a mod ---------------------------------------------------------
# Soulbrandt 0.2.0 reads mods from <data folder>/mods (its docs/143 section 2a). There the translation is one mod
# folder, at the top of load_order.txt and on, and the game folder setup uses is left as it is: no ptbr-game, no
# change to ready.txt. Its files are only font, msg and menu (plus notes), so the game counts it as a look-only mod
# and online play stays on. The player can turn it off in the game's Mods window. Soulbrandt 0.1.x has no mods: there
# the ptbr-game folder above is still used.
MOD_NAME = 'Tradução PT-BR'
MOD_NOTE = 'ptbr.json'          # a note (.json): the game does not count it as a game file
INTRO_HASH = '09b3f685c620c92b'   # the opening movie's subtitle file (movie_subs/<hash>.subs)
SUBS_CFG = 'ptbr-mod.txt'       # in movie_subs/: tells the subtitle stand-in which order-file line to follow


def soulbrandt_version(program):
    try:
        for line in open(os.path.join(program, 'setup', 'release-info.txt'), encoding='utf-8-sig', errors='replace'):
            if line.startswith('version='):
                return tuple(int(x) for x in line[8:].strip().split('-')[0].split('.')[:3])
    except (OSError, ValueError):
        pass
    return None


def mods_supported(program):
    v = soulbrandt_version(program)
    return bool(v) and v >= (0, 2, 0)


def mods_module():
    return load(os.path.join(HERE, 'soulbrandt_mods.py'), 'soulbrandt_mods')


def mod_dir(program):
    return os.path.join(mods_module().mods_folder(program), MOD_NAME)


def mod_info(program):
    """The installed translation mod's note ({'version', 'fonts', ...}), or None."""
    try:
        return json.load(open(os.path.join(mod_dir(program), MOD_NOTE), encoding='utf-8'))
    except (OSError, ValueError):
        pass
    # a mod built by a mod manager before pack 0.1.5 has no note: read what its LEIA-ME says
    try:
        import re
        t = open(os.path.join(mod_dir(program), 'LEIA-ME.txt'), encoding='utf-8-sig').read()
        m = re.search(r'vers.o (\d+\.\d+\.\d+) \(fontes: (\w+)\)', t)
        if m:
            return {'pack': 'demons-souls-ptbr', 'version': m.group(1), 'fonts': m.group(2)}
    except OSError:
        pass
    return None


def mod_enabled(program):
    sbm = mods_module()
    for name, on in sbm.read_order(sbm.mods_folder(program)):
        if name == MOD_NAME:
            return on
    return False


def profile_path(program):
    return os.environ.get('DES_MODS_PROFILE') or os.path.join(mods_module().mods_folder(program), 'soulbrandt.me3')


def install_mod(program, game, text, fonts, pack):
    sbm = mods_module()
    mods = sbm.mods_folder(program)
    os.makedirs(mods, exist_ok=True)
    usr = pack.find_usrdir(game)
    pack.install(usr, text, fonts, mod_out=os.path.join(mods, MOD_NAME))
    with open(os.path.join(mods, MOD_NAME, MOD_NOTE), 'w', encoding='utf-8') as f:
        json.dump({'pack': 'demons-souls-ptbr', 'version': pack.VERSION, 'fonts': fonts}, f, indent=1)
    sbm.set_mod(mods, MOD_NAME, on=True, position='top')
    if os.path.isfile(profile_path(program)):
        print('Aviso: o Soulbrandt esta usando um perfil de mods (%s). Com ele, a lista de mods do jogo vem do perfil: '
              'adicione a pasta "%s" ao perfil para a traducao aparecer no jogo.' % (profile_path(program), MOD_NAME))


def remove_mod(program):
    sbm = mods_module()
    mods = sbm.mods_folder(program)
    d = os.path.join(mods, MOD_NAME)
    if os.path.isdir(d):
        shutil.rmtree(d)
    if os.path.isfile(os.path.join(mods, sbm.ORDER_FILE)):
        sbm.write_order(mods, [(n, on) for n, on in sbm.read_order(mods) if n != MOD_NAME])


def write_subs_cfg(program):
    sbm = mods_module()
    mods = sbm.mods_folder(program)
    with open(os.path.join(program, 'movie_subs', SUBS_CFG), 'w', encoding='utf-8', newline='\n') as f:
        f.write('%s\n%s\n%s\n' % (os.path.join(mods, sbm.ORDER_FILE), MOD_NAME, profile_path(program)))


def clear_cache(data):
    cache = os.path.join(data, 'hdd1', 'cache')
    if os.path.isdir(cache):
        shutil.rmtree(cache, ignore_errors=True)


def dll_exports(path):
    """The names a DLL exports (its PE export table), or None when it cannot be read."""
    import struct
    try:
        d = open(path, 'rb').read()
        pe = struct.unpack_from('<I', d, 0x3C)[0]
        nsec, optsz = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
        opt = pe + 24
        ddir = opt + (112 if struct.unpack_from('<H', d, opt)[0] == 0x20b else 96)
        secs = [struct.unpack_from('<IIII', d, opt + optsz + 40 * i + 8) for i in range(nsec)]

        def off(rva):
            for vs, va, rs, raw in secs:
                if va <= rva < va + max(vs, rs):
                    return rva - va + raw
            raise ValueError(rva)

        def cstr(o):
            return d[o:d.index(b'\0', o)].decode('ascii')
        e = off(struct.unpack_from('<I', d, ddir)[0])
        n, names = struct.unpack_from('<I', d, e + 24)[0], off(struct.unpack_from('<I', d, e + 32)[0])
        return {cstr(off(struct.unpack_from('<I', d, names + 4 * i)[0])) for i in range(n)}
    except (OSError, ValueError, struct.error, UnicodeDecodeError):
        return None


def install_subs(program, game, mod=None):
    shim = os.path.join(HERE, 'movie_subs', DLL)
    cur = os.path.join(program, DLL)
    if not os.path.isfile(shim):
        msg = 'arquivo nao incluido neste pacote'
        print('Legendas dos filmes: %s, seguindo sem elas.' % msg)
        return msg
    if not os.path.isfile(cur):
        msg = 'esta versao do Soulbrandt nao tem %s' % DLL
        print('Legendas dos filmes: %s, seguindo sem elas.' % msg)
        return msg
    official = os.path.join(program, ORIG) if is_ours(cur) else cur
    want, have = dll_exports(official), dll_exports(shim)
    if not want or not have or not want <= have:
        remove_subs(program)
        print('Legendas dos filmes: esta versao do Soulbrandt usa um %s diferente; seguindo sem legendas nos filmes '
              '(os filmes tocam normalmente).' % DLL)
        return 'esta versao do Soulbrandt usa um %s diferente' % DLL
    mk = load(os.path.join(HERE, 'movie_subs', 'make_movie_subs.py'), 'make_movie_subs')
    out = os.path.join(program, 'movie_subs')
    shutil.rmtree(out, ignore_errors=True)
    sys.argv = ['make_movie_subs', '--game', game, '--subs', os.path.join(HERE, '..', 'text', 'movies'), '--out', out] + (['--mod', mod] if mod else [])
    mk.main()
    if official == cur:  # first install, or an update put the official file back: keep the file it brought
        shutil.copyfile(cur, os.path.join(program, ORIG) + '.tmp')
        os.replace(os.path.join(program, ORIG) + '.tmp', os.path.join(program, ORIG))
    shutil.copyfile(shim, cur + '.tmp')
    os.replace(cur + '.tmp', cur)
    old = os.path.join(program, OLD_ORIG)   # an earlier pack's copy of an earlier version's file
    if os.path.isfile(old):
        os.remove(old)
    return None


def _ver(text):
    try:
        return tuple(int(x) for x in str(text).strip().lstrip('v').split('-')[0].split('.')[:3])
    except ValueError:
        return None


def ready_app_version(data):
    """The version that built the game (setup/ready.txt, app=): it changes only when setup's rebuild has run."""
    try:
        for line in open(ready_path(data), encoding='utf-8-sig', errors='replace'):
            if line.startswith('app='):
                return _ver(line[4:])
    except OSError:
        pass
    return None


def newest_release_seen(data):
    """The newest Soulbrandt release its own update check saw (setup/update/feed.json), or None."""
    try:
        feed = json.load(open(os.path.join(data, 'setup', 'update', 'feed.json'), encoding='utf-8-sig'))
        vs = [v for v in (_ver(r.get('tag_name', '')) for r in feed.get('body', [])
                          if not r.get('draft') and not r.get('prerelease')) if v]
        return max(vs) if vs else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def health(program, data):
    """Plain-words problems with the Soulbrandt itself that would make the translation (or its movie subtitles) end
    up partial. Soulbrandt updates in two steps: the program files, then, at its own start screen, a rebuild of the
    game for the new version. Either one left undone shows here."""
    out = []
    prog, built, newest = soulbrandt_version(program), ready_app_version(data), newest_release_seen(data)
    fmt = lambda v: '.'.join(str(x) for x in v)
    if prog and built and prog != built:
        out.append('o Soulbrandt esta so meio atualizado: os arquivos do programa sao da versao %s, mas o jogo foi '
                   'montado pela versao %s. Abra o Soulbrandt.exe e conclua a atualizacao (ele pede de novo na tela '
                   'inicial dele, onde tem Play e Settings), feche, e so depois instale a traducao.' % (fmt(prog), fmt(built)))
    if prog and newest and newest > prog:
        out.append('ha uma versao mais nova do Soulbrandt (%s; esta e a %s). Atualize pelo botao "Update" dele antes '
                   'de instalar a traducao: a atualizacao troca o avcodec-62.dll e desfaz as legendas dos filmes.'
                   % (fmt(newest), fmt(prog)))
    if not has_ready(data):
        out.append('o Soulbrandt ainda nao terminou a preparacao do jogo (setup).')
    return out


def other_copies(program):
    """Other Soulbrandt program folders this PC's own settings name (read only): the mod manager's program_dir and
    DES_PROGRAM_DIR. Several copies are common after an update by hand."""
    found = []
    here = os.path.normcase(os.path.abspath(program))
    cand = [os.environ.get('DES_PROGRAM_DIR')]
    appdata = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Roaming')
    try:
        for line in open(os.path.join(appdata, 'DemonsSoulsModManager', 'settings.txt'), encoding='utf-8-sig'):
            if line.startswith('program_dir='):
                cand.append(line[12:].strip())
    except OSError:
        pass
    for c in cand:
        if c and os.path.isfile(os.path.join(c, 'Soulbrandt.exe')) and os.path.normcase(os.path.abspath(c)) != here \
                and c not in found:
            found.append(c)
    return found


def subs_status(program):
    """('ok' | 'missing' | 'stale', words). 'missing': our stand-in or its files are not there (the translation came
    from a mod manager, which only builds the mod folder, or Soulbrandt put its own avcodec back). 'stale': installed,
    but its record points at another mods folder than the one Soulbrandt reads now."""
    if not is_ours(os.path.join(program, DLL)):
        return 'missing', 'o arquivo %s e o do Soulbrandt (sem legendas)' % DLL
    cfg = os.path.join(program, 'movie_subs', SUBS_CFG)
    if not os.path.isdir(os.path.join(program, 'movie_subs')):
        return 'missing', 'falta a pasta movie_subs'
    if not os.path.isfile(os.path.join(program, 'movie_subs', '%s.subs' % INTRO_HASH)):
        return 'missing', 'falta a legenda da abertura'
    if mods_supported(program):
        try:
            lines = open(cfg, encoding='utf-8').read().splitlines()
        except OSError:
            return 'stale', 'falta o arquivo %s (as legendas nao sabem qual mod seguir)' % SUBS_CFG
        want = os.path.join(mods_module().mods_folder(program), mods_module().ORDER_FILE)
        if not lines or os.path.normcase(os.path.normpath(lines[0])) != os.path.normcase(os.path.normpath(want)):
            return 'stale', 'as legendas seguem outra pasta de mods (%s)' % (lines[0] if lines else '?')
    return 'ok', 'instaladas'


def subs_only(program, source):
    """Install the movie subtitles for a translation that is already a mod in the mods folder in use (the manager
    route builds only the mod). Returns None on success, else why not."""
    mod = mod_dir(program)
    if not os.path.isdir(mod):
        return 'a traducao ainda nao esta instalada como mod (%s)' % mod
    why = install_subs(program, source, mod)
    if why is None and os.path.isdir(os.path.join(program, 'movie_subs')):
        write_subs_cfg(program)
    return why


def find_program_for_generator():
    """The Soulbrandt folder for a run by a mod manager that does not pass it: DES_PROGRAM_DIR, else the manager's own
    settings (program_dir=). Only read, never written."""
    cands = [os.environ.get('DES_PROGRAM_DIR')]
    appdata = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Roaming')
    try:
        for line in open(os.path.join(appdata, 'DemonsSoulsModManager', 'settings.txt'), encoding='utf-8-sig'):
            if line.startswith('program_dir='):
                cands.append(line[12:].strip())
    except OSError:
        pass
    for c in cands:
        if c and os.path.isfile(os.path.join(c, 'Soulbrandt.exe')):
            return os.path.abspath(c)
    return None


def remove_subs(program):
    cur = os.path.join(program, DLL)
    for name in (ORIG, OLD_ORIG):
        orig = os.path.join(program, name)
        if os.path.isfile(orig):
            if is_ours(cur):
                os.replace(orig, cur)
            else:
                os.remove(orig)  # an update already put its own file back
    shutil.rmtree(os.path.join(program, 'movie_subs'), ignore_errors=True)


def ask_fonts(pack, usr):
    """The player picks the fonts: the game's own, or HD versions of them made on this PC (no mod needed)."""
    if pack.font_mod(usr):
        print('Aviso: encontrei um mod de fonte no seu jogo. Ele fica desligado enquanto a traducao estiver '
              'instalada (a traducao faz as proprias fontes, originais ou HD).')
    print()
    print('Com qual fonte voce quer jogar a traducao?')
    print('   1 - Fontes originais do jogo (como no PS3)')
    print('   2 - Fontes HD (as letras do jogo em alta resolucao, geradas no seu PC)')
    while True:
        try:
            r = input('Digite 1 ou 2 e aperte Enter: ').strip()
        except EOFError:
            r = '1'
        if r in ('1', '2'):
            print()
            return 'original' if r == '1' else 'hd'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['instalar', 'desinstalar', 'estado', 'legendas'])
    ap.add_argument('--program', help='the folder with Soulbrandt.exe (default: the nearest one above this pack)')
    ap.add_argument('--data')
    ap.add_argument('--fontes', choices=['hd', 'original', 'novas'],
                    help='instalar: sem perguntar, usar as fontes originais ou as fontes HD (geradas no PC)')
    a = ap.parse_args()
    if a.program:
        program = os.path.abspath(a.program)
    else:
        program = locate_program() or os.path.dirname(PACK_ROOT)
    if not os.path.isfile(os.path.join(program, 'Soulbrandt.exe')):
        fail('nao encontrei o Soulbrandt.exe perto de %s. Coloque a pasta PT-BR dentro da pasta onde esta o '
             'Soulbrandt.exe e rode de novo.' % program)
    data = os.path.abspath(a.data) if a.data else find_data(program)
    game = find_game(data)
    ov = overlay_of(data)
    on = os.path.normcase(game) == os.path.normcase(ov)
    source = overlay_source(ov) if on else game
    pack = load(os.path.join(HERE, 'install_ptbr.py'), 'install_ptbr')
    as_mod = mods_supported(program)
    print('Soulbrandt: ' + program)
    print('Jogo:       ' + (source or game))
    if a.cmd == 'estado':
        if as_mod:
            info = mod_info(program)
            state = ('instalada como mod (%s, %s)' % (mod_dir(program), 'ligado' if mod_enabled(program) else 'DESLIGADO'))
            print('Traducao:   ' + (state if info else 'nao instalada') + (' + pasta propria antiga' if on else ''))
        else:
            print('Traducao:   ' + ('instalada (pasta propria: %s)' % ov if on else 'nao instalada'))
        for w in health(program, data):
            print('AVISO:      ' + w)
        for c in other_copies(program):
            print('Outra copia do Soulbrandt (o gerenciador de mods usa esta): ' + c)
        st, why = subs_status(program)
        print('Legendas:   ' + ('instaladas' if st == 'ok' else 'NAO instaladas (%s). Rode "legendas" para instalar.' % why))
        return
    if game_running():
        fail('feche o Soulbrandt e rode de novo.')
    for w in health(program, data):
        print('AVISO: ' + w)
    for c in other_copies(program):
        print('AVISO: ha outra copia do Soulbrandt em %s. A traducao esta sendo instalada em: %s' % (c, program))
    text = os.path.join(HERE, '..', 'text')
    if a.cmd == 'legendas':
        if not as_mod:
            fail('as legendas separadas so existem para o Soulbrandt 0.2 ou mais novo (mod); use "instalar".')
        why = subs_only(program, source)
        if why:
            fail('as legendas dos filmes nao foram instaladas: %s.' % why)
        print('\nPronto! Legendas dos filmes instaladas (seguem o mod "%s": ligado = com legenda).' % MOD_NAME)
        return
    if a.cmd == 'instalar' and as_mod:
        if not source or not os.path.isdir(source):
            fail('nao encontrei a pasta do jogo (%s).' % source)
        pack.step('folder')
        print('Montando a traducao como mod do Soulbrandt (a pasta do jogo nao e alterada)...')
        install_mod(program, source, text, a.fontes or ask_fonts(pack, pack.find_usrdir(source)), pack)
        if on:   # an earlier pack's own game folder: the mod replaces it
            set_ready_game(data, source)
            remove_overlay(ov)
        pack.step('subs')
        why = install_subs(program, source, mod_dir(program))
        if os.path.isdir(os.path.join(program, 'movie_subs')):
            write_subs_cfg(program)
        clear_cache(data)
        print('\nPronto! Abra o Soulbrandt normalmente. A traducao aparece em Mods como "%s".' % MOD_NAME)
        if why:
            print('ATENCAO: as legendas dos filmes NAO foram instaladas (%s). A traducao do jogo funciona; o filme da '
                  'abertura toca sem legenda.' % why)
    elif a.cmd == 'instalar':
        if source and os.path.isdir(source):
            # a fresh folder every time, copied from the game as it is now (say, freshly extracted without another
            # translation), built beside the current one and swapped in only once the translation is in it: if
            # anything fails, the install already in place (or the plain game) stays exactly as it was
            new = ov + '.new'
            if os.path.isdir(new):
                remove_overlay(new)
            pack.step('folder')
            print('Preparando uma pasta propria para a traducao (a pasta original do jogo nao e alterada)...')
            build_overlay(source, new)
            try:
                usr = pack.find_usrdir(new)
                pack.install(usr, text, a.fontes or ask_fonts(pack, usr))
            except BaseException:
                remove_overlay(new)
                raise
            if os.path.isdir(ov):
                remove_overlay(ov)
            os.rename(new, ov)
            set_ready_game(data, ov)
        else:                            # the game we were copied from is gone: work in our folder as it is
            usr = pack.find_usrdir(ov)
            pack.install(usr, text, a.fontes or ask_fonts(pack, usr))
        pack.step('subs')
        why = install_subs(program, ov)
        clear_cache(data)
        print('\nPronto! Abra o Soulbrandt normalmente.')
        if why:
            print('ATENCAO: as legendas dos filmes NAO foram instaladas (%s).' % why)
    else:
        if on:
            if not source or not os.path.isdir(source):
                fail('nao sei para qual pasta do jogo voltar (%s). Nada foi alterado.' % source)
            set_ready_game(data, source)
        remove_overlay(ov)
        if as_mod:
            remove_mod(program)
        remove_subs(program)
        clear_cache(data)
        print('\nPronto! O jogo voltou ao original.')


if __name__ == '__main__':
    main()
