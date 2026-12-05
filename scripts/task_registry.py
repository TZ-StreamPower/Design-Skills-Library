"""Private branch ownership, manual allocations, and resumable agent state."""

import hashlib
import subprocess
import uuid
from datetime import datetime, timezone

from development_memory import (
    MemoryStore, add_pagination, bounded_text, create_json, page, read_json,
)


def validate_context_budget(size):
    if not 128 <= size <= 65536:
        raise ValueError('Context budget must be between 128 and 65536 bytes')
    return size


def allocation(size, resources):
    if len(resources) > 12:
        raise ValueError('Select at most 12 resource labels')
    labels = [bounded_text(resource, 'resource', 120) for resource in resources]
    return {'context_bytes': validate_context_budget(size), 'resources': list(dict.fromkeys(labels))}


class TaskRegistry:
    def __init__(self, store):
        self.store = store

    def root(self, project):
        return self.store.record_dir(project).parent / 'tasks'

    def branch_dir(self, project, branch):
        if bounded_text(branch, 'branch', 200) != branch:
            raise ValueError('Branch must not have surrounding whitespace')
        key = hashlib.sha256(branch.encode('utf-8')).hexdigest()
        return self.root(project) / key

    @staticmethod
    def latest(directory):
        path = max(directory.glob('*.json'), default=None)
        return read_json(path) if path is not None else None

    def append(self, project, branch, change):
        directory = self.branch_dir(project, branch)
        directory.parent.mkdir(mode=0o700, exist_ok=True)
        previous = self.latest(directory)
        for _ in range(8):
            state = change(previous)
            state['updated_at'] = datetime.now(timezone.utc).isoformat(timespec='microseconds')
            state['revision'] = previous['revision'] + 1 if previous else 1
            try:
                create_json(directory / f'{state["revision"]:020d}.json', state)
                return state
            except FileExistsError:
                latest = self.latest(directory)
                if (previous and latest['id'] != previous['id']) or (not previous and latest):
                    raise ValueError('Branch ownership changed concurrently. Read the current task and retry.')
                previous = latest
        raise ValueError('Task changed repeatedly. Read the current task and retry.')

    def claim(self, project, branch, agent, summary, size, resources):
        self.branch_dir(project, branch)
        result = subprocess.run(['git', 'check-ref-format', f'refs/heads/{branch}'],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        if result.returncode or branch.startswith('-') or branch == 'HEAD':
            raise ValueError('Enter a valid Git branch name')
        state = {
            'id': uuid.uuid4().hex,
            'project': project,
            'branch': branch,
            'agent': bounded_text(agent, 'agent', 80),
            'summary': bounded_text(summary, 'summary', 240),
            'status': 'active',
            **allocation(size, resources),
        }

        def claim_available(current):
            if current and current['status'] == 'active':
                raise ValueError('Branch already has an active task')
            return state.copy()

        return self.append(project, branch, claim_available)

    def update(self, project, branch, agent, fields):
        def update_owned(current):
            if not current or current['status'] != 'active':
                raise ValueError('Branch has no active task')
            if current['agent'] != agent:
                raise ValueError('Only the current task owner can update it')
            return {**current, **fields}

        return self.append(project, branch, update_owned)

    def active_task(self, project, branch):
        state = self.latest(self.branch_dir(project, branch))
        if not state or state['status'] != 'active':
            raise ValueError('Branch has no active task')
        return state

    def list(self, project, limit, offset):
        root = self.root(project)
        entries = [self.latest(directory) for directory in root.iterdir()] if root.is_dir() else []
        fields = ('id', 'branch', 'agent', 'status', 'summary', 'context_bytes', 'updated_at')
        previews = [{key: state[key] for key in fields} for state in entries if state is not None]
        previews.sort(key=lambda state: state['branch'])
        return {'project': project, **page(previews, limit, offset)}


def add_task_commands(commands, git_position, evidence_record):
    tasks = commands.add_parser('task', help='Manage agent assignments and branch checkpoints')
    sub = tasks.add_subparsers(dest='task_command', required=True)

    claim = branch_command(sub, 'claim', 'Claim an available project branch')
    claim.add_argument('--summary', required=True)
    add_allocation(claim, default=4096)
    claim.set_defaults(run=lambda a: registry(a).claim(a.project, a.branch, a.agent,
                                                       a.summary, a.context_bytes, a.resource))

    allocate = branch_command(sub, 'allocate', 'Replace a task’s manual resource allocation')
    add_allocation(allocate)
    allocate.set_defaults(run=lambda a: registry(a).update(a.project, a.branch, a.agent,
                                                           allocation(a.context_bytes, a.resource)))

    checkpoint = branch_command(sub, 'checkpoint', 'Save progress and a Git snapshot reference')
    checkpoint.add_argument('--evidence', required=True, help='Git evidence ID in this project')
    checkpoint.add_argument('--summary', required=True)
    checkpoint.add_argument('--next-step', required=True)

    def save_checkpoint(a):
        tasks = registry(a)
        evidence = evidence_record(tasks.store, a.project, a.evidence)
        if evidence['branch'] != a.branch:
            raise ValueError('Git evidence belongs to a different branch')
        return tasks.update(a.project, a.branch, a.agent, {'checkpoint': {
            'agent': a.agent,
            'evidence_id': a.evidence,
            'summary': bounded_text(a.summary, 'summary', 500),
            'next_step': bounded_text(a.next_step, 'next step', 500),
        }})

    checkpoint.set_defaults(run=save_checkpoint)

    resume = branch_command(sub, 'resume', 'Read a task and compare the checkout to its checkpoint',
                            write=False)
    resume.add_argument('--repo', help='Check live Git HEAD and branch without modifying the checkout')

    def resume_task(a):
        tasks = registry(a)
        state = tasks.active_task(a.project, a.branch)
        checkpoint = state.get('checkpoint')
        if a.repo:
            head, branch = git_position(a.repo)
            expected = (evidence_record(tasks.store, a.project, checkpoint['evidence_id'])['head']
                        if checkpoint else None)
            state['checkout'] = {
                'branch': branch, 'head': head,
                'branch_matches': branch == a.branch,
                'checkpoint_head_matches': head == expected if checkpoint else None,
            }
        return state

    resume.set_defaults(run=resume_task)

    transfer = branch_command(sub, 'transfer', 'Hand off an active task with its checkpoint')
    transfer.add_argument('--to', required=True)
    transfer.set_defaults(run=lambda a: registry(a).update(a.project, a.branch, a.agent,
                                                           {'agent': bounded_text(a.to, 'agent', 80)}))

    release = branch_command(sub, 'release', 'Release an owned branch for a new task')
    release.set_defaults(run=lambda a: registry(a).update(a.project, a.branch, a.agent,
                                                          {'status': 'released'}))

    listing = sub.add_parser('list', help='List the latest branch assignments')
    listing.add_argument('project')
    add_pagination(listing)
    listing.set_defaults(run=lambda a: registry(a).list(a.project, a.limit, a.offset))


def registry(args):
    return TaskRegistry(MemoryStore(args.store))


def branch_command(commands, name, help_text, write=True):
    command = commands.add_parser(name, help=help_text)
    command.add_argument('project')
    command.add_argument('branch')
    if write:
        command.add_argument('--agent', required=True, help='Current owner label, or new owner on claim')
    return command


def add_allocation(command, default=None):
    command.add_argument('--context-bytes', type=int, default=default, required=default is None,
                         help='Output byte ceiling for context packages loaded against this task')
    command.add_argument('--resource', action='append', default=[],
                         help='Manually assigned resource label. Repeat for additional labels.')
