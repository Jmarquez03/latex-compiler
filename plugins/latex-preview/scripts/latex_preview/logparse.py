"""Turn a TeX .log file into a short, structured summary.

Only the standard library is used so that `compile` works without the
plugin's virtual environment.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional

# TeX wraps log lines at max_print_line (79 by default).
WRAP_WIDTH = 79

QUOTE_OPEN = "[`'‘\"]"
QUOTE_CLOSE = "['’\"]"

RE_FILE_LINE_ERROR = re.compile(r"^(?P<file>[^:\s][^:]*?\.\w+):(?P<line>\d+): (?P<msg>.+)$")
RE_LINE_MARKER = re.compile(r"^l\.(?P<line>\d+)(?: (?P<text>.*))?$")
RE_MISSING_FILE = re.compile(r"File " + QUOTE_OPEN + r"(?P<name>[^'’\"]+)" + QUOTE_CLOSE + r" not found")
RE_UNDEF_REF = re.compile(
    r"Reference " + QUOTE_OPEN + r"(?P<key>.+?)" + QUOTE_CLOSE
    + r" on page (?P<page>\S+) undefined(?: on input line (?P<line>\d+))?"
)
RE_UNDEF_CITE = re.compile(
    r"Citation " + QUOTE_OPEN + r"(?P<key>.+?)" + QUOTE_CLOSE
    + r"(?: on page (?P<page>\S+))? undefined(?: on input line (?P<line>\d+))?"
)
RE_MULTI_LABEL = re.compile(r"Label " + QUOTE_OPEN + r"(?P<key>.+?)" + QUOTE_CLOSE + r" multiply defined")
RE_BADBOX = re.compile(
    r"^(?P<kind>Overfull|Underfull) \\(?P<box>[hv])box "
    r"\((?:(?P<amount>\d+(?:\.\d+)?)pt too (?P<dir>wide|high)|badness (?P<badness>\d+))\)"
    r"(?P<rest>.*)$"
)
RE_LINES_RANGE = re.compile(r"lines? (?P<a>\d+)(?:--(?P<b>\d+))?")
RE_MISSING_CHAR = re.compile(
    r"Missing character: There is no (?P<char>.+?)(?: \((?P<code>U\+[0-9A-Fa-f]+)\))? in font (?P<font>.+?)!"
)
RE_OUTPUT_WRITTEN = re.compile(r"Output written on (?P<file>.+?) \((?P<pages>\d+) pages?")
RE_SHIPOUT = re.compile(r"\[-?\d+(?=[\]\s{<]|$)")
RE_WARNING = re.compile(r"^(?:LaTeX|Package \S+|Class \S+|LaTeX Font) Warning: (?P<msg>.+)$")
RE_FILE_OPEN = re.compile(r'\(\s*"?(?P<name>[^\s()"]+)')
RE_FILE_EXT = re.compile(r"\.[A-Za-z]{1,8}$")

NOISE_ERRORS = (
    "Emergency stop.",
    "==> Fatal error occurred, no output PDF file produced!",
)


@dataclass
class LogError:
    message: str
    file: Optional[str] = None
    line: Optional[int] = None
    context: Optional[str] = None


@dataclass
class Undefined:
    key: str
    page: Optional[str] = None
    line: Optional[int] = None


@dataclass
class BadBox:
    box: str  # "hbox" or "vbox"
    amount: float  # points too wide/high
    file: Optional[str] = None
    lines: Optional[str] = None  # "12--14" or "7"
    page: Optional[int] = None  # physical page (1-based), best effort


@dataclass
class LogReport:
    errors: List[LogError] = field(default_factory=list)
    missing_packages: List[str] = field(default_factory=list)
    missing_files: List[str] = field(default_factory=list)
    undefined_refs: List[Undefined] = field(default_factory=list)
    undefined_cites: List[Undefined] = field(default_factory=list)
    multiply_defined_labels: List[str] = field(default_factory=list)
    overfull: List[BadBox] = field(default_factory=list)
    underfull_count: int = 0
    missing_chars: List[str] = field(default_factory=list)
    other_warnings: List[str] = field(default_factory=list)
    pages: Optional[int] = None

    def to_dict(self) -> dict:
        return asdict(self)


def unwrap(text: str, width: int = WRAP_WIDTH) -> List[str]:
    """Rejoin lines that TeX hard-wrapped at `width` characters."""
    out: List[str] = []
    buf = ""
    for raw in text.splitlines():
        # These always begin a new logical line, even after a 79-char line.
        if buf and (raw.startswith("! ") or RE_LINE_MARKER.match(raw)):
            out.append(buf)
            buf = ""
        buf += raw
        if len(raw) == width:
            continue
        out.append(buf)
        buf = ""
    if buf:
        out.append(buf)
    return out


def _clean_file(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    name = name.strip().strip('"')
    if name.startswith("./") or name.startswith(".\\"):
        name = name[2:]
    return name


class _FileStack:
    """Tracks which input file TeX is reading, using the ( and ) it prints."""

    def __init__(self) -> None:
        self.stack: List[Optional[str]] = []

    def feed(self, line: str) -> None:
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            if ch == "(":
                m = RE_FILE_OPEN.match(line, i)
                name = None
                if m:
                    cand = m.group("name")
                    if RE_FILE_EXT.search(cand) or "/" in cand or "\\" in cand:
                        name = cand
                        i = m.end() - 1
                self.stack.append(name)
            elif ch == ")":
                if self.stack:
                    self.stack.pop()
            i += 1

    @property
    def current(self) -> Optional[str]:
        for name in reversed(self.stack):
            if name and RE_FILE_EXT.search(name) and name.lower().endswith((".tex", ".ltx")):
                return _clean_file(name)
        for name in reversed(self.stack):
            if name:
                return _clean_file(name)
        return None


def parse_log(text: str, overfull_threshold: float = 10.0) -> LogReport:
    lines = unwrap(text)
    rep = LogReport()
    files = _FileStack()
    shipouts = 0
    seen_refs = set()
    seen_cites = set()
    seen_chars = set()
    seen_warn = set()

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]

        # ---- errors --------------------------------------------------
        fle = RE_FILE_LINE_ERROR.match(line)
        if line.startswith("! ") or (fle and not line.startswith("(")):
            if line.startswith("! "):
                msg, efile, eline = line[2:].strip(), files.current, None
            else:
                msg, efile, eline = fle.group("msg").strip(), _clean_file(fle.group("file")), int(fle.group("line"))
            context = None
            j = i + 1
            while j < n and j <= i + 25:
                lm = RE_LINE_MARKER.match(lines[j])
                if lm:
                    eline = eline or int(lm.group("line"))
                    before = (lm.group("text") or "").strip()
                    after = lines[j + 1].strip() if j + 1 < n else ""
                    context = (before + " <here> " + after).strip() if after else before
                    break
                if lines[j].startswith("! ") or RE_FILE_LINE_ERROR.match(lines[j]):
                    break
                j += 1
            # Tectonic prints some errors as "! ! LaTeX Error: ... not found.."
            msg = re.sub(r"^(?:!\s*)+", "", msg)
            if msg.endswith(".."):
                msg = msg[:-1]
            if msg not in NOISE_ERRORS:
                rep.errors.append(LogError(msg, efile, eline, context or None))
            mf = RE_MISSING_FILE.search(msg)
            if mf:
                name = mf.group("name")
                if name.endswith((".sty", ".cls")):
                    pkg = name.rsplit(".", 1)[0]
                    if pkg not in rep.missing_packages:
                        rep.missing_packages.append(pkg)
                elif name not in rep.missing_files:
                    rep.missing_files.append(name)
            # Skip the error's help text so its parentheses don't confuse the file stack.
            i = (j + 2) if (j < n and RE_LINE_MARKER.match(lines[j])) else i + 1
            continue

        # ---- bad boxes -----------------------------------------------
        bb = RE_BADBOX.match(line)
        if bb:
            if bb.group("kind") == "Overfull" and bb.group("amount"):
                amount = float(bb.group("amount"))
                if amount > overfull_threshold:
                    lr = RE_LINES_RANGE.search(bb.group("rest"))
                    rng = None
                    if lr:
                        rng = lr.group("a") + ("--" + lr.group("b") if lr.group("b") else "")
                    rep.overfull.append(BadBox("%sbox" % bb.group("box"), amount, files.current, rng, shipouts + 1))
            elif bb.group("kind") == "Underfull":
                rep.underfull_count += 1
            # Box detail lines follow (start with [] or are font dumps); skip until blank.
            i += 1
            while i < n and lines[i].strip() and not lines[i].startswith(("(", "!", "Overfull", "Underfull", "LaTeX", "Package")):
                i += 1
            continue

        # ---- warnings ------------------------------------------------
        handled = False
        m = RE_UNDEF_REF.search(line)
        if m and m.group("key") not in seen_refs:
            seen_refs.add(m.group("key"))
            rep.undefined_refs.append(Undefined(m.group("key"), m.group("page"), _int(m.group("line"))))
            handled = True
        m = RE_UNDEF_CITE.search(line)
        if m and m.group("key") not in seen_cites:
            seen_cites.add(m.group("key"))
            rep.undefined_cites.append(Undefined(m.group("key"), m.group("page"), _int(m.group("line"))))
            handled = True
        m = RE_MULTI_LABEL.search(line)
        if m:
            if m.group("key") not in rep.multiply_defined_labels:
                rep.multiply_defined_labels.append(m.group("key"))
            handled = True
        m = RE_MISSING_CHAR.search(line)
        if m:
            desc = "%s%s in %s" % (m.group("char"), " (%s)" % m.group("code") if m.group("code") else "", m.group("font"))
            if desc not in seen_chars:
                seen_chars.add(desc)
                rep.missing_chars.append(desc)
            handled = True
        m = RE_OUTPUT_WRITTEN.search(line)
        if m:
            rep.pages = int(m.group("pages"))
            handled = True
        if not handled:
            w = RE_WARNING.match(line)
            if w:
                msg = w.group("msg").strip()
                low = msg.lower()
                benign = (
                    "there were undefined references" in low
                    or "there were multiply-defined labels" in low
                    or "label(s) may have changed" in low
                    or "rerun to get" in low
                    or "citation(s) may have changed" in low
                )
                if not benign and msg not in seen_warn:
                    seen_warn.add(msg)
                    rep.other_warnings.append(msg)
                handled = True

        if not handled:
            shipouts += len(RE_SHIPOUT.findall(line))
            files.feed(line)
        i += 1

    return rep


def _int(s: Optional[str]) -> Optional[int]:
    return int(s) if s else None
