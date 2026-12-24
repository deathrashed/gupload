"""Full interactive upload with real terminal input and a denied-network transport."""
import fcntl
import json
import os
from pathlib import Path
import pty
import select
import shutil
import struct
import subprocess
import termios
import time

import pytest


@pytest.mark.parametrize('columns,rows', [(60,20),(127,16),(127,14),(40,18),(100,40)])
def test_finder_upload_prompt_fits_and_execute_reaches_transport(tmp_path,columns,rows):
    source=tmp_path/'upload.txt'; source.write_bytes(b'reviewed fixture')
    cfg=tmp_path/'config/gupload'; cfg.mkdir(parents=True)
    (cfg/'config.json').write_text(json.dumps({'owner':'owner','repo':'repo','branch':'main',
                                             'public_repo':False,'allowed_destinations':['owner/repo']}))
    receipt=tmp_path/'receipt.json'
    scripts=Path(__file__).parents[1]/'scripts'
    harness=tmp_path/'terminal_upload.py'
    harness.write_text('''import base64,json,socket,sys
sys.path.insert(0,sys.argv[1])
import gupload,gupload_menu,gupload_platform
source,receipt=sys.argv[2:]
def reject(*args,**kwargs):raise AssertionError('Live network is forbidden')
socket.socket.connect=reject
socket.socket.connect_ex=reject
def request(method,url,token,data=None,headers=None):
    if url.endswith('/user'):return {'login':'fixture'}
    if url.endswith('/repos/owner/repo'):return {'private':True}
    if '/contents/' in url:
        if method=='GET':raise gupload.GitHubError(method,url,404)
        if method=='PUT':
            open(receipt,'w').write(json.dumps({'content':base64.b64decode(data['content']).decode(),'path':url.split('/contents/')[1]}))
            return {'content':{'download_url':'https://example.invalid/upload.txt','sha':'fixture','path':url.split('/contents/')[1]}}
    raise AssertionError('Unexpected request')
gupload.api_request=request
gupload.get_token=lambda cfg:'offline-fixture'
gupload_platform.finder_selection=lambda:[source]
gupload_platform.clipboard_set=lambda text:False
raise SystemExit(gupload_menu.main())
''')
    master,slave=pty.openpty()
    fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',rows,columns,0,0))
    env={**os.environ,'XDG_CONFIG_HOME':str(cfg.parent),'TERM':'xterm-256color','GUPLOAD_PLAIN':'1','GUPLOAD_ICONS':'ascii'}
    env.pop('COLUMNS',None); env.pop('LINES',None)
    process=subprocess.Popen([shutil.which('python3'),str(harness),str(scripts),str(source),str(receipt)],
                             stdin=slave,stdout=slave,stderr=slave,env=env)
    os.close(slave)
    captured,pending=bytearray(),bytearray()
    def until(marker):
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if marker in pending:
                end=pending.index(marker)+len(marker); result=bytes(pending[:end]); del pending[:end]; return result
            if select.select([master],[],[],0.1)[0]:
                try:data=os.read(master,65536)
                except OSError:break
                if not data:break
                captured.extend(data); pending.extend(data)
        raise AssertionError(f'Missing {marker!r}: {pending.decode(errors="replace")}')
    snapshots=[]
    def prompt(label,placeholder):
        until(label.encode()); until(placeholder.encode()); until(b'C')
        screen=bytes(captured).rsplit(b'\x1b[H\x1b[2J',1)[-1]
        snapshots.append(screen)
    try:
        until(b'\x1b[?25l'); os.write(master,b'1')
        until(b'\x1b[?25l'); os.write(master,b'6')
        prompt('Custom filenames','Enter for automatic'); os.write(master,b'\r')
        prompt('Folder under uploads/','Enter for automatic'); os.write(master,b'\r')
        prompt('Preset','Enter for none'); os.write(master,b'\r')
        prompt('Type EXECUTE','EXECUTE (Enter cancels)')
        for screen in snapshots:
            assert screen.count(b'\n') < rows, 'Prompt overflowed the real split-pane height'
        if (columns,rows)==(127,14):
            os.write(master,b'EX')
            until('❯ EX'.encode()); until(b'C')
            fcntl.ioctl(master,termios.TIOCSWINSZ,struct.pack('HHHH',18,60,0,0))
            until('❯ EX'.encode()); until(b'C')
            os.write(master,b'ECUTE\r')
        else:
            os.write(master,b'EXECUTE\r')
        until(b'\x1b[?25l')
        assert receipt.exists(), captured.decode(errors='replace')
        assert json.loads(receipt.read_text())['content'] == 'reviewed fixture'
        # Result output can have its own acknowledgement before Upload and Dashboard.
        for _ in range(4):
            os.write(master,b'q')
            deadline=time.monotonic()+8
            while time.monotonic()<deadline and b'\x1b[?25l' not in pending and b'\x1b[?1049l' not in pending:
                if select.select([master],[],[],0.1)[0]:
                    try:data=os.read(master,65536)
                    except OSError:break
                    if not data:break
                    captured.extend(data); pending.extend(data)
            if b'\x1b[?1049l' in pending:
                until(b'\x1b[?1049l')
                break
            until(b'\x1b[?25l')
        else:
            raise AssertionError('Back navigation did not leave the upload flow')
        process.wait(timeout=5)
        assert process.returncode==0
        assert b'Traceback' not in captured
    finally:
        if process.poll() is None:process.terminate(); process.wait(timeout=3)
        os.close(master)
