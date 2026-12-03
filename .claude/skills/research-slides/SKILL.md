---
name: research-slides
description: Build a short, well-structured presentation deck (LaTeX Beamer, slides/slides.tex) from the NT547 paper or report using the assertion-evidence method, with the detail in speaker notes. Use when the user asks for slides, a deck, a presentation, a talk, a defence or a pitch of the research, or wants to shorten, restructure or rehearse an existing deck.
---

# Research Slides (Assertion-Evidence, Beamer)

Goal: a deck the audience understands at a glance while the presenter talks. The slides carry claims and evidence; the speaker notes carry the explanation.

## Inputs to gather first

1. **Talk length** in minutes, and whether Q&A is included. Ask if unknown.
2. **Audience:** classmates and instructor (default), or a specialist panel.
3. **Source:** read `paper/main.pdf` (or the `.tex` sections), `report/`, and `notes/`. Slides must not contain any claim, number or figure that is absent from the paper or report.
4. **Template:** use `slides/slides.tex` (metropolis theme, 16:9). If the user supplies a school template, keep its theme and apply the rules below.

## Slide budget

About one content slide per 1 to 1.5 minutes of talk:

| Talk | Content slides |
|---|---|
| 5 min | 4 to 5 |
| 10 min | 7 to 9 |
| 15 min | 10 to 12 |
| 20 min | 13 to 16 |

The title, "Questions?" and references slides do not count. Put extra material in backup slides after `\appendix`.

## Narrative structure

Follow this order, merging or splitting slides to fit the budget:

1. **Title**
2. **Problem:** why it matters, with one striking number or picture
3. **Gap:** what existing work misses (two or three approaches, each with its limitation)
4. **Research question** or hypothesis, in one line
5. **Approach:** one overview diagram
6. **Approach details** (optional): only the one or two ideas the audience needs in order to trust the results
7. **Setup:** data, metrics and baselines, in a compact table
8. **Key result 1:** the headline finding
9. **Key result 2** or a trade-off
10. **Limitations**
11. **Conclusion:** the single take-home message, plus future work
12. **Questions?** (`[standout]` frame)
13. **Backup slides:** extra results, method details, references

## Rules for every content slide

1. **The frame title is one full-sentence claim**, at most two lines, using `\claim{...}`. Write "Caching cuts median latency by 37%", not "Results". If you cannot write the claim, the slide has no point; cut or merge it.
2. **The body is evidence for that claim:** a chart, diagram, table, image, or at most three short bullets. Prefer visuals. Use tables with no more than about 4 rows by 4 columns; highlight the cell that matters.
3. **At most about 25 words** on the slide besides the title. No full paragraphs. No sentences that the presenter will read aloud.
4. **One idea per slide.** If a slide needs two claims, split it.
5. **The detail goes in `\note{...}`:** the explanation, numbers to say out loud, transitions ("Now that we know X, the question is Y"), and a timing hint. Write the notes in spoken, first-person style.
6. **Make figures readable from the back of the room:** at least 18pt equivalent, thick lines, a direct label instead of a legend where possible, and only the data that supports the claim. Re-plot paper figures for slides rather than shrinking them. Use the same colour for the same method on every slide.
7. **Use `\pause` or overlays only** to reveal a comparison step by step. No decorative animation.
8. **Number consistency:** every number on a slide must match the paper exactly (same rounding).
9. **Citations:** a short form on the slide (`\cite{key}` produces [n]), with the full list in the backup References frame.

Apply the `academic-style` rules to claims and notes: precise verbs, hedging that matches the evidence, and no hype words.

## Build and check

```
make slides
pdftoppm -png -r 50 slides/slides.pdf /tmp/slide   # render every page and view them
```

Check each rendered slide for: the title fitting on two lines or fewer, no overflow (look for `Overfull` in `slides/slides.log`), readable figures, and no `[TODO]` left.

To get presenter notes, uncomment one `\setbeameroption` line in the preamble:

- `show notes on second screen=right`, for presenting with `pdfpc` (dual screen)
- `show only notes`, for a printable script

Rebuild into a separate file so the clean deck is not overwritten, for example:

```
cd slides && latexmk -jobname=slides-notes slides.tex
```

## Final self-review (report it to the user)

- [ ] Slide count matches the budget for the talk length
- [ ] Reading only the frame titles in order tells the whole story
- [ ] Every claim is backed by visible evidence on the same slide
- [ ] No content slide exceeds about 25 words of body text
- [ ] Every number matches the paper
- [ ] Speaker notes exist for every content slide, and their timing adds up to the talk length
- [ ] Build is clean, with no overfull boxes or TODOs

## Optional: PowerPoint output

If the user needs .pptx (for example, the instructor requires PowerPoint), keep the same structure and rules, and use the `pptx` skill if it is available in the session. Put the speaker notes in the notes pane.
