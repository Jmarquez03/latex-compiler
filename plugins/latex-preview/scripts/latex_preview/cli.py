"""Command-line entry point: compile, render, doctor, setup, install-tectonic."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from . import env, logparse, project

LAUNCHER_HINT = "latex-preview"

EXIT_OK = 0
EXIT_BUILD_FAILED = 1
EXIT_USAGE = 2
EXIT_MISSING_DEPS = 3


# --------------------------------------------------------------------------- compile


def _rel(path: Optional[str], base: Path) -> Optional[str]:
    if not path:
        return path
    try:
        return str(Path(path).resolve().relative_to(base)).replace("\\", "/") if Path(path).is_absolute() else path
    except ValueError:
        return path


def cmd_compile(args) -> int:
    from . import engines

    data = env.data_dir(args.data_dir)
    try:
        main = project.find_main(Path(args.target), Path(args.main) if args.main else None)
    except project.ProjectError as e:
        print("error: %s" % e, file=sys.stderr)
        return EXIT_USAGE
    try:
        res = engines.run_build(main, data, args.engine, args.shell_escape, args.timeout)
    except RuntimeError as e:
        print("error: %s" % e, file=sys.stderr)
        return EXIT_MISSING_DEPS

    log_text = ""
    if res.log_path:
        log_text = res.log_path.read_text(encoding="utf-8", errors="replace")
    rep = logparse.parse_log(log_text, args.overfull) if log_text else logparse.LogReport()

    pdf_out: Optional[Path] = None
    copy_warning = None
    if res.pdf_build_path:
        target = main.with_suffix(".pdf")
        try:
            shutil.copyfile(res.pdf_build_path, target)
            pdf_out = target
        except OSError as e:
            pdf_out = res.pdf_build_path
            copy_warning = "Could not copy PDF next to the source (%s); it may be open in a viewer." % e

    failed = res.returncode != 0 or res.pdf_build_path is None or bool(rep.errors)
    needs_fixes = bool(
        rep.undefined_refs or rep.undefined_cites or rep.multiply_defined_labels
        or rep.missing_chars or rep.overfull or rep.missing_files
    )
    status = "FAILED" if failed else ("OK, NEEDS FIXES" if needs_fixes else "OK")
    if res.timed_out:
        status = "TIMED OUT"

    base = main.parent
    for e in rep.errors:
        e.file = _rel(e.file, base)
    for b in rep.overfull:
        b.file = _rel(b.file, base)

    if args.json:
        out = {
            "status": status.lower().replace(",", "").replace(" ", "_"),
            "engine": res.engine,
            "program": res.program,
            "main": str(main),
            "pdf": str(pdf_out) if pdf_out else None,
            "log": str(res.log_path) if res.log_path else None,
            "returncode": res.returncode,
            "command": res.command,
            "copy_warning": copy_warning,
            "engine_output_tail": res.output_tail if failed else [],
            **rep.to_dict(),
        }
        print(json.dumps(out, indent=2))
        return EXIT_BUILD_FAILED if failed else EXIT_OK

    w = print
    prog = " / %s" % res.program if res.engine == "latexmk" else ""
    w("LaTeX build: %s  (engine: %s%s, main: %s)" % (status, res.engine, prog, main.name))
    if rep.errors:
        w("Errors (%d):" % len(rep.errors))
        for e in rep.errors[:15]:
            loc = "%s:%s" % (e.file or "?", e.line) if e.line else (e.file or "?")
            w("  %s: %s" % (loc, e.message))
            if e.context:
                w("      at: %s" % e.context[:160])
        if len(rep.errors) > 15:
            w("  ... %d more" % (len(rep.errors) - 15))
    if rep.missing_packages:
        w("Missing packages: %s" % ", ".join(rep.missing_packages))
    if rep.missing_files:
        w("Missing files: %s" % ", ".join(rep.missing_files))
    if rep.undefined_refs:
        w("Undefined references (%d): %s" % (len(rep.undefined_refs), _fmt_undef(rep.undefined_refs)))
    if rep.undefined_cites:
        w("Undefined citations (%d): %s" % (len(rep.undefined_cites), _fmt_undef(rep.undefined_cites)))
    if rep.multiply_defined_labels:
        w("Multiply defined labels: %s" % ", ".join(rep.multiply_defined_labels))
    if rep.overfull:
        w("Overfull boxes > %gpt (%d):" % (args.overfull, len(rep.overfull)))
        for b in rep.overfull[:12]:
            where = "%s lines %s" % (b.file or "?", b.lines) if b.lines else (b.file or "?")
            w("  %s: %.1fpt too %s, ~page %s" % (where, b.amount, "wide" if b.box == "hbox" else "high", b.page))
        if len(rep.overfull) > 12:
            w("  ... %d more" % (len(rep.overfull) - 12))
    if rep.underfull_count:
        w("Underfull boxes: %d (usually cosmetic)" % rep.underfull_count)
    if rep.missing_chars:
        w("Missing characters (glyph not in font): %s" % "; ".join(rep.missing_chars[:8]))
    if rep.other_warnings:
        w("Other warnings (%d):" % len(rep.other_warnings))
        for m in rep.other_warnings[:8]:
            w("  %s" % m[:200])
        if len(rep.other_warnings) > 8:
            w("  ... %d more" % (len(rep.other_warnings) - 8))
    if failed and not rep.errors:
        if res.timed_out:
            w("The engine did not finish within %ds." % args.timeout)
        w("Engine output (last lines):")
        for l in res.output_tail[-15:]:
            w("  | %s" % l)
    if copy_warning:
        w("Note: %s" % copy_warning)
    if pdf_out:
        pages = " (%d page%s)" % (rep.pages, "" if rep.pages == 1 else "s") if rep.pages else ""
        w("PDF: %s%s" % (pdf_out, pages))
    else:
        w("PDF: none produced")
    if res.log_path:
        w("Log: %s" % res.log_path)
    return EXIT_BUILD_FAILED if failed else EXIT_OK


def _fmt_undef(items) -> str:
    parts = []
    for u in items[:10]:
        extra = []
        if u.page:
            extra.append("p.%s" % u.page)
        if u.line:
            extra.append("line %s" % u.line)
        parts.append(u.key + (" (%s)" % ", ".join(extra) if extra else ""))
    if len(items) > 10:
        parts.append("... %d more" % (len(items) - 10))
    return ", ".join(parts)


# --------------------------------------------------------------------------- render


def _resolve_pdf(target: Path, main_arg: Optional[str]) -> Path:
    t = target.resolve()
    if t.suffix.lower() == ".pdf":
        if not t.is_file():
            raise project.ProjectError("PDF not found: %s" % t)
        return t
    main = project.find_main(t, Path(main_arg) if main_arg else None)
    for cand in (project.build_dir(main) / (main.stem + ".pdf"), main.with_suffix(".pdf")):
        if cand.is_file():
            return cand
    raise project.ProjectError("No PDF for %s yet. Run `compile` first." % main.name)


def cmd_render(args, argv: List[str]) -> int:
    data = env.data_dir(args.data_dir)
    if not env.render_deps_available():
        vpy = env.venv_python(data)
        if env.venv_ready(data) and Path(sys.executable).resolve() != vpy.resolve():
            r = subprocess.run([str(vpy), "-I", str(env.ENTRY)] + argv)
            return r.returncode
        print(
            "error: render needs pypdfium2 + Pillow, which are not installed.\n"
            "Ask the user, then run: %s setup" % LAUNCHER_HINT,
            file=sys.stderr,
        )
        return EXIT_MISSING_DEPS

    from . import render

    try:
        pdf = _resolve_pdf(Path(args.target), args.main)
        out_dir = project.pages_dir(pdf)
        count = render.page_count(pdf)
        written: List[Path] = []
        region = render.parse_region(args.region)
        if region:
            page = int(args.pages or "1")
            written.append(render.zoom(pdf, out_dir, page, region, args.dpi or 250))
        else:
            want_sheet = args.sheet or not args.pages
            if want_sheet:
                written += render.contact_sheets(pdf, out_dir)
            spec = args.pages if args.pages else ("1" if not args.sheet else None)
            if spec:
                written += render.full_pages(pdf, out_dir, render.parse_pages(spec, count), args.dpi or 110)
    except (project.ProjectError, ValueError) as e:
        print("error: %s" % e, file=sys.stderr)
        return EXIT_USAGE

    print("PDF: %s (%d page%s)" % (pdf, count, "" if count == 1 else "s"))
    print("Images (open each with the Read tool):")
    for p in written:
        print("  %s" % p)
    return EXIT_OK


# --------------------------------------------------------------------------- main


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--data-dir", help="plugin data folder (pass ${CLAUDE_PLUGIN_DATA})")

    p = argparse.ArgumentParser(prog="latex-preview", description="Compile LaTeX and render pages for review.")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("compile", parents=[common], help="build a document and summarize the log")
    c.add_argument("target", nargs="?", default=".", help=".tex file or folder (default: current folder)")
    c.add_argument("--main", help="main .tex file, overriding detection")
    c.add_argument("--engine", choices=["auto", "latexmk", "tectonic"], default="auto")
    c.add_argument("--shell-escape", action="store_true", help="allow \\write18 (only with user consent)")
    c.add_argument("--overfull", type=float, default=10.0, help="report overfull boxes above this many pt")
    c.add_argument("--timeout", type=int, default=300, help="seconds before the build is stopped")
    c.add_argument("--json", action="store_true", help="machine-readable output")

    r = sub.add_parser("render", parents=[common], help="render pages to PNG")
    r.add_argument("target", nargs="?", default=".", help="PDF, .tex file, or folder")
    r.add_argument("--main", help="main .tex file, overriding detection")
    r.add_argument("--sheet", action="store_true", help="contact sheet(s) of all pages")
    r.add_argument("--pages", help="pages to render, e.g. 1,3-5,last or all")
    r.add_argument("--dpi", type=float, help="resolution (default 110; 250 for --region)")
    r.add_argument("--region", help="zoom box x0,y0,x1,y1 as page fractions from the top-left")

    sub.add_parser("doctor", parents=[common], help="check engines and dependencies")
    sub.add_parser("setup", parents=[common], help="create the private venv with render deps")
    sub.add_parser("install-tectonic", parents=[common], help="download Tectonic into the data folder")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    args = build_parser().parse_args(argv)
    if args.cmd == "compile":
        return cmd_compile(args)
    if args.cmd == "render":
        return cmd_render(args, argv)
    data = env.data_dir(args.data_dir)
    if args.cmd == "doctor":
        from . import doctor

        return doctor.run(data, LAUNCHER_HINT)
    if args.cmd == "setup":
        return env.setup_venv(data)
    if args.cmd == "install-tectonic":
        from . import tectonic_install

        try:
            tectonic_install.install(data)
        except Exception as e:  # network, checksum, platform
            print("error: %s" % e, file=sys.stderr)
            return 1
        return 0
    return EXIT_USAGE
