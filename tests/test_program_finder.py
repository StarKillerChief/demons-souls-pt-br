"""Finding and choosing the Soulbrandt folder (no game files, no dialogs). Run: python -m unittest discover tests"""
import json, os, subprocess, sys, tempfile, unittest, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), 'tools')


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sb = load('ptbr_soulbrandt')


def make_program(folder, version='0.2.2'):
    os.makedirs(os.path.join(folder, 'setup'), exist_ok=True)
    open(os.path.join(folder, 'Soulbrandt.exe'), 'wb').close()
    open(os.path.join(folder, 'setup', 'release-info.txt'), 'w').write('version=%s\n' % version)
    return folder


class Finder(unittest.TestCase):
    ENV = ('DES_PROGRAM_DIR', 'DES_PTBR_CHOICE_FILE', 'DES_SETUP_DATA', 'APPDATA', 'LOCALAPPDATA', 'USERPROFILE',
           'SystemDrive', 'ProgramFiles', 'ProgramFiles(x86)')

    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in self.ENV}
        self.cwd = os.getcwd()
        self.t = tempfile.TemporaryDirectory()
        self.r = os.path.realpath(self.t.name)
        for k in self.ENV:
            os.environ.pop(k, None)
        os.environ.update(APPDATA=os.path.join(self.r, 'AppData', 'Roaming'),
                          LOCALAPPDATA=os.path.join(self.r, 'AppData', 'Local'), USERPROFILE=self.r,
                          SystemDrive=os.path.join(self.r, 'drive'),
                          DES_PTBR_CHOICE_FILE=os.path.join(self.r, 'choice.txt'))
        self.root = os.path.join(self.r, 'pack-place', 'PT-BR')
        os.makedirs(self.root)
        self.old_root = sb.PACK_ROOT
        sb.PACK_ROOT = self.root
        os.chdir(self.r)

    def tearDown(self):
        os.chdir(self.cwd)
        sb.PACK_ROOT = self.old_root
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.t.cleanup()

    def test_nothing(self):
        self.assertIsNone(sb.locate_program())

    def test_next_to_pack(self):
        p = make_program(os.path.join(self.r, 'pack-place'))
        self.assertEqual(sb.locate_program(), p)

    def test_neighbour_folder(self):          # PT-BR unzipped beside a folder named like the version
        p = make_program(os.path.join(self.r, 'pack-place', 'Soulbrandt 0.2.1'))
        self.assertEqual(sb.locate_program(), p)
        self.assertEqual(sb.program_candidates()[0][1], 'neighbour')

    def test_manager_settings(self):
        p = make_program(os.path.join(self.r, 'elsewhere', 'SB'))
        m = os.path.join(os.environ['APPDATA'], 'DemonsSoulsModManager')
        os.makedirs(m)
        open(os.path.join(m, 'settings.txt'), 'w').write('lang=pt-BR\nprogram_dir=%s\n' % p)
        self.assertEqual(sb.locate_program(), p)
        self.assertEqual(sb.program_candidates()[0][1], 'manager')

    def test_data_folder_neighbour(self):     # setup-folder.txt names C:\Soulbrandt\DemonsSoulsRecomp: its sibling holds the exe
        p = make_program(os.path.join(self.r, 'SB', 'Soulbrandt 0.2.1'))
        local = os.path.join(os.environ['LOCALAPPDATA'], 'DemonsSoulsRecomp')
        os.makedirs(os.path.join(local, 'setup'))
        open(os.path.join(local, 'setup', 'ready.txt'), 'w').write('game=x\n')
        open(os.path.join(local, 'setup-folder.txt'), 'w').write(os.path.join(self.r, 'SB', 'DemonsSoulsRecomp') + '\n')
        self.assertEqual(sb.locate_program(), p)

    def test_usual_places(self):
        p = make_program(os.path.join(self.r, 'Downloads', 'Soulbrandt 0.2.2'))
        self.assertEqual(sb.locate_program(), p)

    def test_choice_wins_over_neighbour_and_survives(self):
        near = make_program(os.path.join(self.r, 'pack-place', 'Soulbrandt 0.2.1'))
        chosen = make_program(os.path.join(self.r, 'far', 'mine'))
        ok, why = sb.check_program(chosen)
        self.assertTrue(ok)
        sb.save_program(chosen)
        self.assertEqual(sb.locate_program(), chosen)
        self.assertNotEqual(sb.locate_program(), near)
        os.remove(os.path.join(chosen, 'Soulbrandt.exe'))      # a stale choice is ignored
        self.assertEqual(sb.locate_program(), near)

    def test_validation_messages(self):
        self.assertFalse(sb.check_program(os.path.join(self.r, 'nope'))[0])
        empty = os.path.join(self.r, 'empty')
        os.makedirs(empty)
        ok, why = sb.check_program(empty)
        self.assertFalse(ok)
        self.assertIn('Soulbrandt.exe', why)
        game = os.path.join(self.r, 'game')
        os.makedirs(os.path.join(game, 'PS3_GAME'))
        self.assertIn('pasta do jogo', sb.check_program(game)[1])
        rp = os.path.join(self.r, 'rpcs3')
        os.makedirs(rp)
        open(os.path.join(rp, 'rpcs3.exe'), 'w').close()
        self.assertIn('RPCS3', sb.check_program(rp)[1])
        parent = os.path.join(self.r, 'parent')
        make_program(os.path.join(parent, 'Soulbrandt 0.2.2'))
        ok, why = sb.check_program(parent)
        self.assertFalse(ok)
        self.assertIn('Soulbrandt 0.2.2', why)

    def test_backend_set_program(self):       # the same command the launcher runs; no dialog anywhere
        be = os.path.join(TOOLS, 'launcher_backend.py')
        good = make_program(os.path.join(self.r, 'far', 'sb'))
        bad = os.path.join(self.r, 'bad')
        os.makedirs(bad)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', be, 'set-program', '--folder', bad],
                           capture_output=True, text=True, env=env, timeout=60)
        out = json.loads(r.stdout.strip().splitlines()[-1][2:])
        self.assertEqual((out['step'], out['code']), ('error', 'bad_program'))
        self.assertFalse(os.path.exists(os.environ['DES_PTBR_CHOICE_FILE']))
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', be, 'set-program', '--folder', good],
                           capture_output=True, text=True, env=env, timeout=60)
        out = json.loads(r.stdout.strip().splitlines()[-1][2:])
        self.assertEqual(out['step'], 'done')
        self.assertEqual(sb.locate_program(), good)



class Text(unittest.TestCase):
    def test_door_prompt_is_an_action(self):
        d = json.load(open(os.path.join(os.path.dirname(HERE), 'text', 'menu', '30_event_text.json'), encoding='utf-8'))
        by = {e['id']: e['pt'] for e in d['entries']}
        self.assertEqual(by[10010400], 'Abrir')     # was "Aberto" (Open prompt of doors)
        self.assertEqual(by[10010401], 'Fechar')


if __name__ == '__main__':
    unittest.main()
