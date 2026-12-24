"""Working copies for remote file inspection and reviewed updates."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unicodedata

import gupload
import gupload_platform
import gupload_ui as ui


def checkout(cfg, item):
    """Retain temporary copies so closing an external viewer never deletes its input."""
    remote = item['path']
    name = remote.rsplit('/', 1)[-1]
    if not name or name in {'.', '..'} or '/' in name or '\\' in name:
        raise ValueError('Invalid remote filename.')
    workspace = Path(tempfile.mkdtemp(prefix='gupload-browse-'))
    local = workspace / name
    gupload.download_remote(cfg, remote, local)
    return local


def open_editor(local):
    """An explicit editor command owns the terminal until it exits; otherwise use the OS app."""
    editor = os.environ.get('VISUAL') or os.environ.get('EDITOR')
    if not editor:
        if gupload_platform.platform.system() == 'Darwin':
            result = subprocess.run(['open', '-a', 'TextEdit', '--', str(local)], check=False)
            if result.returncode:
                raise RuntimeError('TextEdit could not open the working copy. Set VISUAL or EDITOR to choose another editor.')
            return
        raise RuntimeError('Set VISUAL or EDITOR to choose an editor. The working copy is retained.')
    active = ui.FULLSCREEN
    if active:
        ui.leave_fullscreen()
    try:
        try:
            subprocess.run([*shlex.split(editor), str(local)], check=True)
        except KeyboardInterrupt:
            raise ui.Cancelled from None
        except subprocess.CalledProcessError as exc:
            raise RuntimeError(f'Editor exited with status {exc.returncode}; working copy retained.') from None
    finally:
        if active:
            ui.enter_fullscreen()


def prepare_update(local, original_cfg, current_cfg, item):
    for key, default in (('owner',None),('repo',None),('branch','main'),('repo_path_prefix','')):
        if original_cfg.get(key,default) != current_cfg.get(key,default):
            raise ValueError('Destination changed while editing; browse the repository again.')
    return gupload.prepare_remote_update(local, current_cfg, item['path'], item.get('sha'))


def preview_lines(local, limit=200000):
    """Plain text previews never interpret terminal controls or execute downloaded scripts."""
    with Path(local).open('rb') as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit or b'\0' in raw:
        return None
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        return None
    text = ''.join(ch if ch in '\n\t' or unicodedata.category(ch) not in {'Cc', 'Cf'}
                   else f'\\x{ord(ch):02x}' for ch in text)
    return text.expandtabs(4).splitlines() or ['(empty file)']
