# latex-compiler

A Claude Code plugin marketplace with one plugin, **`latex-preview`**. It lets Claude compile the LaTeX it writes, read a short build report, and **look at the rendered pages** before telling you the document is done.

## What it does

- **Compiles** with latexmk when you have a TeX distribution, otherwise with [Tectonic](https://tectonic-typesetting.github.io/). It picks pdflatex, xelatex or lualatex automatically and handles multi-file projects (`% !TEX root = ...`) and bibliographies.
- **Summarizes the log**: errors with file:line and context, missing packages and files, undefined references and citations, overfull boxes over 10pt (with the page they are on), and glyphs missing from the font. Plain text, or `--json`.
- **Renders pages** to PNG so Claude can see them: a contact sheet of every page, full pages at 110 DPI, and zoomed regions at higher DPI.
- Keeps build files in `.latex-build/` (which ignores itself in git) and copies the PDF next to your `.tex`.

## Install

In Claude Code:

```
/plugin marketplace add Jmarquez03/latex-compiler
/plugin install latex-preview@latex-compiler
```

Or from a shell:

```
claude plugin marketplace add Jmarquez03/latex-compiler
claude plugin install latex-preview@latex-compiler
```

### Requirements

- **Python 3.9+**: a python.org, Homebrew or distro build. MSYS/MinGW Pythons are skipped because the rendering library has no wheels for them. The launcher tries `py -3.x` (Windows), then `python3`, `python`, and `uv python find`. Set `LATEX_PREVIEW_PYTHON` to override.
- **A TeX engine**: either latexmk plus a TeX distribution, or Tectonic. You don't need either up front. Ask Claude to compile something and it runs `doctor`, tells you what's missing, and installs only with your OK:
  - `install-tectonic` downloads the official Tectonic release (~50 MB, sha256-verified) into the plugin's data folder. No admin rights needed, and nothing goes on your PATH.
  - `setup` creates a private virtual environment with `pypdfium2` and `Pillow` for rendering, using `uv` if it's installed.

## Use

Claude uses it automatically after writing or editing `.tex` files. You can also run it yourself:

```
/latex-preview:latex paper.tex
```

The CLI behind it, usable directly:

```
sh plugins/latex-preview/bin/latex-preview compile paper.tex
sh plugins/latex-preview/bin/latex-preview render paper.tex                  # contact sheet + page 1
sh plugins/latex-preview/bin/latex-preview render paper.pdf --pages 3,5-7
sh plugins/latex-preview/bin/latex-preview render paper.pdf --pages 4 --region 0,0.5,1,1
sh plugins/latex-preview/bin/latex-preview doctor
```

On Windows PowerShell, use `plugins\latex-preview\bin\latex-preview.ps1` with the same arguments.

`--shell-escape` (needed by `minted` and similar packages) is off by default, and the skill tells Claude to ask you before using it.

## Using with other agents

The plugin packaging is specific to Claude Code: the marketplace install, the `/latex-preview:latex` command, the skill loading automatically, and the `${CLAUDE_PLUGIN_*}` placeholders. The tool inside it is an ordinary CLI, so any coding agent can use it if it can **run shell commands** and **look at images**. Without image input, the agent still gets the build report but can't check the pages visually.

1. Clone this repo somewhere permanent, for example `~/tools/latex-compiler`.
2. Put this in the instruction file your agent reads: `AGENTS.md` for most tools, or your tool's own equivalent. Replace `<repo>` with the real path to the clone.

```markdown
## LaTeX documents

After writing or editing any `.tex` file, compile it and check the rendered pages before saying it is done.

Tool (Bash/zsh; on Windows PowerShell use `<repo>/plugins/latex-preview/bin/latex-preview.ps1`):

    sh <repo>/plugins/latex-preview/bin/latex-preview <command> [options]

- `compile <file.tex or folder>`: builds the PDF and prints a short report. Exit 0 = built, 1 = build failed, 2 = bad input, 3 = missing engine or dependencies.
- `render <file.tex or .pdf>`: a contact sheet of all pages plus page 1 as PNGs. `--pages 3,5-7` renders those pages; `--pages 4 --region 0,0.5,1,1` zooms into part of a page (fractions x0,y0,x1,y1 from the top-left).
- `doctor`: shows what is installed and what is missing.

Workflow:
1. Compile. Fix every error, missing package or file, undefined reference or citation, multiply defined label, overfull box over 10pt, and missing character, then compile again. Repeat until the status is `OK`.
2. Run `render` and open every image path it prints: the contact sheet for overall layout, page 1, and each page named in an overfull warning (`~page N`). Zoom with `--region` only when something needs a closer look.
3. Tell me what you checked and fixed, and anything you couldn't fix.

Rules:
- If compile exits 3 or render says dependencies are missing, run `doctor` and ask me before installing anything. Then run the command it suggests (`install-tectonic`, `setup`).
- Never use `--shell-escape` without asking me first; it lets the document run arbitrary commands.
- Only delete files inside `.latex-build/`.
```

Without `--data-dir`, the tool keeps Tectonic and its Python packages in a per-user cache folder: `%LOCALAPPDATA%\latex-preview` on Windows, `~/Library/Caches/latex-preview` on macOS, `~/.cache/latex-preview` on Linux. Set `LATEX_PREVIEW_DATA` to use a different folder.

## Development

```
python -m pip install pytest
python -m pytest -q
```

The end-to-end tests build the sample documents in `tests/fixtures/docs` and are skipped when no engine is installed. The log parser tests use captured logs in `tests/fixtures/logs` and need no TeX. CI runs everything on Linux, macOS and Windows.

Check the plugin manifests with `claude plugin validate .`.

## License

MIT
