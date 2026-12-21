"""Subtitle state checks for a Soulbrandt program folder (no game files needed). Run: python -m unittest discover tests"""
import os, sys, tempfile, unittest, importlib.util

TOOLS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(TOOLS, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sb = load('ptbr_soulbrandt')


class SubsState(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.p = self.t.name
        open(os.path.join(self.p, 'Soulbrandt.exe'), 'wb').close()
        open(os.path.join(self.p, 'portable.txt'), 'w').close()
        os.makedirs(os.path.join(self.p, 'setup'))
        open(os.path.join(self.p, 'setup', 'release-info.txt'), 'w').write('version=0.2.2\n')

    def tearDown(self):
        self.t.cleanup()

    def test_official_dll_is_missing(self):
        open(os.path.join(self.p, sb.DLL), 'wb').write(b'official ffmpeg')
        st, why = sb.subs_status(self.p)
        self.assertEqual(st, 'missing')

    def test_ours_but_no_files(self):
        open(os.path.join(self.p, sb.DLL), 'wb').write(b'x' + sb.ORIG.encode())
        self.assertEqual(sb.subs_status(self.p)[0], 'missing')

    def test_ok_and_stale(self):
        open(os.path.join(self.p, sb.DLL), 'wb').write(b'x' + sb.ORIG.encode())
        ms = os.path.join(self.p, 'movie_subs')
        os.makedirs(ms)
        open(os.path.join(ms, sb.INTRO_HASH + '.subs'), 'w').close()
        self.assertEqual(sb.subs_status(self.p)[0], 'stale')      # no record of which mod to follow
        sb.write_subs_cfg(self.p)
        self.assertEqual(sb.subs_status(self.p)[0], 'ok')
        open(os.path.join(ms, sb.SUBS_CFG), 'w').write('C:\\elsewhere\\load_order.txt\nx\ny\n')
        self.assertEqual(sb.subs_status(self.p)[0], 'stale')

    def test_mod_note_from_readme(self):
        mods = os.path.join(self.p, 'data', 'mods', sb.MOD_NAME)
        os.makedirs(mods)
        open(os.path.join(mods, 'LEIA-ME.txt'), 'w', encoding='utf-8-sig').write(
            'Tradução PT-BR de Demon\'s Souls, versão 0.1.4 (fontes: novas).\n')
        self.assertEqual(sb.mod_info(self.p)['fonts'], 'novas')

    def _data(self, app, feed=None):
        d = os.path.join(self.p, 'datafolder')
        os.makedirs(os.path.join(d, 'setup', 'update'), exist_ok=True)
        with open(os.path.join(d, 'setup', 'ready.txt'), 'w') as f:
            f.write('format=1\napp=%s\ngame=x\n' % app)
        if feed:
            import json
            with open(os.path.join(d, 'setup', 'update', 'feed.json'), 'w') as f:
                json.dump({'body': [{'tag_name': t} for t in feed]}, f)
        return d

    def test_health_half_updated(self):
        d = self._data('0.2.1')            # the program files say 0.2.2, the game was built by 0.2.1
        w = sb.health(self.p, d)
        self.assertEqual(len(w), 1)
        self.assertIn('meio atualizado', w[0])

    def test_health_outdated(self):
        d = self._data('0.2.2', feed=['v0.2.3', 'v0.2.2'])
        w = sb.health(self.p, d)
        self.assertEqual(len(w), 1)
        self.assertIn('0.2.3', w[0])

    def test_health_clean(self):
        self.assertEqual(sb.health(self.p, self._data('0.2.2', feed=['v0.2.2'])), [])

    def test_manager_program_lookup(self):
        old = os.environ.get('DES_PROGRAM_DIR')
        os.environ['DES_PROGRAM_DIR'] = self.p
        try:
            self.assertEqual(sb.find_program_for_generator(), os.path.abspath(self.p))
        finally:
            if old is None:
                del os.environ['DES_PROGRAM_DIR']
            else:
                os.environ['DES_PROGRAM_DIR'] = old


if __name__ == '__main__':
    unittest.main()
