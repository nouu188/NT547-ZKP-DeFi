---
name: academic-style
description: Tone, wording and sentence-level style rules for English scientific writing (papers, reports, abstracts, slide claims). Use whenever drafting, revising, polishing or proofreading any academic prose in this project, when the user asks to "improve the writing", "make it sound academic", "fix the tone", "polish", "proofread", "remove AI-sounding phrasing", or before finalising any section of paper/, report/ or slides/.
---

# Academic Style

Apply these rules to every sentence of academic prose written or edited in this project. They are listed in priority order: when two rules conflict, the earlier one wins. The course instructor's or venue's explicit requirements override everything here.

## 1. Accuracy before elegance

- Never invent facts, numbers, citations, or results. If a claim needs support that is not in the project's data or `bib/references.bib`, write `\todo{source needed: ...}` instead.
- Match claim strength to evidence (see the hedging scale in section 4).
- Every number carries a unit and, where available, a sample size, variance, or confidence interval: "latency fell from 120 ms to 76 ms (n = 30, SD 4.1 ms)", not "latency improved significantly".
- Use "significant" only for statistical significance, and then report the test and p-value.

## 2. Reader-expectation structure (Gopen and Swan, 1990)

1. **Old before new.** Begin a sentence with information the reader already has (a term from the previous sentence); end with the new information. The end of a sentence is the stress position, so put the point you want remembered there.
2. **Subject and verb close together.** Do not wedge a long clause between them. Bad: "The scheduler, which was originally designed for single-core systems and later extended by [3], fails..." Good: "The scheduler fails under load. It was designed for single-core systems and later extended by [3]."
3. **Action in the verb.** Prefer "we measured" to "a measurement was performed"; "X reduces Y" to "X leads to a reduction in Y". Cut nominalisations (-tion, -ment, -ance) when a verb is available.
4. **One topic per paragraph.** The first sentence states the paragraph's point; the rest support it. A reader skimming only first sentences should follow the argument.
5. **Consistent terms.** Once you name a thing ("edge node"), keep that exact name. Synonym variation in technical writing makes readers think you mean different things.

## 3. Sentence and word level

- Aim for an average of 15 to 25 words per sentence; vary the length, and split any sentence over 35 words.
- Use the active voice with "we" for your own actions (accepted in most CS and engineering venues); use the passive when the actor is irrelevant ("Samples were collected hourly"). Check the instructor's preference if unsure.
- Use precise verbs: "show, demonstrate, indicate, suggest, propose, evaluate, compare, outperform, reduce, increase".
- Define every acronym at first use, e.g. "software-defined networking (SDN)", and do not redefine it later. Avoid acronyms used only once or twice.
- Avoid contractions (don't, it's), rhetorical questions, exclamation marks, and second person ("you").
- Write numbers zero to nine as words in running text, unless they carry a unit (5 ms) or appear in a series with larger numbers.
- Use "which" for non-restrictive clauses (with a comma) and "that" for restrictive clauses (no comma).
- Use "fewer" for countable things and "less" for amounts; "data" may be singular or plural, but be consistent.

## 4. Hedging scale

Choose the verb that matches the strength of the evidence:

| Evidence | Verbs and phrases |
|---|---|
| Direct measurement or proof in this work | shows, demonstrates, establishes, is |
| Strong but indirect evidence | indicates, provides evidence that |
| Consistent with the data, other explanations possible | suggests, is consistent with, appears to |
| Speculation or interpretation | may, might, could, one possible explanation is |

Do not stack hedges ("may possibly suggest") and do not hedge measured facts ("the throughput may have been 40 Mb/s").

## 5. Tense by section

| Section | Tense |
|---|---|
| Abstract: what was done / found | Past ("We evaluated...") |
| Abstract: conclusions | Present ("This indicates...") |
| Introduction: established knowledge | Present ("TCP uses...") |
| Related work: what a study did | Past ("Li et al. [4] proposed...") |
| Method and Experimental Setup | Past |
| Results | Past for observations ("Accuracy reached 94%"); present for what a table or figure shows ("Table II lists...") |
| Discussion and Conclusion: interpretation | Present |

## 6. Words and patterns to remove

These mark text as padded or machine-generated. Replace or delete them:

- **Filler openers:** "It is important to note that", "It is worth mentioning that", "It should be noted that", "In today's world", "In recent years" (unless followed by specific dates). Delete them and state the point.
- **Inflated vocabulary:** delve, leverage (use "use"), utilize (use "use"), harness, foster, underscore, showcase, pivotal, crucial (use "important" or say why), paramount, myriad, plethora, realm, landscape, tapestry, intricate, multifaceted, holistic, seamless, robust (unless technically defined), cutting-edge, state-of-the-art (unless you cite the comparison), groundbreaking, novel (let reviewers decide), revolutionize, game-changer, synergy.
- **Empty intensifiers:** very, really, extremely, highly, clearly, obviously, significantly (non-statistical), truly, incredibly.
- **Formulaic structures:** "not only X but also Y" used for emphasis; groups of exactly three adjectives; "This is not just X, it is Y"; ending a paragraph with a summary sentence that repeats it ("Overall, this shows the importance of..."); "In conclusion" in the middle of a section.
- **Vague references:** "this" or "it" with no clear noun. Write "this delay" rather than "this".
- **Punctuation habits:** many em dashes in a row; colons introducing every list; bold text for emphasis inside paragraphs.

Do not over-correct. A single em dash, a list, or a passive sentence is fine when it serves the reader. The goal is precise prose, not mechanically "human-looking" prose.

## 7. Section-specific moves

- **Abstract:** context, gap, approach, key quantitative result, implication. 150 to 250 words, no citations, no undefined acronyms.
- **Introduction:** move from broad context to the specific problem, the gap (cite evidence for it), this work, and a list of contributions. Each contribution should be verifiable ("We release...", "We show that X reduces Y by Z%").
- **Related work:** group by theme and end each theme with how this work differs. Avoid paragraph-per-paper summaries ("[1] did X. [2] did Y.").
- **Results:** state the finding first, then point to the evidence: "Our method reduces latency by 37% (Table II)", not "Table II shows the results."
- **Discussion:** answer the research question explicitly, explain why, compare with prior work, and state limitations plainly.
- **Figure and table captions:** stand alone; say what to notice, not only what is plotted.

## 8. Revision procedure

When asked to polish or review a section, do it in this order and report changes by category:

1. **Argument:** does each paragraph's first sentence carry its point? Is the order logical?
2. **Claims:** check every claim against the evidence and hedging scale; flag unsupported claims with `\todo{}`.
3. **Sentences:** apply sections 2 and 3.
4. **Words:** apply section 6.
5. **Consistency:** terms, acronyms, tense, number formatting, British vs American spelling (pick one; default American).
6. **LaTeX hygiene:** `~\cite{}` with a non-breaking space, `\cref{}` for references, en dash `--` for ranges, `\%` for percent.

Preserve the author's meaning and technical content. When unsure whether a change alters meaning, keep the original and leave a comment.

For example phrasing organised by rhetorical function (introducing a gap, describing method, reporting results, stating limitations), read `references/phrases.md`.
