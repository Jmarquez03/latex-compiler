"""Report what the plugin can use on this machine and how to install what is missing."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from . import engines, env


def _version(cmd) -> str:
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=30)
        first = r.stdout.decode("utf-8", errors="replace").strip().splitlines()
        return first[0] if first else "(no output)"
    except (OSError, subprocess.TimeoutExpired) as e:
        return "(failed: %s)" % e


def run(data: Path, launcher: str) -> int:
    ok = True
    print("latex-preview doctor")
    print("  Python:      %s (%s)" % (sys.version.split()[0], sys.executable))
    print("  Data folder: %s" % data)

    # --- render dependencies ---
    if env.render_deps_available() or env.venv_ready(data):
        print("  Render deps: OK (pypdfium2 + Pillow)")
        need_setup = False
    else:
        print("  Render deps: MISSING (pypdfium2 + Pillow, installed into a private venv)")
        need_setup = True
        ok = False

    # --- engines ---
    lmk = engines.latexmk_works()
    progs = {p: shutil.which(p) for p in ("pdflatex", "xelatex", "lualatex")}
    tect = engines.which_tectonic(data)
    if lmk:
        have = ", ".join(p for p, path in progs.items() if path) or "none"
        print("  latexmk:     %s  [programs: %s]" % (_version([lmk, "-v"]), have))
    else:
        print("  latexmk:     not found (or not runnable)")
    print("  tectonic:    %s" % (_version([tect, "--version"]) + "  (" + tect + ")" if tect else "not found"))
    for tool in ("biber", "bibtex"):
        path = shutil.which(tool)
        print("  %-12s %s" % (tool + ":", path or "not found"))
    uv = shutil.which("uv")
    print("  uv:          %s" % (uv or "not found (optional; speeds up setup)"))

    have_engine = bool(tect) or (bool(lmk) and any(progs.values()))
    if not have_engine:
        ok = False

    if ok:
        print("\nAll good. Engine order: latexmk (when its program is installed), then tectonic.")
        return 0

    print("\nTo fix (ask the user before running any of these):")
    if need_setup:
        print("  - Render deps:  %s setup" % launcher)
    if not have_engine:
        print("  - TeX engine (pick one):")
        print("      * Tectonic into the plugin's data folder (no admin, ~50 MB, verified sha256):")
        print("          %s install-tectonic" % launcher)
        if sys.platform == "darwin":
            print("      * Homebrew:  brew install tectonic   (or full TeX: brew install --cask mactex-no-gui)")
        elif sys.platform == "win32":
            print("      * Full TeX Live/MiKTeX: winget install MiKTeX.MiKTeX  (latexmk also needs Perl:")
            print("        winget install StrawberryPerl.StrawberryPerl)")
            print("      * conda: conda install -c conda-forge tectonic")
        else:
            print("      * Debian/Ubuntu: sudo apt install latexmk texlive-latex-extra texlive-xetex")
            print("      * Fedora:        sudo dnf install latexmk texlive-scheme-medium")
            print("      * conda:         conda install -c conda-forge tectonic")
    return 1
