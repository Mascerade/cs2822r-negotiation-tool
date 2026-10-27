from __future__ import annotations

import pytest

from app import config


def test_key_file_wins(tmp_path, monkeypatch):
    key_file = tmp_path / "api-key.json"
    key_file.write_text('{"claude-key": "from-file"}')
    monkeypatch.setattr(config, "KEY_FILE", key_file)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "from-env")
    assert config.load_api_key() == "from-file"


def test_env_var_is_the_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "KEY_FILE", tmp_path / "missing.json")
    monkeypatch.setenv("ANTHROPIC_API_KEY", " from-env ")
    assert config.load_api_key() == "from-env"


def test_no_key_anywhere_is_a_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "KEY_FILE", tmp_path / "missing.json")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        config.load_api_key()
