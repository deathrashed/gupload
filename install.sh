#!/usr/bin/env bash
# Link gupload into ~/.local/bin, seed the config and add the Dolphin (Linux) or Finder (macOS) menu.
set -euo pipefail

root="$(cd -P "$(dirname "$0")" && pwd)"
command="$HOME/.local/bin/gupload"
config="${XDG_CONFIG_HOME:-$HOME/.config}/gupload/config.json"
menu="${XDG_DATA_HOME:-$HOME/.local/share}/kio/servicemenus/gupload.desktop"

if [[ -e "$command" && ! -L "$command" ]]; then
  echo "install: $command already exists and is not a link; move it first." >&2
  exit 1
fi
mkdir -p "$(dirname "$command")" "$(dirname "$config")"
ln -sfn "$root/src/bin/gupload" "$command"
echo "command: $command"

if [[ ! -e "$config" ]]; then
  cp "$root/src/data/config.example.json" "$config"
  echo "config:  $config (set owner, repo and branch)"
fi

if [[ "$(uname)" == Darwin ]]; then
  services="$HOME/Library/Services"
  mkdir -p "$services"
  # add SOURCE NAME: copy a Finder Quick Action unless one is already there.
  add() {
    if [[ -e "$services/$2.workflow" ]]; then
      echo "finder:  kept your existing $2.workflow"
      return 1
    fi
    cp -R "$root/src/data/$1.workflow" "$services/$2.workflow"
    echo "finder:  $services/$2.workflow"
  }
  add gupload gupload || true
  add gupload-direct gupload-preview || true
  # The options action is the upload action, opening the dialogs instead.
  if add gupload gupload-options; then
    contents="$services/gupload-options.workflow/Contents"
    sed -i.bak 's/--finder-upload --/--dialog --/g' "$contents/document.wflow"
    sed -i.bak 's|<string>Gupload</string>|<string>Gupload (Options)</string>|' "$contents/Info.plist"
    rm -- "$contents/document.wflow.bak" "$contents/Info.plist.bak"
  fi
fi

if [[ "$(uname)" == Linux ]]; then
  mkdir -p "$(dirname "$menu")"
  cat > "$menu" <<MENU
[Desktop Entry]
Type=Service
MimeType=all/allfiles;
Actions=upload;preview;
X-KDE-Submenu=GUpload
Icon=cloud-upload

[Desktop Action upload]
Name=Upload with options…
Icon=cloud-upload
Exec="$command" --dialog -- %F

[Desktop Action preview]
Name=Preview
Icon=document-preview
Exec="$command" --dialog --plan -- %F
MENU
  # Plasma only runs user service menus that are executable.
  chmod +x "$menu"
  echo "dolphin: $menu"
fi
