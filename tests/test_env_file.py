import os

from env import load_env


def test_env_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text('# comment\nMR_TEST_KEY="abc123"\nMR_EMPTY=\nMR_KEEP=from_file\nbad line\n', encoding="utf-8")
    monkeypatch.setenv("MR_KEEP", "from_system")
    monkeypatch.delenv("MR_TEST_KEY", raising=False)
    assert load_env(path) == {"MR_TEST_KEY": "abc123"}
    assert os.environ.pop("MR_TEST_KEY") == "abc123" and "MR_EMPTY" not in os.environ
    assert os.environ["MR_KEEP"] == "from_system"             # system variables win
    assert load_env(tmp_path / "missing") == {}
