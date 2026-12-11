from gameplay_core.settings import LIVE_PLUGINS, Settings
from gameplay_core.steps import SLOTS


def test_every_slot_defaults_to_its_live_plugin_and_env_overrides_one(monkeypatch):
    """Every run is a live run; a stub runs only when a job or the env names it."""
    monkeypatch.setenv("GA_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    monkeypatch.setenv("GA_DEFAULT_PLUGINS", '{"first_pass": "stub"}')
    s = Settings()
    assert s.plugin_for("first_pass") == "stub"
    assert [s.plugin_for(slot) for slot in SLOTS if slot != "first_pass"] == [
        "pyav",
        "scenes",
        "lasting",
        "gemini",
        "trips",
        "sonnet",
        "claude",
    ]
    assert set(LIVE_PLUGINS) == set(SLOTS) and "stub" not in LIVE_PLUGINS.values()


def test_agent_settings_default_to_the_measured_values(monkeypatch):
    monkeypatch.setenv("GA_DATABASE_URL", "postgresql+psycopg://u:p@h/db")
    s = Settings()
    assert (s.analysis_model, s.analysis_effort, s.analysis_budget_usd, s.look_resolution) == (
        "claude-sonnet-5-5",
        "high",
        20.0,
        70,
    )
    assert (s.proof_check_model, s.proof_check_effort, s.proof_check_budget_usd) == ("claude-sonnet-5-5", "high", 20.0)
