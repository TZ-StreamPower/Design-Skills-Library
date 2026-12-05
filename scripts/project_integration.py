"""Read-only Git snapshots and explicit, bounded context packages."""

import json
import os
import subprocess
from pathlib import Path

from development_memory import (
    INDEX_KINDS, MemoryStore, add_pagination, bounded_text, newest_first, page, read_json,
)
from task_registry import TaskRegistry, add_task_commands, validate_context_budget


def git(repo, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    result = subprocess.run(
        ['git', '--no-optional-locks', '-c', 'core.fsmonitor=false', '-C', str(repo), *args],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
    )
    if result.returncode:
        raise ValueError(f'Git {args[0]} failed for the selected checkout or revision')
    return result.stdout


def git_position(repo):
    repo = Path(repo).expanduser().resolve()
    if git(repo, 'rev-parse', '--is-inside-work-tree').strip() != b'true':
        raise ValueError('Select a Git working tree')
    head = git(repo, 'rev-parse', '--verify', 'HEAD').decode('ascii').strip()
    ref = git(repo, 'rev-parse', '--symbolic-full-name', 'HEAD').decode('utf-8').strip()
    branch = ref[len('refs/heads/'):] if ref.startswith('refs/heads/') else None
    return head, branch


def capture(store, project, repo, agent, base=None, detail_limit=0):
    store.record_dir(project)
    if not 0 <= detail_limit <= 25 or (detail_limit and base is None):
        raise ValueError('Detail limit must be 0 to 25 and nonzero values require a base')
    repo = Path(repo).expanduser().resolve()
    head, branch = git_position(repo)
    status = git(repo, 'status', '--porcelain=v1', '-z', '--no-renames',
                 '--untracked-files=normal', '--ignore-submodules=all')
    evidence = {
        'branch': branch,
        'head': head,
        'working_tree_entries': status.count(b'\0'),
    }
    if base is not None:
        commit = git(repo, 'rev-parse', '--verify', '--end-of-options', base + '^{commit}')
        base_sha = commit.decode('ascii').strip()
        common = git(repo, 'merge-base', base_sha, head).decode('ascii').strip()
        behind, ahead = map(int, git(repo, 'rev-list', '--left-right', '--count',
                                    f'{base_sha}...{head}').split())
        changed = git(repo, 'diff', '--no-ext-diff', '--no-textconv', '--name-only',
                      '-z', common, head, '--')
        evidence.update(base=base_sha, merge_base=common, ahead=ahead, behind=behind,
                        committed_paths_changed=changed.count(b'\0'))
        if detail_limit:
            paths = changed.split(b'\0')[:-1]
            evidence['path_sample'] = [path.decode('utf-8', errors='backslashreplace')
                                       for path in paths[:detail_limit]]
            commits = git(repo, 'rev-list', f'--max-count={detail_limit}', f'{common}..{head}')
            evidence['commit_sample'] = commits.decode('ascii').splitlines()
    if git_position(repo) != (head, branch):
        raise ValueError('Git HEAD changed during capture. Retry with a stable checkout.')
    return store.append_record(project, 'git-evidence', agent, {
        'summary': f'Git snapshot at {head[:12]}',
        'tags': ['git'],
        'git_evidence': evidence,
    })


def evidence_record(store, project, record_id):
    evidence = store.load(project, record_id)
    if evidence['kind'] != 'git-evidence':
        raise ValueError('Expected a Git evidence record from memory capture')
    return evidence['git_evidence']


def review_draft(store, project, record_id, agent, text):
    evidence = evidence_record(store, project, record_id)
    if not isinstance(text, dict) or text.keys() - {'agent_summary', 'human_feedback'}:
        raise ValueError('Review draft JSON accepts agent_summary and human_feedback')
    notes = {}
    if 'agent_summary' in text:
        notes['agent_summary'] = bounded_text(text['agent_summary'], 'agent_summary', 4000)
    if 'human_feedback' in text:
        feedback = text['human_feedback']
        if not isinstance(feedback, list) or len(feedback) > 20:
            raise ValueError('human_feedback accepts a list of up to 20 strings')
        notes['human_feedback'] = [bounded_text(item, 'human_feedback item', 1000) for item in feedback]
    return store.append_record(project, 'review-draft', agent, {
        'summary': f'Review draft for Git snapshot at {evidence["head"][:12]}',
        'tags': ['review-draft'],
        'evidence_id': record_id,
        **notes,
    })


def search_projects(store, query, projects, kind, limit, offset):
    if not query.strip():
        raise ValueError('Search query must contain at least one term')
    if projects is None:
        projects = [read_json(path)['id'] for path in store.project_paths()]
    previews = []
    for project in dict.fromkeys(projects):
        previews.extend({'project': project, **entry}
                        for entry in store.record_previews(project, kind, query))
    return page(newest_first(previews), limit, offset)


def compact_json(value):
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'))


def context_package(store, refs, maximum):
    validate_context_budget(maximum)
    if len(refs) > 50:
        raise ValueError('Select at most 50 record references')
    refs = list(dict.fromkeys(refs))
    output = {'records': [], 'omitted': len(refs)}
    for ref in refs:
        project, slash, record_id = ref.partition('/')
        if not slash:
            raise ValueError('Use PROJECT/RECORD_ID for each selected record')
        record = store.load(project, record_id)
        proposed = {'records': [*output['records'], record], 'omitted': output['omitted'] - 1}
        if len(compact_json(proposed)) + len(os.linesep) <= maximum:
            output = proposed
    return output


def run_context(args):
    store = MemoryStore(args.store)
    maximum = args.max_bytes
    if args.task:
        allocation = TaskRegistry(store).active_task(*args.task)['context_bytes']
        maximum = min(maximum, allocation) if maximum is not None else allocation
    return context_package(store, args.record, maximum if maximum is not None else 4096)


def add_commands(sub):
    snapshot = sub.add_parser('capture', help='Record verified local Git metadata')
    snapshot.add_argument('project')
    snapshot.add_argument('--repo', required=True, help='Local Git working tree')
    snapshot.add_argument('--agent', required=True)
    snapshot.add_argument('--base', help='Optional comparison ref or commit')
    snapshot.add_argument('--detail-limit', type=int, default=0,
                          help='Include up to this many changed paths and commit IDs (0–25)')
    snapshot.set_defaults(run=lambda a: capture(MemoryStore(a.store), a.project, a.repo,
                                                a.agent, a.base, a.detail_limit))

    draft = sub.add_parser('review-draft', help='Save a private draft linked to a Git snapshot')
    draft.add_argument('project')
    draft.add_argument('evidence_id')
    draft.add_argument('--agent', required=True)
    draft.add_argument('--file', type=Path, help='Optional JSON with agent summary and attributed human feedback')
    draft.set_defaults(run=lambda a: review_draft(MemoryStore(a.store), a.project, a.evidence_id,
                                                a.agent, read_json(a.file) if a.file else {}))

    search = sub.add_parser('search-projects', help='Search previews in explicitly selected projects')
    search.add_argument('query')
    scope = search.add_mutually_exclusive_group(required=True)
    scope.add_argument('--project', action='append', help='Repeat to select multiple projects')
    scope.add_argument('--all-projects', action='store_true')
    search.add_argument('--kind', choices=INDEX_KINDS)
    add_pagination(search)
    search.set_defaults(run=lambda a: search_projects(MemoryStore(a.store), a.query, a.project,
                                                      a.kind, a.limit, a.offset))

    context = sub.add_parser('context', help='Load selected records within an output byte budget')
    context.add_argument('--record', action='append', required=True, metavar='PROJECT/RECORD_ID')
    context.add_argument('--task', nargs=2, metavar=('PROJECT', 'BRANCH'), help='Apply a task allocation')
    context.add_argument('--max-bytes', type=int, help='Maximum output bytes, default 4096 without a task')
    context.set_defaults(run=run_context, compact_output=True)

    add_task_commands(sub, git_position, evidence_record)
