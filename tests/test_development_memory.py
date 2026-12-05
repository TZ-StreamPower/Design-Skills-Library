import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from development_memory import MemoryStore


class MemoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / '.dsl-memory'
        self.store = MemoryStore(self.root)

    def test_registry_and_project_isolation(self):
        self.assertEqual(self.store.projects()['items'], [])
        self.assertFalse(self.root.exists())
        self.store.register('a', 'Project A')
        self.store.register('b', 'Project B')
        with self.assertRaisesRegex(ValueError, 'already registered'):
            self.store.register('a', 'Replacement name')
        self.assertEqual(self.store.projects(limit=1)['items'][0]['name'], 'Project A')
        self.assertEqual(self.store.projects(limit=1)['next_offset'], 1)
        self.assertEqual(self.store.projects(limit=1, offset=1)['items'][0]['id'], 'b')
        record = self.store.record('a', 'decision', 'agent-a', {'summary': 'Use JSON'})
        self.assertEqual(self.store.index('b')['total'], 0)
        with self.assertRaisesRegex(ValueError, 'Unknown record'):
            self.store.load('b', record['id'])

    def test_progressive_search_and_full_load(self):
        self.store.register('a', 'Project A')
        body = {
            'summary': 'Choose local files', 'details': 'No service dependency.', 'tags': ['Storage'],
            'feedback': ['Keep setup simple'], 'rejected_alternatives': ['Hosted SQL'],
            'lessons': ['Atomic writes prevent partial reads'], 'verification': ['Smoke test passed'],
            'next_steps': ['Review Windows behavior'],
        }
        first = self.store.record('a', 'decision', 'agent-a', body)
        second = self.store.record('a', 'handoff', 'agent-b', {'summary': 'Check the documentation'})
        index = self.store.index('a', limit=1)
        self.assertEqual(index['items'], [second])
        self.assertEqual(index['total'], 2)
        self.assertEqual(self.store.index('a', limit=1, offset=index['next_offset'])['items'], [first])
        self.assertEqual(self.store.index('a', kind='handoff')['items'], [second])
        for query in ('SIMPLE sql', 'smoke windows', 'storage atomic', 'agent-a dependency'):
            with self.subTest(query=query):
                self.assertEqual(self.store.index('a', query=query)['items'], [first])
        self.assertEqual(self.store.index('a', query='SQL', kind='handoff')['items'], [])
        loaded = self.store.load('a', first['id'])
        self.assertEqual({key: loaded[key] for key in body}, body)
        self.assertEqual(loaded['agent'], 'agent-a')

    def test_invalid_inputs_leave_no_records(self):
        with self.assertRaises(ValueError):
            self.store.register('../outside', 'Outside')
        with self.assertRaisesRegex(ValueError, 'Unknown project'):
            self.store.record('missing', 'review', 'agent', {'summary': 'Valid text'})
        self.store.register('a', 'Project A')
        for payload in ({}, {'summary': ' '}, {'summary': 'x' * 241},
                        {'summary': 'x', 'verification': 'wrong type'},
                        {'summary': 'x', 'unexpected': 'wrong field'}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.store.record('a', 'review', 'agent', payload)
        self.assertEqual(self.store.index('a')['total'], 0)
        with self.assertRaisesRegex(ValueError, 'Record ID'):
            self.store.load('a', '../project')
        with self.assertRaisesRegex(ValueError, 'Search query'):
            self.store.index('a', query=' ')
        with self.assertRaisesRegex(ValueError, 'limit'):
            self.store.index('a', limit=51)

    def test_concurrent_appends_and_failed_publish(self):
        self.store.register('a', 'Project A')

        def append(number):
            return self.store.record('a', 'review', f'agent-{number}', {'summary': f'Review {number}'})

        with ThreadPoolExecutor(max_workers=8) as pool:
            ids = {item['id'] for item in pool.map(append, range(20))}
        self.assertEqual(len(ids), 20)
        self.assertEqual(ids, {item['id'] for item in self.store.index('a', limit=50)['items']})
        original = self.store.load('a', next(iter(ids)))
        with patch('development_memory.uuid.uuid4') as uuid4:
            uuid4.return_value.hex = original['id']
            with self.assertRaises(FileExistsError):
                append(20)
        self.assertEqual(self.store.load('a', original['id']), original)
        self.assertEqual(list(self.store.record_dir('a').glob('*.tmp')), [])

    @unittest.skipUnless(os.name == 'posix', 'POSIX permission bits')
    def test_owner_only_modes(self):
        self.store.register('a', 'Project A')
        self.store.record('a', 'review', 'agent', {'summary': 'Private review'})
        for path in [self.root, *self.root.rglob('*')]:
            with self.subTest(path=path):
                mode = stat.S_IMODE(path.stat().st_mode)
                self.assertEqual(mode & 0o077, 0)

    def test_cli_handoff_across_processes(self):
        store = self.root.with_name('explicit-store')
        env = {**os.environ, 'DSL_MEMORY_ROOT': str(self.root)}
        command = [sys.executable, str(ROOT / 'scripts' / 'dsl.py'), 'memory']

        def run(*args, stdin=None):
            result = subprocess.run(command + list(args), env=env, input=stdin,
                                    capture_output=True, text=True, encoding='utf-8')
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        run('--store', str(store), 'register', 'a', '--name', 'Project A', '--location', '/project/a')
        self.assertEqual(run('projects')['total'], 0)
        env['DSL_MEMORY_ROOT'] = str(store)
        self.assertEqual(run('projects')['items'][0]['location'], '/project/a')
        first = run('record', 'a', 'handoff', '--agent', 'agent-1', '--file', '-',
                    stdin=json.dumps({'summary': 'Continue work', 'next_steps': ['检查测试']}))
        results = run('search', 'a', 'continue', '--kind', 'handoff')
        self.assertEqual(results['items'], [first])
        self.assertNotIn('next_steps', results['items'][0])
        self.assertEqual(run('load', 'a', first['id'])['next_steps'], ['检查测试'])
