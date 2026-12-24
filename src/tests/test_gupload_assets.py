import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch

import gupload_assets as assets
import gupload_menu as menu


def make_artwork(root):
    names = ['cover.PNG', 'logo.svg', 'artist.webp', 'Album/artwork.jpg', 'Album/art.avif',
             'Album/logo.png', 'Album/artist.jpg', 'Album/song.flac', 'Album/cover.txt']
    for name in names:
        path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'fixture')
    (root / 'Album/cover.jpg').symlink_to(root / 'cover.PNG')
    outside = root.parent / 'outside'; outside.mkdir()
    (outside / 'artwork.png').write_bytes(b'outside')
    (root / 'linked-album').symlink_to(outside, target_is_directory=True)
    return sorted(str(root / name) for name in names[:5])


def test_shell_and_tui_share_selection_and_keep_arguments_as_data(tmp_path, capsys):
    root = tmp_path / "Artist's 音楽"; root.mkdir()
    expected = make_artwork(root)
    assert assets.discover_artwork(root) == expected
    selected = []
    with patch.object(menu, 'choose', return_value='1'), patch.object(menu, 'ask', return_value=str(root)), \
         patch.object(menu, '_plan_and_execute', side_effect=lambda files: selected.extend(files)):
        menu.artist_asset_workflow()
    assert selected == expected
    launcher = tmp_path / 'fake-gupload'
    launcher.write_text('#!/usr/bin/env python3\nimport json,os,sys\nopen(os.environ["CAPTURE"],"w").write(json.dumps(sys.argv[1:]))\n')
    launcher.chmod(0o755)
    capture = tmp_path / 'arguments.json'
    env = {**os.environ, 'GHU':str(launcher), 'CAPTURE':str(capture)}
    script = Path(__file__).parents[1] / 'scripts/upload-artist-assets.sh'
    result = subprocess.run(['bash',str(script),'--plan',str(root)], input='y\n', text=True,
                            capture_output=True, env=env)
    assert result.returncode == 0, result.stderr
    args = json.loads(capture.read_text())
    assert args == ['--plan', '--', *expected]


def test_discovery_cli_uses_nul_for_newlines_in_paths(tmp_path):
    root = tmp_path / 'Artist\nName'; root.mkdir()
    (root / 'art.png').write_bytes(b'fixture')
    script = Path(assets.__file__)
    import sys
    result = subprocess.run([sys.executable,str(script),'--null','--',str(root)],capture_output=True)
    assert result.returncode == 0
    assert result.stdout == str(root / 'art.png').encode() + b'\0'
