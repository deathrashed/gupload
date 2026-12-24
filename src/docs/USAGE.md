# Gupload Usage Guide

## Plan first, publish explicitly

Gupload runs on macOS and Linux with Python 3.9+ and Bash. Its default is a local plan, not an upload.
Planning reads configuration and source files but does not retrieve credentials, download URLs,
contact GitHub, write history, or change the clipboard.

```bash
./src/bin/gupload ~/Desktop/example.png
./src/bin/gupload file1.jpg file2.pdf --json
printf '%s\n' /path/to/file1.mp3 /path/to/file2.jpg | ./src/bin/gupload
./src/bin/gupload icon.svg --preset wtfpl --name "WTFPL logo.svg"
./src/bin/gupload cover.jpg --format mdimage,jsdelivr,literal --preview
```

`--plan`, `--preview`, and `--dry-run` all request offline planning. Missing files, invalid formats,
and mismatched `--names` counts fail before publication. `--name` requires exactly one input.
An invalid item makes the process fail even when other batch items succeed.

## Configuration and dependencies

Configuration lives at `$XDG_CONFIG_HOME/gupload/config.json`, or `~/.config/gupload/config.json`
when `XDG_CONFIG_HOME` is unset. Start from `src/data/config.example.json`, then set `owner`, `repo`,
and `branch`. Keep real config and credentials outside the repository.

The launcher prefers the project's `.venv`, then Python from `PATH`. It does not automatically install
packages or retrieve a token. Install optional UI, detection, and metadata dependencies explicitly:

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install -r requirements.txt
```

Content-based detection needs `libmagic`. Audio metadata support depends on the metadata module being
installed; path-based naming remains available without it. Use `.venv/bin/python3 -m pip install
mutagen` if your environment does not already provide it.

## Review and apply a saved plan

```bash
./src/bin/gupload cover.jpg --preset album-covers \
  --save-plan /tmp/gupload-review.json
```

A saved plan records the destination, final naming decisions, source hashes, transport, collision
policy, and warnings. Applying it checks that local sources and the destination have not changed.
Source URLs remain unresolved until a network-enabled action downloads them; an offline plan cannot
claim to know their content hash or size.

Publication is an explicit operation. The following example assumes the configured destination is
`deathrashed/gupload`; use your exact configured repository for other destinations:

```bash
./src/bin/gupload --apply-plan /tmp/gupload-review.json \
  --execute --expect-repo deathrashed/gupload
```

`--execute` changes GitHub through its API even though no `git push` is run. The terminal menu and
native dialog show the plan and require a separate confirmation before requesting execution.

## Destination and account safeguards

`--expect-repo OWNER/REPO` must match the configured target. Alternatively, configure exact entries in
`allowed_destinations` for destinations you deliberately permit. `--expect-account LOGIN` or the
`expected_account` configuration key requires the publishing token to belong to that login.
Execution checks token identity and repository visibility before remote mutations.

Authentication is consulted only for execution or an explicitly requested remote inspection:

1. `GITHUB_TOKEN`.
2. `GH_TOKEN`.
3. GitHub CLI, if enabled in configuration.
4. The macOS Keychain service `GuploadGitHubToken`, on macOS only.

GitHub authentication tokens are never saved to disk, embedded in plans, or recorded in history.
However, source file paths and source URLs (including any signed query parameters or URL userinfo supplied
as input) are retained in saved plans and local history records to enable retry and integrity validation. Protect
saved plan files accordingly. Sensitive sources such as real config, environment files, private keys,
tooling caches, and URLs carrying embedded credentials or tokens are identified in plans and blocked
from execution unless `--allow-sensitive` is explicitly supplied.
Review them yourself; this check is not a guarantee that an arbitrary file contains no secrets.
Gupload does not use `.gitignore` as an authorization mechanism for API uploads.
A public repository is required for anonymously accessible raw and jsDelivr URLs. Release assets
attached to draft releases are not public. Planning and execution warn about accessibility limits;
Gupload never changes repository visibility on your behalf.

## File destinations and naming

Repository files are stored below `uploads/`, with an optional `repo_path_prefix` above that root.
Default categories include audio, images, video, scripts, text documents, Office/PDF documents,
data, archives, and other files. Scripts can be grouped by language and recognized package layout.

```text
uploads/
├── audio/                  # Audio, or artist-organized music assets
├── images/                 # Images; optional covers/logos/artists subfolders
├── video/                  # Video files
├── scripts/                # Language and optional package directories
├── documents/              # Text and Markdown
├── docs/                   # PDF and Office-style documents
├── data/                   # JSON, YAML, CSV, and similar data
├── files/licenses/         # License collections
├── icons/                  # Icon files and explicit icon destinations
├── archives/               # Archive files
└── other/                  # Uncategorized files
```

Folder precedence is explicit `--path`, selected preset, configured filename rules, built-in rules,
then automatic category/artist/image/script routing. Custom names still take part in routing and
collision handling. A custom name is not a custom path.

Legacy `dedup_strategy` and `append_short_hash` settings are no longer used. Collision policies
perform remote checks only when requested; destination routing never hashes a file for its name.
The example config also omits the unused `continue_on_error` and `verbose` settings and includes
`download_max_mb` (512 MiB by default). Existing user configuration is left untouched.

`use_path_for_generic_names` derives useful names for generic images such as `cover.jpg`.
`use_audio_metadata` reads artist/title tags when support is installed; `use_path_for_audio_names`
provides path-based artist/title naming. `organize_by_artist` groups recognized music-related images
and audio under `uploads/audio/<Artist>/`. `use_image_subfolders` controls covers/logos/artists when
artist organization is not selected.

Filename-based license detection recognizes names such as `LICENSE` and `COPYING`; it does not infer
a specific license from file contents. Use a license preset (`gpl`, `lgpl`, `mit`, `bsd`, `apache`, `wtfpl`,
`unlicense`, `cc0`, `cc-by`, `cc-by-sa`, or `license-common` for shared art) to keep license text and artwork together:

```bash
./src/bin/gupload logo.svg --preset wtfpl
./src/bin/gupload LICENSE --path files/licenses/mit
```

Source files are never moved or renamed locally. Uploads write directly to the remote repository,
not the local checkout. URL downloads use temporary storage while retaining the source's suggested
filename for naming; temporary files are cleaned up on success and failure.

## Presets, templates, and collisions

Built-in presets are `wtfpl`, `mit`, `gpl`, and `docker-icons`. Add custom entries under `presets`:

```json
{
  "presets": {
    "album-covers": {
      "path": "images/covers",
      "formats": ["mdimage", "jsdelivr"],
      "collision": "rename"
    }
  }
}
```

Explicit CLI options override preset values. Menu templates save reusable destination, naming,
output, and collision selections and apply them through the same engine as CLI calls.

| Policy | Existing destination |
| --- | --- |
| `skip-identical` | Reuse the link when content matches; reject different content. Default. |
| `rename` | Choose an available numbered filename in the final destination directory. |
| `update` | Explicitly replace different content using the remote file identity. |

Collision checks use the complete destination after artist, image, script, and preset routing.
Non-404 errors such as authentication failures and network errors are not treated as missing files.
Read-only collision inspection requires an explicit remote action; offline plans leave it unresolved.

## Large files and link formats

Files within `contents_max_mb` use the GitHub Contents API. Larger files use Release attachments,
which have filenames rather than directories. The plan and execution share the same Release filename;
custom names are respected. Files over the supported Release size limit fail rather than upload.

`release_draft` defaults to true. Review release publication separately before sharing anonymous links.
The uploader does not publish a draft simply to make a link appear usable.

```bash
./src/bin/gupload file.png --format mdlink,mdimage,literal,html,jsdelivr
```

Available formats are `mdlink`, `mdimage`, `literal`, `html`, and `jsdelivr`. `output_mode` controls
config-driven defaults. HTML output selects image, audio, or ordinary link markup. jsDelivr applies
only to repository files, not Release assets. Unknown formats are rejected before network activity.
Successful execution can copy the resulting links to the clipboard; offline plans do not.

## Terminal menu, history, and remote browsing

```bash
./src/bin/gupload --menu
# Equivalent entry point:
./src/scripts/gupload-menu.sh
```

The menu provides file/URL/folder and artist-asset selection; names and destination overrides;
presets and saved templates; category and artist browsing; history search/export and galleries;
favorites; queue management; settings, logs, stats, and help. Browse fetches a listing only after
you open it; changing a remote file still requires a reviewed plan and exact `EXECUTE`.

On a terminal the menu takes over the page like a TUI (the alternate screen, so your scrollback is
untouched when it quits): a header with the current section, a list
you move through with `↑`/`↓` (or `j`/`k`) and pick with Enter or the row's number or letter, and a
key-hint footer. `q`, `b`, `esc` or backspace go back. Picking an action opens its own framed page:
what it prints and each answer stay in the frame, questions are typed on a framed input row (`←`/`→`,
`Ctrl-U` clears, `↑`/`↓` or PgUp/PgDn scroll the page), and `esc` drops the action and returns to its
menu. Short messages carry onto the next menu; longer output stays on the action page until a key
is pressed. `Ctrl-C` leaves gupload. `GUPLOAD_FULLSCREEN=0`, or a non-terminal stdin or
stdout, keeps the scrolling menu, where each line is typed and a mistyped key re-asks. Before anything uploads, the menu shows a plan card
(destination, names, size, transport, collisions, warnings); type `json` at the EXECUTE prompt to see
the full plan, `EXECUTE` to upload, or press Enter to cancel. A mistyped confirmation stays open
with guidance; it never authorizes an upload. Short split panes retain the input field even when
shortcut hints wrap. Results come back as a card with each
item's status and links (`GUPLOAD_MENU_JSON=1` also prints the raw JSON).

Artist artwork selection is shared by the menu and `upload-artist-assets.sh`. Covers (`cover`,
`artwork`, or `art`, case-insensitive) are found recursively; `logo` and `artist` files are selected
only at the artist root. Any supported image extension is accepted. Symlinked files and child
directories are excluded. This broadens the shell helper's former exact filenames and restricts
the menu's former recursive logo/photo search to match the artist-root rule.

In fullscreen menus, press `/` to filter action names and descriptions. Enter finishes editing
the filter; a second Enter opens the highlighted match. Esc clears an active filter before going
back. `?` opens contextual help and returns to the same selection. Short windows keep the selected
menu row and footer visible; idle menus and input fields redraw after resizing. Warm-white frames
and brighter selected labels separate structure from Gupload's purple/magenta actions. Layouts
remain centered and grow to 127 columns; working lists stop at 103 columns. `GUPLOAD_COMPACT_HEADER=1` forces the compact header;
it is also used automatically below 28 rows or 67 columns.

Navigation uses individual framed actions when there is room, with a compact list fallback on
short terminals. Main labels are Upload, Browse, History, Favorites, Queue, Templates, Monitor,
Settings and Help. Row descriptions are omitted; the selected action's explanation and notices sit inside a
plain, contrasting frame below the actions, without a redundant heading or repeated path. The arrow keys navigate the card grid, and Enter opens the selected action. List
screens retain a framed selection area and a framed filter field. On taller terminals, titles,
filters and path/status values use small inset boxes joined directly into the parent border.
Short panes use compact frames so input and shortcut rows remain visible.

### Browse actions

Select a folder to enter it or a file to open its action menu:

| Action | Result |
| --- | --- |
| GitHub | Open the selected file or current folder in the default browser. |
| Chrome | Open GitHub's viewer in a separate Chrome app window; no PWA installation. |
| Download | Save an authenticated copy to your chosen path, without overwriting an existing file. |
| View | Download a retained temporary copy; preview UTF-8 text in the TUI or open supported media/documents in their default viewer. |
| Edit | Download a working copy, open the editor, then review a plan that updates the exact remote path. |
| Copy | Copy the GitHub file URL. |
| Checkout | Download the current folder and its subfolders into an editable local workspace. |
| Workspaces | Reopen, review, sync, or remove a retained folder workspace. |

Folder screens also offer Refresh and Up. The `/` filter matches filenames and full paths.
Temporary working copies remain in the OS temporary directory and their path is shown. They are
kept after cancellation or failure so an external viewer can finish opening them and edits are
recoverable; the OS may eventually clear temporary storage.

Edit uses `VISUAL`, then `EDITOR`, with TextEdit as the macOS fallback. After saving, select Review,
inspect the update plan and type exact `EXECUTE` to publish. No change is uploaded automatically.
If the repository/branch/prefix changed during editing, the plan is refused. If the remote file
changed or disappeared, the upload is refused; refresh and reconcile your retained copy first.
Failed retries retain this remote identity check. Oversized edits cannot silently become release
assets instead of replacing the selected contents file.

### Edit a remote folder locally

Browse into the folder you want, then choose **Checkout**. Gupload downloads only that folder's
repository files at one branch commit and opens the local `files` folder. You can add, edit, move,
rename, or remove files in Finder or another file manager. The workspace is retained under
`${XDG_DATA_HOME:-~/.local/share}/gupload/workspaces/` until you choose **Remove local** and type
`DELETE LOCAL`; it is not removed automatically after a sync.

Choose **Workspaces** in Browse to return to a copy later. Select **Review sync** to compare it
with its checkout. The review lists additions, updates, and deletions; a rename is shown as an
addition plus a deletion. Type exact `EXECUTE` to publish the reviewed changes, or press Enter to
keep the local copy without publishing. Gupload rechecks the files and the destination after review,
then creates a single Git commit and updates the branch without force, using an atomic check that
the branch still points to the checkout commit. If the branch has moved since checkout, the sync
stops; keep your working copy and reconcile it with a fresh checkout.
If the remote listing fails, Browse still offers **Workspaces** so local copies can be opened or reviewed.

A failed or interrupted checkout retains its partial files and reports their path. It appears as
incomplete in **Workspaces**, where **Resume download** checks existing files against the original
snapshot and fetches the missing files. It cannot be synced until the checkout completes. If an
existing partial file differs, Gupload leaves it untouched and asks you to resolve it before resuming.
Folder workspaces cover repository files, not Release attachments;
Git does not preserve empty directories. Symlinks and submodules are rejected. New or edited files
must fit the repository contents size limit; sensitive source names follow the normal upload rules.
Moving an unchanged file reuses its existing Git blob. The [Git trees API](https://docs.github.com/en/rest/git/trees)
and [guarded ref update](https://docs.github.com/en/graphql/reference/git#updaterefs) apply the approved folder changes together.

Downloads use the authenticated raw contents request and honor `download_max_mb`. GitHub's
[contents endpoint](https://docs.github.com/en/rest/repos/contents) supports files up to 100 MB and
lists at most 1,000 entries per directory. Browse currently covers repository contents, not release
attachments. Non-text editing depends on the editor you select; unrecognized binary previews are
left as retained downloads rather than executed.

Colour is truecolor purple/violet/magenta on gray and white, and switches off for `NO_COLOR`,
`GUPLOAD_PLAIN=1`, `TERM=dumb` or a non-terminal stdout (`FORCE_COLOR=1` forces it on). Icons follow
`GUPLOAD_ICONS=nerd|unicode|ascii`: Nerd Font by default, unicode without colour, ascii off UTF-8.

Durable state is stored in the config directory's `data/` folder. Atomic serialized updates protect
history, favorites, templates, and queues. History records source hashes, actual remote identity,
destination, transport, status, errors, and successful links. Existing `recent.json` history remains
available; planning does not migrate or rewrite it.

Retry failed items without replaying successes:

```bash
./src/bin/gupload --retry-failed --preview
# Publishing retries still requires --execute and the destination guard.
```

Clipboard monitoring is opt-in and queues/plans detected inputs instead of silently publishing them.
Do not enable monitoring while copying credentials or private URLs.

## Native dialogs and platform integration

```bash
./src/bin/gupload --dialog
```

On macOS, native dialogs accept file selections or a URL, custom names, destination presets or paths,
link formats, and collision policy. You can view a plan or cancel; publication requires its own
confirmation. Finder selections can be supplied as workflow inputs.

`./install.sh` installs three Quick Actions into `~/Library/Services` and keeps any that already
exist under the same name:

- **Gupload** (`gupload.workflow`): uploads the selection at once with your configured defaults.
- **Gupload (Options)**: the same action opening the dialogs, with a confirmation before upload.
- **Gupload (Plan)** (`gupload-direct.workflow`): preview only; never uploads.

To update an installed action, remove it in Finder and run the installer again. On Linux the
installer adds the Dolphin **GUpload** menu with *Upload with options…* and *Preview*.

Launcher lookup checks executable `GUPLOAD_BIN`, then `~/.local/bin/gupload`, `~/bin/gupload`,
and `gupload` on `PATH`. If none is found, macOS asks you to choose `src/bin/gupload`.
Keep that launcher executable. To make it discoverable without relying on your terminal's PATH,
you can create a local symlink from the repository root:

```bash
mkdir -p ~/.local/bin
ln -s "$PWD/src/bin/gupload" ~/.local/bin/gupload
```

If that destination already exists, inspect it rather than replacing it blindly.

On Linux, native selection uses Zenity or KDialog when a desktop session is available. Without a
supported desktop picker, use the terminal menu or pass file paths directly. Clipboard tools are
`wl-copy` (Wayland), `xclip`/`xsel` (X11), and `termux-clipboard-set` (Termux). The terminal uploader does
not require Finder, Keychain, AppleScript, or a graphical session.

## Local verification

```bash
.venv/bin/python3 -m pytest -p no:cacheprovider src/tests/ -q
./src/bin/gupload LICENSE --preview --json
./src/scripts/test-menu.sh
```

These checks must not publish, change GitHub account settings, or require live credentials. Use
isolated config/state and offline transport fixtures for development tests. Keep generated caches,
agent plans, and editor-specific state out of the repository.
