"""End-to-end: build the sample documents with a real engine.

Skipped when no engine is available. Uses the plugin data folder from
LATEX_PREVIEW_DATA, or the default per-user cache folder.
"""

import json
import shutil
import subprocess
import sys

import pytest

from conftest import FIXTURES, ROOT
from latex_preview import engines, env

ENTRY = ROOT / "plugins" / "latex-preview" / "scripts" / "run.py"
DOCS = FIXTURES / "docs"
DATA = env.data_dir(None)

HAVE_ENGINE = bool(engines.which_tectonic(DATA) or (engines.latexmk_works() and shutil.which("pdflatex")))
pytestmark = pytest.mark.skipif(not HAVE_ENGINE, reason="no TeX engine installed")


def run(*args, cwd=None):
    r = subprocess.run(
        [sys.executable, "-I", str(ENTRY)] + list(args),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=900,
    )
    return r.returncode, r.stdout.decode("utf-8", errors="replace")


@pytest.fixture
def doc(tmp_path):
    def copy(name):
        dest = tmp_path / name
        shutil.copytree(DOCS / name, dest, ignore=shutil.ignore_patterns(".latex-build", "*.pdf"))
        return dest

    return copy


def compile_json(target):
    code, out = run("compile", str(target), "--json")
    return code, json.loads(out[out.index("{") :])


def test_clean(doc):
    d = doc("clean")
    code, rep = compile_json(d / "clean.tex")
    assert code == 0, rep
    assert rep["status"] == "ok"
    assert rep["pages"] == 2
    assert (d / "clean.pdf").is_file()
    assert (d / ".latex-build" / ".gitignore").is_file()


def test_error(doc):
    d = doc("error")
    code, rep = compile_json(d / "error.tex")
    assert code == 1
    assert rep["status"] == "failed"
    assert rep["errors"][0]["line"] == 4
    assert rep["pdf"] is None


def test_undefined(doc):
    code, rep = compile_json(doc("undefref"))
    assert code == 0
    assert rep["status"] == "ok_needs_fixes"
    assert [u["key"] for u in rep["undefined_refs"]] == ["fig:missing"]
    assert [u["key"] for u in rep["undefined_cites"]] == ["nobody99"]


def test_overfull(doc):
    code, rep = compile_json(doc("overfull") / "overfull.tex")
    assert code == 0
    assert len(rep["overfull"]) == 2
    assert all(b["page"] == 2 for b in rep["overfull"])


def test_multifile_root(doc):
    d = doc("multifile")
    code, rep = compile_json(d / "chapters" / "intro.tex")
    assert code == 0, rep
    assert rep["main"].endswith("main.tex")
    assert (d / "main.pdf").is_file()


def test_bibliography(doc):
    code, rep = compile_json(doc("bib") / "bib.tex")
    assert code == 0, rep
    assert rep["undefined_cites"] == []


def test_missing_package(doc):
    code, rep = compile_json(doc("missingpkg"))
    assert code == 1
    assert rep["missing_packages"] == ["thispackagedoesnotexist"]


def test_stale_pdf_not_reported(doc):
    d = doc("error")
    stale = d / ".latex-build"
    stale.mkdir()
    (stale / "error.pdf").write_bytes(b"%PDF-1.4 old")
    code, rep = compile_json(d / "error.tex")
    assert code == 1 and rep["pdf"] is None


HAVE_RENDER = env.render_deps_available() or env.venv_ready(DATA)


@pytest.mark.skipif(not HAVE_RENDER, reason="render deps not installed (run setup)")
def test_render(doc):
    d = doc("overfull")
    assert run("compile", str(d))[0] == 0
    code, out = run("render", str(d))
    assert code == 0, out
    pages = d / ".latex-build" / "pages"
    assert (pages / "sheet-01.png").is_file()
    assert (pages / "page-001.png").is_file()
    code, out = run("render", str(d / "overfull.pdf"), "--pages", "2", "--region", "0,0,1,0.3")
    assert code == 0, out
    assert list(pages.glob("page-002-zoom-*.png"))
    code, out = run("render", str(d), "--pages", "9")
    assert code == 2 and "out of range" in out
