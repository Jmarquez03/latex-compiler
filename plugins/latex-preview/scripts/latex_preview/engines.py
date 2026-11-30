"""Detect TeX engines and run a build."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from . import env, project

EXE = ".exe" if sys.platform == "win32" else ""


@dataclass
class BuildResult:
    engine: str
    program: Optional[str]
    main: Path
    returncode: int
    log_path: Optional[Path]
    pdf_build_path: Optional[Path]
    command: List[str] = field(default_factory=list)
    output_tail: List[str] = field(default_factory=list)
    timed_out: bool = False


def which_tectonic(data: Path) -> Optional[str]:
    found = shutil.which("tectonic")
    if found:
        return found
    local = env.bin_dir(data) / ("tectonic" + EXE)
    return str(local) if local.is_file() else None


def latexmk_works() -> Optional[str]:
    """Path to latexmk if it actually runs (MiKTeX's needs Perl, for example)."""
    exe = shutil.which("latexmk")
    if not exe:
        return None
    try:
        r = subprocess.run([exe, "-v"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return exe if r.returncode == 0 else None


def choose_engine(requested: str, data: Path, program: str) -> str:
    """Return "latexmk" or "tectonic", or raise RuntimeError with advice."""
    if requested in ("auto", "latexmk"):
        if latexmk_works() and shutil.which(program):
            return "latexmk"
        if requested == "latexmk":
            raise RuntimeError(
                "latexmk (with %s) is not available. Run `doctor` for install options." % program
            )
    if which_tectonic(data):
        return "tectonic"
    raise RuntimeError(
        "No TeX engine found (need latexmk + %s, or tectonic). "
        "Run `doctor` to see install options; ask the user before installing anything." % program
    )


def _ensure_build_dir(build: Path) -> None:
    build.mkdir(parents=True, exist_ok=True)
    gi = build / ".gitignore"
    if not gi.exists():
        gi.write_text("# Created by latex-preview\n*\n", encoding="utf-8")
    pages = build / "pages"
    if pages.is_dir():
        for f in pages.glob("*.png"):
            try:
                f.unlink()
            except OSError:
                pass


def run_build(
    main: Path,
    data: Path,
    engine: str = "auto",
    shell_escape: bool = False,
    timeout: int = 300,
) -> BuildResult:
    program = project.detect_program(main)
    chosen = choose_engine(engine, data, program)
    build = project.build_dir(main)
    _ensure_build_dir(build)
    stem = main.stem

    run_env = dict(os.environ)
    # Ask TeX Live not to hard-wrap log lines (ignored where unsupported).
    run_env.setdefault("max_print_line", "10000")
    run_env.setdefault("error_line", "254")
    run_env.setdefault("half_error_line", "238")

    if chosen == "latexmk":
        flag = {"pdflatex": "-pdf", "xelatex": "-pdfxe", "lualatex": "-pdflua"}[program]
        cmd = [
            latexmk_works() or "latexmk",
            flag,
            "-interaction=nonstopmode",
            "-file-line-error",
            "-outdir=%s" % project.BUILD_DIR_NAME,
        ]
        if shell_escape:
            cmd.append("-shell-escape")
        cmd.append(main.name)
        used_program: Optional[str] = program
    else:
        cmd = [
            which_tectonic(data) or "tectonic",
            "--outdir",
            project.BUILD_DIR_NAME,
            "--keep-logs",
            "--keep-intermediates",
            "--chatter",
            "minimal",
        ]
        if shell_escape:
            cmd += ["-Z", "shell-escape"]
        cmd.append(main.name)
        used_program = "xelatex"  # Tectonic is XeTeX-based

    pdf = build / (stem + ".pdf")
    before = pdf.stat().st_mtime_ns if pdf.is_file() else None

    timed_out = False
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(main.parent),
            env=run_env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
        rc = proc.returncode
        output = proc.stdout.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as e:
        timed_out = True
        rc = 124
        output = (e.stdout or b"").decode("utf-8", errors="replace")

    log = build / (stem + ".log")
    tail = [l for l in output.splitlines() if l.strip()][-20:]
    fresh = pdf.is_file() and pdf.stat().st_mtime_ns != before
    return BuildResult(
        engine=chosen,
        program=used_program,
        main=main,
        returncode=rc,
        log_path=log if log.is_file() else None,
        pdf_build_path=pdf if fresh else None,
        command=cmd,
        output_tail=tail,
        timed_out=timed_out,
    )
