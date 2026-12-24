import os
from unittest.mock import patch

import pytest
import gupload_ui as ui
import gupload_menu as menu


@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setenv('GUPLOAD_ICONS', 'ascii')
    monkeypatch.setenv('GUPLOAD_PLAIN', '1')
    monkeypatch.setattr(ui, 'FULLSCREEN', True)
    monkeypatch.setattr(ui, '_inset', 0)
    monkeypatch.setattr(menu, '_INPUT_CLOSED', False)
    monkeypatch.setattr(menu, '_CURSOR', {})
    monkeypatch.setattr(menu, '_FORM', None)
    monkeypatch.setattr(menu, '_tab', lambda: 'github.com/owner/repository-with-a-very-long-name')
    monkeypatch.setattr(ui, '_raw', lambda text: None)
    def resize(width, height):
        monkeypatch.setattr(ui.shutil, 'get_terminal_size', lambda *args: os.terminal_size((width,height)))
    return resize


@pytest.mark.parametrize('width,height', [(40,18),(67,24),(80,28),(112,40),(160,48)])
def test_header_frame_and_footer_fit_cell_width(terminal, width, height):
    terminal(width,height)
    head = ui.header('Templates and upload naming options', tab='github.com/'+'音楽'*40)
    limit = ui._layout()[0]
    assert all(ui.visible_width(line) <= limit for line in head)
    frame = ui.frame('Very long title '*20, ['Artist 音楽 '+('x'*150)], subtitle='Long status '*30)
    assert all(ui.visible_width(line) == limit for line in frame.splitlines())
    foot = ui.footer([('↑↓','navigate'),('enter','select'),('/','filter'),('?','help'),('q','back')])
    assert all(ui.visible_width(line) <= limit for line in foot.splitlines())
    if height < 28:
        assert len(head) == 4


def test_menu_filter_matches_descriptions_and_requires_second_enter(terminal, monkeypatch, capsys):
    terminal(80,24)
    keys = iter(['/', *'saved', 'enter', 'enter'])
    monkeypatch.setattr(ui, 'read_key', lambda: next(keys))
    assert menu._screen_choose('Dashboard', {'1':'Upload','6':'Templates','q':'Quit'}, 'upload',
                               {'1':'files and folders','6':'saved naming choices'}, None, '') == '6'
    output = capsys.readouterr().out
    assert 'github.com/' not in output
    assert 'FILTER' in output and 'saved' in output
    assert output.index('FILTER') < output.rindex('Templates')
    assert 'No matching actions' not in output
    assert menu._CURSOR['Dashboard'] == 1


def test_empty_filter_cannot_select_an_action(terminal, monkeypatch, capsys):
    terminal(40,18)
    keys = iter(['/', *'nothing', 'enter', 'enter', 'esc', 'q'])
    monkeypatch.setattr(ui, 'read_key', lambda: next(keys))
    assert menu._screen_choose('Upload', {'1':'File','q':'Back'}, 'upload', None, None, '') == 'q'
    assert 'No matching actions' in capsys.readouterr().out


def test_help_returns_to_same_selection_and_resize_preserves_it(terminal, monkeypatch, capsys):
    terminal(67,24)
    keys = iter(['down', '?', 'esc', 'resize', 'enter'])
    monkeypatch.setattr(ui, 'read_key', lambda: next(keys))
    assert menu._screen_choose('Dashboard', {'1':'Upload','2':'History','q':'Quit'}, 'upload',
                               {'2':'search recorded outcomes'}, None, '') == '2'
    assert 'Uploads require review and confirmation' in capsys.readouterr().out


def test_short_terminal_keeps_selected_row_and_footer_visible(terminal, monkeypatch, capsys):
    terminal(40,18)
    keys = iter(['end','enter'])
    snapshots = []
    def read():
        snapshots.append(capsys.readouterr().out)
        return next(keys)
    monkeypatch.setattr(ui, 'read_key', read)
    options = {str(i):f'Action {i}' for i in range(1,10)} | {'q':'Quit'}
    assert menu._screen_choose('Dashboard', options, 'upload', None, None, '') == '9'
    for snapshot in snapshots:
        assert len(snapshot.splitlines()) <= 18
        assert 'q quit' in snapshot
    assert 'Action 9' in snapshots[-1]
    assert 'of 9' in snapshots[-1]


def test_ctrl_c_from_help_closes_cleanly(terminal, monkeypatch):
    terminal(80,24)
    keys = iter(['?',KeyboardInterrupt()])
    def read():
        key = next(keys)
        if isinstance(key,BaseException):raise key
        return key
    monkeypatch.setattr(ui, 'read_key', read)
    assert menu._screen_choose('Dashboard', {'1':'Upload','q':'Quit'}, 'upload', None, None, '') == 'q'
    assert menu._INPUT_CLOSED


def test_real_terminal_filter_help_resize_and_exit(tmp_path):
    """Exercise cbreak key parsing and terminal resize, not only render helpers."""
    import fcntl
    from pathlib import Path
    import pty
    import select
    import struct
    import subprocess
    import termios
    import time

    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH',40,100,0,0))
    env = {**os.environ, 'XDG_CONFIG_HOME':str(tmp_path / 'config'), 'TERM':'xterm-256color',
           'GUPLOAD_ICONS':'ascii', 'GUPLOAD_PLAIN':'1'}
    env.pop('COLUMNS',None); env.pop('LINES',None)
    launcher = Path(__file__).parents[1] / 'bin/gupload'
    process = subprocess.Popen([str(launcher),'--menu'], stdin=slave,stdout=slave,stderr=slave,env=env)
    os.close(slave)
    captured, pending = bytearray(), bytearray()
    def read_until(marker):
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if marker in pending:
                end = pending.index(marker) + len(marker)
                segment = bytes(pending[:end])
                del pending[:end]
                return segment
            if select.select([master],[],[],0.1)[0]:
                try:
                    data = os.read(master,65536)
                except OSError:
                    break
                if not data:break
                captured.extend(data); pending.extend(data)
        raise AssertionError(f'Terminal did not show {marker!r}: {pending.decode(errors="replace")}')
    try:
        read_until(b'\x1b[?25l')
        os.write(master,b'?')
        read_until(b'? / esc')
        os.write(master,b'\x1b')
        read_until(b'\x1b[?25l')
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH',20,60,0,0))
        resized = read_until(b'\x1b[?25l')
        assert 'G U P L O A D' in resized.decode()
        os.write(master,b'/upload\r')
        read_until(b'esc clears')
        read_until(b'\x1b[?25l')
        os.write(master,b'\r')
        upload_menu = read_until(b'\x1b[?25l')
        assert b'File' in upload_menu and b'Folder' in upload_menu
        os.write(master,b'q')
        dashboard = read_until(b'\x1b[?25l')
        assert b'q quit' in dashboard
        os.write(master,b'q')
        read_until(b"\x1b[?1049l")
        process.wait(timeout=8)
        # Read final cursor and alternate-screen restoration after the process exits.
        while select.select([master],[],[],0.1)[0]:
            try:data=os.read(master,65536)
            except OSError:break
            if not data:break
            captured.extend(data)
        assert process.returncode == 0
        assert b'\x1b[?1049h' in captured and b'\x1b[?1049l' in captured
        assert b'Traceback' not in captured
    finally:
        if process.poll() is None:
            process.terminate(); process.wait(timeout=3)
        os.close(master)


def test_clipping_retains_focus_color_without_bleeding_into_border(monkeypatch):
    monkeypatch.delenv('GUPLOAD_PLAIN', raising=False)
    monkeypatch.delenv('NO_COLOR', raising=False)
    monkeypatch.setenv('FORCE_COLOR','1')
    monkeypatch.setenv('TERM','xterm-256color')
    colored = ui.paint('Selected 音楽 with a long description', ui.SELECTED, bold=True)
    clipped = ui._clip(colored,12)
    assert ui.visible_width(clipped) <= 12
    assert clipped.startswith('\x1b[')
    assert clipped.endswith('…\x1b[0m')
    assert 'Selected' in ui.strip(clipped)


@pytest.mark.parametrize('width', [40,67,80,112,160])
def test_action_cards_are_framed_and_fit_without_descriptions(terminal, width):
    terminal(width,48)
    cards, columns = ui.menu_cards(menu._MAIN_OPTIONS, 1)
    assert 1 <= columns <= 5
    assert all(ui.visible_width(line) <= ui._layout()[0] for line in cards)
    text = '\n'.join(cards)
    assert 'BROWSE' in text and 'MONITOR' in text
    assert 'Browse remote' not in text and 'Clipboard monitor' not in text
    assert '╭' in text or '+' in text
    rows = ui.menu_rows({'1':'Browse','q':'Back'},0,hints={'1':'unique description'})
    assert 'unique description' not in '\n'.join(rows)


def test_card_navigation_uses_arrow_grid(terminal, monkeypatch):
    terminal(112,48)
    keys = iter(['right','enter'])
    monkeypatch.setattr(ui, 'read_key', lambda: next(keys))
    assert menu._screen_choose('Dashboard',menu._MAIN_OPTIONS,'upload',None,None,'',layout='auto') == '2'


def test_upload_input_cursor_targets_field_when_footer_wraps(terminal,monkeypatch,capsys):
    terminal(40,18)
    raw=[]
    monkeypatch.setattr(ui,'_raw',raw.append)
    form={'section':'Upload','glyph':'upload','blurb':'','lines':['selected upload.txt']}
    keys=[('enter','confirm'),('esc','back'),('↑↓','scroll'),('←→','edit'),('ctrl-u','clear')]
    menu._draw_form(form,question=['Type EXECUTE to upload'],keys=keys)
    lines=capsys.readouterr().out.splitlines()
    question_row=next(index for index,line in enumerate(lines) if 'Type EXECUTE to upload' in line)
    assert raw[-1] == f'\x1b[{question_row+2};1H', 'The input must land directly below its question'
    assert len(lines) < 18


def test_selected_description_is_attached_to_the_action_frame(terminal,monkeypatch,capsys):
    terminal(80,24)
    monkeypatch.setattr(ui,'read_key',lambda:'q')
    menu._screen_choose('Upload',{'1':'File','q':'Back'},'upload',{'1':'Unique action explanation'},None,'',layout='auto')
    lines=capsys.readouterr().out.splitlines()
    description=next(line.strip() for line in lines if 'Unique action explanation' in line)
    assert description.startswith('╰') and '┤' in description and '├' in description and description.endswith('╯')
    assert sum('Unique action explanation' in line for line in lines)==1
    assert len(lines) < 24


def test_hint_frame_has_no_info_heading_or_repeated_path(terminal,monkeypatch,capsys):
    terminal(100,36)
    monkeypatch.setattr(ui,'read_key',lambda:'q')
    menu._screen_choose('Browse',{'1':'video/','q':'Back'},'cloud',
                        {'1':'Open the selected folder'},None,'uploads/',layout='list')
    output=capsys.readouterr().out
    assert 'Info' not in output
    assert output.count('uploads/') == 1
    top_row=next(line for line in output.splitlines() if line.startswith('│') and '╭' in line and '╮' in line)
    assert top_row.count('╭') == 1 and top_row.count('╮') == 1
    hint_row=next(line for line in output.splitlines() if 'Open the selected folder' in line)
    assert '┤' in hint_row and '├' in hint_row


def test_hint_panel_continues_from_parent_frame(terminal):
    terminal(100,40)
    parent=ui.frame('', ['action 1','action 2'], width=80).splitlines()
    panel=ui.attached_information(parent, 'Selected action', notices=['more detail'], width=80)
    lines=panel.splitlines()
    assert all(ui.visible_width(line)==80 for line in lines)
    assert '╭' in lines[-4] and '╮' in lines[-4]
    assert '┤' in lines[-3] and '├' in lines[-3]
    assert 'Selected action' in lines[-3]
    assert lines[-2].strip().startswith('│') and 'more detail' in lines[-2]
    assert lines[-1].strip().endswith('╯')


@pytest.mark.parametrize(('mode','expected'), [('nerd','\U000f06e8'), ('unicode','✧'), ('ascii','*')])
def test_hint_panel_marks_context_with_lightbulb(terminal,monkeypatch,mode,expected):
    terminal(80,30)
    monkeypatch.setenv('GUPLOAD_ICONS',mode)
    parent=ui.frame('', ['action'], width=72).splitlines()
    panel=ui.attached_information(parent, 'Helpful context', width=72)
    hint_edge=panel.splitlines()[-2]
    visible=ui.strip(hint_edge)
    assert expected in visible and visible.index(expected) < visible.index('Helpful context')
    assert all(ui.visible_width(line)==72 for line in panel.splitlines())


@pytest.mark.parametrize('width',[38,65,100,125])
def test_hint_panel_path_is_a_top_right_inset_badge(terminal,width):
    terminal(width,36)
    path='uploads/audio/DJ Premier'
    panel=ui.attached_information(ui.frame('', ['file actions'], width=width).splitlines(),
                                  'Open or edit this file', top_right=path, width=width)
    lines=panel.splitlines()
    assert all(ui.visible_width(line)==width for line in lines)
    assert path[:min(8,max(1,width//2-8))] in ui.strip(lines[1])
    assert '┤' in lines[1] and '├' in lines[1]


def test_filter_fuzzy_matches_across_label_and_description(terminal,monkeypatch,capsys):
    terminal(100,36)
    keys=iter(['/', *'tmplt', 'enter', 'enter'])
    monkeypatch.setattr(ui,'read_key',lambda:next(keys))
    assert menu._screen_choose('Actions', {'1':'Audio','2':'Templates','q':'Back'}, 'help',
                               {'2':'saved naming presets'}, None, '', layout='list')=='2'
    output=capsys.readouterr().out
    assert 'Templates' in output and 'No matching actions' not in output


@pytest.mark.parametrize('width',[38,65,101,125])
def test_connected_frame_badges_fit_terminal_cells(terminal,width):
    terminal(width+2,40)
    panel=ui.attached_frame(['body'],top=[ui.key('FILTER')],
                            bottom=['RESULTS  199','SELECTED  0'],width=width)
    lines=panel.splitlines()
    assert all(ui.visible_width(line)==width for line in lines)
    assert len(lines)==7
    assert '┤' in lines[1] and '├' in lines[1]
    assert '┤' in lines[-2] and '├' in lines[-2]
    assert '╭' in lines[0] and '╰' in lines[-1]
    assert 'body' in lines[3]


def test_action_panel_uses_existing_page_header_without_a_duplicate_title(terminal,monkeypatch,capsys):
    terminal(100,40)
    raw=[]
    monkeypatch.setattr(ui,'_raw',raw.append)
    form={'section':'Apply template','glyph':'template','blurb':'','lines':[]}
    menu._draw_form(form,question=['Template name'],keys=[('enter','confirm'),('esc','back')])
    lines=capsys.readouterr().out.splitlines()
    assert not any('Apply template' in line for line in lines)
    question_row=next(index for index,line in enumerate(lines) if 'Template name' in line)
    assert raw[-1] == f'\x1b[{question_row+2};1H'
    assert len(lines) < 40


def test_fullscreen_page_content_does_not_repeat_section_title(terminal,monkeypatch):
    terminal(80,30)
    monkeypatch.setattr(ui,'FULLSCREEN',True)
    assert menu._content_heading('chart','Stats')==''
    monkeypatch.setattr(ui,'FULLSCREEN',False)
    assert 'Stats' in menu._content_heading('chart','Stats')


def test_dashboard_does_not_repeat_repository_in_hint_panel(monkeypatch):
    seen={}
    def choose(*args,**kwargs):
        seen.update(kwargs)
        return 'q'
    monkeypatch.setattr(menu,'choose',choose)
    assert menu._main_loop()==0
    assert 'subtitle' not in seen


def test_context_hint_uses_lavender_theme_color(terminal,monkeypatch):
    terminal(80,30)
    monkeypatch.setenv('GUPLOAD_PLAIN','0')
    monkeypatch.setenv('FORCE_COLOR','1')
    monkeypatch.setenv('TERM','xterm-256color')
    monkeypatch.delenv('NO_COLOR',raising=False)
    panel=ui.attached_information(ui.frame('', ['action'], width=72).splitlines(),
                                  'Helpful context', width=72)
    assert '\x1b[1;38;2;92;90;106m' in panel


def test_favorites_view_opens_a_waitable_read_page(terminal,monkeypatch,capsys):
    terminal(100,36)
    monkeypatch.setattr(menu,'_favorites',lambda:['~/Music/album-cover.jpg'])
    choices=iter(['v','q'])
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    reads=[]
    monkeypatch.setattr(ui,'read_key',lambda:reads.append('read') or 'enter')
    menu.favorites_menu()
    assert reads==['read']
    assert '~/Music/album-cover.jpg' in capsys.readouterr().out


def test_history_search_fuzzy_matches_and_waits_for_continue(terminal,monkeypatch,capsys):
    terminal(100,36)
    monkeypatch.setattr(menu,'_history',lambda:[{'filename':'Sleepwalker','url':'https://example.test/sleepwalker.png',
                                                 'status':'completed'}])
    monkeypatch.setattr(menu,'ask',lambda prompt:'slp')
    choices=iter(['v','q'])
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    reads=[]
    monkeypatch.setattr(ui,'read_key',lambda:reads.append('read') or 'enter')
    menu.history_menu()
    output=capsys.readouterr().out
    assert reads==['read']
    assert 'Sleepwalker' in output


def test_template_view_waits_for_continue(terminal,monkeypatch,capsys):
    terminal(100,36)
    monkeypatch.setattr(menu,'_templates',lambda:{'covers':{'path':'artists/example'}})
    choices=iter(['v','q'])
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:next(choices))
    reads=[]
    monkeypatch.setattr(ui,'read_key',lambda:reads.append('read') or 'enter')
    menu._template_menu()
    assert reads==['read']
    assert 'covers' in capsys.readouterr().out


@pytest.mark.parametrize('error',[KeyboardInterrupt,EOFError])
def test_view_interrupt_closes_cleanly(terminal,monkeypatch,error):
    terminal(100,36)
    monkeypatch.setattr(menu,'_favorites',lambda:['/tmp/example'])
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:'v')
    def interrupt():
        raise error
    monkeypatch.setattr(ui,'read_key',interrupt)
    assert menu.favorites_menu() is None
    assert menu._INPUT_CLOSED


def test_interrupt_in_carried_output_closes_menu(terminal,monkeypatch):
    terminal(100,36)
    monkeypatch.setattr(menu,'_pending',lambda:['one','two','three'])
    def interrupt():
        raise KeyboardInterrupt
    monkeypatch.setattr(ui,'read_key',interrupt)
    assert menu._screen_choose('Dashboard',{'1':'Upload','q':'Quit'},'upload',None,None,'')=='q'
    assert menu._INPUT_CLOSED


def test_scrolling_menu_views_work_with_piped_input(tmp_path):
    import json
    import subprocess
    from pathlib import Path
    config=tmp_path/'gupload'
    data=config/'data'
    data.mkdir(parents=True)
    (config/'config.json').write_text(json.dumps({'owner':'example','repo':'example','branch':'main'}))
    (data/'favorites.json').write_text(json.dumps(['/tmp/favorite.txt']))
    (data/'upload_queue.json').write_text(json.dumps([{'id':'one','source':'/tmp/queued.txt','status':'pending'}]))
    (data/'history.json').write_text(json.dumps([{'filename':'past.txt','status':'completed','url':'https://example.test/past'}]))
    env={**os.environ,'XDG_CONFIG_HOME':str(tmp_path),'GUPLOAD_FULLSCREEN':'0','GUPLOAD_PLAIN':'1'}
    launcher=Path(__file__).parents[1]/'bin'/'gupload'
    result=subprocess.run([str(launcher),'--menu'],input='4\nv\nq\n5\nv\nq\n3\nv\n\nq\nq\n',
                          text=True,capture_output=True,env=env,timeout=10)
    assert result.returncode==0, result.stderr
    assert all(value in result.stdout for value in ('favorite.txt','queued.txt','past.txt'))
    assert '\x1b[H\x1b[2J' not in result.stdout


def test_invalid_input_returns_to_upload_menu_without_traceback(tmp_path):
    import json
    import subprocess
    from pathlib import Path
    config=tmp_path/'gupload'
    config.mkdir()
    (config/'config.json').write_text(json.dumps({'owner':'example','repo':'example','branch':'main'}))
    env={**os.environ,'XDG_CONFIG_HOME':str(tmp_path),'GUPLOAD_FULLSCREEN':'0','GUPLOAD_PLAIN':'1'}
    launcher=Path(__file__).parents[1]/'bin'/'gupload'
    result=subprocess.run([str(launcher),'--menu'],input='1\n1\nftp://example.test/file\nq\nq\n',
                          text=True,capture_output=True,env=env,timeout=10)
    assert result.returncode==0, result.stderr
    assert 'Unsupported input URL' in result.stdout
    assert 'Traceback' not in result.stderr


def test_blank_artist_folder_does_not_scan_current_directory(monkeypatch,capsys):
    monkeypatch.setattr(menu,'choose',lambda *args,**kwargs:'1')
    monkeypatch.setattr(menu,'ask',lambda prompt:'')
    monkeypatch.setattr(menu,'discover_artwork',lambda path:pytest.fail('blank path must not scan'))
    menu.artist_asset_workflow()
    assert 'No artist folder selected' in capsys.readouterr().out


def test_filter_keeps_current_browse_path_visible(terminal,monkeypatch,capsys):
    terminal(100,36)
    keys=iter(['/','esc','q'])
    snapshots=[]
    def read():
        snapshots.append(capsys.readouterr().out)
        return next(keys)
    monkeypatch.setattr(ui,'read_key',read)
    menu._screen_choose('Browse',{'1':'cover.png','q':'Back'},'cloud',
                        {'1':'open file'},None,'uploads/audio/DJ Premier',layout='list')
    assert 'FILTER' in snapshots[1]
    assert 'uploads/audio/DJ Premier' in snapshots[1]


@pytest.mark.parametrize(('width','height'),[(30,14),(30,18),(40,14),(40,18),(60,18),(80,24)])
def test_browse_filter_and_location_fit_split_panes(terminal,monkeypatch,capsys,width,height):
    terminal(width,height)
    keys=iter(['/','esc','q'])
    snapshots=[]
    def read():
        snapshots.append(capsys.readouterr().out)
        return next(keys)
    monkeypatch.setattr(ui,'read_key',read)
    options={str(i):f'file-{i}.txt' for i in range(1,16)} | {'q':'Back'}
    hints={str(i):f'uploads/audio/DJ Premier/file-{i}.txt' for i in range(1,16)}
    menu._screen_choose('Browse',options,'cloud',hints,None,'uploads/audio/DJ Premier',layout='list')
    assert all(len(snapshot.splitlines()) < height for snapshot in snapshots)
    assert all(ui.visible_width(line) <= width for snapshot in snapshots for line in snapshot.splitlines())
    assert all('Browse' in snapshot for snapshot in snapshots)
    assert 'FILTER' in snapshots[1] and 'uploads/' in snapshots[1]
    assert 'esc cancel' in snapshots[1] and 'q back' in snapshots[-1]


def test_scrolling_menu_keeps_back_only_in_footer(monkeypatch):
    monkeypatch.setattr(ui,'FULLSCREEN',False)
    panel=ui.strip(ui.menu('Upload',{'1':'File','q':'Back'}))
    assert 'File' in panel and 'Back' not in panel
