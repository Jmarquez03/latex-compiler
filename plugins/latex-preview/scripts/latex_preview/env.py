"""Where the plugin keeps its private files, and its Python virtual environment."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

APP = "latex-preview"
PY_REQUIREMENTS = ["pypdfium2>=4.30,<6", "Pillow>=9.5"]
SCRIPTS_DIR = Path(__file__).resolve().parent.parent
ENTRY = SCRIPTS_DIR / "run.py"


def data_dir(explicit: Optional[str] = None) -> Path:
    """Plugin data folder: --data-dir, then env vars, then a per-user cache folder."""
    for cand in (explicit, os.environ.get("LATEX_PREVIEW_DATA"), os.environ.get("CLAUDE_PLUGIN_DATA")):
        # An unsubstituted "${CLAUDE_PLUGIN_DATA}" expands to "" in a shell; ignore it.
        if cand and "${" not in cand:
            return Path(cand).expanduser()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Caches"
    else:
        base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / APP


def venv_dir(data: Path) -> Path:
    return data / "venv"


def venv_python(data: Path) -> Path:
    v = venv_dir(data)
    return v / "Scripts" / "python.exe" if sys.platform == "win32" else v / "bin" / "python"


def running_in_venv(data: Path) -> bool:
    """True if this process is the plugin venv's Python.

    Compare sys.prefix, not interpreter paths: on macOS/Linux the venv's
    bin/python is a symlink to the base interpreter, so resolved paths match.
    """
    try:
        return Path(sys.prefix).resolve() == venv_dir(data).resolve()
    except OSError:
        return False


def bin_dir(data: Path) -> Path:
    return data / "bin"


def render_deps_available() -> bool:
    try:
        import PIL  # noqa: F401
        import pypdfium2  # noqa: F401
    except ImportError:
        return False
    return True


def venv_ready(data: Path) -> bool:
    py = venv_python(data)
    if not py.exists():
        return False
    r = subprocess.run(
        [str(py), "-I", "-c", "import pypdfium2, PIL"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return r.returncode == 0


def setup_venv(data: Path) -> int:
    """Create the private venv and install the render dependencies into it."""
    data.mkdir(parents=True, exist_ok=True)
    vdir = venv_dir(data)
    py = venv_python(data)
    uv = shutil.which("uv")
    if uv:
        print("Creating virtual environment with uv: %s" % vdir)
        if not py.exists():
            r = subprocess.run([uv, "venv", "--quiet", "--python", sys.executable, str(vdir)])
            if r.returncode != 0:
                return r.returncode
        cmd = [uv, "pip", "install", "--quiet", "--python", str(py)] + PY_REQUIREMENTS
    else:
        print("Creating virtual environment with venv: %s" % vdir)
        if not py.exists():
            r = subprocess.run([sys.executable, "-m", "venv", str(vdir)])
            if r.returncode != 0:
                return r.returncode
        cmd = [str(py), "-m", "pip", "install", "--quiet", "--disable-pip-version-check"] + PY_REQUIREMENTS
    print("Installing: %s" % " ".join(PY_REQUIREMENTS))
    r = subprocess.run(cmd)
    if r.returncode == 0 and venv_ready(data):
        print("Render dependencies ready.")
        return 0
    print("Installing render dependencies failed.", file=sys.stderr)
    return r.returncode or 1
