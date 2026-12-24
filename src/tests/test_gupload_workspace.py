import base64
import hashlib
from pathlib import Path

import pytest

import gupload
import gupload_workspace as workspace
import gupload_menu as menu


def blob(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


class OfflineGit:
    def __init__(self):
        self.head = '1' * 40
        self.root = '2' * 40
        self.uploads = '3' * 40
        self.artist = '4' * 40
        self.nested = '5' * 40
        self.token, self.request = 'offline', lambda *args, **kwargs: None
        self.files = {'uploads/artist/old.txt': b'original', 'uploads/artist/sub/note.txt': b'note'}
        self.trees = {
            self.root: [{'path': 'uploads', 'type': 'tree', 'sha': self.uploads}],
            self.uploads: [{'path': 'artist', 'type': 'tree', 'sha': self.artist}],
            self.artist: [{'path': 'old.txt', 'type': 'blob', 'mode': '100644', 'sha': blob(b'original')},
                          {'path': 'sub', 'type': 'tree', 'sha': self.nested}],
            self.nested: [{'path': 'note.txt', 'type': 'blob', 'mode': '100644', 'sha': blob(b'note')}],
        }
        self.blobs, self.tree_entries, self.updates = [], [], []

    def branch_head(self):
        return self.head

    def git_commit(self, sha):
        assert sha == self.head
        return {'tree': {'sha': self.root}}

    def git_tree(self, sha):
        return self.trees[sha]

    def download_file(self, path, destination, max_bytes):
        data = self.files[path]
        if len(data) > max_bytes:
            raise RuntimeError('download limit')
        Path(destination).write_bytes(data)

    def create_blob(self, encoded):
        data = base64.b64decode(encoded)
        self.blobs.append(data)
        return blob(data)

    def create_tree(self, base, entries):
        assert base == self.root
        self.tree_entries = entries
        return '6' * 40

    def create_commit(self, message, tree, parent):
        assert tree == '6' * 40 and parent == self.head
        return '7' * 40

    def update_branch(self, commit, expected_head):
        assert expected_head == self.head
        self.updates.append(commit)
        self.head = commit


@pytest.fixture
def setup_workspace(tmp_path, monkeypatch):
    repo = OfflineGit()
    cfg = {'owner': 'owner', 'repo': 'repo', 'branch': 'main', 'public_repo': False,
           'allowed_destinations': ['owner/repo']}
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path))
    monkeypatch.setattr(gupload, 'authenticated_repository', lambda *args, **kwargs: repo)
    monkeypatch.setattr(workspace, 'GitHubRepo', lambda *args, **kwargs: repo)
    return repo, cfg


def test_checkout_and_reviewed_sync_add_edit_move_and_remove(setup_workspace):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    files = path / workspace.FILES
    assert (files / 'old.txt').read_bytes() == b'original'
    assert (files / 'sub' / 'note.txt').read_bytes() == b'note'
    (files / 'old.txt').rename(files / 'renamed.txt')
    (files / 'sub' / 'note.txt').write_bytes(b'changed')
    (files / 'added.txt').write_bytes(b'added')
    plan = workspace.prepare_sync(path, cfg)
    assert [(change['action'], change['path']) for change in plan['changes']] == [
        ('add', 'added.txt'), ('delete', 'old.txt'), ('add', 'renamed.txt'), ('update', 'sub/note.txt')]
    assert workspace.apply_sync(plan, cfg) == '7' * 40
    assert repo.updates == ['7' * 40]
    assert next(item for item in repo.tree_entries if item['path'].endswith('/old.txt'))['sha'] is None
    assert set(repo.blobs) == {b'added', b'changed'}  # the move reuses the existing Git blob
    assert workspace.prepare_sync(path, cfg)['changes'] == []


def test_changed_remote_or_local_state_blocks_sync(setup_workspace):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / 'old.txt').write_bytes(b'edited')
    plan = workspace.prepare_sync(path, cfg)
    repo.head = '9' * 40
    with pytest.raises(ValueError, match='remote branch changed'):
        workspace.apply_sync(plan, cfg)
    assert not repo.blobs and not repo.updates
    repo.head = plan['head']
    (path / workspace.FILES / 'old.txt').write_bytes(b'changed after review')
    with pytest.raises(ValueError, match='changed after review'):
        workspace.apply_sync(plan, cfg)
    assert not repo.updates


def test_remote_move_during_blob_upload_does_not_update_branch(setup_workspace, monkeypatch):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / 'old.txt').write_bytes(b'edited')
    plan = workspace.prepare_sync(path, cfg)
    old_commit = repo.create_commit
    def commit_then_advance(*args):
        commit = old_commit(*args)
        repo.head = '8' * 40
        return commit
    monkeypatch.setattr(repo, 'create_commit', commit_then_advance)
    with pytest.raises(ValueError, match='remote branch changed during upload'):
        workspace.apply_sync(plan, cfg)
    assert not repo.updates


def test_incomplete_checkout_is_not_a_syncable_workspace(setup_workspace, monkeypatch, tmp_path):
    repo, cfg = setup_workspace
    original = repo.download_file
    calls = []
    def interrupted(path, *args):
        calls.append(path)
        if path.endswith('note.txt'):
            raise RuntimeError('offline')
        return original(path, *args)
    monkeypatch.setattr(repo, 'download_file', interrupted)
    with pytest.raises(RuntimeError, match='Partial files retained'):
        workspace.checkout_folder(cfg, 'uploads/artist')
    partial = next(workspace.workspace_root().glob(workspace.PREFIX + '*'))
    assert not workspace.load_workspace(partial, allow_incomplete=True)['complete']
    with pytest.raises(ValueError, match='incomplete'):
        workspace.prepare_sync(partial, cfg)
    assert workspace.workspaces() == [partial]
    calls.clear()
    def resume(path, *args):
        calls.append(path)
        return original(path, *args)
    monkeypatch.setattr(repo, 'download_file', resume)
    workspace.resume_checkout(partial, cfg)
    assert calls == ['uploads/artist/sub/note.txt']
    assert workspace.load_workspace(partial)['complete']
    assert workspace.prepare_sync(partial, cfg)['changes'] == []


def test_download_must_match_snapshot_blob(setup_workspace):
    repo, cfg = setup_workspace
    repo.files['uploads/artist/old.txt'] = b'not the snapshot'
    with pytest.raises(RuntimeError, match='did not match the selected snapshot'):
        workspace.checkout_folder(cfg, 'uploads/artist')
    assert not workspace.load_workspace(workspace.workspaces()[0], allow_incomplete=True)['complete']


def test_workspace_rejects_symlinks_sensitive_files_and_changed_destination(setup_workspace):
    _, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    files = path / workspace.FILES
    (files / 'link').symlink_to(files / 'old.txt')
    with pytest.raises(ValueError, match='Symlinks'):
        workspace.prepare_sync(path, cfg)
    (files / 'link').unlink()
    (files / '.env').write_text('secret')
    with pytest.raises(ValueError, match='Sensitive file'):
        workspace.prepare_sync(path, cfg)
    (files / '.env').unlink()
    with pytest.raises(ValueError, match='Repository, branch, or uploads prefix changed'):
        workspace.prepare_sync(path, {**cfg, 'branch': 'other'})


def test_review_flags_macos_metadata_without_silently_discarding_it(setup_workspace):
    _, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / '.DS_Store').write_bytes(b'metadata')
    plan = workspace.prepare_sync(path, cfg)
    assert any('macOS metadata' in warning for warning in plan['warnings'])
    assert any(item['path'] == '.DS_Store' and item['action'] == 'add' for item in plan['changes'])


def test_workspace_menu_does_not_sync_when_review_is_cancelled(setup_workspace, monkeypatch):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / 'old.txt').write_bytes(b'edited')
    monkeypatch.setattr(menu, '_config', lambda: cfg)
    choices = iter(['r', 'q'])
    monkeypatch.setattr(menu, 'choose', lambda *args, **kwargs: next(choices))
    monkeypatch.setattr(menu, 'confirm_exact', lambda prompt, plan: False)
    menu._folder_workspace_menu(path)
    assert not repo.blobs and not repo.updates


def test_workspace_menu_syncs_only_after_confirmation(setup_workspace, monkeypatch):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / 'old.txt').write_bytes(b'edited')
    monkeypatch.setattr(menu, '_config', lambda: cfg)
    choices = iter(['r', 'q'])
    monkeypatch.setattr(menu, 'choose', lambda *args, **kwargs: next(choices))
    reviewed = []
    monkeypatch.setattr(menu, 'confirm_exact', lambda prompt, plan: reviewed.append(plan) or True)
    menu._folder_workspace_menu(path)
    assert reviewed[0]['changes'][0]['action'] == 'update'
    assert repo.updates == ['7' * 40]


def test_workspace_menu_reloads_destination_after_review(setup_workspace, monkeypatch, capsys):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    (path / workspace.FILES / 'old.txt').write_bytes(b'edited')
    configurations = iter([cfg, {**cfg, 'branch': 'other'}])
    monkeypatch.setattr(menu, '_config', lambda: next(configurations))
    choices = iter(['r', 'q'])
    monkeypatch.setattr(menu, 'choose', lambda *args, **kwargs: next(choices))
    monkeypatch.setattr(menu, 'confirm_exact', lambda prompt, plan: True)
    menu._folder_workspace_menu(path)
    assert 'changed since checkout' in capsys.readouterr().err
    assert not repo.updates


def test_local_workspaces_remain_accessible_when_browse_is_offline(monkeypatch):
    monkeypatch.setattr(menu, '_config', lambda: {'owner':'owner','repo':'repo'})
    monkeypatch.setattr(gupload, 'list_remote', lambda *args: (_ for _ in ()).throw(RuntimeError('offline')))
    choices = iter(['w', 'q'])
    monkeypatch.setattr(menu, 'choose', lambda *args, **kwargs: next(choices))
    opened = []
    monkeypatch.setattr(menu, '_folder_workspaces_menu', lambda: opened.append(True))
    menu.remote_browse()
    assert opened == [True]


def test_edit_after_commit_creation_remains_visible_in_next_review(setup_workspace, monkeypatch):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    local = path / workspace.FILES / 'old.txt'
    local.write_bytes(b'reviewed edit')
    plan = workspace.prepare_sync(path, cfg)
    original = repo.create_commit
    def commit_then_edit(*args):
        commit = original(*args)
        local.write_bytes(b'later edit')
        return commit
    monkeypatch.setattr(repo, 'create_commit', commit_then_edit)
    workspace.apply_sync(plan, cfg)
    changes = workspace.prepare_sync(path, cfg)['changes']
    assert len(changes) == 1 and changes[0]['path'] == 'old.txt'


def test_remove_only_managed_workspace(setup_workspace, tmp_path):
    _, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    other = tmp_path / 'other'
    other.mkdir()
    with pytest.raises(ValueError, match='workspace list'):
        workspace.remove_workspace(other)
    workspace.remove_workspace(path)
    assert not path.exists() and other.exists()


def test_failed_branch_update_keeps_original_snapshot_and_local_edits(setup_workspace, monkeypatch):
    repo, cfg = setup_workspace
    path = workspace.checkout_folder(cfg, 'uploads/artist')
    local = path / workspace.FILES / 'old.txt'
    local.write_bytes(b'edited')
    plan = workspace.prepare_sync(path, cfg)
    monkeypatch.setattr(repo, 'update_branch', lambda *args: (_ for _ in ()).throw(RuntimeError('protected branch')))
    with pytest.raises(RuntimeError, match='protected branch'):
        workspace.apply_sync(plan, cfg)
    assert workspace.load_workspace(path)['head'] == plan['head']
    assert local.read_bytes() == b'edited'
    assert workspace.prepare_sync(path, cfg) == plan


def test_folder_checkout_and_review_through_real_terminal(tmp_path):
    import fcntl
    import json
    import os
    import pty
    import select
    import struct
    import subprocess
    import termios
    import time

    config = tmp_path / 'config' / 'gupload'
    config.mkdir(parents=True)
    (config / 'config.json').write_text(json.dumps({'owner':'owner','repo':'repo','branch':'main'}))
    receipt = tmp_path / 'receipt.json'
    scripts = Path(__file__).parents[1] / 'scripts'
    env = {**os.environ, 'XDG_CONFIG_HOME':str(tmp_path / 'config'), 'XDG_DATA_HOME':str(tmp_path / 'data'),
           'GUPLOAD_PLAIN':'1', 'GUPLOAD_ICONS':'ascii', 'TERM':'xterm-256color',
           'PYTHONPATH':str(scripts), 'GUPLOAD_FIXTURE_RECEIPT':str(receipt)}
    env.pop('COLUMNS', None)
    env.pop('LINES', None)
    child = r'''
import base64,hashlib,json,os
from pathlib import Path
import gupload,gupload_menu,gupload_workspace,gupload_platform
def blob(data):return hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
class Repo:
 token='offline';request=None
 def branch_head(self):return '1'*40
 def git_commit(self,sha):return {'tree':{'sha':'2'*40}}
 def git_tree(self,sha):
  return {'2'*40:[{'path':'uploads','type':'tree','sha':'3'*40}],
          '3'*40:[{'path':'artist','type':'tree','sha':'4'*40}],
          '4'*40:[{'path':'old.txt','type':'blob','mode':'100644','sha':blob(b'original')}]}[sha]
 def download_file(self,path,destination,max_bytes):Path(destination).write_bytes(b'original')
 def create_blob(self,encoded):return blob(base64.b64decode(encoded))
 def create_tree(self,base,entries):self.entries=entries;return '6'*40
 def create_commit(self,message,tree,parent):return '7'*40
 def update_branch(self,commit,expected_head):
  assert expected_head=='1'*40
  Path(os.environ['GUPLOAD_FIXTURE_RECEIPT']).write_text(json.dumps(self.entries))
repo=Repo()
gupload.authenticated_repository=lambda *args,**kwargs:repo
gupload_workspace.GitHubRepo=lambda *args,**kwargs:repo
gupload_platform.open_target=lambda *args,**kwargs:True
gupload.list_remote=lambda cfg,folder=None:{'items':[{'path':'uploads/artist','name':'artist','type':'dir'}] if not folder else []}
raise SystemExit(gupload_menu.main(['--menu']))
'''
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 100, 0, 0))
    process = subprocess.Popen(['python3', '-c', child], stdin=slave, stdout=slave, stderr=slave, env=env)
    os.close(slave)
    pending, captured = bytearray(), bytearray()
    def wait(marker):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if marker in pending:
                end = pending.index(marker) + len(marker)
                output = bytes(pending[:end])
                del pending[:end]
                return output
            if select.select([master], [], [], 0.1)[0]:
                try:
                    output = os.read(master, 65536)
                except OSError:
                    break
                if not output:
                    break
                pending.extend(output)
                captured.extend(output)
        raise AssertionError(f'Missing {marker!r}: {pending.decode(errors="replace")}')
    try:
        wait(b'\x1b[?25l'); os.write(master, b'2')
        wait(b'\x1b[?25l'); os.write(master, b'1')
        wait(b'\x1b[?25l'); os.write(master, b'c')
        workspace_screen = wait(b'\x1b[?25l')
        if b'REVIEW SYNC' not in workspace_screen:
            os.write(master, b'\r')
            workspace_screen = wait(b'\x1b[?25l')
        assert b'REVIEW SYNC' in workspace_screen
        files = next((tmp_path / 'data' / 'gupload' / 'workspaces').glob('gupload-folder-*')) / 'files'
        (files / 'old.txt').rename(files / 'renamed.txt')
        (files / 'new.txt').write_bytes(b'new')
        os.write(master, b'r')
        review = wait(b'EXECUTE (Enter cancels)')
        assert b'DELETE' in review and b'old.txt' in review and b'renamed.txt' in review
        assert not receipt.exists()
        os.write(master, b'EXECUTE\r')
        wait(b'\x1b[?25l')
        assert receipt.exists()
        changes = json.loads(receipt.read_text())
        assert {entry['path'] for entry in changes} == {
            'uploads/artist/old.txt','uploads/artist/renamed.txt','uploads/artist/new.txt'}
        assert next(entry for entry in changes if entry['path'].endswith('/old.txt'))['sha'] is None
        os.write(master, b'q'); wait(b'\x1b[?25l')
        os.write(master, b'q'); wait(b'\x1b[?25l')
        os.write(master, b'q'); wait(b'\x1b[?1049l')
        process.wait(timeout=5)
        assert process.returncode == 0 and b'Traceback' not in captured
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=3)
        os.close(master)
