import io
from pathlib import Path
import subprocess

import pytest
import gupload
import gupload_browse as browse
import gupload_github as github
import gupload_menu as menu
import gupload_platform as platform_adapter
from test_upload_transactions import OfflineRepository, blob_sha


@pytest.fixture
def remote(monkeypatch):
    repository = OfflineRepository()
    monkeypatch.setattr(gupload,'api_request',repository.request)
    monkeypatch.setattr(gupload,'get_token',lambda cfg:'offline-token')
    monkeypatch.setattr(platform_adapter,'clipboard_set',lambda text:True)
    return repository


@pytest.fixture
def cfg():
    return {'owner':'owner','repo':'repo','branch':'main','allowed_destinations':['owner/repo'],
            'public_repo':False, 'use_path_for_generic_names':False}


@pytest.mark.parametrize('path', ['uploads/notes.txt','uploads/documents/notes.txt','media/uploads/custom/notes.txt'])
def test_reviewed_update_preserves_exact_target_and_guards_remote_identity(tmp_path,remote,cfg,path):
    if path.startswith('media/'):
        cfg = {**cfg,'repo_path_prefix':'media'}
    remote.files[path] = b'old contents'
    edited = tmp_path / 'notes.txt'; edited.write_bytes(b'edited contents')
    plan = gupload.prepare_remote_update(edited,cfg,path,blob_sha(b'old contents'))
    assert plan['items'][0]['remote_path'] == path
    saved = tmp_path / 'review.json'; gupload.save_plan(plan,saved)
    result = gupload.apply_saved_plan(saved,cfg,expect_repo='owner/repo')
    assert result['items'][0]['status'] == 'succeeded'
    assert remote.files[path] == b'edited contents'


def test_remote_edit_conflict_retains_server_data_and_retry_guard(tmp_path,remote,cfg):
    path = 'uploads/documents/notes.txt'
    edited = tmp_path / 'notes.txt'; edited.write_bytes(b'edited contents')
    old_sha = blob_sha(b'old contents')
    plan = gupload.prepare_remote_update(edited,cfg,path,old_sha)
    remote.files[path] = b'someone else edited'
    result = gupload.execute_plan(plan,cfg)
    assert result['items'][0]['status'] == 'failed'
    assert 'changed or was removed' in result['items'][0]['error']
    assert remote.files[path] == b'someone else edited'
    retry = gupload.build_retry_plan(cfg)
    assert retry['items'][0]['expected_remote_sha'] == old_sha
    assert gupload.execute_plan(retry,cfg)['items'][0]['status'] == 'failed'
    del remote.files[path]
    assert gupload.execute_plan(gupload.prepare_remote_update(edited,cfg,path,old_sha),cfg)['items'][0]['status'] == 'failed'
    assert path not in remote.files


def test_update_rejects_missing_identity_wrong_tree_changed_destination_and_release(tmp_path,cfg):
    local = tmp_path / 'notes.txt'; local.write_bytes(b'edited')
    with pytest.raises(ValueError,match='identity'):
        gupload.prepare_remote_update(local,cfg,'uploads/documents/notes.txt',None)
    with pytest.raises(ValueError,match='uploads tree'):
        gupload.prepare_remote_update(local,cfg,'README.md','a'*40)
    with pytest.raises(ValueError,match='Destination changed'):
        browse.prepare_update(local,cfg,{**cfg,'repo':'elsewhere'},{'path':'uploads/a.txt','sha':'a'*40})
    with pytest.raises(ValueError,match='size'):
        gupload.prepare_remote_update(local,{**cfg,'contents_max_mb':0},'uploads/a.txt','a'*40)


def test_authenticated_download_streams_and_never_overwrites(tmp_path,monkeypatch):
    requests=[]
    def request(req):
        requests.append(req)
        return io.BytesIO(b'private content')
    monkeypatch.setattr(github.urllib.request,'urlopen',request)
    repo = github.GitHubRepo({'owner':'owner','repo':'repo','branch':'topic/one'},'test-token')
    target=tmp_path/'copy.txt'
    assert repo.download_file('uploads/音楽.txt',target,100) == target
    assert target.read_bytes() == b'private content'
    assert requests[0].get_header('Authorization') == 'Bearer test-token'
    assert requests[0].get_header('Accept') == 'application/vnd.github.raw+json'
    assert 'test-token' not in requests[0].full_url
    with pytest.raises(FileExistsError):
        repo.download_file('uploads/音楽.txt',target,100)
    assert target.read_bytes() == b'private content'
    with pytest.raises(RuntimeError,match='download_max_mb'):
        repo.download_file('uploads/large.bin',tmp_path/'large.bin',2)
    assert not (tmp_path/'large.bin').exists()


def test_browser_urls_and_chrome_popup_are_argument_safe(monkeypatch):
    cfg={'owner':'owner','repo':'repo','branch':'topic/name'}
    url=github.GitHubRepo(cfg,'').web_url("uploads/Artist's 音楽.txt")
    assert url == 'https://github.com/owner/repo/blob/topic%2Fname/uploads/Artist%27s%20%E9%9F%B3%E6%A5%BD.txt'
    commands=[]
    monkeypatch.setattr(platform_adapter.platform,'system',lambda:'Darwin')
    monkeypatch.setattr(Path,'is_dir',lambda path:True)
    monkeypatch.setattr(platform_adapter.subprocess,'run',lambda argv,**kwargs: commands.append(argv) or subprocess.CompletedProcess(argv,0))
    assert platform_adapter.open_target(url,app_window=True)
    assert commands == [['open','-na','Google Chrome','--args','--app='+url]]
    assert platform_adapter.open_target('/tmp/file with spaces.txt')
    assert commands[-1] == ['open','--','/tmp/file with spaces.txt']


def test_remote_file_menu_browser_actions_do_not_download_or_execute(monkeypatch,cfg):
    choices=iter(['g','p','c','q'])
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    monkeypatch.setattr(gupload,'download_remote',lambda *args:pytest.fail('browser action downloaded file'))
    monkeypatch.setattr(gupload,'execute_plan',lambda *args:pytest.fail('browser action executed upload'))
    opened=[]
    monkeypatch.setattr(platform_adapter,'open_target',lambda url,**kwargs:opened.append((url,kwargs)) or True)
    monkeypatch.setattr(platform_adapter,'clipboard_set',lambda text:True)
    menu._remote_file_menu(cfg,{'path':'uploads/documents/notes.txt','sha':'a'*40})
    assert [options['app_window'] for _,options in opened] == [False,True]


def test_view_keeps_downloaded_copy_for_external_app(tmp_path,monkeypatch,cfg):
    choices=iter(['v','q']); local=tmp_path/'copy.txt'
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    def checkout(*args):local.write_bytes(b'view copy');return local
    monkeypatch.setattr(browse,'checkout',checkout)
    monkeypatch.setattr(platform_adapter,'open_target',lambda target:True)
    monkeypatch.setattr(menu,'_form_view',lambda lines:None)
    menu._remote_file_menu(cfg,{'path':'uploads/copy.txt','sha':'a'*40})
    assert local.read_bytes() == b'view copy'


def test_edit_builds_exact_update_plan_and_still_requires_confirmation(tmp_path,monkeypatch,cfg):
    choices=iter(['e','r']); local=tmp_path/'notes.txt'; local.write_bytes(b'original')
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    monkeypatch.setattr(menu,'_config',lambda:cfg)
    monkeypatch.setattr(browse,'checkout',lambda *args:local)
    monkeypatch.setattr(browse,'open_editor',lambda path:path.write_bytes(b'edited'))
    plans=[]
    monkeypatch.setattr(menu,'_plan_and_execute',lambda inputs,**kwargs:plans.append(kwargs['prepared_plan']))
    menu._remote_file_menu(cfg,{'path':'uploads/documents/notes.txt','sha':blob_sha(b'original')})
    assert plans[0]['items'][0]['remote_path'] == 'uploads/documents/notes.txt'
    assert plans[0]['items'][0]['collision'] == 'update'
    assert plans[0]['items'][0]['expected_remote_sha'] == blob_sha(b'original')
    assert local.read_bytes() == b'edited'


def test_text_preview_escapes_terminal_controls_and_rejects_binary(tmp_path):
    text=tmp_path/'script.sh'; text.write_bytes(b'#!/bin/sh\n\x1b]52;bad\x07\n')
    lines=browse.preview_lines(text)
    assert lines[0] == '#!/bin/sh'
    assert '\x1b' not in '\n'.join(lines)
    assert r'\x1b' in lines[1]
    binary=tmp_path/'program'; binary.write_bytes(b'ELF\0fixture')
    assert browse.preview_lines(binary) is None


def test_browse_selects_files_and_up_returns_to_original_root(monkeypatch,cfg):
    choices=iter(['1','1','u','q']); folders=[]; selected=[]
    monkeypatch.setattr(menu,'_config',lambda:cfg)
    def listing(cfg,folder):
        folders.append(folder)
        return {'items':[{'name':'notes.txt','path':'uploads/folder/notes.txt','type':'file'}] if folder else
                        [{'name':'folder','path':'uploads/folder','type':'dir'}]}
    monkeypatch.setattr(gupload,'list_remote',listing)
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    monkeypatch.setattr(menu,'_remote_file_menu',lambda cfg,item:selected.append(item['path']))
    menu.remote_browse()
    assert folders == [None,'uploads/folder','uploads/folder',None]
    assert selected == ['uploads/folder/notes.txt']


def test_edit_cancel_uses_real_review_without_credentials(tmp_path,monkeypatch,cfg):
    choices=iter(['e','r']); local=tmp_path/'notes.txt'; local.write_bytes(b'original')
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    monkeypatch.setattr(menu,'_config',lambda:cfg)
    monkeypatch.setattr(browse,'checkout',lambda *args:local)
    monkeypatch.setattr(browse,'open_editor',lambda path:path.write_bytes(b'edited'))
    monkeypatch.setattr(menu,'confirm_exact',lambda *args:False)
    monkeypatch.setattr(gupload,'get_token',lambda cfg:pytest.fail('cancelled edit retrieved credentials'))
    menu._remote_file_menu(cfg,{'path':'uploads/documents/notes.txt','sha':blob_sha(b'original')})
    assert menu._LAST_PLAN['items'][0]['collision'] == 'update'
    assert menu._LAST_PLAN['items'][0]['expected_remote_sha'] == blob_sha(b'original')
    assert gupload.read_history() == []
    assert local.read_bytes() == b'edited'


def test_edit_autosave_at_upload_boundary_cannot_publish_unreviewed_bytes(tmp_path,remote,cfg,monkeypatch):
    path='uploads/documents/notes.txt'; remote.files[path]=b'old'
    local=tmp_path/'notes.txt'; local.write_bytes(b'reviewed')
    plan=gupload.prepare_remote_update(local,cfg,path,blob_sha(b'old'))
    resolve=gupload._collision_target
    def resolve_then_autosave(*args):
        result=resolve(*args)
        local.write_bytes(b'changed!')
        return result
    monkeypatch.setattr(gupload,'_collision_target',resolve_then_autosave)
    result=gupload.execute_plan(plan,cfg)
    assert result['items'][0]['status'] == 'failed'
    assert 'SHA-256 changed' in result['items'][0]['error']
    assert remote.files[path] == b'old'


def test_default_macos_editor_opens_textedit_without_executing_file(tmp_path,monkeypatch):
    monkeypatch.delenv('VISUAL',raising=False)
    monkeypatch.delenv('EDITOR',raising=False)
    monkeypatch.setattr(platform_adapter.platform,'system',lambda:'Darwin')
    commands=[]
    monkeypatch.setattr(browse.subprocess,'run',lambda command,**kwargs:commands.append(command) or subprocess.CompletedProcess(command,0))
    script=tmp_path/'untrusted.command'; script.write_text('echo not executed')
    browse.open_editor(script)
    assert commands == [['open','-a','TextEdit','--',str(script)]]
