"""The installer and the file-manager entry points it wires up."""
import os
from pathlib import Path
import platform
import plistlib
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def install(home):
    env = {"HOME": str(home), "PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"}
    return subprocess.run(["bash", str(ROOT / "install.sh")], env=env, text=True, capture_output=True)


def test_install_provides_the_command_config_and_dolphin_menu(tmp_path):
    home = tmp_path / "home with space"
    assert install(home).returncode == 0
    command = home / ".local/bin/gupload"
    assert subprocess.check_output([str(command), "--version"], text=True) == "gupload 0.1.0\n"
    config = home / ".config/gupload/config.json"
    config.write_text('{"mine": true}')
    assert install(home).returncode == 0
    assert config.read_text() == '{"mine": true}'
    menu = home / ".local/share/kio/servicemenus/gupload.desktop"
    if platform.system() != "Linux":
        assert not menu.exists()
        return
    assert os.access(menu, os.X_OK)
    text = menu.read_text()
    assert f'Exec="{command}" --dialog -- %F' in text
    assert f'Exec="{command}" --dialog --plan -- %F' in text


def test_install_refuses_to_replace_another_gupload(tmp_path):
    command = tmp_path / ".local/bin/gupload"
    command.parent.mkdir(parents=True)
    command.write_text("not ours")
    assert install(tmp_path).returncode != 0
    assert command.read_text() == "not ours"


def test_direct_finder_action_shows_a_preview():
    workflow = ROOT / "src/data/gupload-direct.workflow/Contents/document.wflow"
    script = plistlib.loads(workflow.read_bytes())["actions"][0]["action"]["ActionParameters"]["COMMAND_STRING"]
    assert '--dialog --plan -- "$@"' in script
    assert '--plan "$@"' not in script.replace('--dialog --plan -- "$@"', "")


def test_install_on_macos_adds_finder_actions_without_replacing_any(tmp_path):
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    (stubs / "uname").write_text("#!/bin/sh\necho Darwin\n")
    (stubs / "uname").chmod(0o755)
    home = tmp_path / "home"
    env = {"HOME": str(home), "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"}
    services = home / "Library/Services"
    mine = services / "gupload.workflow"
    mine.mkdir(parents=True)

    subprocess.run(["bash", str(ROOT / "install.sh")], env=env, check=True, capture_output=True)

    assert list(mine.iterdir()) == []
    preview = services / "gupload-preview.workflow/Contents"
    assert plistlib.loads((preview / "Info.plist").read_bytes())["NSServices"]
    options = services / "gupload-options.workflow/Contents"
    script = plistlib.loads((options / "document.wflow").read_bytes())["actions"][0]["action"]["ActionParameters"]["COMMAND_STRING"]
    assert '--dialog -- "$@"' in script and "--finder-upload" not in script
    menu = plistlib.loads((options / "Info.plist").read_bytes())["NSServices"][0]["NSMenuItem"]
    assert menu == {"default": "Gupload (Options)"}
    assert not (home / ".local/share/kio").exists()
