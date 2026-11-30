import pytest

from latex_preview import project


def write(p, text):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_main_is_file_with_documentclass(tmp_path):
    m = write(tmp_path / "doc.tex", "\\documentclass{article}\n")
    assert project.find_main(m) == m.resolve()


def test_tex_root_comment(tmp_path):
    m = write(tmp_path / "main.tex", "\\documentclass{book}\n")
    ch = write(tmp_path / "ch" / "one.tex", "% !TEX root = ../main.tex\n\\chapter{One}\n")
    assert project.find_main(ch) == m.resolve()


def test_tex_root_case_insensitive_and_missing_target(tmp_path):
    ch = write(tmp_path / "one.tex", "%!TeX root=nope.tex\n")
    with pytest.raises(project.ProjectError, match="missing file"):
        project.find_main(ch)


def test_chapter_without_root_finds_parent_main(tmp_path):
    m = write(tmp_path / "main.tex", "\\documentclass{book}\n")
    ch = write(tmp_path / "chapters" / "two.tex", "\\chapter{Two}\n")
    assert project.find_main(ch) == m.resolve()


def test_commented_documentclass_is_ignored(tmp_path):
    write(tmp_path / "a.tex", "% \\documentclass{article}\n")
    m = write(tmp_path / "b.tex", "\\documentclass{article}\n")
    assert project.find_main(tmp_path) == m.resolve()


def test_ambiguous_folder(tmp_path):
    write(tmp_path / "a.tex", "\\documentclass{article}\n")
    write(tmp_path / "b.tex", "\\documentclass{article}\n")
    with pytest.raises(project.ProjectError, match="Several"):
        project.find_main(tmp_path)


def test_explicit_main_wins(tmp_path):
    write(tmp_path / "a.tex", "\\documentclass{article}\n")
    b = write(tmp_path / "b.tex", "\\documentclass{article}\n")
    assert project.find_main(tmp_path, b) == b.resolve()


@pytest.mark.parametrize(
    "src,expected",
    [
        ("\\documentclass{article}\n", "pdflatex"),
        ("\\documentclass{article}\n\\usepackage{fontspec}\n", "xelatex"),
        ("\\documentclass{article}\n\\usepackage[math-style=ISO]{unicode-math}\n", "xelatex"),
        ("\\documentclass{article}\n\\usepackage{amsmath,fontspec}\n", "xelatex"),
        ("\\documentclass{article}\n%\\usepackage{fontspec}\n", "pdflatex"),
        ("\\documentclass{article}\n\\usepackage{luacode}\n", "lualatex"),
        ("% !TEX program = lualatex\n\\documentclass{article}\n\\usepackage{fontspec}\n", "lualatex"),
        ("% !TEX TS-program = xelatex\n\\documentclass{article}\n", "xelatex"),
    ],
)
def test_detect_program(tmp_path, src, expected):
    m = write(tmp_path / "d.tex", src)
    assert project.detect_program(m) == expected


def test_pages_dir(tmp_path):
    assert project.pages_dir(tmp_path / ".latex-build" / "d.pdf") == (tmp_path / ".latex-build" / "pages").resolve()
    assert project.pages_dir(tmp_path / "d.pdf") == (tmp_path / ".latex-build" / "pages").resolve()
