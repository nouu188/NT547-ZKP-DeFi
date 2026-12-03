---
name: latex-paper
description: Write, edit, build and check the NT547 LaTeX paper (paper/, IEEE conference format) and project report (report/). Use when drafting or filling a section of the paper or report, adding figures, tables, equations or citations, converting a Markdown or academic-paper skill draft into the LaTeX template, fixing LaTeX build errors or warnings, or running the pre-submission check.
---

# LaTeX Paper and Report

## Project layout

```
paper/main.tex              IEEE conference paper (IEEEtran); sections in paper/sections/NN-*.tex
paper/figures/              figures for the paper (PDF for vector, PNG at 300 dpi for raster)
report/main.tex             longer chapter-based report (report class); chapters in report/chapters/
bib/references.bib          ONE shared bibliography for paper, report and slides
latex/IEEEtran.cls|.bst     vendored IEEE class and BibTeX style (do not edit)
latexmkrc                   shared build config (each folder's latexmkrc includes it)
Makefile                    make paper | make report | make slides | make clean
notes/                      research notes, literature matrix, AI-use log
```

Edit section files, not `main.tex`, unless you change the overall structure. Keep the file names and `\label{sec:...}` keys stable because other sections reference them.

## Build and verify

Run from the project root:

```
make paper     # or: make report / make slides
```

After every substantive edit:

1. Build. Read errors from the `.log` (`grep -n "Error\|undefined\|Overfull" paper/main.log`).
2. Fix every error, undefined reference and undefined citation. Fix overfull boxes over 10pt.
3. Render a page to check the layout if figures or tables changed: `pdftoppm -png -r 60 -f N -l N paper/main.pdf /tmp/page`, then view the image.

Do not claim a section is done if the build fails.

Packages available on this machine: amsmath, amssymb, graphicx, booktabs, multirow, subcaption, listings, xcolor, hyperref, cleveref, microtype, cite, tikz, pgfplots. **Not installed:** siunitx, algorithm, algpseudocode, algorithm2e, biber/biblatex. For pseudocode, use a `listings` block or an `enumerate` inside a `figure`. Alternatively, ask the user to install `texlive-science`. `tectonic` is also available and downloads missing packages automatically: `cd paper && tectonic main.tex` (note that it ignores latexmkrc, so copy the files from `latex/` first if you use it).

## Writing a section

1. Read the guidance comments at the top of the section file. They define the moves the section must make.
2. Read `notes/` and the existing sections, so terms, notation and claims stay consistent.
3. Draft by following the `academic-style` skill (load it).
4. Replace `\todo{...}` placeholders as you fill them. Leave `\todo{}` wherever information is missing (data, a source, the user's decision). Never fill a gap with invented content.
5. Build and fix (see above).

### Converting a draft from the academic-paper skill

The academic-research-skills plugin may produce Markdown or its own LaTeX. Map its sections onto `paper/sections/*.tex` (Introduction to 01, Literature Review to 02, Methodology to 03 and 04, Results to 05, Discussion to 06, Conclusion to 07). Convert APA citations to `\cite{key}` with IEEE numbering, and add each verified reference to `bib/references.bib`. Do not keep its preamble; this project's preamble is canonical.

## Conventions

- **Citations:** `text~\cite{key}`, or `\cite{a,b,c}` for several (the `cite` package sorts and compresses them). Treat citations as nouns sparingly ("[3] showed" is acceptable in IEEE style; "Li et al.~\cite{li2024} showed" is better).
- **Cross-references:** `\cref{fig:x}`, `\cref{tab:x}`, `\cref{sec:x}`, `\cref{eq:x}`; `\Cref` at the start of a sentence. Label prefixes: `sec:`, `fig:`, `tab:`, `eq:`, `lst:`.
- **Figures:** `[t]` placement; `width=\linewidth` (single column) or `figure*` with `\textwidth` (both columns). The caption goes below the figure. Every figure is referenced in the text before it appears. Use vector PDF for plots (matplotlib: `savefig("x.pdf", bbox_inches="tight")`), font size at least 8pt at final size, and colour-blind-safe palettes with distinguishable line styles.
- **Tables:** `booktabs` only (`\toprule`, `\midrule`, `\bottomrule`; no vertical lines). The caption goes above the table. Put units in the column headers. Bold the best value. Mark direction with $\uparrow$ or $\downarrow$.
- **Equations:** number only the equations you reference. Define every symbol right after its first use. Punctuate equations as part of the sentence.
- **Typography:** `--` for number ranges (10--20), `---` rarely, `\%` for percent, `~` before `\cite` and between a number and its unit (`5~ms`), `\,` for thin spaces. Use `\emph{}` rather than bold for emphasis in text. Use `` `quotes' `` and ``` ``double'' ```, never straight `"`.
- **Code and identifiers:** `\texttt{name}` inline; `lstlisting` for blocks of five or more lines, always with a caption.

## Bibliography rules (strict)

- Add only references whose existence you have verified (the DOI resolves, or the paper appears on Semantic Scholar, Crossref, arXiv, DBLP or the publisher's page). If you cannot verify one, do not add it; tell the user instead.
- Prefer BibTeX exported from DBLP, Crossref (`https://api.crossref.org/works/DOI/transform/application/x-bibtex`), or the publisher's site, over hand-typed entries.
- Key format: `firstauthorYEARfirstword`, e.g. `gopen1990science`.
- Include the `doi` field whenever one exists. Cite the published version over the arXiv version when both exist.
- Remove the example citation (`gopen1990science`) from the templates once the paper has real citations. Keep the bib entry only if the paper still cites it.

## Paper length and format

The IEEE conference default is 6 pages including references, unless the instructor specifies otherwise. Check with `pdfinfo paper/main.pdf | grep Pages`. If the page limit is exceeded, tighten the prose (via academic-style) before shrinking figures, and never shrink fonts or margins.

## Pre-submission checklist

Run through this before calling the paper or report finished, and report each item as pass or fail:

- [ ] Builds with no errors, undefined references, or undefined citations
- [ ] `grep -rn "\\\\todo" paper/ report/` returns nothing (or only items the user accepted)
- [ ] Title states the contribution; the abstract has all five moves and gives a key number
- [ ] Each contribution in the Introduction is supported in Results
- [ ] Every figure and table is referenced in the text, readable in print, and has a self-contained caption
- [ ] Every citation key resolves to a verified reference; there are no orphan entries in the reference list
- [ ] Limitations are stated explicitly
- [ ] The AI-assistance statement is present and accurate (per course policy)
- [ ] Author names, affiliation and email are filled in
- [ ] Page count is within the limit
- [ ] An `academic-style` revision pass has been run on every section
