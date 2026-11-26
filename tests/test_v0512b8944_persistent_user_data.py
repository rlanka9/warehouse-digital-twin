import json
from pathlib import Path
import studio.app as appmod


def test_pytest_persistence_is_isolated_from_user_library():
    assert appmod.PERSISTENT_DATA_ROOT.name == '.studio_test_state'
    assert appmod.ANALYTICS_RUN_DIR.parent == appmod.PERSISTENT_DATA_ROOT
    assert appmod.OBSERVED_BASELINE_FILE.parent == appmod.PERSISTENT_DATA_ROOT


def test_default_user_data_root_is_version_independent(monkeypatch, tmp_path):
    monkeypatch.delitem(__import__('sys').modules, 'pytest', raising=False)
    monkeypatch.delenv('PYTEST_CURRENT_TEST', raising=False)
    monkeypatch.delenv('WDT_DATA_DIR', raising=False)
    monkeypatch.delenv('WAREHOUSE_TWIN_DATA_DIR', raising=False)
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    assert appmod._default_data_root() == tmp_path / 'WarehouseDigitalTwinData'


def test_legacy_run_and_baseline_migration(monkeypatch, tmp_path):
    legacy=tmp_path/'legacy_state'; legacy_runs=legacy/'simulation_runs'; legacy_runs.mkdir(parents=True)
    run={'session_id':'legacy-1','metrics':{'orders_completed':7}}
    (legacy_runs/'run_legacy.json').write_text(json.dumps(run), encoding='utf-8')
    baseline={'metrics':{'orders_per_hour':12.3},'source':'warehouse'}
    (legacy/'observed_as_is_baseline.json').write_text(json.dumps(baseline), encoding='utf-8')
    dest=tmp_path/'stable'; runs=dest/'simulation_runs'; base=dest/'observed_as_is_baseline.json'
    monkeypatch.setattr(appmod,'ANALYTICS_RUN_DIR',runs)
    monkeypatch.setattr(appmod,'OBSERVED_BASELINE_FILE',base)
    monkeypatch.setattr(appmod,'_legacy_state_candidates',lambda:[legacy])
    # bypass pytest migration guard for this focused migration unit test
    monkeypatch.delitem(__import__('sys').modules,'pytest',raising=False)
    monkeypatch.delenv('PYTEST_CURRENT_TEST',raising=False)
    result=appmod._migrate_legacy_user_state()
    assert result == {'runs':1,'baseline':1}
    assert json.loads((runs/'run_legacy.json').read_text())['session_id']=='legacy-1'
    assert json.loads(base.read_text())['source']=='warehouse'
