import io
import json
from pathlib import Path
import subprocess
import urllib.error

import pytest
import gupload_github as github


def test_contents_and_release_names_encode_slashes_and_unicode():
    calls = []
    def request(method, url, token, **kwargs):
        calls.append((method, url, token, kwargs))
        return {'id': 42, 'browser_download_url': 'https://example.invalid/download'}
    repo = github.GitHubRepo({'owner': 'owner', 'repo': 'repo', 'branch': 'topic/音楽'}, 'offline', request)
    repo.contents("uploads/O'Brien & 音楽/cover.png")
    assert calls[0][1].endswith('/contents/uploads/O%27Brien%20%26%20%E9%9F%B3%E6%A5%BD/cover.png?ref=topic%2F%E9%9F%B3%E6%A5%BD')
    repo.upload_asset('https://example.invalid/upload{?name,label}', '/fixture.zip', 'A/B & 音楽.zip', 'application/zip')
    assert calls[1][1].endswith('?name=A%2FB%20%26%20%E9%9F%B3%E6%A5%BD.zip')
    assert calls[1][3]['data'] == Path('/fixture.zip')


def test_only_typed_404_is_absent_and_release_lookup_paginates():
    calls = []
    def request(method, url, token, **kwargs):
        calls.append(url)
        if '/tags/' in url or '/contents/' in url:
            raise github.GitHubError(method, url, 404)
        if url.endswith('&page=1'):
            return [{'tag_name': 'other'}] * 100
        return [{'tag_name': 'wanted', 'id': 7}]
    repo = github.GitHubRepo({'owner': 'o', 'repo': 'r', 'release_tag': 'wanted'}, 'offline', request)
    assert repo.contents('missing', missing_ok=True) is None
    assert repo.find_release()['id'] == 7
    assert calls[-1].endswith('page=2')
    def forbidden(method, url, token, **kwargs):
        raise github.GitHubError(method, url, 403)
    repo.request = forbidden
    with pytest.raises(github.GitHubError) as error:
        repo.contents('missing', missing_ok=True)
    assert error.value.status == 403
    with pytest.raises(github.GitHubError):
        repo.find_release()


def test_git_folder_sync_uses_non_force_branch_update():
    calls = []
    def request(method, url, token, **kwargs):
        calls.append((method, url, kwargs.get('data')))
        if '/git/ref/heads/' in url:
            return {'object': {'sha': 'a' * 40}}
        if method == 'GET' and '/git/trees/' in url:
            return {'tree': [], 'truncated': False}
        if url.endswith('/repos/o/r'):
            return {'node_id': 'fixture-repository'}
        if url == 'https://api.github.com/graphql':
            return {'data': {'updateRefs': {'clientMutationId': None}}}
        return {'sha': 'b' * 40}
    repo = github.GitHubRepo({'owner': 'o', 'repo': 'r', 'branch': 'topic/音楽'}, 'offline', request)
    assert repo.branch_head() == 'a' * 40
    assert calls[-1][1].endswith('/git/ref/heads/topic/%E9%9F%B3%E6%A5%BD')
    repo.create_tree('a' * 40, [{'path': 'uploads/a.txt', 'mode': '100644', 'type': 'blob', 'sha': None}])
    assert calls[-1][2]['tree'][0]['sha'] is None
    repo.update_branch('b' * 40, 'a' * 40)
    assert calls[-1][0:2] == ('POST', 'https://api.github.com/graphql')
    update = calls[-1][2]['variables']['input']
    assert update['repositoryId'] == 'fixture-repository'
    assert update['refUpdates'] == [{'name': 'refs/heads/topic/音楽', 'beforeOid': 'a' * 40,
                                     'afterOid': 'b' * 40, 'force': False}]


def test_graphql_branch_conflict_is_reported():
    def request(method, url, token, **kwargs):
        if url.endswith('/repos/o/r'):
            return {'node_id': 'fixture-repository'}
        return {'errors': [{'message': 'Reference changed'}], 'data': {'updateRefs': None}}
    repo = github.GitHubRepo({'owner':'o', 'repo':'r', 'branch':'main'}, 'offline', request)
    with pytest.raises(RuntimeError, match='Reference changed'):
        repo.update_branch('b' * 40, 'a' * 40)


def test_json_http_adapter_headers_body_empty_response_and_status(monkeypatch):
    calls = []
    def urlopen(request):
        calls.append(request)
        return io.BytesIO(b'{"id":1}')
    monkeypatch.setattr(github.urllib.request, 'urlopen', urlopen)
    assert github.api_request('POST', 'https://example.invalid', 'fixture', data={'name':'x'}) == {'id':1}
    request = calls[0]
    assert json.loads(request.data) == {'name':'x'}
    assert request.get_header('Authorization') == 'Bearer fixture'
    assert request.get_header('X-github-api-version') == '2022-11-28'
    monkeypatch.setattr(github.urllib.request, 'urlopen', lambda request: io.BytesIO(b''))
    assert github.api_request('DELETE', 'https://example.invalid', 'fixture') is None
    def fail(request):
        raise urllib.error.HTTPError(request.full_url, 403, 'Forbidden', {}, io.BytesIO(b'denied'))
    monkeypatch.setattr(github.urllib.request, 'urlopen', fail)
    with pytest.raises(github.GitHubError) as error:
        github.api_request('GET', 'https://example.invalid', 'fixture')
    assert error.value.status == 403


def test_binary_http_adapter_streams_file_and_redacts_failed_command(tmp_path, monkeypatch):
    source = tmp_path / 'large asset.zip'; source.write_bytes(b'fixture')
    commands = []
    def upload(command):
        commands.append(command)
        return b'{"id":9}'
    monkeypatch.setattr(github.subprocess, 'check_output', upload)
    assert github.api_request('POST', 'https://example.invalid', 'fixture-secret', data=source,
                              headers={'Content-Type':'application/zip'}) == {'id':9}
    command = commands[0]
    assert command[command.index('--data-binary')+1] == '@'+str(source)
    assert 'X-GitHub-Api-Version: 2022-11-28' in command
    assert 'Content-Type: application/zip' in command
    def fail(command):
        raise subprocess.CalledProcessError(22, command)
    monkeypatch.setattr(github.subprocess, 'check_output', fail)
    with pytest.raises(RuntimeError) as error:
        github.api_request('POST', 'https://example.invalid', 'fixture-secret', data=source)
    assert 'fixture-secret' not in str(error.value)
