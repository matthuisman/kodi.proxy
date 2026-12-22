import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import proxy


ADDON_ID = 'plugin.video.proxy_test_echo'

ADDON_XML = '''<?xml version="1.0" encoding="UTF-8"?>
<addon id="{id}" name="Proxy Test Echo" version="1.0.0" provider-name="test">
  <extension point="xbmc.python.pluginsource" library="default.py"/>
</addon>
'''

ADDON_PY = '''
import json
import sys

with open({capture!r}, 'w', encoding='utf-8') as f:
    json.dump(list(sys.argv), f)
'''


class ProxyRunTests(unittest.TestCase):
    def setUp(self):
        self._orig_cwd = os.getcwd()
        self._orig_argv = sys.argv[:]
        self._orig_paths = {
            name: getattr(proxy, name)
            for name in ('addons_dir', 'addons_data', 'tmp_dir', 'start_path', 'last_path', 'current_path', 'next_path')
        }

        self.userdata = tempfile.mkdtemp(prefix='kodi-proxy-test-')
        self.capture_path = os.path.join(self.userdata, 'argv.json')

        addons_dir = os.path.join(self.userdata, 'addons')
        addon_path = os.path.join(addons_dir, ADDON_ID)
        os.makedirs(addon_path)

        proxy.addons_dir = addons_dir
        proxy.addons_data = os.path.join(self.userdata, 'addon_data')
        proxy.tmp_dir = os.path.join(self.userdata, 'tmp')
        proxy.start_path = None
        proxy.last_path = None
        proxy.current_path = None
        proxy.next_path = None

        with open(os.path.join(addon_path, 'addon.xml'), 'w', encoding='utf-8') as f:
            f.write(ADDON_XML.format(id=ADDON_ID))

        with open(os.path.join(addon_path, 'default.py'), 'w', encoding='utf-8') as f:
            f.write(ADDON_PY.format(capture=self.capture_path))

    def tearDown(self):
        os.chdir(self._orig_cwd)
        sys.argv = self._orig_argv
        for name, value in self._orig_paths.items():
            setattr(proxy, name, value)
        shutil.rmtree(self.userdata, ignore_errors=True)

    def _run(self, url):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            proxy.run(url)

        with open(self.capture_path, encoding='utf-8') as f:
            return json.load(f)

    def test_preserves_percent_encoded_query(self):
        argv = self._run('plugin://{}/?url=%2Fshow%2Fnews+reader'.format(ADDON_ID))
        self.assertEqual(argv[2], '?url=%2Fshow%2Fnews+reader')

    def test_encodes_raw_spaces_in_query(self):
        argv = self._run('plugin://{}/?url=/show/news reader'.format(ADDON_ID))
        self.assertEqual(argv[2], '?url=%2Fshow%2Fnews+reader')

    def test_preserves_encoded_plus_in_query(self):
        argv = self._run('plugin://{}/?url=a%2Bb'.format(ADDON_ID))
        self.assertEqual(argv[2], '?url=a%2Bb')

    def test_preserves_encoded_fragment(self):
        argv = self._run('plugin://{}/#key=a%20b&v=1+2'.format(ADDON_ID))
        self.assertEqual(argv[2], '#key=a%20b&v=1+2')

    def test_query_and_fragment(self):
        argv = self._run('plugin://{}/?url=a%2Bb#frag%20ment'.format(ADDON_ID))
        self.assertEqual(argv[2], '?url=a%2Bb%23frag%20ment')


class ProxyListdirTests(unittest.TestCase):
    def test_listdir_passes_encoded_plugin_path_through(self):
        captured = []

        def fake_run_plugin(path, wait=True):
            captured.append(path)
            return ['item1\r', 'item2\r', '']

        paths = [
            'plugin://plugin.video.echo/?url=a%2Bb',
            'plugin://plugin.video.echo/?url=%2Fshow%2Fnews+reader',
        ]

        with mock.patch.object(proxy, 'run_plugin', fake_run_plugin):
            for path in paths:
                dirs, files = proxy.listdir(path)
                self.assertEqual(dirs, [])
                self.assertEqual(files, ['item1\r', 'item2\r'])

        self.assertEqual(captured, paths)


if __name__ == '__main__':
    unittest.main()
