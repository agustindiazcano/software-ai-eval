"""Budget guard and the access check, with scripted fake providers."""

import json

import pytest
import yaml

import adapters
import budget
import run_eval
from modelcfg import ModelSpec
from scripts import check_models as cm
from tests.conftest import REFERENCE, edit_models

KEY = "FIXTURE_NOT_A_REAL_KEY_12345"


class Fake(adapters.Provider):
    required_env = ("FAKE_KEY",)
    calls = 0
    probe_calls = 0
    reject_probe = False
    fail_with = None
    echo = "fake-model-1"

    def build_payload(self, prompt, probe_sampling=False):
        return {"model": self.spec.model_id}

    def complete(self, prompt, probe_sampling=False):
        if probe_sampling:
            type(self).probe_calls += 1
            if type(self).reject_probe:
                raise adapters.ProviderHTTPError(400, "temperature is not supported", param="temperature")
        else:
            type(self).calls += 1
        if type(self).fail_with is not None:
            raise type(self).fail_with
        return adapters.Completion(REFERENCE, 100, 50, stop_reason="end_turn", model_id_echo=type(self).echo)


@pytest.fixture(autouse=True)
def fake(monkeypatch):
    Fake.calls = Fake.probe_calls = 0
    Fake.reject_probe, Fake.fail_with, Fake.echo = False, None, "fake-model-1"
    monkeypatch.setitem(adapters.PROVIDERS, "fake_api", Fake)
    monkeypatch.setitem(run_eval.PROVIDERS, "fake_api", Fake)
    monkeypatch.setenv("FAKE_KEY", KEY)
    monkeypatch.setattr(run_eval, "SLEEP", lambda s: None)


# ---------------------------------------------------------------- budget guard


def test_entry_budget_stops_before_it_would_be_exceeded():
    g = budget.BudgetGuard(entry_caps={"a": 0.001}, groups={"a": "x"})
    assert g.allow("a", 0.0004)
    g.add("a", 0.0004)
    assert g.allow("a", 0.0004)
    g.add("a", 0.0004)
    assert not g.allow("a", 0.0004), "0.0012 would exceed 0.001"
    assert g.remaining("a") == pytest.approx(0.0002)


def test_provider_group_budget_is_shared_between_entries():
    g = budget.BudgetGuard(entry_caps={"a": 1, "b": 1}, provider_caps={"vertex": 0.001}, groups={"a": "vertex", "b": "vertex"})
    g.add("a", 0.0007)
    assert not g.allow("b", 0.0005)
    assert g.allow("b", 0.0003)


def test_vertex_entries_share_one_group_and_other_providers_do_not():
    assert budget.group_of("vertex_gemini") == "vertex"
    assert budget.group_of("meta_muse") == "meta_muse" and budget.group_of("anthropic") == "anthropic"


def run(root, *args):
    return run_eval.main(["--root", str(root), "--run-id", "t1", *args])


def test_a_run_stops_when_the_entry_budget_is_used_up(toy_root, capsys):
    edit_models(toy_root, lambda d: d["models"][0].update(budget_usd=0.0005))
    code = run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "3", "--confirm")
    out = capsys.readouterr().out
    rows = [json.loads(l) for l in (toy_root / "results" / "t1.jsonl").read_text().splitlines()]
    # each call costs 0.0002 USD; the probe used 0.0002, so only one more trial fits in 0.0005
    assert len(rows) == 1
    assert code == run_eval.EXIT_BUDGET and "budget" in out.lower() and "fake-a" in out


def test_parallel_workers_write_every_trial_once(toy_root):
    code = run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "3", "--workers", "6", "--confirm")
    rows = [json.loads(l) for l in (toy_root / "results" / "t1.jsonl").read_text().splitlines()]
    assert code == run_eval.EXIT_OK
    assert sorted(r["trial"] for r in rows) == [1, 2, 3]


def test_parallel_workers_still_respect_the_entry_budget(toy_root):
    edit_models(toy_root, lambda d: d["models"][0].update(budget_usd=0.0005))
    code = run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "3", "--workers", "6", "--confirm")
    rows = [json.loads(l) for l in (toy_root / "results" / "t1.jsonl").read_text().splitlines()]
    assert len(rows) == 1 and code == run_eval.EXIT_BUDGET


def test_the_projection_warns_when_it_exceeds_the_budget(toy_root, capsys):
    edit_models(toy_root, lambda d: d["models"][0].update(budget_usd=0.0005))
    assert run(toy_root, "--domain", "toy") == run_eval.EXIT_CONFIRM
    assert "exceeds budget" in capsys.readouterr().out.lower()


def test_provider_budgets_apply_across_entries(toy_root, capsys):
    edit_models(toy_root, lambda d: d.update(provider_budgets={"fake_api": 0.0005}))
    code = run(toy_root, "--domain", "toy", "--task", "echo", "--limit-trials", "3", "--confirm")
    assert code == run_eval.EXIT_BUDGET and "fake_api" in capsys.readouterr().out


# ----------------------------------------------------------------- access check


def specs(toy_root):
    import modelcfg
    return modelcfg.load_config(toy_root / "config" / "models.yaml")


def test_check_prints_ids_effort_stop_reason_tokens_and_cost(toy_root, capsys):
    assert cm.run(specs(toy_root), names=["fake-a"]) == 0
    out = capsys.readouterr().out
    assert out.count("fake-model-1") >= 2, "configured id and echoed id"
    assert "effort accepted: yes" in out and "end_turn" in out
    assert "input tokens 100" in out and "output tokens 50" in out and "0.000200" in out
    assert Fake.calls == 1 and KEY not in out


def test_check_flags_a_different_echoed_id(toy_root, capsys):
    Fake.echo = "something-else"
    assert cm.run(specs(toy_root), names=["fake-a"]) == 0
    assert "differs" in capsys.readouterr().out.lower()


def test_check_reports_a_400_with_its_message_and_field(toy_root, capsys):
    Fake.fail_with = adapters.ProviderHTTPError(400, "unsupported effort level", param="output_config.effort")
    assert cm.run(specs(toy_root), names=["fake-a"]) == 1
    out = capsys.readouterr().out
    assert "unsupported effort level" in out and "output_config.effort" in out and "effort accepted: no" in out


def test_check_fails_without_calling_when_a_key_is_missing(toy_root, monkeypatch, capsys):
    monkeypatch.delenv("FAKE_KEY")
    assert cm.run(specs(toy_root), names=["fake-a"]) == 1
    assert "FAKE_KEY" in capsys.readouterr().out and Fake.calls == 0


def test_check_skips_disabled_entries_and_needs_a_selection(toy_root, capsys):
    assert cm.run(specs(toy_root), names=None, all_models=True) == 0
    assert Fake.calls == 1, "only the enabled entry is checked"
    assert cm.main(["--config", str(toy_root / "config" / "models.yaml")]) == 2


def test_probe_sampling_is_off_by_default_and_writes_a_doc_without_secrets(toy_root, tmp_path, capsys):
    cm.run(specs(toy_root), names=["fake-a"])
    assert Fake.probe_calls == 0
    doc = tmp_path / "ACCESS_CHECK.md"
    assert cm.run(specs(toy_root), names=["fake-a"], probe_sampling=True, doc=doc) == 0
    text = doc.read_text()
    assert Fake.probe_calls == 1 and "accepted" in text and "fake-model-1" in text and KEY not in text


def test_probe_sampling_records_a_rejection(toy_root, tmp_path):
    Fake.reject_probe = True
    doc = tmp_path / "ACCESS_CHECK.md"
    assert cm.run(specs(toy_root), names=["fake-a"], probe_sampling=True, doc=doc) == 0
    assert "rejected" in doc.read_text() and "temperature is not supported" in doc.read_text()


def test_provider_builds_its_client_once_under_concurrent_calls():
    import threading
    import time

    built = []

    class Slow(adapters.Provider):
        def make_client(self):
            time.sleep(0.05)
            built.append(1)
            return object()

    p = Slow(spec=None)
    threads = [threading.Thread(target=p.client) for _ in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(built) == 1
