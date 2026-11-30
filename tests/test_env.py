import sys

from latex_preview import env


def test_not_in_venv_for_other_prefix(tmp_path):
    assert env.running_in_venv(tmp_path) is False


def test_in_venv_when_prefix_is_venv_dir(tmp_path, monkeypatch):
    venv = env.venv_dir(tmp_path)
    venv.mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(venv))
    assert env.running_in_venv(tmp_path) is True


def test_symlinked_interpreter_does_not_count_as_in_venv(tmp_path, monkeypatch):
    # On macOS/Linux the venv python is a symlink to the base interpreter, so
    # the base interpreter resolves to the same file. What matters is sys.prefix.
    venv = env.venv_dir(tmp_path)
    venv.mkdir(parents=True)
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "base-python"))
    assert env.running_in_venv(tmp_path) is False


def test_data_dir_ignores_unsubstituted_placeholder(monkeypatch):
    monkeypatch.delenv("LATEX_PREVIEW_DATA", raising=False)
    monkeypatch.delenv("CLAUDE_PLUGIN_DATA", raising=False)
    assert "${" not in str(env.data_dir("${CLAUDE_PLUGIN_DATA}"))
    assert "${" not in str(env.data_dir(""))
