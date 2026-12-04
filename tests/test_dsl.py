import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import dsl
class Tests(unittest.TestCase):
    def test_registry(self):
        self.assertEqual(len(dsl.REG), 13)
        for profile in dsl.PROFILES.values():
            self.assertTrue(set(profile['skills']) <= dsl.REG.keys())
    def test_route(self):
        r=dsl.route('CoreS3 AAC')
        self.assertEqual(r['profile'],'accessible-interface')
        self.assertEqual(r['selected'][0]['id'],'accessibility-first')
        self.assertIn('archify',r['pending'])
    def test_no_match(self):
        self.assertEqual(dsl.route('fix syntax error')['selected'],[])
    def test_tie(self):
        self.assertEqual(dsl.route('dashboard svg')['selected'],[])
    def test_budget(self):
        self.assertEqual(dsl.route(profile='accessible-interface',budget=0)['selected'],[])
        with self.assertRaises(ValueError): dsl.route(budget=4)
    def test_install(self):
        with tempfile.TemporaryDirectory() as d:
            name='personal-design-language'
            self.assertEqual(dsl.install(name,d)['status'],'dry-run')
            self.assertFalse((Path(d)/name).exists())
            self.assertEqual(dsl.install(name,d,True)['status'],'installed')
            self.assertEqual(dsl.install(name,d,True)['status'],'unchanged')
            (Path(d)/name/'SKILL.md').write_text('local changes')
            with self.assertRaises(ValueError): dsl.install(name,d,True)
    def test_pending_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): dsl.install('taste-skill',d,True)
if __name__=='__main__': unittest.main()
