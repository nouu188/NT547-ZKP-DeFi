# NT547 Research Project: Paper, Report and Slides

This folder produces three deliverables in **English** and **LaTeX**:

1. a research paper (`paper/`, IEEE conference format)
2. a project report (`report/`)
3. a presentation (`slides/`, Beamer)

All three share `bib/references.bib`. Build with `make paper`, `make report`, `make slides`, or `make` for all three.

## Project facts (fill in, then keep up to date)

- Course: NT547
- Instructor / tutor: Tran Tuan Dung. Team: Duong Phuoc Thinh, Cao Trinh Thinh
- Topic / working title: ZKP for DeFi with non-polynomial functions: accuracy, circuit depth and prover cost (see notes/brief.md)
- Research question: see notes/brief.md
- Discipline: information security / applied cryptography (zero-knowledge proofs, DeFi)
- Paper page limit: \<default 6 pages, IEEE conference\>
- Report requirements: \<length, required chapters\>
- Talk length: \<minutes\>, Q&A \<minutes\>
- Deadlines: paper \<date\>, report \<date\>, presentation \<date\>
- Course AI policy: \<allowed uses; disclosure required?\>

## Skills and when to use them

| Need | Use |
|---|---|
| Choose or sharpen a topic and research question | `deep-research` (plugin) in socratic mode, or `/ars-plan` |
| Literature search and review | `deep-research` (quick, full, or lit-review mode), or `/ars-lit-review` |
| Outline or draft the paper | `academic-paper` (plugin) in plan or outline mode, or `/ars-outline`; then write into the LaTeX template using **latex-paper** |
| End-to-end guided pipeline with stage checkpoints | `academic-pipeline` (plugin), or `/ars-full` |
| Verify citations | `/ars-citation-check`, plus the bibliography rules in **latex-paper** |
| Simulated peer review before submission | `academic-paper-reviewer` (plugin), or `/ars-reviewer` |
| Tone, wording, polishing, proofreading | **academic-style** |
| LaTeX editing, building, figures, tables, final checklist | **latex-paper** |
| Presentation slides | **research-slides** |
| AI-use disclosure text | `/ars-disclosure` |

Skills in **bold** are local (`.claude/skills/`). The others come from the `academic-research-skills` plugin, enabled in `.claude/settings.json` (license CC BY-NC 4.0: non-commercial use only).

### Settings to give the plugin

The plugin defaults to APA 7 and to a higher-education domain. When its intake interview asks, answer as follows (unless the facts above say otherwise):

- Paper type: conference paper, IMRaD
- Citation format: **IEEE**
- Output: **LaTeX**, written into this project's `paper/sections/*.tex` (do not create a separate preamble or a new main file)
- Language: English
- Discipline: as given in Project facts

## Workflow

1. **Topic:** fill in Project facts with the user. Keep `notes/brief.md` (problem, research question, scope, method, success criteria) current.
2. **Literature:** search, then record every source you read in `notes/literature-matrix.md`. Add only verified sources to `bib/references.bib`.
3. **Outline:** agree on the section outline and contributions with the user before drafting the full text.
4. **Experiments and data:** results come from the user's real experiments or data. Record the setup in `notes/experiments.md`.
5. **Draft:** draft the paper section by section (latex-paper plus academic-style), then expand it into the report.
6. **Review:** run the simulated peer review, the academic-style revision pass on each section, and the latex-paper pre-submission checklist.
7. **Slides:** build the deck from the finished paper (research-slides).
8. **Disclosure:** finalise the AI-use statement from `notes/ai-use-log.md`.

Stop and check with the user at the end of each stage. Do not run the whole pipeline unattended.

## Non-negotiable rules

- **No fabrication.** Never invent citations, quotes, data, experimental results, or numbers. A missing input becomes `\todo{...}` plus a question to the user.
- **Verify every reference** before adding it to `bib/references.bib`: the DOI resolves, or the paper appears on Semantic Scholar, Crossref, arXiv, DBLP or the publisher's site. Read at least the abstract before citing it for a specific claim.
- **One source of truth.** The slides and report must match the paper's numbers and claims.
- **Builds must pass.** Do not call a deliverable done if `make` fails or the log shows undefined references or citations.
- **Log AI use.** After each working session, append a short entry to `notes/ai-use-log.md` (date, what the AI did, what the human verified or decided).
- **Academic integrity.** The student owns the research decisions, the experiments and the final text. Follow the course AI policy recorded in Project facts.
