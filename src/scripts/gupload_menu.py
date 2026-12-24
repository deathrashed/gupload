#!/usr/bin/env python3
"""Portable terminal menu for gupload. Uploads always pass through an offline plan."""
from __future__ import annotations

import functools
import html
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import gupload
import gupload_browse
import gupload_workspace
from gupload_assets import discover_artwork
import gupload_state
import gupload_platform
import gupload_ui as ui


def _data(name: str) -> Path:
    return gupload_state.data_path(name)


def _read(name: str, default: Any) -> Any:
    return gupload_state.read_json(_data(name), default)
def _update(name: str, default: Any, mutate: Any) -> Any:
    return gupload_state.update_json(_data(name), default, mutate)


_INPUT_CLOSED = False

def ask(prompt: str, *, default: str = "") -> str:
    global _INPUT_CLOSED
    if ui.FULLSCREEN:
        return _form_ask(prompt, default)
    try:
        value = input(prompt)
    except (EOFError, KeyboardInterrupt):
        _INPUT_CLOSED = True
        return ""
    return value if value else default


_BACK_WORDS = {"q", "b", "back", "quit", "exit", "esc", ":q"}


_BLURBS = {
    "Dashboard": "pick something to upload, or look after what you already have",
    "Upload": "every upload becomes an offline plan you review before anything is sent",
    "Artist files": "collect an artist folder's artwork or audio in one go",
    "History": "everything gupload has uploaded, with links ready to copy",
    "Favorites": "paths you upload again and again",
    "Queue": "collect inputs now, upload them together later",
    "Templates": "saved destination, preset and naming you can reuse",
    "Help": "what happened, how much, and how the menu works",
}
_CURSOR: dict[str, int] = {}


def _tab() -> str:
    try:
        cfg = _config()
    except (OSError, ValueError):
        return "config.json unreadable"
    if cfg.get("owner") and cfg.get("repo"):
        return f"github.com/{cfg['owner']}/{cfg['repo']}"
    return "no destination set"


_FORM: dict[str, Any] | None = None


def page(section: str, glyph: str = "upload", blurb: str | None = None) -> None:
    """Start a fresh full-screen page for *section* (no-op in the scrolling menu). What the action
    prints and asks from here on is collected into the page's frame."""
    global _FORM
    if not ui.FULLSCREEN:
        return
    blurb = _BLURBS.get(section, "") if blurb is None else blurb
    _FORM = {"section": section, "glyph": glyph, "blurb": blurb, "lines": []}
    ui.set_inset(4, section, glyph)
    _draw_head(_FORM)
    ui.answered()


def _end_form() -> None:
    global _FORM
    _FORM = None
    ui.set_inset(0)


def _draw_head(form: dict[str, Any]) -> int:
    ui.clear()
    head = ui.header(form["section"], glyph=form["glyph"])
    for line in head:
        print(line)
    show_blurb = bool(form["blurb"]) and ui._layout()[1] >= 18
    if show_blurb:
        print(ui.center(ui.hint(ui._clip(form["blurb"], ui._layout()[0]))))
    spacer = ui._layout()[1] >= 18
    if spacer:
        print()
    return len(head) + int(show_blurb) + int(spacer)


def _pending() -> list[str]:
    """Lines printed since the last answer, wrapped to the action frame, outer blank lines dropped."""
    if not isinstance(sys.stdout, ui._Page):
        return []
    lines = "".join(sys.stdout.since_answer).splitlines()
    ui.answered()
    while lines and not ui.strip(lines[0]).strip():
        lines.pop(0)
    while lines and not ui.strip(lines[-1]).strip():
        lines.pop()
    out: list[str] = []
    width = ui._layout()[0] - 4
    for line in lines:
        out.extend(ui.wrap_styled(line.expandtabs(4), width))
    return out


def _content_heading(glyph: str, title: str) -> str:
    """Keep a section title in scrolling mode; fullscreen already has its dynamic header."""
    return "" if ui.FULLSCREEN else ui.heading(glyph, title)


def _draw_form(form: dict[str, Any], *, question: list[str] | None = None, top: int | None = None,
               keys: list[tuple[str, str]] | None = None) -> tuple[int, int]:
    """Redraw an action page: header, then one frame holding the page's lines (from *top*, or the
    newest ones) and, when asking, the question and an input row; the key hints sit under the
    frame as on a menu. Returns (top, visible rows) so callers can scroll."""
    width, rows = ui._layout()
    used = _draw_head(form)
    lines = form["lines"]
    asking = question is not None
    footer = ui.footer(keys) if keys else ""
    footer_rows = len(footer.splitlines()) + 1 if footer else 0
    # Reserve the border, actual shortcut rows and a spare terminal row so printing
    # does not scroll the header or the active input off the pane.
    attached_layout = rows >= 28
    top_rows = 1
    question_rows = len(question) + 1 if asking else 0
    available = max(0, rows - used - top_rows - 1 - footer_rows - 1)
    room = max(0, available - question_rows - (1 if asking and lines else 0))
    attached_status = attached_layout and len(lines) > room
    if attached_status:
        room = max(0, room - 2)
    last = max(0, len(lines) - room)
    top = last if top is None else max(0, min(top, last))
    shown = lines[top:top + room]
    body = list(shown)
    if asking:
        body += ([""] if shown else []) + question + [""]
    above, below = top, len(lines) - top - len(shown)
    marks = ([f"↑ {above} more"] if above else []) + ([f"↓ {below} more"] if below else [])
    if attached_layout:
        framed = ui.attached_frame(body or [ui.hint("Working…")],
                                   bottom=[ui.hint("  ".join(marks))] if attached_status else [], width=width)
    else:
        framed = ui.frame("", body or [ui.hint("Working…")], subtitle=ui.hint("  ".join(marks)), width=width)
    print(framed)
    if footer:
        print()
        print(footer)
    if asking:
        sys.stdout.flush()
        # Address the field itself; footer wrapping must never change its position.
        ui._raw(f"\x1b[{used + len(body) + top_rows};1H")
    sys.stdout.flush()
    ui.answered()
    return top, room


def _form_ask(prompt: str, default: str) -> str:
    """A question on the action page: everything printed so far stays in the frame above it, the
    answer is typed on a framed input row, and Esc goes back to the menu."""
    global _INPUT_CLOSED
    if _FORM is None:
        page("Gupload", "upload", "")
    form = _FORM
    form["lines"].extend(_pending())
    width, height = ui._layout()
    head = getattr(prompt, "head", "") or ui.strip(prompt).strip()
    extra = getattr(prompt, "extra", "")
    one_line = head + (" " + extra if extra else "")
    question = [one_line] if ui.visible_width(one_line) <= width - 4 else [head] + ([extra] if extra else [])
    placeholder = getattr(prompt, "default", "") or ""
    placeholder = getattr(prompt, "placeholder", "") or (f"Enter for {placeholder}" if placeholder else "type here")
    keys = [("enter", "confirm"), ("esc", "back"), ("←→", "edit"), ("ctrl-u", "clear")]
    view = {"top": None, "room": 0}
    view["top"], view["room"] = _draw_form(form, question=question, keys=keys)
    if len(form["lines"]) > view["room"]:
        keys.insert(2, ("↑↓", "scroll"))
        view["top"], view["room"] = _draw_form(form, question=question, keys=keys)

    def render(text: str, cursor: int) -> None:
        nonlocal width, height
        current_width, current_height = ui._layout()
        if (current_width, current_height) != (width, height):
            width, height = current_width, current_height
            view["top"], view["room"] = _draw_form(form, question=question, top=view["top"], keys=keys)
        row, column = ui.input_row(text, cursor, placeholder=placeholder, width=width)
        ui._raw("\r" + ui.margin() + row + "\r\x1b[%dC" % (len(ui.margin()) + column))

    def scroll(pressed: str) -> None:
        step = {"up": -1, "down": 1, "pgup": -view["room"], "pgdn": view["room"]}[pressed]
        view["top"], view["room"] = _draw_form(form, question=question, top=view["top"] + step, keys=keys)

    try:
        value = ui.edit_line(render, scroll)
    except (EOFError, KeyboardInterrupt):
        _INPUT_CLOSED = True
        raise ui.Cancelled from None
    finally:
        ui._raw("\r\n")
    label = getattr(prompt, "label", "") or ui.strip(head)
    shown = ui.value(value) if value else ui.hint(getattr(prompt, "default", "") or "—")
    form["lines"].append(ui.paint(ui.icon("arrow") or ">", ui.VIOLET) + " " + ui.hint(label) + "  " + shown)
    _draw_form(form)
    return value if value else default


def _form_view(lines: list[str]) -> None:
    """Show output that is too long for a notice in the action frame and wait for a key;
    ↑↓/PgUp/PgDn scroll when it does not fit."""
    global _INPUT_CLOSED
    if not ui.FULLSCREEN:
        print("\n".join(lines))
        return
    form = _FORM or {"section": "Gupload", "glyph": "upload", "blurb": "", "lines": []}
    start = len(form["lines"])
    form["lines"].extend(lines)
    keys = [("any key", "to continue")]
    top, room = _draw_form(form, top=start, keys=keys)
    top = min(top, start)
    if len(form["lines"]) > room:
        keys = [("↑↓", "scroll"), ("pgup pgdn", "page"), ("enter", "continue")]
        top, room = _draw_form(form, top=top, keys=keys)
    ui._raw("\x1b[?25l")
    try:
        while True:
            pressed = ui.read_key()
            step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -room, "pgdn": room, "home": -len(form["lines"]),
                    "end": len(form["lines"])}.get(pressed)
            if pressed == "resize":
                top, room = _draw_form(form, top=top, keys=keys)
            elif step is None or len(form["lines"]) <= room:
                return
            else:
                top, room = _draw_form(form, top=top + step, keys=keys)
    except (EOFError, KeyboardInterrupt):
        _INPUT_CLOSED = True
        raise ui.Cancelled from None
    finally:
        ui._raw("\x1b[?25h")


def _fuzzy_score(query: str, *fields: str) -> float | None:
    """Score a query as a substring or ordered character match across searchable fields."""
    needle = query.casefold().strip()
    if not needle:
        return 0.0
    best = None
    for field in fields:
        text = field.casefold()
        start = text.find(needle)
        if start >= 0:
            score = 1000 - start * 2 - (len(text) - len(needle)) * 0.01
            best = score if best is None else max(best, score)
            continue
        positions = []
        cursor = 0
        for character in needle:
            found = text.find(character, cursor)
            if found < 0:
                break
            positions.append(found)
            cursor = found + 1
        if len(positions) != len(needle):
            continue
        gaps = positions[-1] - positions[0] + 1 - len(positions)
        boundaries = sum(position == 0 or text[position - 1] in " _-/" for position in positions)
        score = 500 - gaps * 4 - positions[0] + boundaries * 8
        best = score if best is None else max(best, score)
    return best


def _screen_choose(title: str, options: dict[str, str], glyph: str, hints: dict[str, str] | None,
                   icons: dict[str, str] | None, subtitle: str, layout: str = "list") -> str:
    """Arrow-key menu on its own page. Short notices from the last action carry over; longer
    output is shown in the action's frame first so the redraw never wipes something unread."""
    global _INPUT_CLOSED
    pending = _pending()
    notices = [line for line in pending if ui.strip(line).strip()]
    try:
        if len(notices) > 2:
            _form_view(pending)
            notices = []
    except (EOFError, KeyboardInterrupt, ui.Cancelled):
        _INPUT_CLOSED = True
        return "q"
    finally:
        _end_form()
    all_keys = [k for k in options if k != "q"]
    cursor = min(_CURSOR.get(title, 0), max(0, len(all_keys) - 1))
    query, filtering = "", False
    back = options.get("q", "back").lower()
    while True:
        ranked = []
        for index, k in enumerate(all_keys):
            score = _fuzzy_score(query, k, options[k], (icons or {}).get(k, ""), (hints or {}).get(k, ""))
            if score is not None:
                ranked.append((-score, index, k))
        keys = [item[2] for item in sorted(ranked)] if query else list(all_keys)
        cursor = min(cursor, max(0, len(keys) - 1))
        used = _draw_head({"section": title, "glyph": glyph, "blurb": _BLURBS.get(title, "")})
        actions = ([("type", "filter"), ("enter", "done"), ("ctrl-u", "clear"), ("esc", "cancel")]
                   if filtering else [("↑↓" if layout == "list" else "↑↓←→", "navigate"), ("enter", "select"), ("/", "filter"),
                                      ("?", "help"), ("q", back)])
        footer = ui.footer(actions)
        screen_width, screen_rows = ui._layout()
        work_width = min(screen_width, 103)
        compact = screen_rows <= 18
        filter_visible = filtering or bool(query)
        filter_body = []
        if filter_visible:
            filter_text = ui.value(query or "type to find an action") + (ui.key(" ▏") if filtering else "")
            filter_body = [filter_text]
            if query and not filtering:
                filter_body.append(ui.hint("esc clears"))
        detail = (hints or {}).get(keys[cursor], "") if keys else "Edit the filter or press Esc to clear it."
        detail = detail or "Enter opens this action."
        if compact:
            hint_width = min(work_width - 4, max(24, work_width - 16)) - 6
            detail = ui._clip(detail, max(1, hint_width))
        context_notices = list(notices)
        top_right = subtitle if subtitle and not filter_visible and not compact else ""
        empty_panel = ui.frame("", [], width=work_width).splitlines()
        context_rows = len(ui.attached_information(empty_panel, detail, notices=context_notices,
                                                   top_right=top_right, width=work_width).splitlines()) - 2
        # Include attached badge rows in the real viewport budget, especially in split panes.
        pane_budget = screen_rows - used - len(footer.splitlines()) - context_rows - 1
        border_rows = 2
        filter_extra = len(filter_body) + (1 if filter_body and not compact else 0)
        filter_extra += 2 if filter_visible and not compact else 0
        capacity = max(1, pane_budget - border_rows - filter_extra)
        show_range = len(keys) > capacity and capacity > 1
        room = max(1, capacity - int(show_range))
        start = max(0, cursor - room + 1)
        visible = keys[start:start + room]
        window = {k: options[k] for k in visible}
        range_note = f"{start + 1}–{start + len(visible)} of {len(keys)}" if show_range else ""
        columns = 1
        card_width = work_width - 4
        cards, card_columns = ui.menu_cards({k: options[k] for k in keys}, cursor, icons=icons, width=card_width)
        card_lines = cards
        if not filter_visible and layout != "list" and len(keys) <= 9 and cards and len(card_lines) + 2 <= pane_budget:
            panel = ui.frame(ui.value(ui.strip(subtitle)) if compact and subtitle else "", card_lines, width=work_width)
            panel = ui.attached_information(panel.splitlines(), detail,
                                            notices=context_notices, top_right=top_right, width=work_width)
            print("\n".join(ui.center(line, ui._layout()[0]) for line in panel.splitlines()))
            columns = card_columns
        else:
            lines = ui.menu_rows(window, cursor - start, icons=icons)
            if not lines:
                lines = [ui.hint("No matching actions. Esc clears the filter.")]
            status = range_note
            body = filter_body + ([''] if filter_body and not compact else []) + lines + ([ui.hint(status)] if status else [])
            if filter_visible and not compact:
                top_badges = [ui.key("FILTER")]
                if subtitle:
                    top_badges.append(ui.value(ui.strip(subtitle)))
                panel = ui.attached_frame(body, top=top_badges,
                                          border=ui.MAGENTA if filtering else ui.WHITE, width=work_width)
            else:
                panel_title = (ui.key("FILTER") + (" · " if subtitle else "") if filter_visible else "")
                if subtitle and compact:
                    panel_title += ui.value(ui.strip(subtitle))
                panel = ui.frame(panel_title, body, border=ui.MAGENTA if filtering else ui.WHITE, width=work_width)
            panel = ui.attached_information(panel.splitlines(), detail,
                                            notices=context_notices, top_right=top_right, width=work_width)
            print("\n".join(ui.center(line, ui._layout()[0]) for line in panel.splitlines()))
        print(footer)
        sys.stdout.flush()
        ui.answered()
        ui._raw("\x1b[?25l")
        try:
            pressed = ui.read_key()
        except (EOFError, KeyboardInterrupt):
            _INPUT_CLOSED = True
            return "q"
        finally:
            ui._raw("\x1b[?25h")
        if filtering:
            if pressed == "enter":
                filtering = False
            elif pressed == "esc":
                query, filtering = "", False
            elif pressed == "backspace":
                query = query[:-1]
            elif pressed == "ctrl-u":
                query = ""
            elif len(pressed) == 1 and pressed.isprintable():
                query += pressed
            cursor = 0
        elif pressed == "/":
            filtering = True
        elif pressed == "?":
            try:
                _menu_help(title, options, hints)
            except (EOFError, KeyboardInterrupt):
                _INPUT_CLOSED = True
                return "q"
        elif pressed == "esc" and query:
            query, cursor = "", 0
        elif pressed in ("up", "k", "shift-tab") and keys:
            cursor = (cursor - (columns if pressed in ("up", "k") else 1)) % len(keys)
        elif pressed in ("down", "j", "\t") and keys:
            cursor = (cursor + (columns if pressed in ("down", "j") else 1)) % len(keys)
        elif columns > 1 and pressed in ("left", "right") and keys:
            cursor = (cursor + (1 if pressed == "right" else -1)) % len(keys)
        elif pressed in ("home", "pgup"):
            cursor = 0
        elif pressed in ("end", "pgdn"):
            cursor = max(0, len(keys) - 1)
        elif keys and (pressed in ("enter", "right") or pressed.lower() in keys):
            choice = keys[cursor] if pressed in ("enter", "right") else pressed.lower()
            _CURSOR[title] = all_keys.index(choice)
            page(options[choice], (icons or {}).get(choice, glyph))
            return choice
        elif pressed in ("esc", "backspace", "left") or pressed.lower() in _BACK_WORDS:
            return "q"
        notices = []


def _menu_help(title, options, hints):
    """Contextual help returns to the same menu and highlighted action."""
    lines = [ui.heading("help", title), "", "Arrows / j k   Navigate     Enter   Select",
             "/   Filter names and descriptions     ?   Help", "Esc / q   Back     Ctrl-C   Quit", "",
             ui.hint("Planning is offline."), ui.hint("Uploads require review and confirmation."), ""]
    for key, label in options.items():
        if key != "q":
            lines.extend(ui.wrap_styled(ui.key(key) + "  " + ui.value(label) + "  " +
                                       ui.hint((hints or {}).get(key, "")), ui._layout()[0] - 4))
    lines = [row for line in lines for row in ui.wrap_styled(line, ui._layout()[0] - 4)]
    form = {"section": "Help", "glyph": "help", "blurb": "", "lines": lines}
    top, room = _draw_form(form, top=0, keys=[("↑↓", "scroll"), ("? / esc", "close")])
    while True:
        pressed = ui.read_key()
        if pressed in ("?", "esc", "enter", "q", "left", "backspace"):
            return
        step = {"up": -1, "k": -1, "down": 1, "j": 1, "pgup": -room, "pgdn": room,
                "home": -len(lines), "end": len(lines)}.get(pressed, 0)
        top, room = _draw_form(form, top=top + step, keys=[("↑↓", "scroll"), ("? / esc", "close")])


def _cancellable(menu: Any) -> Any:
    """Esc at any question inside *menu* abandons that action and redraws the menu."""
    @functools.wraps(menu)
    def run(*args: Any, **kwargs: Any) -> Any:
        while True:
            try:
                return menu(*args, **kwargs)
            except ui.Cancelled:
                if _INPUT_CLOSED:
                    return None
                print(ui.info("Cancelled; back to the menu."))
    return run


def choose(prompt: str, options: dict[str, str], *, title: str | None = None, glyph: str = "arrow",
           hints: dict[str, str] | None = None, icons: dict[str, str] | None = None,
           subtitle: str = "", layout: str = "auto") -> str:
    """Draw a framed menu and keep asking until a listed key (or a back word) is typed."""
    if _INPUT_CLOSED:
        return "q"
    if ui.FULLSCREEN:
        return _screen_choose(title or prompt.rstrip(": "), options, glyph, hints, icons, subtitle, layout)
    print(ui.menu(title or prompt.rstrip(": "), options, glyph=glyph, hints=hints,
                  icons=icons, subtitle=subtitle))
    keys = [k for k in options if k != "q"]
    numbered = [k for k in keys if k.isdigit()]
    span = f"{numbered[0]}-{numbered[-1]}" if len(numbered) == len(keys) > 1 else "/".join(keys)
    print(ui.keybar([(span, "choose"), ("q", options.get("q", "back").lower()),
                     ("Ctrl-C", "leave")]))
    while True:
        answer = ask(ui.prompt("Choose")).strip().lower()
        if answer in options:
            return answer
        if _INPUT_CLOSED or answer in _BACK_WORDS:
            return "q"
        if answer:
            print(ui.warn(f"{answer!r} is not on this menu. ") + ui.hint(
                "Type one of " + ", ".join(k for k in options if k != "q") + ", or q to go back."))


def confirm_exact(prompt: str, plan: dict[str, Any] | None = None) -> bool:
    """Require the literal phrase, not a y/yes, to authorize execution."""
    print(ui.info(prompt))
    while True:
        answer = ask(ui.prompt("Type EXECUTE to upload", options=["json"] if plan else [],
                               note="Enter cancels", placeholder="EXECUTE (Enter cancels)")).strip()
        if answer == "EXECUTE":
            return True
        if plan is not None and answer.lower() in ("j", "json"):
            print(json.dumps(plan, ensure_ascii=False, indent=2))
            continue
        if not answer:
            return False
        if answer.upper() == "EXECUTE":
            print(ui.warn("EXECUTE must be typed in capitals; nothing was uploaded."))
        else:
            print(ui.warn("Type exact EXECUTE to upload, or press Enter to cancel. Nothing was uploaded."))


def _human_size(size: Any) -> str:
    try:
        value = float(size)
    except (TypeError, ValueError):
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024 or unit == "GB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return "?"


_STATUS_LOOK = {
    "succeeded": ("ok", ui.GREEN), "uploaded": ("ok", ui.GREEN), "completed": ("ok", ui.GREEN),
    "skipped": ("skip", ui.GRAY), "failed": ("fail", ui.RED), "error": ("fail", ui.RED),
}


def _item_line(item: dict[str, Any]) -> list[str]:
    status = str(item.get("status") or "planned").lower()
    glyph, rgb = _STATUS_LOOK.get(status, ("plan", ui.VIOLET))
    mark = ui.icon(glyph)
    head = (ui.paint(mark, rgb, bold=True) + " " if mark else "") + ui.paint(
        str(item.get("filename") or item.get("source_name") or "file"), ui.WHITE, bold=True)
    meta = [ui.hint(_human_size(item.get("size_bytes"))), ui.hint(str(item.get("transport") or "")),
            ui.hint(f"collision: {item.get('collision')}") if item.get("collision") else ""]
    lines = [head + "  " + ui.paint(" · ", ui.DIM_GRAY).join(m for m in meta if m)]
    target = item.get("url") or item.get("remote_path")
    if target:
        lines.append("   " + ui.hint("→ ") + ui.value(str(target)))
    if item.get("error"):
        lines.extend(ui.wrap(str(item["error"]), 3, ui.error))
    for warning in item.get("warnings") or []:
        wrapped = ui.wrap(str(warning), 5)
        lines.append("   " + ui.warn(wrapped[0].strip()))
        lines.extend(ui.paint(row, ui.AMBER) for row in wrapped[1:])
    return lines


def show_plan(plan: dict[str, Any], plan_path: str) -> None:
    destination = plan.get("destination") or {}
    items = plan.get("items") or []
    failed = sum(1 for item in items if item.get("status") == "failed")
    lines = [ui.hint("Destination ") + ui.value(f"{destination.get('owner')}/{destination.get('repo')}")
             + ui.hint(" on ") + ui.value(str(destination.get("branch", "main"))), ""]
    for item in items:
        lines.extend(_item_line(item))
    subtitle = ui.chip(f"{len(items) - failed} ready", ui.VIOLET) + (
        ui.chip(f"{failed} blocked", ui.RED) if failed else "")
    print(ui.frame(ui.heading("plan", "Offline plan · nothing uploaded yet"), lines, subtitle=subtitle))
    print(ui.hint(f"  Offline plan saved: {os.path.basename(plan_path)} · deleted after this prompt"))


def show_result(result: dict[str, Any]) -> None:
    items = result.get("items") or []
    counts: dict[str, int] = {}
    lines: list[str] = []
    for item in items:
        status = str(item.get("status") or "").lower()
        counts[status] = counts.get(status, 0) + 1
        lines.extend(_item_line(item))
        output = str(item.get("output") or "").strip()
        if output and status == "succeeded":
            lines.extend("   " + ui.hint(row) for row in output.splitlines()[:4])
    for problem in result.get("errors") or []:
        lines.append(ui.error(str(problem)))
    done, bad = counts.get("succeeded", 0), counts.get("failed", 0)
    subtitle = ui.chip(f"{done} uploaded", ui.GREEN) + (ui.chip(f"{bad} failed", ui.RED) if bad else "") \
        + (ui.chip(f"{counts['skipped']} skipped", ui.GRAY) if counts.get("skipped") else "")
    print(ui.frame(ui.heading("upload", "Upload result"), lines or [ui.hint("No items were processed.")],
                   subtitle=subtitle))
    if bad:
        print(ui.info("Failed items stay in history: History → r retries only those."))
    if os.environ.get("GUPLOAD_MENU_JSON"):
        print(json.dumps(result, ensure_ascii=False, indent=2))


def expand_input(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    normalized = gupload_platform.normalize_inputs([value])
    if not normalized:
        return ""
    value = os.path.expanduser(normalized[0])
    return value if gupload.is_url(value) else os.path.abspath(value)


def expand_sources(values: list[str]) -> list[str]:
    expanded: list[str] = []
    for raw_value in values:
        value = expand_input(raw_value)
        if not value:
            continue
        if os.path.isdir(value):
            expanded.extend(sorted(
                str(path) for path in Path(value).rglob("*") if path.is_file()
            ))
        else:
            expanded.append(value)
    return expanded


_LAST_RESULT: dict[str, Any] = {}
_LAST_PLAN: dict[str, Any] = {}


def _plan_and_execute(inputs: list[str], *, names: list[str] | None = None,
                      path: str | None = None, preset: str | None = None,
                      collision: str | None = None, formats: list[str] | None = None,
                      retry_failed: bool = False, prepared_plan: dict | None = None) -> int:
    global _LAST_PLAN
    inputs = expand_sources(inputs)
    _LAST_RESULT.clear()
    _LAST_PLAN = {}
    if not inputs and not retry_failed:
        print(ui.info("No inputs selected; cancelled."))
        return 0
    if names is not None and len(names) != len(inputs):
        print(ui.error(f"Expected {len(inputs)} custom names; got {len(names)}.")
              + ui.hint(" Give one name per file, comma-separated, or leave blank."))
        return 2
    plan_directory = tempfile.TemporaryDirectory(prefix="gupload-menu-plan-")
    plan_path = str(Path(plan_directory.name) / "reviewed-plan.json")
    try:
        try:
            plan = prepared_plan if prepared_plan is not None else gupload.prepare_plan(
                inputs, _config(), names=names, path=path, preset=preset,
                collision=collision, formats=formats, retry_failed=retry_failed)
            gupload.save_plan(plan, plan_path)
        except (OSError, ValueError, TypeError) as exc:
            print(ui.error(f"Unable to create offline plan: {exc}"), file=sys.stderr)
            return 2
        _LAST_PLAN = plan
        _LAST_RESULT.update(plan)
        page("Review", "plan", "check the destination and files; exact EXECUTE uploads, Enter cancels")
        show_plan(plan, plan_path)
        if gupload.plan_failed(plan):
            return 1
        if not confirm_exact("Review the plan above. No upload has occurred.", plan):
            print(ui.info("Cancelled; plan was not executed."))
            return 0
        destination = plan["destination"]
        try:
            result = gupload.apply_saved_plan(
                plan_path, _config(), expect_repo=f"{destination['owner']}/{destination['repo']}")
        except (OSError, ValueError, TypeError) as exc:
            print(ui.error(str(exc)), file=sys.stderr)
            return 2
        _LAST_RESULT.clear()
        _LAST_RESULT.update(result)
        page("Result", "upload", "")
        show_result(result)
        return int(gupload.plan_failed(result))

    finally:
        plan_directory.cleanup()


def _config() -> dict[str, Any]:
    path = gupload_state.config_path() / "config.json"
    value = gupload_state.read_json(path, {})
    if not isinstance(value, dict):
        raise ValueError("Gupload config must be a JSON object.")
    return value


_SECRET_KEY = re.compile(r"(token|password|secret|credential|authorization|private[_-]?key|api[_-]?key)", re.I)
_LOG_SECRET = re.compile(
    r"(?i)\b(token|password|secret|credential|authorization|api[_-]?key)\b(\s*[:=]\s*)([^\s,;]+)"
)


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: "[REDACTED]" if _SECRET_KEY.search(str(key)) else _redact(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _redact_log(text: str) -> str:
    text = re.sub(
        r"(?i)\b(authorization\s*[:=]\s*)(?:bearer|basic)\s+\S+",
        r"\1[REDACTED]", text)
    text = re.sub(r"(?i)\bBearer\s+\S+", "Bearer [REDACTED]", text)
    return _LOG_SECRET.sub(r"\1\2[REDACTED]", text)


def _template_map(value: Any) -> dict[str, dict[str, Any]]:
    if isinstance(value, list):
        return {str(item.get("name")): item for item in value
                if isinstance(item, dict) and item.get("name")}
    if isinstance(value, dict):
        return value
    raise ValueError("Template state must be a JSON object or list.")


def _templates() -> dict[str, dict[str, Any]]:
    return _template_map(_read("templates.json", {}))


def _update_templates(change: Any) -> dict[str, dict[str, Any]]:
    def mutate(value: Any) -> dict[str, dict[str, Any]]:
        if not isinstance(value, (dict, list)):
            raise ValueError("Template state must be a JSON object or list.")
        templates = _template_map(value)
        change(templates)
        return templates
    return _update("templates.json", {}, mutate)

@_cancellable
def _template_menu() -> None:
    while True:
        templates = _templates()
        key = choose("Select: ", {"a": "Apply template", "c": "Create", "v": "View", "d": "Delete", "q": "Back"},
                     title="Templates", glyph="template",
                     icons={"a": "bolt", "c": "plus", "v": "eye", "d": "trash"},
                     hints={"a": "reuse saved folder, preset and naming",
                            "c": "save settings you upload with often",
                            "v": f"{len(templates)} saved", "d": "asks you to type DELETE <name>"})
        if key == "q":
            return
        if key == "v":
            lines = [f"  {ui.key(name)}  {ui.hint(json.dumps(value, ensure_ascii=False, sort_keys=True))}"
                     for name, value in templates.items()]
            _form_view(lines or [ui.info("No saved templates. Use Create to add one.")])
            continue
        if key == "c":
            name = ask(ui.prompt("Template name", example="artist-covers")).strip()
            if not name:
                continue
            print(ui.info("Every setting is optional: Enter skips it. Explicit values override the preset."))
            path = ask(ui.prompt("Destination folder under uploads/", default="automatic")).strip()
            presets = sorted(gupload.get_presets(_config()))
            if presets:
                for row in ui.wrap("Presets: " + ", ".join(presets), 2):
                    print(ui.hint(row))
            preset = ask(ui.prompt("Preset", default="none")).strip()
            collision = ask(ui.prompt("When the file exists", options=["skip-identical", "rename", "update"],
                                      default="config")).strip()
            formats = ask(ui.prompt("Link formats", default="config", example="mdimage,literal")).strip()
            pattern = ask(ui.prompt("Filename pattern", default="unchanged", example="{category}-{stem}.{ext}")).strip()
            setting: dict[str, Any] = {}
            if path: setting["path"] = path
            if preset: setting["preset"] = preset
            if collision: setting["collision"] = collision
            if formats: setting["formats"] = [v.strip() for v in formats.split(",") if v.strip()]
            if pattern:
                try:
                    gupload.apply_name_pattern(pattern, "example.png", "Images")
                except ValueError as exc:
                    print(ui.error(f"Invalid filename pattern: {exc}"))
                    continue
                setting["name_pattern"] = pattern
            _update_templates(lambda current: current.__setitem__(name, setting))
            print(ui.ok(f"Saved template {name!r}."))
            continue
        if key == "d":
            name = ask(ui.prompt("Template to delete", options=list(templates))).strip()
            if ask(ui.prompt(f"Type DELETE {name} to confirm")) == f"DELETE {name}":
                _update_templates(lambda current: current.pop(name, None))
                print(ui.ok(f"Deleted template {name!r}."))
            else:
                print(ui.info("Nothing deleted."))
            continue
        if key == "a":
            name = ask(ui.prompt("Template name", options=list(templates))).strip()
            template = templates.get(name)
            if not template:
                print(ui.warn("Template not found.") + ui.hint(" v lists the saved names."))
                continue
            values = collect_upload_inputs()
            if not values:
                continue
            try:
                apply_template(template, values)
            except ValueError as exc:
                print(ui.error(f"Cannot apply template: {exc}"))


def apply_name_pattern(pattern: str, source: str) -> str:
    source_name = gupload.source_basename(source)
    return gupload.apply_name_pattern(pattern, source_name, gupload.category_for_path(source_name))


def apply_template(template: dict[str, Any], values: list[str]) -> int:
    sources = expand_sources(values)
    preset = gupload.get_presets(_config()).get(template.get("preset"), {})
    pattern = template.get("name_pattern") or preset.get("name_pattern")
    names = ([apply_name_pattern(str(pattern), value) for value in sources] if pattern else None)
    return _plan_and_execute(
        sources,
        names=names,
        path=template.get("path"),
        preset=template.get("preset"),
        collision=template.get("collision"),
        formats=template.get("formats"),
    )


def collect_upload_inputs() -> list[str]:
    print(ui.info("One file, folder or URL per line; drag files in from Finder. Enter on an empty line finishes."))
    values: list[str] = []
    while True:
        value = ask(ui.prompt(f"Input {len(values)+1}", default="done" if values else "")).strip()
        if not value:
            break
        try:
            values.append(expand_input(value))
        except ValueError as exc:
            print(ui.warn(str(exc)))
    return values


_UPLOAD_OPTIONS = {"1": "File", "2": "Files", "3": "URL",
                   "4": "Folder", "5": "Picker", "6": "Finder",
                   "7": "Artist", "q": "Back"}


@_cancellable
def upload_workflow() -> None:
    while True:
        key = choose("Select: ", _UPLOAD_OPTIONS, title="Upload", glyph="upload",
                     icons={"1": "file", "2": "queue", "3": "link", "4": "folder", "5": "search",
                            "6": "eye", "7": "artist"},
                     hints={"1": "type or drag a path", "2": "one per line, Enter to finish",
                            "3": "http(s) link, downloaded then uploaded", "4": "every file inside, recursively",
                            "5": "open the system file picker", "6": "whatever is selected in Finder",
                            "7": "shared artwork discovery, or all audio"})
        if key == "q": return
        if key == "1":
            try:
                value = expand_input(ask(ui.prompt("File or folder path", example="~/Pictures/cover.jpg")))
            except ValueError as exc:
                print(ui.warn(str(exc)))
                continue
            if value and not (Path(value).is_file() or Path(value).is_dir()):
                print(ui.warn("Path is not a readable file or directory.")); continue
            values = [value] if value else []
        elif key == "2": values = collect_upload_inputs()
        elif key == "3":
            value = ask(ui.prompt("URL", example="https://example.com/image.png")).strip()
            values = [value] if urllib.parse.urlsplit(value).scheme in ("http", "https") else []
            if value and not values: print(ui.warn("Only http:// and https:// links can be fetched."))
        elif key == "4":
            folder = expand_input(ask(ui.prompt("Folder path")))
            if not folder or not Path(folder).is_dir(): print(ui.warn("Folder not found.")); continue
            values = sorted(str(p) for p in Path(folder).rglob("*") if p.is_file())
            print(ui.info(f"Selected {len(values)} files."))
        elif key == "5":
            values = gupload_platform.choose_files()
        elif key == "6":
            values = gupload_platform.finder_selection()
            if not values: print(ui.warn("No Finder selection was returned.") + ui.hint(" Select files in Finder first."))
        elif key == "7":
            artist_asset_workflow()
            continue
        else: continue
        values = expand_sources(values)
        if not values: print(ui.info("No files selected; cancelled.")); continue
        print(ui.ok(f"{len(values)} file{'s' if len(values) != 1 else ''} selected.")
              + ui.hint("  Press Enter at each question below to keep the automatic choice."))
        names_text = ask(ui.prompt("Custom filenames, comma-separated", default="automatic"))
        names = [n.strip() for n in names_text.split(",")] if names_text else None
        path = ask(ui.prompt("Folder under uploads/", default="automatic", example="artists/Name")).strip() or None
        presets = gupload.get_presets(_config())
        if presets:
            for row in ui.wrap("Presets: " + ", ".join(sorted(presets)), 2):
                print(ui.hint(row))
        preset = (ask(ui.prompt("Preset", default="none")).strip() or None) if presets else None
        _plan_and_execute(values, names=names, path=path, preset=preset)


def artist_asset_workflow() -> None:
    kind = choose("Artist files: ", {"1": "Artwork set", "2": "All audio", "q": "Back"},
                  title="Artist files", glyph="artist", icons={"1": "image", "2": "music"},
                  hints={"1": "album covers; artist-root logo and photo", "2": "every audio file in the folder"})
    if kind == "q": return
    source = expand_input(ask(ui.prompt("Artist folder", example="~/Music/Artist")))
    if not source:
        print(ui.info("No artist folder selected."))
        return
    artist_dir = Path(source)
    if not artist_dir.is_dir():
        print(ui.warn("Artist folder not found."))
        return
    if kind == "1":
        files = discover_artwork(artist_dir)
        label = "artist assets"
    elif kind == "2":
        files = sorted(str(path) for path in artist_dir.rglob("*")
                       if path.is_file() and path.suffix.lower() in gupload.AUDIO_EXT)
        label = "artist audio"
    else:
        return
    if not files:
        print(ui.warn(f"No {label} found under {artist_dir}."))
        return
    print(ui.ok(f"Found {len(files)} {label} files:"))
    for path in files:
        print(f"    {ui.hint(path)}")
    _plan_and_execute(files)




def _folder_workspace_menu(workspace: Path) -> None:
    """Reopen, review, sync, or explicitly remove one retained working copy."""
    manifest = gupload_workspace.load_workspace(workspace, allow_incomplete=True)
    while True:
        complete = manifest.get('complete', True)
        choices = {'o': 'Open folder', 'r': 'Review sync' if complete else 'Resume download',
                   'd': 'Remove local', 'q': 'Back'}
        choice = choose('Workspace: ', choices,
                        title='Folder workspace', glyph='folder',
                        hints={'o': 'open the local files to edit, move, rename, or add items',
                               'r': ('compare against the checkout and review all remote changes' if complete
                                     else 'continue downloading the original snapshot'),
                               'd': 'remove this local copy after confirmation'},
                        subtitle=ui.hint(manifest['folder']))
        if choice == 'q':
            return
        try:
            if choice == 'o':
                target = workspace / gupload_workspace.FILES
                if not gupload_platform.open_target(str(target)):
                    print(ui.warn('Could not open the folder; local copy: ') + ui.value(str(target)))
            elif choice == 'd':
                print(ui.warn('This removes the local working copy and any unsynced edits.'))
                if ask(ui.prompt('Type DELETE LOCAL to remove this workspace', note='Enter keeps it')) == 'DELETE LOCAL':
                    gupload_workspace.remove_workspace(workspace)
                    print(ui.ok('Local workspace removed.'))
                    return
            elif choice == 'r':
                cfg = _config()
                if not complete:
                    page('Resume checkout', 'folder', 'continue downloading the selected folder')
                    print(ui.info('Resuming the original folder snapshot…'))
                    sys.stdout.flush()
                    gupload_workspace.resume_checkout(workspace, cfg)
                    manifest = gupload_workspace.load_workspace(workspace)
                    print(ui.ok('Folder checkout completed.'))
                    if not gupload_platform.open_target(str(workspace / gupload_workspace.FILES)):
                        print(ui.warn('Could not open the local folder; use Open folder in the workspace menu.'))
                    continue
                plan = gupload_workspace.prepare_sync(workspace, cfg)
                if not plan['changes']:
                    print(ui.info('No local changes to sync.'))
                    continue
                page('Review folder', 'folder', 'review additions, updates and deletions before syncing')
                destination = plan['destination']
                print(ui.info(f"Destination: {destination['owner']}/{destination['repo']}@{destination['branch']}"))
                print(ui.info(f"Folder: {plan['folder']} · {len(plan['changes'])} change(s)"))
                print(ui.hint('Renames appear as an addition and a deletion; empty folders are not stored by Git.'))
                for warning in plan['warnings']:
                    print(ui.warn(warning))
                for change in plan['changes']:
                    action = change['action'].upper()
                    color = ui.RED if action == 'DELETE' else ui.GREEN if action == 'ADD' else ui.VIOLET
                    print(ui.paint(action.ljust(7), color, bold=True) + ' ' + ui.value(change['path']))
                if not confirm_exact('Review the complete folder changes above. Nothing has been uploaded.', plan):
                    print(ui.info('Folder sync cancelled; the local copy is retained.'))
                    continue
                print(ui.info('Uploading folder changes and updating the branch…'))
                sys.stdout.flush()
                commit = gupload_workspace.apply_sync(plan, _config())
                manifest = gupload_workspace.load_workspace(workspace)
                print(ui.ok(f'Folder synced in commit {commit[:12]}.'))
        except KeyboardInterrupt:
            print(ui.warn('Interrupted; the local workspace is retained. Check the branch before retrying a sync.'))
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            print(ui.error(str(exc)), file=sys.stderr)


def _folder_workspaces_menu() -> None:
    paths = gupload_workspace.workspaces()
    if not paths:
        print(ui.info('No folder workspaces. Browse a folder and choose Checkout.'))
        return
    options, hints, usable = {}, {}, {}
    for path in paths:
        try:
            manifest = gupload_workspace.load_workspace(path, allow_incomplete=True)
        except (OSError, ValueError, KeyError):
            continue
        key = str(len(usable) + 1)
        usable[key] = path
        options[key] = manifest['folder'] + '  @ ' + manifest['destination']['branch']
        if not manifest.get('complete', True):
            options[key] += '  (incomplete)'
        hints[key] = str(path / gupload_workspace.FILES)
    if not usable:
        print(ui.warn('No readable folder workspaces were found.'))
        return
    options['q'] = 'Back'
    choice = choose('Workspace: ', options, title='Folder workspaces', glyph='folder', hints=hints, layout='list')
    if choice in usable:
        _folder_workspace_menu(usable[choice])


def remote_browse() -> None:
    """Navigate repository files; network and desktop actions are always explicit."""
    folder, parents = None, []
    while True:
        try:
            cfg = _config()
            listing = gupload.list_remote(cfg, folder)
        except (OSError, RuntimeError, ValueError) as exc:
            print(ui.error(str(exc)), file=sys.stderr)
            choice = choose('Browse: ', {'w': 'Workspaces', 'r': 'Retry', 'q': 'Back'},
                            title='Browse', glyph='cloud',
                            hints={'w': 'open a retained local folder workspace',
                                   'r': 'try loading the remote folder again'})
            if choice == 'w':
                _folder_workspaces_menu()
                continue
            if choice == 'r':
                continue
            return
        items = listing.get("items", [])
        entries = {str(index): item for index, item in enumerate(items, 1)}
        options = {key: str(item.get("name", "file")) + ("/" if item.get("type") == "dir" else "")
                   for key, item in entries.items()}
        hints = {key: str(item.get("path", "")) for key, item in entries.items()}
        icons = {key: "folder" if item.get("type") == "dir" else "file" for key, item in entries.items()}
        options.update({"g": "GitHub", "p": "Chrome", "r": "Refresh", "c": "Checkout", "w": "Workspaces"})
        hints.update({"g": "open this folder on GitHub", "p": "open this folder in a Chrome app window",
                      "r": "reload files from the repository",
                      "c": "download this folder into a retained editable workspace",
                      "w": "reopen or review your retained folder workspaces"})
        if parents:
            options["u"], hints["u"] = "Up", "return to the parent folder"
        options["q"] = "Back"
        selected = choose("Browse: ", options, title="Browse", glyph="cloud", hints=hints, icons=icons,
                          subtitle=ui.hint(folder or "uploads/"), layout="list")
        if selected == "q":
            return
        if selected == "u" and parents:
            folder = parents.pop()
        elif selected == "w":
            _folder_workspaces_menu()
        elif selected == "c":
            prefix = cfg.get('repo_path_prefix', '').strip('/')
            target = folder or (prefix + '/uploads' if prefix else 'uploads')
            page('Checkout folder', 'folder', 'download this folder and its subfolders into a local workspace')
            print(ui.info(f'Downloading {target}; this may take a while for large folders.'))
            sys.stdout.flush()
            count = 0
            def progress(relative):
                nonlocal count
                count += 1
                if count % 25 == 0:
                    print(ui.hint(f'Downloading file {count}: {relative}'))
                    sys.stdout.flush()
            try:
                workspace = gupload_workspace.checkout_folder(cfg, target, progress=progress)
                print(ui.ok(f'Checked out {count} file(s). Local copy: ') + ui.value(str(workspace / gupload_workspace.FILES)))
                if not gupload_platform.open_target(str(workspace / gupload_workspace.FILES)):
                    print(ui.warn('Could not open the local folder; use Open folder in the workspace menu.'))
                _folder_workspace_menu(workspace)
            except KeyboardInterrupt:
                print(ui.info('Folder checkout interrupted.'))
            except (OSError, RuntimeError, ValueError, KeyError) as exc:
                print(ui.error(str(exc)), file=sys.stderr)
        elif selected in {"g", "p"}:
            prefix = cfg.get("repo_path_prefix", "").strip("/")
            target = folder or (prefix + "/uploads" if prefix else "uploads")
            url = gupload.GitHubRepo(cfg, "").web_url(target, directory=True)
            if not gupload_platform.open_target(url, app_window=selected == "p"):
                print(ui.warn("The browser could not be opened. ") + ui.value(url))
        elif selected in entries:
            item = entries[selected]
            if item.get("type") == "dir":
                parents.append(folder)
                folder = item["path"]
            else:
                _remote_file_menu(cfg, item)


def _remote_file_menu(cfg, item):
    options = {"g": "GitHub", "p": "Chrome", "d": "Download", "v": "View", "e": "Edit", "c": "Copy", "q": "Back"}
    hints = {"g": "open this file on GitHub", "p": "open GitHub's file viewer in a Chrome app window",
             "d": "save a copy to a path you choose", "v": "preview text here, or open media in its default viewer",
             "e": "edit a temporary copy, then review an update to this exact destination",
             "c": "copy the GitHub URL"}
    url = gupload.GitHubRepo(cfg, "").web_url(item["path"])
    while True:
        action = choose("File: ", options, title="File", glyph="file", hints=hints,
                        subtitle=ui.hint(item["path"]))
        if action == "q":
            return
        try:
            if action in {"g", "p"}:
                if not gupload_platform.open_target(url, app_window=action == "p"):
                    print(ui.warn("The browser could not be opened. ") + ui.value(url))
            elif action == "c":
                if not gupload_platform.clipboard_set(url):
                    print(ui.value(url))
            elif action == "d":
                default = str(Path.home() / "Downloads" / item["path"].rsplit("/", 1)[-1])
                target = ask(ui.prompt("Save to", default=default)).strip() or default
                target = Path(expand_input(target))
                target.parent.mkdir(parents=True, exist_ok=True)
                gupload.download_remote(cfg, item["path"], target)
                print(ui.ok("Downloaded: ") + ui.value(str(target)))
            elif action in {"v", "e"}:
                local = gupload_browse.checkout(cfg, item)
                print(ui.info("Working copy retained at: ") + ui.value(str(local)))
                if action == "v":
                    preview = gupload_browse.preview_lines(local)
                    if preview is not None:
                        _form_view([ui.value(str(local)), "", *[row for line in preview for row in ui.wrap(line)]])
                    elif local.suffix.lower() in gupload.IMAGE_EXT | gupload.AUDIO_EXT | gupload.VIDEO_EXT | gupload.DOC_EXT:
                        if not gupload_platform.open_target(str(local)):
                            print(ui.warn("No viewer opened; open the retained file manually."))
                    else:
                        print(ui.info("No preview available. The downloaded copy is retained."))
                    continue
                if gupload.source_blob_sha(local) != item.get("sha"):
                    raise ValueError("Remote file changed since browsing; refresh before editing. Download retained.")
                original_hash = gupload.source_sha256(local)
                gupload_browse.open_editor(local)
                page("Edit", "file", "save the working copy, then review its upload plan")
                print(ui.info("Working copy retained at: ") + ui.value(str(local)))
                review = choose("After saving: ", {"r": "Review", "q": "Back"}, title="Edit", glyph="file",
                                hints={"r": "build a reviewed update plan after saving your changes"})
                if review != "r":
                    continue
                if gupload.source_sha256(local) == original_hash:
                    print(ui.info("File is unchanged; no update is needed."))
                    continue
                plan = gupload_browse.prepare_update(local, cfg, _config(), item)
                _plan_and_execute([str(local)], prepared_plan=plan)
                # Reload the directory so subsequent edits use the new remote identity.
                return
        except (OSError, RuntimeError, ValueError) as exc:
            print(ui.error(str(exc)), file=sys.stderr)


def _history() -> list[dict[str, Any]]:
    records = gupload.read_history()
    if not isinstance(records, list):
        raise ValueError("History state must be a JSON list.")
    return records


def _record_name(record: dict[str, Any]) -> str:
    return str(record.get("filename", record.get("source_name", "file")))


@_cancellable
def history_menu() -> None:
    while True:
        records = _history()
        failed_count = sum(1 for r in records if str(r.get("status", "")).lower() in {"failed", "error"} or r.get("error"))
        key = choose("Select: ", {"v": "Search", "c": "Copy", "e": "Export",
                                  "m": "Markdown", "h": "HTML", "r": "Retry",
                                  "p": "Repeat", "q": "Back"},
                     title="History", glyph="history",
                     icons={"v": "search", "c": "copy", "e": "export", "m": "file", "h": "image",
                            "r": "retry", "p": "bolt"},
                     hints={"v": "filter by name, path or status", "c": "puts a link on the clipboard",
                            "e": "every record to a file", "m": "list of links", "h": "image grid page",
                            "r": f"{failed_count} failed" if failed_count else "nothing failed",
                            "p": _record_name(records[-1]) if records else "no uploads yet"},
                     subtitle=ui.hint(f"{len(records)} records"))
        if key == "q": return
        if not records and key != "p":
            print(ui.empty_state("No uploads recorded yet.", "Main menu → 1 Upload", title="History"))
            continue
        query = ""
        rows = records
        if key == "v":
            query = ask(ui.prompt("Search", note="Enter to show all")).casefold().strip()
            rows = [r for r in records if _fuzzy_score(query, json.dumps(r, ensure_ascii=False)) is not None]
            rows.sort(key=lambda row: -(_fuzzy_score(query, json.dumps(row, ensure_ascii=False)) or 0))
            output = []
            for i, record in enumerate(rows, 1):
                status = str(record.get("status", "")).lower()
                look = ui.error if status in {"failed", "error"} or record.get("error") else ui.ok
                output.append(f"  {ui.key(str(i).rjust(3))}  " + look(ui.paint(_record_name(record), ui.WHITE))
                              + "  " + ui.hint(str(record.get("url") or record.get("error") or "")))
            if not rows:
                output = [ui.info("No records match that search.")]
            _form_view(output)
        elif key == "c":
            for i, record in enumerate(records, 1):
                print(f"  {ui.key(str(i).rjust(3))}  {ui.paint(_record_name(record), ui.WHITE)}  {ui.hint(str(record.get('url', '')))}")
            try: index = int(ask(ui.prompt("Number to copy", default=str(len(records))) ) or len(records)) - 1
            except ValueError: continue
            if 0 <= index < len(records):
                url = str(records[index].get("url", ""))
                if url and gupload_platform.clipboard_set(url): print(ui.ok(f"Copied {url}"))
                elif url: print(ui.warn("Clipboard is unavailable; URL: ") + ui.value(url))
        elif key == "e":
            fmt = ask(ui.prompt("Format", options=["json", "csv"], default="json")).strip().lower() or "json"
            target = ask(ui.prompt("Output file", example=f"~/Desktop/gupload-history.{fmt}"))
            if not target.strip(): print(ui.info("No file given; nothing exported.")); continue
            destination = Path(expand_input(target))
            destination.parent.mkdir(parents=True, exist_ok=True)
            if fmt == "json": destination.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            elif fmt == "csv":
                import csv
                keys = sorted({k for row in records for k in row})
                with destination.open("w", encoding="utf-8", newline="") as f:
                    writer = csv.DictWriter(f, fieldnames=keys); writer.writeheader(); writer.writerows(records)
            else: print(ui.warn("Choose json or csv.")); continue
            print(ui.ok(f"Exported {len(records)} records to {destination}"))
        elif key in ("m", "h"):
            suffix = "md" if key == "m" else "html"
            target = ask(ui.prompt("Gallery output file", example=f"~/Desktop/gupload-gallery.{suffix}"))
            if not target.strip(): print(ui.info("No file given; nothing written.")); continue
            destination = Path(expand_input(target))
            if key == "m":
                content = "\n".join(f"- [{r.get('filename', r.get('source_name','file'))}]({r.get('url','')})" for r in records) + "\n"
            else:
                content = "<!doctype html><meta charset='utf-8'><title>Gupload gallery</title><main>" + "".join(
                    f"<figure><a href='{html.escape(str(r.get('url','')), quote=True)}'><img loading='lazy' src='{html.escape(str(r.get('url','')), quote=True)}' alt='{html.escape(str(r.get('filename','file')), quote=True)}'></a><figcaption>{html.escape(str(r.get('filename','file')))}</figcaption></figure>"
                    for r in records) + "</main>"
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(content, encoding="utf-8")
            print(ui.ok(f"Gallery written to {destination}"))
        elif key == "r":
            if not failed_count:
                print(ui.ok("No failed history items."))
                continue
            _plan_and_execute([], retry_failed=True)
        elif key == "p":
            last = records[-1] if records else None
            src = last and (last.get("source") or last.get("source_path") or last.get("filepath")
                            or last.get("file_path") or last.get("path"))
            if src: _plan_and_execute([str(src)])
            else: print(ui.info("No previous upload source is available."))


def _favorite_path(value: Any) -> str:
    if isinstance(value, dict):
        return str(value.get("path") or value.get("source") or value.get("filepath")
                   or value.get("file_path") or value.get("source_path") or "")
    return str(value)


def _favorites() -> list[Any]:
    value = _read("favorites.json", [])
    if isinstance(value, dict) and any(key in value for key in ("path", "source", "filepath", "file_path")):
        return [value]
    if isinstance(value, dict):
        return list(value.values())
    if isinstance(value, list):
        return value
    raise ValueError("Favorites state must be a JSON list or object.")


def _update_favorites(change: Any) -> list[Any]:
    def mutate(value: Any) -> list[Any]:
        if not isinstance(value, (list, dict)):
            raise ValueError("Favorites state must be a JSON list or object.")
        if isinstance(value, dict) and any(key in value for key in ("path", "source", "filepath", "file_path")):
            favorites = [value]
        elif isinstance(value, list):
            favorites = value
        else:
            favorites = list(value.values())
        change(favorites)
        return favorites
    return _update("favorites.json", [], mutate)


@_cancellable
def favorites_menu() -> None:
    while True:
        favorites = _favorites()
        key = choose("Select: ", {"v": "View", "a": "Add file or URL", "u": "Upload a favorite", "d": "Remove", "q": "Back"},
                     title="Favorites", glyph="star", icons={"v": "eye", "a": "plus", "u": "upload", "d": "trash"},
                     hints={"v": f"{len(favorites)} saved", "a": "keep a path you upload again and again",
                            "u": "plan + review, like any upload", "d": "forget one (the file stays)"})
        if key == "q": return
        if not favorites and key != "a":
            print(ui.empty_state("No favorites saved.", "a  Add file or URL", title="Favorites"))
            continue
        if key in ("v", "u", "d"):
            rows = [f"  {ui.key(str(i).rjust(3))}  {ui.paint(_favorite_path(item), ui.WHITE)}"
                    for i, item in enumerate(favorites, 1)]
            if key == "v":
                _form_view(rows or [ui.info("No favorites saved.")])
            else:
                print("\n".join(rows))
        if key == "a":
            value = expand_input(ask(ui.prompt("File path or URL")))
            if value:
                _update_favorites(lambda current: current.append(value) if value not in
                                  [_favorite_path(item) for item in current] else None)
                print(ui.ok(f"Added {value}"))
        elif key in ("u", "d"):
            try: index = int(ask(ui.prompt("Favorite number"))) - 1
            except ValueError: continue
            if not 0 <= index < len(favorites): continue
            if key == "u": _plan_and_execute([_favorite_path(favorites[index])])
            else:
                item = favorites[index]
                _update_favorites(lambda current: current.remove(item) if item in current else None)
                print(ui.ok(f"Removed {_favorite_path(item)}"))

def queue_results(queue: list[dict[str, Any]], inputs: list[str], result: dict[str, Any],
                  eligible: tuple[str, ...] = ("pending",), queue_ids: set[str] | None = None) -> None:
    """Account only completed outcomes; planned and unresolved entries remain retryable."""
    successful = {"succeeded", "skipped", "uploaded", "completed"}
    failed = {"failed", "error"}
    result_items = result.get("items", [])
    requested = set(inputs)
    for item in queue:
        source = item.get("source")
        if item.get("status", "pending") not in eligible:
            continue
        if queue_ids is not None and item.get("id") not in queue_ids:
            continue
        if queue_ids is None and source not in requested:
            continue
        normalized = expand_input(str(source))
        is_directory = bool(normalized and os.path.isdir(normalized))
        states: list[str] = []
        for result_item in result_items:
            result_source = str(result_item.get("source", ""))
            matches = result_source == normalized
            if is_directory and not matches:
                try:
                    matches = os.path.commonpath([normalized, result_source]) == normalized
                except ValueError:
                    matches = False
            if not matches:
                continue
            status = str(result_item.get("status", "")).lower()
            if result_item.get("error") or status in failed:
                states.append("failed")
            elif status in successful:
                states.append("completed")
            else:
                states.append("pending")
        if "failed" in states:
            item["status"] = "failed"
        elif states and all(state == "completed" for state in states):
            item["status"] = "completed"
        elif not states and result.get("errors"):
            item["status"] = "failed"


def _queue_item(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        return {"id": uuid.uuid4().hex, "source": value, "status": "pending"}
    if not isinstance(value, dict):
        raise ValueError("Queue entries must be strings or JSON objects.")
    item = dict(value)
    item.setdefault("id", uuid.uuid4().hex)
    item["source"] = str(item.get("source") or item.get("filepath") or item.get("file_path") or item.get("path") or "")
    status = str(item.get("status", "pending")).lower()
    item["status"] = {"completed": "completed", "uploaded": "completed", "succeeded": "completed",
                      "done": "completed", "error": "failed"}.get(status, status)
    return item


def _queue() -> list[dict[str, Any]]:
    return _update_queue(lambda queue: None)


def _update_queue(change: Any) -> list[dict[str, Any]]:
    def mutate(value: Any) -> list[dict[str, Any]]:
        if not isinstance(value, list):
            raise ValueError("Queue state must be a JSON list.")
        queue = [_queue_item(item) for item in value]
        change(queue)
        return queue
    return _update("upload_queue.json", [], mutate)


@_cancellable
def queue_menu() -> None:
    while True:
        queue = _queue()
        counts = {state: sum(1 for item in queue if item.get("status", "pending") == state)
                  for state in ("pending", "failed", "completed")}
        key = choose("Select: ", {"a": "Add inputs", "v": "View", "r": "Remove one", "p": "Process pending",
                                  "f": "Retry", "c": "Clear queue", "q": "Back"},
                     title="Queue", glyph="queue",
                     icons={"a": "plus", "v": "eye", "r": "trash", "p": "upload", "f": "retry", "c": "trash"},
                     hints={"a": "collect now, upload later", "v": f"{len(queue)} items",
                            "p": f"{counts['pending']} pending", "f": f"{counts['failed']} failed",
                            "c": "asks you to type CLEAR QUEUE"},
                     subtitle=ui.hint(f"{counts['pending']} pending · {counts['failed']} failed · {counts['completed']} done"))
        if key == "q": return
        if not queue and key not in ("a",):
            print(ui.empty_state("The queue is empty.", "a  Add inputs, or start the clipboard monitor", title="Queue"))
            continue
        if key == "a":
            additions = [{"id": uuid.uuid4().hex, "source": value, "status": "pending"}
                         for value in collect_upload_inputs() if value]
            if additions:
                _update_queue(lambda current: current.extend(additions))
                print(ui.ok(f"Queued {len(additions)} input{'s' if len(additions) != 1 else ''}."))
        if key in ("v", "r"):
            rows = []
            for i, item in enumerate(queue, 1):
                status = item.get("status", "pending")
                look = {"failed": ui.error, "completed": ui.ok}.get(status, lambda t: ui._status("dot", ui.VIOLET, t))
                rows.append(f"  {ui.key(str(i).rjust(3))}  " + look(ui.paint(str(item.get("source")), ui.WHITE)) + "  " + ui.hint(status))
            if key == "v":
                _form_view(rows or [ui.info("The queue is empty.")])
            else:
                print("\n".join(rows))
        if key == "r":
            try: index = int(ask(ui.prompt("Queue number to remove"))) - 1
            except ValueError: continue
            if 0 <= index < len(queue):
                ident = queue[index]["id"]
                _update_queue(lambda current: current.__setitem__(
                    slice(None), [item for item in current if item.get("id") != ident]))
        elif key == "c":
            if ask(ui.prompt("Type CLEAR QUEUE to confirm")) == "CLEAR QUEUE":
                _update_queue(lambda current: current.clear())
                print(ui.ok("Queue cleared."))
            else:
                print(ui.info("Queue left as it was."))
        elif key in ("p", "f"):
            eligible = ("pending",) if key == "p" else ("failed",)
            selected = [item for item in queue if item.get("status", "pending") in eligible]
            sources = [str(item["source"]) for item in selected if item.get("source")]
            if not sources: print(ui.info("No eligible queue items.")); continue
            ids = {item["id"] for item in selected}
            _plan_and_execute(sources)

            def account(current: list[dict[str, Any]]) -> None:
                queue_results(current, sources, _LAST_RESULT, eligible, ids)
            _update_queue(account)


def clipboard_monitor() -> None:
    """Opt-in clipboard watcher. Candidates are queued, never auto-uploaded."""
    print(ui.frame(_content_heading("clipboard", "Monitor"), [
        ui.paint("Copied file paths and links are added to the queue as you copy them.", ui.WHITE),
        ui.hint("Nothing uploads by itself: process the queue later, review the plan, type EXECUTE."),
        ui.hint("Ctrl-C stops watching."),
    ]))
    if not gupload_platform.clipboard_available():
        print(ui.error("Clipboard monitoring is unavailable: no compatible clipboard utility was found."), file=sys.stderr)
        return
    if ask(ui.prompt("Type MONITOR to start", note="Enter goes back")) != "MONITOR": return
    print(ui.ok("Watching the clipboard…"))
    last = None
    try:
        while True:
            value = gupload_platform.clipboard_get()
            if value and value != last:
                last = value
                candidate = expand_input(value)
                if candidate and (Path(candidate).is_file() or urllib.parse.urlsplit(candidate).scheme in ("http", "https")):
                    entry = {"id": uuid.uuid4().hex, "source": candidate, "status": "pending"}
                    _update_queue(lambda queue: queue.append(entry))
                    print(ui.ok("Queued ") + ui.value(candidate))
            time.sleep(1)
    except (KeyboardInterrupt, EOFError):
        print("\n" + ui.info("Clipboard monitor stopped."))


def configure() -> None:
    path = gupload_state.config_path() / "config.json"
    cfg = gupload_state.read_json(path, {})
    shown = _redact(cfg) if isinstance(cfg, dict) else {}
    width = max((len(str(k)) for k in shown), default=0)
    print(ui.frame(_content_heading("cog", "Settings"),
                   [f"{ui.key(str(k).ljust(width))}  {ui.value(json.dumps(v, ensure_ascii=False))}" for k, v in sorted(shown.items())]
                   or [ui.hint("config.json is empty.")], subtitle=ui.hint(str(path))))
    print(ui.info('Values are JSON: strings in quotes ("main"), numbers bare (95), true/false.'))
    key = ask(ui.prompt("Key to change", note="Enter goes back")).strip()
    if not key: return
    current = shown.get(key)
    raw = ask(ui.prompt(f"New value for {key}", default=json.dumps(current, ensure_ascii=False) if key in shown and current != "[REDACTED]" else ""))
    if not raw.strip(): print(ui.info("Unchanged.")); return
    try: value = json.loads(raw)
    except json.JSONDecodeError: print(ui.warn("Value must be valid JSON.") + ui.hint(' Wrap text in quotes, e.g. "main".')); return

    def mutate(current: Any) -> dict[str, Any]:
        if not isinstance(current, dict):
            raise ValueError("Gupload config must be a JSON object.")
        current[key] = value
        return current
    gupload_state.update_json(path, {}, mutate)
    print(ui.ok(f"Saved {key}."))


@_cancellable
def logs_stats_help() -> None:
    while True:
        key = choose("Select: ", {"l": "View log", "s": "Stats", "c": "Config summary", "h": "How the menu works", "q": "Back"},
                     title="Help", glyph="help",
                     icons={"l": "log", "s": "chart", "c": "cog", "h": "help"},
                     hints={"l": "last 20 KB, secrets redacted", "s": "uploads so far",
                            "c": "current settings, secrets redacted", "h": "plan, review, EXECUTE"})
        if key == "q": return
        if key == "l":
            log_path = Path(os.environ.get("GUPLOAD_LOG", "/tmp/gupload.log"))
            if log_path.exists():
                print(_redact_log(log_path.read_text(encoding="utf-8", errors="replace")[-20000:]))
            else: print(ui.info(f"No log file at {log_path}"))
        elif key == "s":
            records = _history(); failed = sum(1 for x in records if x.get("error") or x.get("status") in ("failed", "error"))
            print(ui.frame(_content_heading("chart", "Stats"), [
                f"{ui.hint('History  ')}{ui.value(str(len(records)))} records",
                f"{ui.hint('Uploaded ')}{ui.paint(str(len(records) - failed), ui.GREEN, bold=True)}",
                f"{ui.hint('Failed   ')}{ui.paint(str(failed), ui.RED if failed else ui.GRAY, bold=True)}",
            ]))
        elif key == "c":
            print(json.dumps(_redact(_config()), ensure_ascii=False, indent=2, sort_keys=True))
        elif key == "h":
            print(ui.frame(_content_heading("help", "How the menu works"), [
                ui.paint("1  Pick what to upload. 2  gupload builds an offline plan: destination, names,", ui.WHITE),
                ui.paint("   collisions and warnings. 3  Nothing is sent until you type EXECUTE.", ui.WHITE),
                "",
                f"{ui.key('↑↓ j k')}   {ui.hint('move through a menu; Enter picks the highlighted row')}",
                f"{ui.key('1-9 a-z')}  {ui.hint('jump straight to that row')}",
                f"{ui.key('q')}        {ui.hint('back out of any menu (b, esc and backspace work too)')}",
                f"{ui.key('Enter')}    {ui.hint('at a question, an empty answer takes the [default] shown')}",
                f"{ui.key('Esc')}      {ui.hint('at a question, drops the action and returns to its menu')}",
                f"{ui.key('↑↓ PgUp')}  {ui.hint('at a question, scroll what the page printed above it')}",
                f"{ui.key('json')}     {ui.hint('at the EXECUTE prompt, prints the full plan')}",
                f"{ui.key('Ctrl-C')}   {ui.hint('leave gupload')}",
                "",
                ui.hint("Browsing is read-only; edits need a reviewed update and exact EXECUTE."),
                ui.hint("NO_COLOR or GUPLOAD_PLAIN=1: no colour.  GUPLOAD_ICONS=nerd|unicode|ascii: icon set."),
                ui.hint("GUPLOAD_FULLSCREEN=0: scroll in the terminal instead of taking over the page."),
            ]))


_MAIN_OPTIONS = {"1": "Upload", "2": "Browse", "3": "History", "4": "Favorites", "5": "Queue",
                 "6": "Templates", "7": "Monitor", "8": "Settings", "9": "Help",
                 "q": "Quit"}


def _main_hints() -> dict[str, str]:
    hints = {"1": "files, folders, URLs, Finder, artist assets", "2": "browse files, open, download or review edits",
             "3": "search, copy links, export, galleries, retry", "4": "paths you upload often",
             "5": "collect now, upload later", "6": "saved folder + preset + naming",
             "7": "queue whatever you copy (opt-in)", "8": "owner, repo, branch, defaults",
             "9": "log, stats, how plans work"}
    try:
        pending = sum(1 for item in _queue() if item.get("status", "pending") == "pending")
        if pending: hints["5"] = f"{pending} pending, ready to process"
        count = len(_history())
        hints["3"] += f" · {count} record{'s' if count != 1 else ''}"
    except (OSError, ValueError):
        pass
    return hints


def main(argv: list[str] | None = None) -> int:
    if argv not in (None, [], ["--menu"]):
        return 2
    if ui.fullscreen_supported():
        ui.enter_fullscreen()
    try:
        return _main_loop()
    finally:
        ui.leave_fullscreen()


def _main_loop() -> int:
    if not ui.FULLSCREEN:
        print(ui.banner("offline-first uploader for GitHub"))
    while True:
        if not ui.FULLSCREEN:
            print()
        key = choose("Select: ", _MAIN_OPTIONS, title="Dashboard", glyph="upload",
                     icons={"1": "upload", "2": "cloud", "3": "history", "4": "star", "5": "queue",
                            "6": "template", "7": "clipboard", "8": "cog", "9": "help"},
                     hints=_main_hints())
        if key == "q": return 0
        try:
            if key == "1": upload_workflow()
            elif key == "2": remote_browse()
            elif key == "3": history_menu()
            elif key == "4": favorites_menu()
            elif key == "5": queue_menu()
            elif key == "6": _template_menu()
            elif key == "7": clipboard_monitor()
            elif key == "8": configure()
            elif key == "9": logs_stats_help()
        except ui.Cancelled:
            if not _INPUT_CLOSED:
                print(ui.info("Cancelled; back to the menu."))
        except (OSError, ValueError, RuntimeError) as exc:
            print(ui.error(str(exc)), file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
