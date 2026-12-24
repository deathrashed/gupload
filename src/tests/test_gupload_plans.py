import json
from pathlib import Path

import pytest
import gupload
import gupload_menu as menu


@pytest.mark.parametrize('change', ['source', 'destination', 'integrity'])
def test_reviewed_plan_rejects_changes_before_credentials(tmp_path, monkeypatch, change):
    source = tmp_path / 'landscape.png'; source.write_bytes(b'reviewed')
    cfg = {'owner':'owner', 'repo':'repo', 'public_repo':False}
    saved = tmp_path / 'plan.json'
    plan = gupload.prepare_plan([str(source)], cfg, preset='mit')
    gupload.save_plan(plan, saved)
    if change == 'source':
        source.write_bytes(b'changed')
    elif change == 'destination':
        cfg = {**cfg, 'repo':'different'}
    else:
        altered = json.loads(saved.read_text()); altered['items'][0]['remote_path'] = 'uploads/elsewhere.png'
        saved.write_text(json.dumps(altered))
    monkeypatch.setattr(gupload, 'get_token', lambda cfg: pytest.fail('read credentials before validation'))
    with pytest.raises(ValueError):
        gupload.apply_saved_plan(saved, cfg, expect_repo='owner/repo')
    assert gupload.read_history() == []


def test_tui_revalidates_after_confirmation_without_calling_cli(tmp_path, monkeypatch):
    source = tmp_path / 'landscape.png'; source.write_bytes(b'reviewed')
    monkeypatch.setattr(menu, '_config', lambda: {'owner':'owner','repo':'repo'})
    monkeypatch.setattr(gupload, 'main', lambda *args: pytest.fail('TUI called CLI'))
    monkeypatch.setattr(gupload, 'get_token', lambda cfg: pytest.fail('read credentials before validation'))
    def confirm(*args):
        source.write_bytes(b'changed during review')
        return True
    monkeypatch.setattr(menu, 'confirm_exact', confirm)
    assert menu._plan_and_execute([str(source)]) == 2
    assert gupload.read_history() == []


def test_shared_preparation_applies_presets_and_explicit_overrides(tmp_path):
    source = tmp_path / 'landscape.png'; source.write_bytes(b'fixture')
    cfg = {'owner':'owner','repo':'repo','presets':{'custom':{
        'path':'images/artwork','formats':['mdimage'],'collision':'rename',
        'name_pattern':'chosen-{stem}.{ext}'}}}
    before = json.loads(json.dumps(cfg))
    plan = gupload.prepare_plan([str(source)], cfg, preset='custom', collision='update', formats=['literal'])
    item = plan['items'][0]
    assert item['remote_path'] == 'uploads/images/artwork/chosen-landscape.png'
    assert item['collision'] == 'update'
    assert item['formats'] == ['literal']
    assert cfg == before
    with pytest.raises(ValueError, match='Unknown preset'):
        gupload.prepare_plan([str(source)], cfg, preset='missing')
