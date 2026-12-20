#!/usr/bin/env python3
"""Soulbrandt's mods folder, as its docs/143 section 2a describes it (Soulbrandt 0.2.0 and later).

The folder is the whole contract between a mod manager and the game:

- `<data folder>\\mods`, where the data folder holds `settings.ini` (see data_folder), or `DES_MODS_DIR` when set.
- One folder per mod, named as the mod, laid out as below the disc's `PS3_GAME\\USRDIR`.
- `mods\\load_order.txt`: UTF-8 (a byte order mark is allowed), one line per mod, the first one first:
  `on` or `off` (any case), spaces or a tab, then the folder's name. `#` lines, blank lines and lines that start with
  any other word are passed over. A name listed twice counts once, at its first line. A name with no folder is
  dropped. Folders the file doesn't name come after, A to Z, off. When two mods that are on change the same file,
  the higher one wins.
- The game reads the file at start, so it is only changed while the game is closed. Its own Mods window rewrites the
  file with only the on/off lines, so nothing else we put there would survive: our records live elsewhere.

This module reads and writes that file and nothing else. It never opens a mod's files.
"""
import os

ORDER_FILE = 'load_order.txt'
HEADER = ('# The mods, the first one first. When two mods that are on change the same file, the higher one wins.\n'
          '# Written by the Demon\'s Souls mod manager; Soulbrandt\'s Mods window (F1 > Mods) writes it too.\n')


def data_folder(program=None):
    """Soulbrandt's data folder (the one with settings.ini) for the program folder given: data beside the program in a
    portable install; else the earlier versions' %APPDATA%\\DemonsSoulsRecomp\\DemonsSouls when it holds anything;
    else the one data folder %LOCALAPPDATA%\\Soulbrandt (Soulbrandt 0.2.1 and later, setup_folder.hpp)."""
    given = os.environ.get('DES_DATA_DIR')
    if given:
        return given
    if program and os.path.isfile(os.path.join(program, 'portable.txt')):
        return os.path.join(program, 'data')
    appdata = os.environ.get('APPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Roaming')
    old = os.path.join(appdata, 'DemonsSoulsRecomp', 'DemonsSouls')
    try:
        if any(os.scandir(old)):
            return old
    except OSError:
        pass
    local = os.environ.get('LOCALAPPDATA') or os.path.join(os.path.expanduser('~'), 'AppData', 'Local')
    return os.path.join(local, 'Soulbrandt')


def mods_folder(program=None):
    given = os.environ.get('DES_MODS_DIR')
    if given:
        return given
    d = data_folder(program)
    return os.path.join(d, 'mods') if d else None


def _folders(mods):
    try:
        return sorted((e.name for e in os.scandir(mods) if e.is_dir() and not e.name.endswith(('.new', '.old'))),
                      key=lambda n: n.lower())
    except OSError:
        return []


def read_order(mods):
    """[(name, on)] in the game's order: the file's lines whose folder exists, then the rest A to Z, off."""
    folders = _folders(mods)
    present = set(folders)
    out, seen = [], set()
    try:
        raw = open(os.path.join(mods, ORDER_FILE), 'rb').read()
    except OSError:
        raw = b''
    text = raw.decode('utf-8-sig', errors='replace')
    for line in text.splitlines():
        line = line.rstrip()
        parts = line.lstrip().split(None, 1)
        if len(parts) != 2 or parts[0].lower() not in ('on', 'off'):
            continue
        word = parts[0]
        name = line.lstrip()[len(word):].lstrip(' \t')
        if name in present and name not in seen:
            seen.add(name)
            out.append((name, word.lower() == 'on'))
    out += [(n, False) for n in folders if n not in seen]
    return out


def write_order(mods, order):
    """Write the whole file through a .new file renamed over it, as the game does."""
    os.makedirs(mods, exist_ok=True)
    path = os.path.join(mods, ORDER_FILE)
    body = HEADER + ''.join('%s %s\n' % ('on' if on else 'off', name) for name, on in order)
    with open(path + '.new', 'w', encoding='utf-8', newline='\n') as f:
        f.write(body)
    os.replace(path + '.new', path)


def set_mod(mods, name, on=None, position=None):
    """Turn a mod on or off and/or move it (position: index, 'top' or 'bottom'); other lines keep their order."""
    order = read_order(mods)
    names = [n for n, _ in order]
    if name not in names:
        raise ValueError('no mod folder named %r in %s' % (name, mods))
    i = names.index(name)
    entry = (name, order[i][1] if on is None else bool(on))
    del order[i]
    if position == 'top':
        order.insert(0, entry)
    elif position == 'bottom':
        order.append(entry)
    elif isinstance(position, int):
        order.insert(max(0, min(position, len(order))), entry)
    else:
        order.insert(i, entry)
    write_order(mods, order)
    return order
