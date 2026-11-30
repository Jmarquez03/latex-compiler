---
name: latex-preview
description: Compile LaTeX documents and look at the rendered pages to check they came out right. Use after writing or editing any .tex file (papers, reports, CVs, letters, slides, theses), when the user asks to build, compile, preview or check a LaTeX document, or when a LaTeX build fails.
---

# LaTeX preview

Compile the document, read the build report, fix what it flags, then **look at the pages** before telling the user it is done. A document that compiles can still be wrong: tables run off the page, figures land in the wrong place, math renders as boxes. Only the rendered pages show that.

## The tool

Run it through Bash (works on Windows Git Bash, macOS and Linux):

```bash
sh "${CLAUDE_PLUGIN_ROOT}/bin/latex-preview" <command> [options] --data-dir "${CLAUDE_PLUGIN_DATA}"
```

Always pass `--data-dir "${CLAUDE_PLUGIN_DATA}"` so the tool finds its private Tectonic and Python packages. In PowerShell, use `& "${CLAUDE_PLUGIN_ROOT}/bin/latex-preview.ps1" <command> ...` instead.

| Command | What it does |
|---|---|
| `compile <file.tex or folder>` | Builds the PDF and prints a short report. Exit 0 = built, 1 = build failed, 2 = bad input, 3 = missing engine/deps. |
| `render <file.tex, .pdf or folder>` | Default: a contact sheet of all pages plus page 1 at 110 DPI. |
| `render ... --pages 3,5-7` | Those pages at 110 DPI (`--dpi` to change). |
| `render ... --pages 4 --region 0,0.5,1,1` | Zoom into a region of one page (fractions x0,y0,x1,y1 from the top-left; 250 DPI default). |
| `doctor` | Lists what is installed and what is missing, with install commands. |
| `setup` | Creates the plugin's private Python venv (pypdfium2 + Pillow) for rendering. |
| `install-tectonic` | Downloads the official Tectonic binary (~50 MB, sha256-checked) into the data folder. |

Useful `compile` options: `--main <file>` to force the main file, `--engine latexmk|tectonic`, `--overfull <pt>` (default 10), `--json`, `--timeout <s>`.

`compile` finds the main file itself: a `% !TEX root = ...` comment, else the file with `\documentclass`, else a main file next to or above a chapter file. So after editing a chapter, compile that chapter file. It picks latexmk when installed (choosing pdflatex, xelatex or lualatex from `% !TEX program` or the packages used), otherwise Tectonic. Build files go to `.latex-build/` next to the main file. The PDF is copied next to the `.tex`.

## Workflow

1. **Compile** the file you wrote or changed.
2. **Fix everything must-fix**, then compile again. Repeat until the status is `OK`:
   - Errors (the report gives file:line and the source near the error).
   - Missing packages or files. For a missing package, prefer a standard alternative or drop it. Do not install TeX packages without asking.
   - Undefined references and citations, and multiply defined labels.
   - Overfull boxes over 10pt: they stick out into the margin.
   - Missing characters: the font has no glyph, so text silently disappears. Use a font that has it, or the LaTeX command for the symbol.
   Status `OK, NEEDS FIXES` means the PDF was built but some of these remain.
3. **Look at the pages.** Run `render` and open every image path it prints with the Read tool:
   - Contact sheet first, for overall layout: blank or nearly empty pages, figures and tables floating far from their text, a stray last page with a line or two, inconsistent margins.
   - Then full pages: always page 1, plus every page named in the overfull warnings (`~page N`), and any page that looked wrong on the sheet.
   - Zoom with `--region` only when something needs a closer look: a dense table, small math, a figure label. Do not zoom on every page.
   Documents over 16 pages produce several contact sheets; look at each.
4. **Report** to the user what you checked and fixed. If you could not fix something, say so and show where.

Underfull boxes and the other warnings are usually cosmetic. Mention them only if they show up visibly on the page.

## When something is missing

If `compile` exits with code 3 or `render` says its dependencies are missing, run `doctor`. Then **ask the user before installing anything**: say what would be installed and where. With their OK, run the command `doctor` suggests (usually `install-tectonic` and/or `setup`). The first Tectonic build downloads TeX packages and takes longer; later builds are fast.

If the launcher reports that no suitable Python was found, tell the user. It needs Python 3.9+ (not an MSYS/MinGW build). If `uv` is installed, `uv python install 3.12` works, again only with their OK.

## Safety

- Never pass `--shell-escape` without asking the user first. It lets the document run arbitrary commands. Packages that need it include `minted`, `svg` and some `tikz` externalisation setups. Explain this when asking.
- Do not delete files outside `.latex-build/`.

## Engine notes

- Tectonic is XeTeX-based: `fontspec` and Unicode input work, `\usepackage[utf8]{inputenc}` is harmless, and system fonts are available. It runs BibTeX automatically. It does not run biber, so with Tectonic use `biblatex` with `backend=bibtex`, or natbib/BibTeX.
- With latexmk, biber/BibTeX and makeindex run automatically when needed.
