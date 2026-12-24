"""GitHub repository operations and the replaceable HTTP transport."""
import json
from pathlib import Path
import subprocess
import urllib.error
import urllib.parse
import urllib.request


class GitHubError(RuntimeError):
    def __init__(self, method, url, status, message=''):
        self.status = status
        super().__init__(f"{method} {url} -> {status}\n{message}")


def api_request(method, url, token, data=None, headers=None, output_path=None, max_bytes=None):
    """JSON requests use urllib; binary files stream through curl, never base64."""
    request_headers = {
        'Accept': 'application/vnd.github+json',
        'Authorization': f'Bearer {token}',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'gupload',
    }
    request_headers.update(headers or {})
    if isinstance(data, Path):
        command = ['curl', '-fS', '-L', '-X', method]
        for key, value in request_headers.items():
            command.extend(['-H', f'{key}: {value}'])
        command.extend(['--data-binary', f'@{data}', url])
        # Keep streaming for large release assets; tests replace this transport seam.
        try:
            raw = subprocess.check_output(command)
        except subprocess.CalledProcessError as exc:
            # CalledProcessError includes argv, which contains the authentication header.
            raise RuntimeError(f"GitHub asset upload failed (curl exit {exc.returncode}).") from None
    else:
        body = None
        if data is not None:
            body = json.dumps(data).encode('utf-8')
            request_headers['Content-Type'] = 'application/json'
        request = urllib.request.Request(url, data=body, headers=request_headers, method=method)
        try:
            with urllib.request.urlopen(request) as response:
                if output_path is not None:
                    target = Path(output_path)
                    owned = False
                    try:
                        with target.open('xb') as stream:
                            owned = True
                            count = 0
                            while True:
                                chunk = response.read(65536)
                                if not chunk:
                                    break
                                count += len(chunk)
                                if max_bytes is not None and count > max_bytes:
                                    raise RuntimeError('Remote download exceeds download_max_mb.')
                                stream.write(chunk)
                    except BaseException:
                        if owned:
                            target.unlink(missing_ok=True)
                        raise
                    return target
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise GitHubError(method, url, exc.code, exc.read().decode('utf-8', errors='replace')) from None
    return json.loads(raw.decode('utf-8')) if raw else None


class GitHubRepo:
    """Repository addressing and response handling shared by uploads and browsing."""
    def __init__(self, cfg, token, request=api_request):
        self.cfg, self.token, self.request = cfg, token, request
        self.base = 'https://api.github.com/repos/' + '/'.join(
            urllib.parse.quote(str(cfg[key]), safe='') for key in ('owner', 'repo'))

    def _call(self, method, url, **kwargs):
        return self.request(method, url, self.token, **kwargs)

    def contents_url(self, path, with_ref=True):
        encoded = '/'.join(urllib.parse.quote(part, safe='') for part in path.split('/'))
        url = f'{self.base}/contents/{encoded}'
        if with_ref:
            url += '?ref=' + urllib.parse.quote(self.cfg.get('branch', 'main'), safe='')
        return url

    def contents(self, path, missing_ok=False):
        try:
            return self._call('GET', self.contents_url(path))
        except GitHubError as exc:
            if missing_ok and exc.status == 404:
                return None
            raise

    def put_contents(self, path, payload):
        return self._call('PUT', self.contents_url(path, with_ref=False), data=payload)

    def branch_head(self):
        branch = '/'.join(urllib.parse.quote(part, safe='') for part in self.cfg.get('branch', 'main').split('/'))
        result = self._call('GET', f'{self.base}/git/ref/heads/{branch}')
        return result['object']['sha']

    def git_commit(self, sha):
        return self._call('GET', f'{self.base}/git/commits/{sha}')

    def git_tree(self, sha):
        result = self._call('GET', f'{self.base}/git/trees/{sha}')
        if result.get('truncated') or not isinstance(result.get('tree'), list):
            raise RuntimeError('GitHub returned an incomplete directory tree.')
        return result['tree']

    def create_blob(self, encoded):
        return self._call('POST', f'{self.base}/git/blobs', data={'content': encoded, 'encoding': 'base64'})['sha']

    def create_tree(self, base_tree, entries):
        return self._call('POST', f'{self.base}/git/trees', data={'base_tree': base_tree, 'tree': entries})['sha']

    def create_commit(self, message, tree, parent):
        return self._call('POST', f'{self.base}/git/commits', data={'message': message, 'tree': tree, 'parents': [parent]})['sha']

    def update_branch(self, commit, expected_head):
        """Advance the branch only if its exact reviewed head is still current."""
        repository = self.repository()
        node_id = repository.get('node_id') if isinstance(repository, dict) else None
        if not node_id:
            raise RuntimeError('GitHub did not return a repository identity for the guarded branch update.')
        mutation = ('mutation($input: UpdateRefsInput!) { '
                    'updateRefs(input: $input) { clientMutationId } }')
        variables = {'input': {'repositoryId': node_id, 'refUpdates': [{
            'name': 'refs/heads/' + self.cfg.get('branch', 'main'),
            'beforeOid': expected_head, 'afterOid': commit, 'force': False}]}}
        result = self._call('POST', 'https://api.github.com/graphql',
                            data={'query': mutation, 'variables': variables})
        if not isinstance(result, dict) or result.get('errors') or not (result.get('data') or {}).get('updateRefs'):
            details = '; '.join(str(error.get('message', 'GitHub rejected the update'))
                                for error in (result.get('errors') or []) if isinstance(error, dict)) if isinstance(result, dict) else ''
            raise RuntimeError('GitHub refused the guarded branch update' + (f': {details}' if details else '.'))
        return result['data']['updateRefs']

    def user(self):
        return self._call('GET', 'https://api.github.com/user')

    def repository(self):
        return self._call('GET', self.base)

    def find_release(self):
        tag = self.cfg.get('release_tag', 'gupload-uploads')
        try:
            return self._call('GET', f'{self.base}/releases/tags/{urllib.parse.quote(tag, safe="")}')
        except GitHubError as exc:
            if exc.status != 404:
                raise
        page = 1
        while True:
            releases = self._call('GET', f'{self.base}/releases?per_page=100&page={page}')
            if not isinstance(releases, list):
                raise RuntimeError('GitHub returned an invalid releases list.')
            existing = next((release for release in releases if release.get('tag_name') == tag), None)
            if existing:
                return existing
            if len(releases) < 100:
                return None
            page += 1

    def create_release(self):
        payload = {'tag_name': self.cfg.get('release_tag', 'gupload-uploads'),
                   'name': self.cfg.get('release_name', 'Uploads'),
                   'draft': bool(self.cfg.get('release_draft', True)),
                   'prerelease': bool(self.cfg.get('release_prerelease', False)),
                   'generate_release_notes': False, 'body': 'Automated uploads via Gupload.'}
        return self._call('POST', f'{self.base}/releases', data=payload)

    def upload_asset(self, upload_url, path, name, content_type):
        url = upload_url.split('{')[0] + '?name=' + urllib.parse.quote(name, safe='')
        return self._call('POST', url, data=Path(path), headers={'Content-Type': content_type})

    def rename_asset(self, asset_id, name):
        return self._call('PATCH', f'{self.base}/releases/assets/{asset_id}', data={'name': name})

    def delete_asset(self, asset_id):
        return self._call('DELETE', f'{self.base}/releases/assets/{asset_id}')


    def download_file(self, path, destination, max_bytes):
        return self._call('GET', self.contents_url(path),
                          headers={'Accept': 'application/vnd.github.raw+json'},
                          output_path=Path(destination), max_bytes=max_bytes)

    def web_url(self, path, directory=False):
        branch = urllib.parse.quote(self.cfg.get('branch', 'main'), safe='')
        encoded = '/'.join(urllib.parse.quote(part, safe='') for part in path.split('/'))
        owner_repo = self.base.removeprefix('https://api.github.com/repos/')
        return f"https://github.com/{owner_repo}/{'tree' if directory else 'blob'}/{branch}/{encoded}"
