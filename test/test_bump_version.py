import importlib.util
import tempfile
import unittest
from pathlib import Path

from puma.utils import PROJECT_ROOT


def _load_bump_version():
    spec = importlib.util.spec_from_file_location('bump_version', f'{PROJECT_ROOT}/.github/scripts/bump_version.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestBumpVersion(unittest.TestCase):
    def setUp(self):
        self.bump_version = _load_bump_version().bump_version
        self.root = Path(tempfile.mkdtemp())
        (self.root / 'puma').mkdir()
        (self.root / 'puma' / 'version.py').write_text('version = "7.1.0"\n')
        (self.root / 'RELEASE_NOTES').write_text('Version 7.1.0\n-------------\n348. Bump versions\n')

    def test_starts_next_minor_version(self):
        self.assertEqual('7.2.0', self.bump_version('7.1.0', self.root))
        self.assertEqual('version = "7.2.0"\n', (self.root / 'puma' / 'version.py').read_text())
        self.assertEqual('Version 7.2.0\n-------------\n\nVersion 7.1.0\n-------------\n348. Bump versions\n',
                         (self.root / 'RELEASE_NOTES').read_text())

    def test_leaves_a_newer_version_alone(self):
        self.assertIsNone(self.bump_version('7.0.0', self.root))
        self.assertEqual('version = "7.1.0"\n', (self.root / 'puma' / 'version.py').read_text())


if __name__ == '__main__':
    unittest.main()
