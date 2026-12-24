# Gupload architecture

The upload vocabulary is recorded in [GLOSSARY.md](../../GLOSSARY.md).

## Reviewed plans

`gupload.py` exposes the plan lifecycle shared by the CLI, terminal menu and native dialogs:

- `prepare_plan` applies presets and explicit choices to an offline plan, or builds a failed-only retry.
- `save_plan` writes the reviewed data with its integrity digest.
- `load_saved_plan` checks integrity, destination, source contents and execution settings.
- `apply_saved_plan` validates that saved plan, then executes and collects outcomes.
- `run_plan` collects execution errors, warnings and clipboard output for all three callers.
- `read_history` returns recorded outcomes; `list_remote` performs explicit read-only browsing.

Each presentation adapter owns its prompts and confirmation. The terminal menu still requires exact
`EXECUTE`; native dialogs still require review followed by the separate publish confirmation.
Publishing validates the saved plan again after confirmation and loads the current configuration.
CLI parsing and JSON serialization stay in the CLI adapter. Front ends pass Python data directly.

## Source inspection and routing

`inspect_source` reads classification, optional audio tags and script package context into
`SourceFacts`. `gupload_routing.route_destination` makes naming and folder decisions using those
facts and configuration, without opening files or inspecting directories. Custom naming and the
`uploads/` prefix join happen once. `build_repo_path` combines inspection and routing for callers.

The 1,000 recorded results from commit `9a9cec5` characterize the old effective no-hash routing
behavior. They are supplemented by real filesystem checks for package discovery, content
classification and plan validation. These cases do not establish correctness for every possible
metadata provider or folder structure.

## GitHub repository operations

`gupload_github.GitHubRepo` owns URL encoding, repository reads and writes, release lookup and
creation, and asset requests. Its injected request callable is the transport seam: production
uses HTTP, while transaction tests use a stateful offline repository. Missing contents are
recognized by a typed HTTP status, not an error-message substring.

The production transport uses urllib for JSON and streams release files with curl. Both share
request headers. Curl failures are translated without including the command's token header.
Collision decisions and release replacement recovery remain in the engine: rename the prior
asset, upload the replacement, restore the prior name on failure, then delete only the old asset
on success. Tests exercise the real release-upload implementation through the transport seam.

## Browsed working copies

`gupload_browse.py` retains downloaded working copies and prepares an exact-path update after
editing. Source fingerprints use the engine's public `source_sha256` and `source_blob_sha` helpers. Downloads stream through the authenticated repository transport into a new file and
remove their own incomplete output on failure. Existing local files are never overwritten.
`gupload_platform.open_target` owns default-browser/file opening and Chrome app windows.

`prepare_remote_update` captures the original remote blob identity in the reviewed plan. Collision
resolution checks that identity before writing; GitHub's update request also carries the existing
blob SHA. The check survives history and failed-only retry. Local source, plan integrity and
current destination checks still run before execution; the bytes read for the contents upload are
checked once more against the reviewed hash and size, including late editor autosaves. Explicit empty folder overrides represent
the uploads root so root files can be updated without inventing a category folder.

## Artist artwork

`gupload_assets.discover_artwork` uses the same image roles and supported extensions as routing.
Covers recurse into album folders; logos and artist photos stay at the artist root. Selection
is deterministic and excludes symlinks. Both the TUI and shell helper call it; the shell uses
NUL-delimited paths so whitespace and newlines remain filename data.

## Terminal presentation

`gupload_ui.py` owns cell-aware clipping, contrast, terminal sizing and key decoding. Menu filtering,
help and selection stay in the menu adapter; they never execute uploads. The input reader reports
idle resizes as redraw events and preserves queued keystrokes when changing terminal modes.
Individual framed actions form a responsive grid; working lists use a framed selection area.
Descriptions and notices appear in an untitled, high-contrast frame. Short menu viewports retain the highlighted
action and contextual footer. The scrolling fallback
continues to use line input. Upload forms budget the actual wrapped shortcut rows and position
the input with an absolute cursor address. Connected inset badges use the same cell-aware frame renderer for filter controls,
path/status values and action titles; their extra rows are included in the viewport budget.
The Review page contains the plan and exact confirmation
field; resizing preserves the typed text.

## Verification

Run `python -m pytest -q src/tests`, syntax-check every shell script, and run
`bash src/scripts/test-menu.sh`. CI checks Python 3.12 and 3.14 on Linux and macOS. Tests isolate
configuration and deny live socket connections. No development check needs a real upload.
