"""Retained, reviewable checkouts of one GitHub repository directory."""
from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

import gupload
from gupload_github import GitHubRepo
from gupload_state import write_json

PREFIX = 'gupload-folder-'
MANIFEST = '.gupload-workspace.json'
FILES = 'files'
_SHA = re.compile(r'^[0-9a-f]{40}$')


def workspace_root():
    data_home = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share')
    return data_home / 'gupload' / 'workspaces'


def _digest(value):
    data = {key: item for key, item in value.items() if key != 'integrity'}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def _save_manifest(workspace, manifest):
    manifest['integrity'] = _digest(manifest)
    write_json(Path(workspace) / MANIFEST, manifest)


def _relative_path(path):
    if not isinstance(path, str) or not path or path.startswith('/') or '\\' in path:
        raise ValueError('Workspace contains an invalid path.')
    parts = path.split('/')
    if any(part in ('', '.', '..') or any(ord(char) < 32 or ord(char) == 127 for char in part) for part in parts):
        raise ValueError('Workspace contains an invalid path.')
    return path


def _root(cfg):
    prefix = cfg.get('repo_path_prefix', '').strip('/')
    return f'{prefix}/uploads' if prefix else 'uploads'


def _folder(cfg, folder):
    folder = _relative_path(folder)
    root = _root(cfg)
    if folder != root and not folder.startswith(root + '/'):
        raise ValueError('Folder must be inside the configured uploads tree.')
    return folder


def _destination(cfg):
    return {'owner': cfg.get('owner'), 'repo': cfg.get('repo'),
            'branch': cfg.get('branch', 'main'), 'repo_path_prefix': cfg.get('repo_path_prefix', '')}


def _workspace_path(workspace):
    path = Path(workspace)
    managed_root = workspace_root().resolve()
    if path.is_symlink() or path.resolve().parent != managed_root or not path.name.startswith(PREFIX):
        raise ValueError('Choose a Gupload folder workspace from the workspace list.')
    return path.resolve()


def load_workspace(workspace, cfg=None, *, allow_incomplete=False):
    workspace = _workspace_path(workspace)
    if (workspace / MANIFEST).is_symlink():
        raise ValueError('Workspace manifest cannot be a symlink.')
    with (workspace / MANIFEST).open(encoding='utf-8') as stream:
        manifest = json.load(stream)
    if not isinstance(manifest, dict) or manifest.get('version') != 1 or manifest.get('integrity') != _digest(manifest):
        raise ValueError('Workspace manifest is invalid or incomplete.')
    if not isinstance(manifest.get('complete', True), bool):
        raise ValueError('Workspace completion state is invalid.')
    if not manifest.get('complete', True) and not allow_incomplete:
        raise ValueError('Folder download is incomplete; resume it before reviewing a sync.')
    if cfg is not None and manifest.get('destination') != _destination(cfg):
        raise ValueError('Repository, branch, or uploads prefix changed since checkout.')
    destination = manifest.get('destination')
    if (not isinstance(destination, dict)
            or any(not isinstance(destination.get(key), str) or not destination[key] for key in ('owner', 'repo', 'branch'))
            or not isinstance(destination.get('repo_path_prefix', ''), str)):
        raise ValueError('Workspace destination is invalid.')
    _folder(destination, manifest.get('folder'))
    if not _SHA.fullmatch(str(manifest.get('head', ''))) or not _SHA.fullmatch(str(manifest.get('tree', ''))):
        raise ValueError('Workspace snapshot identity is invalid.')
    if not isinstance(manifest.get('files'), dict):
        raise ValueError('Workspace file list is invalid.')
    for path, entry in manifest['files'].items():
        _relative_path(path)
        if not isinstance(entry, dict) or not _SHA.fullmatch(str(entry.get('sha', ''))) or entry.get('mode') not in ('100644', '100755'):
            raise ValueError('Workspace file identity is invalid.')
    if (workspace / FILES).is_symlink() or not (workspace / FILES).is_dir():
        raise ValueError('Workspace files folder is missing or is a symlink.')
    return manifest


def _tree_entries(repo, tree_sha):
    entries = repo.git_tree(tree_sha)
    for entry in entries:
        name = _relative_path(entry.get('path'))
        if '/' in name:
            raise ValueError('GitHub returned an invalid tree entry.')
    return entries


def _find_tree(repo, root_tree, folder):
    tree = root_tree
    for part in folder.split('/'):
        entry = next((item for item in _tree_entries(repo, tree) if item.get('path') == part), None)
        if not entry or entry.get('type') != 'tree':
            raise ValueError(f'Remote folder no longer exists: {folder}')
        tree = entry['sha']
    return tree


def checkout_folder(cfg, folder, progress=None):
    """Download one directory at a single commit; incomplete checkouts cannot be synced."""
    folder = _folder(cfg, folder)
    repo = gupload.authenticated_repository(cfg)
    head = repo.branch_head()
    root_tree = repo.git_commit(head)['tree']['sha']
    selected = _find_tree(repo, root_tree, folder)
    files = {}

    def walk(tree, relative=''):
        for entry in _tree_entries(repo, tree):
            rel = f"{relative}/{entry['path']}".lstrip('/')
            _relative_path(rel)
            if entry.get('type') == 'tree':
                walk(entry['sha'], rel)
            elif entry.get('type') == 'blob' and entry.get('mode') in ('100644', '100755'):
                sha = entry.get('sha', '')
                if not _SHA.fullmatch(str(sha)):
                    raise ValueError('GitHub returned an invalid file identity.')
                files[rel] = {'sha': sha, 'mode': entry['mode']}
            else:
                raise ValueError(f'Unsupported symlink or submodule in selected folder: {rel}')

    walk(selected)
    managed_root = workspace_root()
    managed_root.mkdir(parents=True, exist_ok=True)
    workspace = Path(tempfile.mkdtemp(prefix=PREFIX, dir=managed_root))
    (workspace / FILES).mkdir()
    manifest = {'version': 1, 'destination': _destination(cfg), 'folder': folder,
                'head': head, 'tree': root_tree, 'files': files, 'complete': False}
    try:
        _save_manifest(workspace, manifest)
        resume_checkout(workspace, cfg, progress=progress, repo=repo)
    except (Exception, KeyboardInterrupt) as exc:
        raise RuntimeError(f'Folder checkout incomplete. Partial files retained at {workspace}: {exc}') from exc
    return workspace


def resume_checkout(workspace, cfg, *, progress=None, repo=None):
    """Continue an incomplete download without replacing existing local files."""
    workspace = _workspace_path(workspace)
    manifest = load_workspace(workspace, cfg, allow_incomplete=True)
    if manifest.get('complete', True):
        return workspace
    repo = repo or gupload.authenticated_repository(cfg)
    pinned = GitHubRepo({**cfg, 'branch': manifest['head']}, repo.token, request=repo.request)
    target = workspace / FILES
    max_bytes = int(float(cfg.get('download_max_mb', 512)) * 1024 * 1024)
    for relative, entry in sorted(manifest['files'].items()):
        parent = target
        parts = _relative_path(relative).split('/')
        for part in parts[:-1]:
            parent = parent / part
            if parent.is_symlink():
                raise ValueError(f'Symlink in local workspace: {relative}')
            parent.mkdir(exist_ok=True)
        local = parent / parts[-1]
        if local.is_symlink():
            raise ValueError(f'Symlink in local workspace: {relative}')
        if local.exists():
            if not local.is_file() or gupload.source_blob_sha(local) != entry['sha']:
                raise ValueError(f'Existing local file differs from the checkout snapshot: {relative}')
            continue
        if progress:
            progress(relative)
        pinned.download_file(manifest['folder'] + '/' + relative, local, max_bytes)
        if gupload.source_blob_sha(local) != entry['sha']:
            raise ValueError(f'Download did not match the selected snapshot: {relative}')
        local.chmod(0o755 if entry['mode'] == '100755' else 0o644)
    actual = _local_files(workspace)
    for relative, entry in manifest['files'].items():
        if relative not in actual or actual[relative]['sha'] != entry['sha']:
            raise ValueError(f'Local file changed during checkout: {relative}')
    manifest['complete'] = True
    _save_manifest(workspace, manifest)
    return workspace


def workspaces():
    return sorted((path for path in workspace_root().glob(PREFIX + '*')
                   if path.is_dir() and not path.is_symlink() and (path / MANIFEST).is_file()), key=lambda path: path.name)


def _local_files(workspace):
    root = workspace / FILES
    found = {}

    def fail_walk(error):
        raise error

    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail_walk):
        dirs.sort()
        names.sort()
        for name in dirs + names:
            path = Path(directory) / name
            if path.is_symlink():
                raise ValueError(f'Symlinks are not supported in folder workspaces: {path.relative_to(root)}')
        for name in names:
            path = Path(directory) / name
            if not path.is_file():
                raise ValueError(f'Unsupported local entry: {path.relative_to(root)}')
            relative = _relative_path(path.relative_to(root).as_posix())
            flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
            with os.fdopen(os.open(path, flags), 'rb') as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise ValueError(f'Unsupported local entry: {relative}')
                git_hash = hashlib.sha1(f'blob {before.st_size}\0'.encode())
                digest = hashlib.sha256()
                count = 0
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    count += len(chunk)
                    git_hash.update(chunk)
                    digest.update(chunk)
                after = os.fstat(stream.fileno())
                if count != before.st_size or after.st_size != before.st_size or after.st_mtime_ns != before.st_mtime_ns:
                    raise ValueError(f'Workspace file changed while reading: {relative}')
            found[relative] = {'sha': git_hash.hexdigest(), 'sha256': digest.hexdigest(),
                               'size': before.st_size, 'mode': '100755' if before.st_mode & 0o111 else '100644'}
    return found


def prepare_sync(workspace, cfg):
    """Compare the local folder to its complete checkout without contacting GitHub."""
    workspace = _workspace_path(workspace)
    manifest = load_workspace(workspace, cfg)
    local = _local_files(workspace)
    previous = manifest['files']
    changes = []
    known_blobs = {entry['sha'] for entry in previous.values()}
    limit = min(95.0, float(cfg.get('contents_max_mb', 95))) * 1024 * 1024
    for path in sorted(set(previous) | set(local)):
        before, after = previous.get(path), local.get(path)
        if before and after and before['sha'] == after['sha'] and before['mode'] == after['mode']:
            continue
        action = 'delete' if after is None else 'add' if before is None else 'update'
        if after:
            source = workspace / FILES / path
            reasons = gupload.source_sensitivity(source)
            if reasons:
                raise ValueError(f'Sensitive file blocked: {path} ({", ".join(reasons)})')
            if after['sha'] not in known_blobs and after['size'] > limit:
                raise ValueError(f'File exceeds the repository contents size limit: {path}')
        changes.append({'action': action, 'path': path, 'before': before, 'after': after})
    warnings = ([] if cfg.get('public_repo') is False else
                ['Repository visibility is not verified offline; synced files may be public.'])
    for change in changes:
        name = Path(change['path']).name
        if change['after'] is not None and (name == '.DS_Store' or name.startswith('._')):
            warnings.append(f"macOS metadata is included in this sync: {change['path']}")
    return {'workspace': str(workspace), 'destination': manifest['destination'], 'folder': manifest['folder'],
            'head': manifest['head'], 'tree': manifest['tree'], 'changes': changes, 'warnings': warnings}


def apply_sync(plan, cfg, progress=None):
    """Publish the reviewed changes in one Git commit with a non-force branch update."""
    workspace = _workspace_path(plan['workspace'])
    if prepare_sync(workspace, cfg) != plan:
        raise ValueError('Workspace changed after review; review the folder again.')
    if not plan['changes']:
        return None
    destination = plan['destination']
    repo = gupload.authenticated_repository(cfg, expect_repo=f"{destination['owner']}/{destination['repo']}",
                                            require_approval=True)
    if repo.branch_head() != plan['head']:
        raise ValueError('The remote branch changed since checkout; keep this workspace and check out the folder again.')
    manifest = load_workspace(workspace, cfg)
    known_blobs = {entry['sha'] for entry in manifest['files'].values()}
    entries = []
    for change in plan['changes']:
        relative = _relative_path(change['path'])
        target = plan['folder'] + '/' + relative
        after = change['after']
        if after is None:
            entries.append({'path': target, 'mode': change['before']['mode'], 'type': 'blob', 'sha': None})
            continue
        local = workspace / FILES / relative
        if local.is_symlink():
            raise ValueError(f'Workspace file became a symlink: {relative}')
        sha = after['sha']
        if sha not in known_blobs:
            flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
            with os.fdopen(os.open(local, flags), 'rb') as stream:
                data = stream.read(after['size'] + 1)
            if len(data) != after['size'] or hashlib.sha256(data).hexdigest() != after['sha256']:
                raise ValueError(f'Workspace file changed after review: {relative}')
            if progress:
                progress(relative)
            sha = repo.create_blob(base64.b64encode(data).decode('ascii'))
            if sha != after['sha']:
                raise RuntimeError(f'GitHub returned an unexpected blob identity: {relative}')
        elif local.stat().st_size != after['size'] or gupload.source_sha256(local) != after['sha256']:
            raise ValueError(f'Workspace file changed after review: {relative}')
        entries.append({'path': target, 'mode': after['mode'], 'type': 'blob', 'sha': sha})
    if prepare_sync(workspace, cfg) != plan:
        raise ValueError('Workspace changed during upload; no branch update was made.')
    tree = repo.create_tree(plan['tree'], entries)
    commit = repo.create_commit(f"Update {plan['folder']} via Gupload", tree, plan['head'])
    if repo.branch_head() != plan['head']:
        raise ValueError('The remote branch changed during upload; no branch update was made.')
    repo.update_branch(commit, plan['head'])
    manifest['head'], manifest['tree'] = commit, tree
    for change in plan['changes']:
        if change['after'] is None:
            manifest['files'].pop(change['path'], None)
        else:
            manifest['files'][change['path']] = {key: change['after'][key] for key in ('sha', 'mode')}
    try:
        _save_manifest(workspace, manifest)
    except OSError as exc:
        raise RuntimeError(f'Commit {commit} was published, but the workspace snapshot could not be saved: {exc}') from exc
    return commit


def remove_workspace(workspace):
    workspace = _workspace_path(workspace)
    load_workspace(workspace, allow_incomplete=True)
    shutil.rmtree(workspace)
