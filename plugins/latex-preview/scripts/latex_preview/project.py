"""Find a document's main file and decide which TeX program it needs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional

BUILD_DIR_NAME = ".latex-build"

RE_ROOT = re.compile(r"^\s*%\s*!\s*TeX\s+root\s*=\s*(?P<path>.+?)\s*$", re.IGNORECASE | re.MULTILINE)
RE_PROGRAM = re.compile(
    r"^\s*%\s*!\s*TeX\s+(?:TS-)?program\s*=\s*(?P<prog>[A-Za-z]+)\s*$", re.IGNORECASE | re.MULTILINE
)
RE_DOCCLASS = re.compile(r"^[^%\n]*\\documentclass\b", re.MULTILINE)
RE_UNICODE_PKGS = re.compile(
    r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{[^}]*\b(?:fontspec|unicode-math|polyglossia|xeCJK)\b"
)
RE_LUA_PKGS = re.compile(
    r"\\(?:usepackage|RequirePackage)\s*(?:\[[^\]]*\])?\s*\{[^}]*\b(?:luacode|luatexja|luaotfload|lua-visual-debug)\b"
)
KNOWN_PROGRAMS = {"pdflatex", "xelatex", "lualatex"}


class ProjectError(Exception):
    pass


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        raise ProjectError("Cannot read %s: %s" % (path, e))


def _head(text: str, lines: int = 25) -> str:
    return "\n".join(text.splitlines()[:lines])


def strip_comments(text: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", text)


def has_documentclass(text: str) -> bool:
    return bool(RE_DOCCLASS.search(text))


def _candidates(folder: Path) -> List[Path]:
    out = []
    for p in sorted(folder.glob("*.tex")):
        try:
            if has_documentclass(_read(p)):
                out.append(p)
        except ProjectError:
            pass
    return out


def find_main(target: Path, explicit_main: Optional[Path] = None) -> Path:
    """Resolve the main .tex file for `target` (a .tex file or a folder)."""
    if explicit_main is not None:
        main = explicit_main.resolve()
        if not main.is_file():
            raise ProjectError("--main file not found: %s" % main)
        return main

    target = target.resolve()
    if not target.exists():
        raise ProjectError("Not found: %s" % target)

    if target.is_file():
        text = _read(target)
        m = RE_ROOT.search(_head(text))
        if m:
            root = (target.parent / m.group("path").strip().strip('"')).resolve()
            if not root.is_file():
                raise ProjectError("%% !TEX root in %s points to a missing file: %s" % (target.name, root))
            return root
        if has_documentclass(text):
            return target
        # A chapter/section file: look for the main file next to it, then one level up.
        for folder in (target.parent, target.parent.parent):
            cands = _candidates(folder)
            if len(cands) == 1:
                return cands[0]
            if len(cands) > 1:
                raise ProjectError(
                    "%s has no \\documentclass and several possible main files exist in %s: %s. "
                    "Pass --main or add '%% !TEX root = <main>.tex' to its first line."
                    % (target.name, folder, ", ".join(c.name for c in cands))
                )
        raise ProjectError(
            "%s has no \\documentclass and no main file was found next to it. Pass --main." % target.name
        )

    cands = _candidates(target)
    if len(cands) == 1:
        return cands[0]
    if not cands:
        raise ProjectError("No .tex file with \\documentclass in %s" % target)
    raise ProjectError(
        "Several main files in %s: %s. Pass the file you want, or --main."
        % (target, ", ".join(c.name for c in cands))
    )


def detect_program(main: Path) -> str:
    """pdflatex / xelatex / lualatex for latexmk, from magic comments or packages."""
    text = _read(main)
    m = RE_PROGRAM.search(_head(text))
    if m and m.group("prog").lower() in KNOWN_PROGRAMS:
        return m.group("prog").lower()
    body = strip_comments(text)
    if RE_LUA_PKGS.search(body):
        return "lualatex"
    if RE_UNICODE_PKGS.search(body):
        return "xelatex"
    return "pdflatex"


def build_dir(main: Path) -> Path:
    return main.parent / BUILD_DIR_NAME


def pages_dir(main_or_pdf: Path) -> Path:
    p = main_or_pdf.resolve()
    if p.parent.name == BUILD_DIR_NAME:
        return p.parent / "pages"
    return p.parent / BUILD_DIR_NAME / "pages"
