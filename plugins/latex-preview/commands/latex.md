---
description: Compile a LaTeX document, fix problems, and visually check the rendered pages
argument-hint: "[file.tex or folder] [extra compile options]"
---

Compile and visually check the LaTeX document `$ARGUMENTS` (if empty, use the .tex file most recently written or edited in this conversation, or the current folder).

Follow the `latex-preview` skill workflow: compile with
`sh "${CLAUDE_PLUGIN_ROOT}/bin/latex-preview" compile <target> --data-dir "${CLAUDE_PLUGIN_DATA}"`,
fix every must-fix item in the report and recompile until the status is `OK`, then run `render` and look at the contact sheet and the relevant pages with the Read tool before reporting what you checked and fixed. Ask before installing anything or using `--shell-escape`.
