from pathlib import Path
import json
import pytest
import run_eval
from scripts import preflight
from modelcfg import load_config

ROOT = Path(__file__).resolve().parents[1]


def test_final_config_covers_four_providers_with_equal_trials_and_caps():
    cfg = load_config(ROOT / 'config/final.yaml')
    models = [m for m in cfg.models if m.enabled]
    assert len(models) == 8
    assert {m.provider for m in models} == {'openai', 'anthropic', 'meta_muse', 'vertex_gemini'}
    assert {m.trials for m in models} == {3}
    assert {m.max_tokens for m in models} == {65536}
    assert all(m.auth_env == ('META_MUSE_API_KEY',) for m in models if m.provider == 'meta_muse')


def test_every_task_has_an_offline_reference_deliverable():
    for task in run_eval.discover_tasks(ROOT, include_unreviewed=True):
        result = run_eval.FakeModel(task, 'reference').complete(task.prompt)
        assert result.text.strip(), task.key


@pytest.mark.parametrize('flag', ['--include-unreviewed', '--pilot', '--dry-run'])
def test_final_rejects_exploratory_flags_before_freeze(toy_root, flag, capsys):
    assert run_eval.main(['--root', str(toy_root), '--final', flag]) == run_eval.EXIT_CONFIG
    assert 'cannot combine --final' in capsys.readouterr().out


def test_preflight_reports_missing_credentials_without_values(monkeypatch):
    cfg = load_config(ROOT / 'config/final.yaml')
    for model in cfg.models:
        for name in model.auth_env:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('META_MUSE_API_KEY', 'fixture-sensitive-value')
    checks = preflight.credential_checks(cfg)
    encoded = json.dumps(checks)
    assert 'fixture-sensitive-value' not in encoded
    assert any(c['name'] == 'OPENAI_API_KEY' and not c['ok'] for c in checks)
    assert any(c['name'] == 'META_MUSE_API_KEY' and c['ok'] for c in checks)


def test_preflight_does_not_treat_no_reviewed_tasks_as_ready():
    checks = preflight.task_checks(ROOT)
    assert any(c['name'] == 'owner_review' and not c['ok'] for c in checks)
    assert any(c['name'] == 'task_inventory' and c['ok'] for c in checks)
