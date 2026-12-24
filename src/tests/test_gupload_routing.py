"""Characterization captured from 9a9cec5 before refactoring, plus source checks."""
import builtins
import json
from pathlib import Path

import gupload
from gupload_routing import SourceFacts, route_destination


def test_1000_recorded_destinations_without_source_io(monkeypatch):
    cases = json.loads((Path(__file__).parent / 'fixtures/routing-9a9cec5.json').read_text())
    def reject(*args, **kwargs):
        raise AssertionError('pure routing attempted source I/O')
    monkeypatch.setattr(builtins, 'open', reject)
    monkeypatch.setattr(gupload.os, 'listdir', reject)
    assert len(cases) == 1000
    for case in cases:
        assert list(route_destination(case['cfg'], case['source'], SourceFacts(**case['facts']),
                                      case['name'], case['override'])) == case['expected']


def test_source_inspection_preserves_package_and_metadata(tmp_path, monkeypatch):
    project = tmp_path / 'package'; project.mkdir()
    (project / 'pyproject.toml').write_text('[project]\nname="package"')
    script = project / 'src/main.py'; script.parent.mkdir(); script.write_text('print(1)')
    facts = gupload.inspect_source({}, str(script))
    assert facts.category == 'Scripts'
    assert facts.package == (True, str(project), 'src/main.py')
    assert gupload.build_repo_path({}, str(script))[0].endswith('/scripts/python/package/src/main.py')
    audio = tmp_path / '01 song.flac'; audio.write_bytes(b'fixture')
    monkeypatch.setattr(gupload, 'extract_audio_metadata', lambda path: ('Tag Artist', 'Tag Title'))
    cfg = {'use_audio_metadata': True}
    assert gupload.inspect_source(cfg, str(audio)).metadata == ('Tag Artist', 'Tag Title')
    assert gupload.build_repo_path(cfg, str(audio))[0].endswith('/audio/Tag-Artist-Tag-Title.flac')


def test_routing_no_longer_hashes_nonexistent_sources():
    assert gupload.build_repo_path({'dedup_strategy': 'hash', 'append_short_hash': True},
                                   '/missing/landscape.png') == ('uploads/images/landscape.png', 'Images')
