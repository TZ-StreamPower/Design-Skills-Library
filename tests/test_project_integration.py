import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from development_memory import MemoryStore
from project_integration import capture, context_package, review_draft, search_projects
from task_registry import TaskRegistry


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.store = MemoryStore(self.work / '.dsl-memory')
        self.store.register('library', 'Design Skills Library')
        self.store.register('aac', 'AAC project')
        self.repo = self.work / 'repo'
        self.repo.mkdir()
        self.run_git('init', '-b', 'review')
        self.run_git('config', 'user.name', 'Test Agent')
        self.run_git('config', 'user.email', 'test@example.invalid')
        self.run_git('config', 'commit.gpgsign', 'false')
        self.commit('readme.md', 'Initial', 'Snapshot baseline')
        self.base = self.run_git('rev-parse', 'HEAD')
        self.run_git('switch', '-c', 'feature/context')
        self.commit('source.txt', 'Fixture text', 'Message kept out of snapshot')

    def run_git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args],
                                       stderr=subprocess.PIPE, text=True).strip()

    def commit(self, path, content, message):
        (self.repo / path).write_text(content, encoding='utf-8')
        self.run_git('add', '--', path)
        self.run_git('commit', '-m', message)

    def run_cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'dsl.py'), 'memory',
                                 '--store', str(self.store.root), *args],
                                capture_output=True, check=False)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr.decode('utf-8', errors='replace'))
        else:
            self.assertNotEqual(result.returncode, 0)
        return result

    def test_git_capture_and_review_provenance(self):
        (self.repo / 'untracked-private.txt').write_text('private fixture', encoding='utf-8')
        previous_status = self.run_git('status', '--porcelain')
        evidence_id = capture(self.store, 'library', self.repo, 'agent-a', 'review', 1)['id']
        record = self.store.load('library', evidence_id)
        head = self.run_git('rev-parse', 'HEAD')
        self.assertEqual(record['git_evidence'], {
            'branch': 'feature/context', 'head': head, 'base': self.base, 'merge_base': self.base,
            'working_tree_entries': 1, 'ahead': 1, 'behind': 0, 'committed_paths_changed': 1,
            'path_sample': ['source.txt'], 'commit_sample': [head],
        })
        self.assertEqual(self.run_git('status', '--porcelain'), previous_status)
        self.assertNotIn('untracked-private', json.dumps(record))
        self.assertNotIn('Message kept out', json.dumps(record))
        draft = review_draft(self.store, 'library', evidence_id, 'agent-b', {
            'agent_summary': 'Agent interpretation',
            'human_feedback': ['Developer: keep examples small'],
        })
        loaded = self.store.load('library', draft['id'])
        self.assertEqual(loaded['evidence_id'], evidence_id)
        self.assertEqual(loaded['agent_summary'], 'Agent interpretation')
        self.assertEqual(loaded['human_feedback'], ['Developer: keep examples small'])
        self.assertNotIn('git_evidence', loaded)
        with self.assertRaises(ValueError):
            review_draft(self.store, 'library', draft['id'], 'agent-a', {})
        with self.assertRaises(ValueError):
            review_draft(self.store, 'library', evidence_id, 'agent-a', {'git_evidence': {}})
        self.run_git('switch', '--detach')
        detached = capture(self.store, 'aac', self.repo, 'agent-a')['id']
        self.assertIsNone(self.store.load('aac', detached)['git_evidence']['branch'])

    def test_cross_project_search_and_byte_budget(self):
        large = self.store.record('library', 'review', 'agent-a', {
            'summary': 'AAC review', 'details': 'large ' * 300,
        })
        small = self.store.record('aac', 'decision', 'agent-b', {'summary': 'AAC 数据'})
        selected = search_projects(self.store, 'aac', ['aac', 'aac'], None, 10, 0)
        self.assertEqual(selected['total'], 1)
        self.assertEqual(selected['items'][0]['project'], 'aac')
        all_matches = search_projects(self.store, 'aac', None, None, 1, 0)
        self.assertEqual(all_matches['total'], 2)
        self.assertEqual(all_matches['next_offset'], 1)
        refs = [f'library/{large["id"]}', f'aac/{small["id"]}']
        with self.assertRaises(ValueError):
            context_package(self.store, refs, 100)
        result = self.run_cli('context', '--record', refs[0], '--record', refs[1],
                              '--max-bytes', '400')
        self.assertLessEqual(len(result.stdout), 400)
        bundle = json.loads(result.stdout)
        self.assertEqual(bundle['omitted'], 1)
        self.assertEqual([record['id'] for record in bundle['records']], [small['id']])
        self.run_cli('search-projects', 'aac', ok=False)

    def test_checkpoint_transfer_and_resume(self):
        branch = 'feature/context'
        tasks = TaskRegistry(self.store)
        task = tasks.claim('library', branch, 'agent-a', 'Context work', 700, ['test slot'])
        tasks.claim('aac', branch, 'agent-b', 'Separate project', 800, [])
        snapshot = capture(self.store, 'library', self.repo, 'agent-a')['id']
        wrong = capture(self.store, 'aac', self.repo, 'agent-a')['id']
        self.run_cli('task', 'checkpoint', 'library', branch, '--agent', 'agent-a',
                     '--evidence', wrong, '--summary', 'Cross-project evidence', '--next-step', 'Review', ok=False)
        self.run_cli('task', 'checkpoint', 'library', branch, '--agent', 'agent-a',
                     '--evidence', snapshot, '--summary', 'Ready', '--next-step', 'Review')
        self.run_cli('task', 'transfer', 'library', branch, '--agent', 'agent-a', '--to', 'agent-b')
        self.run_cli('task', 'release', 'library', branch, '--agent', 'agent-a', ok=False)
        resume = ['task', 'resume', 'library', branch, '--repo', str(self.repo)]
        resumed = json.loads(self.run_cli(*resume).stdout)
        self.assertEqual(resumed['id'], task['id'])
        self.assertEqual(resumed['agent'], 'agent-b')
        self.assertEqual(resumed['resources'], ['test slot'])
        self.assertEqual(resumed['checkpoint']['agent'], 'agent-a')
        self.assertTrue(resumed['checkout']['checkpoint_head_matches'])
        self.commit('followup.txt', 'Follow-up', 'Drift')
        self.assertFalse(json.loads(self.run_cli(*resume).stdout)['checkout']['checkpoint_head_matches'])
        self.run_cli('task', 'allocate', 'library', branch, '--agent', 'agent-b',
                     '--context-bytes', '128', '--resource', 'review slot')
        context = self.run_cli('context', '--record', f'library/{snapshot}',
                               '--task', 'library', branch, '--max-bytes', '4096')
        self.assertLessEqual(len(context.stdout), 128)
        self.assertEqual(json.loads(context.stdout), {'records': [], 'omitted': 1})
        self.run_cli('task', 'release', 'library', branch, '--agent', 'agent-b')
        new_task = tasks.claim('library', branch, 'agent-c', 'Follow-up', 4096, [])
        self.assertNotEqual(new_task['id'], task['id'])
        self.assertNotIn('checkpoint', new_task)

    def test_competing_branch_claims(self):
        tasks = TaskRegistry(self.store)

        def claim(number):
            try:
                tasks.claim('library', 'feature/same', f'agent-{number}', 'Competing claim', 128, [])
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=6) as pool:
            self.assertEqual(sum(pool.map(claim, range(12))), 1)
        self.assertEqual(tasks.list('library', 10, 0)['total'], 1)
        if os.name == 'posix':
            self.assertTrue(all(path.stat().st_mode & 0o077 == 0
                                for path in self.store.root.rglob('*')))
