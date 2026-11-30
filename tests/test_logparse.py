from conftest import FIXTURES
from latex_preview.logparse import parse_log, unwrap

LOGS = FIXTURES / "logs"


def load(name):
    return (LOGS / name).read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- TeX Live style


def test_texlive_errors_have_file_and_line():
    rep = parse_log(load("texlive-pdflatex.log"))
    msgs = [(e.file, e.line, e.message) for e in rep.errors]
    assert ("chapters/intro.tex", 31, "Undefined control sequence.") in msgs
    assert any(f == "chapters/results.tex" and l == 50 and "missing-figure.png" in m for f, l, m in msgs)


def test_texlive_error_context():
    rep = parse_log(load("texlive-pdflatex.log"))
    err = next(e for e in rep.errors if e.line == 31)
    assert err.context.startswith("Some text with \\badmacro")
    assert "{arg} here." in err.context


def test_texlive_missing_file_is_not_a_package():
    rep = parse_log(load("texlive-pdflatex.log"))
    assert rep.missing_files == ["missing-figure.png"]
    assert rep.missing_packages == []


def test_texlive_undefined_refs_and_cites():
    rep = parse_log(load("texlive-pdflatex.log"))
    assert [(u.key, u.page, u.line) for u in rep.undefined_refs] == [("fig:pipeline", "1", 12)]
    assert [u.key for u in rep.undefined_cites] == ["smith2020"]
    assert rep.multiply_defined_labels == ["sec:dup"]


def test_texlive_overfull_threshold_file_and_page():
    rep = parse_log(load("texlive-pdflatex.log"))
    got = [(b.file, b.lines, round(b.amount, 1), b.page) for b in rep.overfull]
    # 4pt box is below the 10pt default threshold
    assert got == [
        ("chapters/intro.tex", "20--22", 23.5, 2),
        ("chapters/results.tex", "44", 15.0, 3),
    ]
    assert rep.underfull_count == 1


def test_texlive_threshold_is_configurable():
    rep = parse_log(load("texlive-pdflatex.log"), overfull_threshold=1.0)
    assert len(rep.overfull) == 3


def test_texlive_misc():
    rep = parse_log(load("texlive-pdflatex.log"))
    assert rep.pages == 4
    assert rep.missing_chars == ["^^c3 in cmr10"]
    assert any("Token not allowed" in w for w in rep.other_warnings)
    assert not any("There were undefined references" in w for w in rep.other_warnings)


def test_unwrap_joins_79_char_lines_but_not_line_markers():
    a = "x" * 79
    assert unwrap(a + "\nyz\n") == [a + "yz"]
    assert unwrap(a + "\nl.12 foo\n") == [a, "l.12 foo"]
    assert unwrap(a + "\n! Error\n") == [a, "! Error"]


# ---------------------------------------------------------------- Tectonic logs


def test_tectonic_clean():
    rep = parse_log(load("tectonic-clean.log"))
    assert rep.errors == []
    assert rep.undefined_refs == []
    assert rep.pages == 2


def test_tectonic_error():
    rep = parse_log(load("tectonic-error.log"))
    assert len(rep.errors) == 1
    e = rep.errors[0]
    assert (e.file, e.line, e.message) == ("error.tex", 4, "Undefined control sequence.")
    assert "\\undefinedmacro" in e.context


def test_tectonic_missing_package():
    rep = parse_log(load("tectonic-missingpkg.log"))
    assert rep.missing_packages == ["thispackagedoesnotexist"]
    assert rep.errors[0].message == "LaTeX Error: File `thispackagedoesnotexist.sty' not found."


def test_tectonic_undefined():
    rep = parse_log(load("tectonic-undefref.log"))
    assert [u.key for u in rep.undefined_refs] == ["fig:missing"]
    assert [u.key for u in rep.undefined_cites] == ["nobody99"]


def test_tectonic_overfull_pages():
    rep = parse_log(load("tectonic-overfull.log"))
    assert [(b.page, int(b.amount)) for b in rep.overfull] == [(2, 60), (2, 167)]


def test_tectonic_bib_resolves_citation():
    rep = parse_log(load("tectonic-bib.log"))
    assert rep.undefined_cites == []
    assert rep.errors == []


def test_empty_log():
    rep = parse_log("")
    assert rep.errors == [] and rep.pages is None
