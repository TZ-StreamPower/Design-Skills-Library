"""A filesystem-backed project registry and append-only development record store."""

import json
import os
import re
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path


PROJECT_ID = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}')
RECORD_ID = re.compile(r'[a-f0-9]{32}')
KINDS = ('review', 'decision', 'handoff')
INDEX_KINDS = (*KINDS, 'git-evidence', 'review-draft')
LIST_FIELDS = (
    'feedback', 'rejected_alternatives', 'lessons', 'verification', 'next_steps',
)
PREVIEW_FIELDS = ('id', 'kind', 'created_at', 'agent', 'summary', 'tags')


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'Invalid JSON in {path}') from exc


def create_json(path, value):
    """Publish complete JSON atomically without replacing an existing entry."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    encoded = (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    fd, temp = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(encoded)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path)
    finally:
        os.unlink(temp)


def bounded_text(value, field, maximum):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > maximum:
        raise ValueError(f'{field} must contain 1 to {maximum} characters')
    return value.strip()


def record_payload(payload):
    allowed = {'summary', 'details', 'tags', *LIST_FIELDS}
    if not isinstance(payload, dict) or payload.keys() - allowed:
        raise ValueError('Record JSON must be an object with fields: ' + ', '.join(sorted(allowed)))
    result = {'summary': bounded_text(payload.get('summary'), 'summary', 240)}
    if 'details' in payload:
        if not isinstance(payload['details'], str):
            raise ValueError('details must be a string')
        result['details'] = payload['details'].strip()
    for field in ('tags', *LIST_FIELDS):
        values = payload.get(field, [])
        if not isinstance(values, list) or any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f'{field} must be a list of non-empty strings')
        if field == 'tags' and (len(values) > 8 or any(len(value.strip()) > 32 for value in values)):
            raise ValueError('tags accepts up to 8 values of at most 32 characters each')
        if values or field == 'tags':
            result[field] = [value.strip() for value in values]
    return result


def page(items, limit, offset):
    if limit < 1 or limit > 50 or offset < 0:
        raise ValueError('limit must be between 1 and 50 and offset must be non-negative')
    end = offset + limit
    return {'total': len(items), 'next_offset': end if end < len(items) else None,
            'items': items[offset:end]}


def newest_first(previews):
    return sorted(previews, key=lambda entry: (entry['created_at'], entry['id']), reverse=True)


class MemoryStore:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()

    def project_path(self, project):
        if not PROJECT_ID.fullmatch(project):
            raise ValueError('Project ID must be 1 to 63 lowercase letters, digits, hyphens or underscores, starting with a letter or digit')
        return self.root / 'projects' / ('project-' + project) / 'project.json'

    def register(self, project, name, description='', location=''):
        path = self.project_path(project)
        entry = {'id': project, 'name': bounded_text(name, 'name', 100),
                 'description': bounded_text(description, 'description', 240) if description else ''}
        if location:
            entry['location'] = bounded_text(location, 'location', 300)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        (self.root / 'projects').mkdir(mode=0o700, exist_ok=True)
        try:
            create_json(path, entry)
        except FileExistsError as exc:
            raise ValueError(f'Project already registered: {project}') from exc
        return entry

    def projects(self, limit=10, offset=0):
        paths = self.project_paths()
        result = page(paths, limit, offset)
        result['items'] = [read_json(path) for path in result['items']]
        return result

    def project_paths(self):
        return sorted((self.root / 'projects').glob('project-*/project.json'))

    def record_dir(self, project):
        path = self.project_path(project)
        if not path.is_file():
            raise ValueError(f'Unknown project: {project}')
        return path.parent / 'records'

    def record(self, project, kind, agent, payload):
        if kind not in KINDS:
            raise ValueError(f'Unknown record kind: {kind}')
        return self.append_record(project, kind, agent, record_payload(payload))

    def append_record(self, project, kind, agent, fields):
        directory = self.record_dir(project)
        entry = {
            'id': uuid.uuid4().hex,
            'project': project,
            'kind': kind,
            'created_at': datetime.now(timezone.utc).isoformat(timespec='microseconds'),
            'agent': bounded_text(agent, 'agent', 80),
            **fields,
        }
        create_json(directory / (entry['id'] + '.json'), entry)
        return {field: entry[field] for field in PREVIEW_FIELDS}

    def index(self, project, kind=None, query=None, limit=10, offset=0):
        previews = self.record_previews(project, kind, query)
        return {'project': project, **page(newest_first(previews), limit, offset)}

    def record_previews(self, project, kind=None, query=None):
        directory = self.record_dir(project)
        terms = query.casefold().split() if query is not None else []
        if query is not None and not terms:
            raise ValueError('Search query must contain at least one term')
        previews = []
        for path in directory.glob('*.json'):
            entry = read_json(path)
            if kind and entry['kind'] != kind:
                continue
            if terms:
                searchable = [entry[field] for field in ('summary', 'agent', 'kind')]
                searchable.extend(entry.get(field, '') for field in ('details', 'agent_summary'))
                for field in ('tags', 'human_feedback', *LIST_FIELDS):
                    searchable.extend(entry.get(field, []))
                evidence = entry.get('git_evidence', {})
                searchable.extend(evidence.get(field) or '' for field in ('branch', 'head', 'base'))
                haystack = '\n'.join(searchable).casefold()
                if any(term not in haystack for term in terms):
                    continue
            previews.append({field: entry[field] for field in PREVIEW_FIELDS})
        return previews

    def load(self, project, record_id):
        if not RECORD_ID.fullmatch(record_id):
            raise ValueError('Record ID must be 32 lowercase hexadecimal characters')
        path = self.record_dir(project) / (record_id + '.json')
        try:
            return read_json(path)
        except FileNotFoundError as exc:
            raise ValueError(f'Unknown record {record_id} in project {project}') from exc


def add_commands(commands, default_store):
    memory = commands.add_parser('memory', help='Manage private project development records')
    memory.add_argument('--store', default=os.environ.get('DSL_MEMORY_ROOT') or default_store,
                        help='Store directory, defaults to DSL_MEMORY_ROOT or the library’s .dsl-memory')
    sub = memory.add_subparsers(dest='memory_command', required=True)

    register = sub.add_parser('register', help='Register a project in this store')
    register.add_argument('project')
    register.add_argument('--name', required=True)
    register.add_argument('--description', default='')
    register.add_argument('--location', default='', help='Repository URL or other project location')
    register.set_defaults(run=lambda a: MemoryStore(a.store).register(a.project, a.name, a.description, a.location))

    projects = sub.add_parser('projects', help='List registered projects')
    add_pagination(projects)
    projects.set_defaults(run=lambda a: MemoryStore(a.store).projects(a.limit, a.offset))

    record = sub.add_parser('record', help='Append a review, decision or handoff as JSON')
    record.add_argument('project')
    record.add_argument('kind', choices=KINDS)
    record.add_argument('--agent', required=True)
    record.add_argument('--file', required=True, help='JSON input file, or - for stdin')
    record.set_defaults(run=record_command)

    index = sub.add_parser('index', help='List compact record previews, newest first')
    index.add_argument('project')
    index.add_argument('--kind', choices=INDEX_KINDS)
    add_pagination(index)
    index.set_defaults(run=lambda a: MemoryStore(a.store).index(a.project, a.kind, limit=a.limit, offset=a.offset))

    search = sub.add_parser('search', help='Find record previews matching all query terms')
    search.add_argument('project')
    search.add_argument('query')
    search.add_argument('--kind', choices=INDEX_KINDS)
    add_pagination(search)
    search.set_defaults(run=lambda a: MemoryStore(a.store).index(a.project, a.kind, a.query, a.limit, a.offset))

    load = sub.add_parser('load', help='Load one full record using an ID from index or search')
    load.add_argument('project')
    load.add_argument('record_id')
    load.set_defaults(run=lambda a: MemoryStore(a.store).load(a.project, a.record_id))
    return sub


def add_pagination(parser):
    parser.add_argument('--limit', type=int, default=10, help='Results per page (1–50, default 10)')
    parser.add_argument('--offset', type=int, default=0, help='Start at this result offset')


def record_command(args):
    payload = json.load(sys.stdin.buffer) if args.file == '-' else read_json(Path(args.file))
    return MemoryStore(args.store).record(args.project, args.kind, args.agent, payload)
