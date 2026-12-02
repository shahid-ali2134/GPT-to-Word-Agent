# Standing instructions for every section-writer unit (read fully)

Paths are relative to `projects/book3-intelligent-platform-stack/`. Also follow your agent file and `brief.md`.

## KAIRO METHOD FOR HUMANIZING (user, 2026-11-27; overrides every older humanize/fix rule below)
See CLAUDE.md "KAIRO'S HUMANIZE METHOD". Section-writers do NOT humanize: the orchestrator humanizes
joined units in big runs (~2,000-2,500 words, Ghost 5.2 Pro Level 8) with the ported Kairo tools:
humanize_blocks(..., rehumanize="unchanged"|"all"|"original"), review flags OPENING / COMMA /
FIRST_PERSON / MEANING, G1 UNCHANGED, and fixes only via stealthwriter_alternatives(..., choose=)
GREEN options. No "fewest words" hand fixes, no hand-finishing (needs_manual_finish is gone).
Writers deliver ChatGPT text with no first person, professional paragraph openings and no clause
squeezed between two commas.

## ChatGPT
- Send the prompt you were given verbatim. Rules are already in the chat; don't resend them unless
  ChatGPT clearly breaks one (then resend only that topic via `chatgpt_rules(topic=…, send=True)`).
- If the reply looks cut off, `chatgpt_read_last` first; only then `prompts.complete_truncated`.

## LENGTH RULE (user, 2026-10-14): each chapter at most 25–26 Word pages
- Unit prose budgets for Book 3 (10 sections per chapter, 12 in ch15; calibrated in Word on Book 2:
  11,039 words rendered at 27 pages): intro ≈ 600 words; each content section ≈ 1,000 words in
  total (≈ 150 per subsection; fewer when the section has many equations); Chapter Summary ≈ 400. Humanizing adds a few percent. Keep every heading, figure, equation and
  table; merge paragraphs so none is only 1–2 lines.
- If ChatGPT's reply is longer, condense it to the budget BEFORE humanizing (same method as
  work/compress_rules.md). Report the prose word count.

## ZERO REPETITION (user, 2026-10-14, book-wide; see brief.md)
- No equation, definition, explanation, figure or table may repeat anything already in the book,
  even in other notation (once a formula or definition is in Word, it lives ONLY there). Use a
  back-reference and add only new material. ChatGPT often re-derives basics: cut them.
- Before returning, run from projects/book3-intelligent-platform-stack/work: `python dup_check.py <blocks>`,
  `python dup_check_loose.py <blocks>`, `python concept_eq_check.py <blocks>`. Fix every NEW: hit
  (or explain why it is a use, not a redefinition) and report the result.
- AI SCORE LESSON (2026-10-24): every StealthWriter sentence alternative used after humanizing
  lowers the Check-for-AI score. ch12 r01 got 43 with 5 alternatives and r05 got 57 with 8, while the
  raw runs were 78 and 83. Use at most 3 alternatives per unit. Fix everything else with 1-4 word
  hand fixes, and leave clunky but clear wording alone.
- FEW SECTION REFERENCES (user, 2026-10-23; CLAUDE.md): avoid repeats by writing NEW content,
  not by citing. At most ONE "Section X.Y(.Z)" back-reference per subsection, and only where the
  earlier definition or equation is really needed. That means about 8 per full section unit and
  about 4 in a conclude unit. Never list several sections in one sentence, and never write a
  paragraph that mostly points elsewhere. Cut extras before humanizing. Report the count.

## RESERVED SYMBOLS (already used in Word; never reuse with a different meaning)
None yet (new book). Add each symbol here with its meaning and section as units reach Word.
Before adding a symbol, Grep `work/ch*/*.blocks.json` (all units already written for this book) for it.

## Auto-fix (MCP does the mechanical repairs)
- markdown_to_blocks now auto-fixes and lists them in `autofix`: broken LaTeX escapes, \tag/labels,
  unconvertible LaTeX commands, <text> wrappers, chatter, curly quotes, stray spaces, and figure/table
  numbers (renumbered from Word's next numbers, prose references remapped). Check the list; after
  your own edits run `autofix_blocks` once. Report anything it could not fix.
- chatgpt_send / chatgpt_draw_figure retry once on their own and return `diagnosis`; serious
  failures are pinged to the user automatically. Never message the user yourself (no bookdev_* tools).

## Cleanup known ChatGPT quirks (whatever auto-fix did not cover)
- Strip `<text weight="medium">` wrappers and leftover "Placement:" lines.
- Tab-separated tables are fine if the converter parsed them; otherwise rebuild as rows.
- Equations are never numbered: strip `\tag{}`/labels, rewrite "Equation (N)"/"Eq. N" to positional
  references that point to the right equation.
- Tables are numbered book-wide (Word's numbers), not per chapter: renumber + fix prose references.
- Figure cap: max 5–6 per chapter, about one per section, none in the summary. If ChatGPT puts more
  than 2 figures in one section, keep the best-fitting ones only if prose doesn't depend on the rest;
  otherwise keep them and report. Report the figure count.

## Editing LaTeX in the blocks JSON
- Never edit JSON through Bash heredocs or `python -c` (Git Bash mangles backslashes: `\rho`
  becomes a carriage return + "ho"). Use the Edit tool, or write a Python script file and run it.
- `validate_blocks` now reports control characters; `scan_blocks.py` must print 0.

## Speed
- Right after `markdown_to_blocks` + numbering fixes, draw figures; make edits in few, batched writes.

## Figures
- STYLE MUST VARY (user, 2026-10-14): before drawing, Read the previous 3 figure images in
  `projects/book3-intelligent-platform-stack/figures/` and pick a style from brief.md "Figure styles must vary" that none of
  them uses. Pass it in the prompt: `chatgpt_draw_figure(number=N, prompt="Draw figure N please!
  Style: <style> (not boxes in layers), palette: <colours>. <what to show>")`. Reject and redraw an
  image whose style matches the previous figures. Report the style used.
- `chatgpt_draw_figure`, then Read the image: must match caption, spelling correct, legible, not a
  duplicate; up to 3 redraws with specific corrections.
- Every figure/table must be referenced in prose; add the reference sentence BEFORE humanizing.

## Code listings (user, 2026-10-19; approved look: gray shaded box, thin border, Consolas)
- Keep ChatGPT's code as its own block: {"type": "code", "language": "python", "text": "<exact
  code, newlines and indentation kept>"}. markdown_to_blocks turns ``` fences into these blocks.
- NEVER humanize or reword code (humanize_blocks, the AI check and the chapter scans skip it).
- Check code like equations: valid syntax, names match the prose, no secrets (env variables), no
  invented APIs (a real SDK call must exist, else use a clearly generic helper such as
  call_model and say so). Short listings (<= 30 lines, lines <= 90 chars). Refer to them
  positionally ("the listing above"); no "Listing N" numbers.
- VENDOR-NEUTRAL (user, 2026-10-19): no vendor/product/framework/SDK/model names in code or
  prose. Model access goes through a generic `call_model(instructions, history, tools)` helper
  (documented in 2.1 as wrapping whichever model service is used); fix before humanizing.
- Until the MCP server is restarted: build blocks with the new tools.blocks in a fresh Python
  process and validate/append through `python mcp_cli.py <tool> '<json>'` (work folder).

## Humanize (user's rule: no ChatGPT-worded text in Word)
0. AUTO MODE (after the MCP server restart that loads it; the result then has a `diagnosis` key):
   humanize_blocks(blocks_file, max_words_per_run=4900) diagnoses and fixes small failures itself:
   reloads the StealthWriter page before every run, retries a failed/timed-out/mismatched run once,
   switches failed paragraphs between whole and sentence mode, and keeps paragraphs where every
   sentence contains math as written ("humanize": false + humanize_note; that is accepted, not a
   failure). Make ONE call, report its `diagnosis` in your summary, and only handle what is left in
   not_humanized_blocks / problems. sw_prepare.ps1 is then unnecessary. If the result has no
   `diagnosis` key, the old server is still running: follow steps 1–3 below.
1. Before EVERY humanize_blocks call, run (PowerShell tool):
   `& "F:\Upwork\Portfolio Projects\AI Agents & LLM Systems\GPT to Word Agent\projects\book1-engineering-intelligent-systems\work\sw_prepare.ps1"`
   It brings the StealthWriter window to the front and reloads it (F5). Without the reload a result
   left from the previous run makes the tool copy a half-finished new result -> paragraph-count
   mismatch and a wasted credit. If it prints FRONT_ONLY or NO_WINDOW, call `stealthwriter_open`
   and run it again.
2. `humanize_blocks(blocks_file, max_words_per_run=4900)` — one run when the unit fits under
   StealthWriter's 5,000-word limit (second runs on the same page are the ones that misfire).
   If "Could not select StealthWriter mode": `stealthwriter_open`, run sw_prepare.ps1, retry (max 3).
   If `problems` reports a paragraph-count mismatch: run sw_prepare.ps1 and call again once (only the
   not-yet-humanized blocks are sent).
3. If `kept_original_blocks`/`not_humanized_blocks` still non-empty: sw_prepare.ps1, then
   `humanize_blocks(..., sentence_mode=True, max_words_per_run=4900)`.
4. Quota exhausted ("humanizations left" 0 / limit message): STOP and report "QUOTA" — the orchestrator waits for the reset.
4b. SAVE HUMANIZATIONS (user, 2026-10-15): if StealthWriter only dropped or doubled one or two
   formula placeholders, humanize_blocks now repairs them in place (block gets "math_repaired")
   instead of re-running. Read every math_repaired sentence and move the formula to the right
   spot by hand if needed. Never re-humanize a paragraph just to fix one symbol; fix it manually.
4c. NEVER A FULL RUN FOR 1-2 LINES (user, 2026-10-15): humanize_blocks no longer starts a second
   StealthWriter run for fewer than 300 words. A block left with "needs_manual_finish" keeps its
   first-pass StealthWriter text in "humanized_candidate" (formulas shown as LaTeX): put the
   formulas back by hand, copy it into "text", set "humanized": true, and delete the two helper
   keys. If there is no candidate (run failed), keep the block's text and fix only clearly odd
   sentences by hand; report it. Never call humanize_blocks again for such a block.
4d. SENTENCE ALTERNATIVES (user, 2026-10-15): right after humanize_blocks, for a sentence whose
   meaning or symbols came out WRONG (not merely red), call stealthwriter_alternatives(project,
   sentence=<its start>, new_rounds=0..2) and copy the best option (prefer green, correct meaning)
   into the blocks file by hand. Free, but only for wrong sentences; max 2 new rounds, no loops.
5. After humanizing: follow "HUMANIZED TEXT IS FINAL" below. Never paste the `original` back.
   Inline math must stay byte-identical.

## HUMANIZED TEXT IS FINAL (user, 2026-10-16; STRICT, every book/session/machine; overrides any older touch-up rule)
Proven on this book: the final Word text scored 4-38% human on StealthWriter's "Check for AI"
although every unit scored 83-91% right after humanizing, because the writer and auditor made
10-12 "minimal" rewrites per unit. Re-humanized Chapter 1 with only the edits below: 72-100%.
A. EVERYTHING EDITORIAL HAPPENS BEFORE HUMANIZING: condensing, back-references, figure/table
   reference sentences, and ALL the STYLE RULES below are applied to ChatGPT's text first.
B. ONE StealthWriter run at a time (the alternatives in step D only exist for the result still on
   the page). Green 70+; "Humanize More" max 2x, then accept that version (no loops).
C. Allowed afterwards without asking (mechanical):
   - em/en dashes -> comma (number ranges "2 to 6", compound words with a hyphen)
   - contractions/apostrophes expanded (it's -> it is, doesn't -> does not; possessives stay)
   - first-person words (I, we, our, us, you, your, let us) replaced with the fewest words
     ("helps us realize" -> "shows", "you can parallelize" -> "can be parallelized")
   - a lost/moved/misspelled formula placeholder put back (symbols, equations, figures, tables and
     their numbers never change)
D. BROKEN-SENTENCE CHECK right after the run, while the result is still on the StealthWriter page.
   Only three kinds count:
   - SYMBOL: a definition attached to the wrong symbol, a symbol left undefined, "is the value of ."
   - MEANING: reversed or wrong technical claim, wrong number, wrong Section/Figure/Table reference
   - UNREADABLE: cannot be parsed however it is read (non-words, missing words, fragments)
   NOT counted and left exactly as StealthWriter wrote it: clunky or odd-but-clear wording, mild
   grammar slips, colons/semicolons that StealthWriter produced, word choice. British spelling is
   NOT left: change it to American (-ise -> -ize, -yse -> -yze, -our -> -or, towards -> toward).
E. FIX each one: stealthwriter_alternatives(project, sentence=<its start>, new_rounds=0..2) and copy
   the option that fixes it (prefer a green dot, never one that lowers the score). Only if no option
   works: change the fewest words (typically 1-4: swap, insert or delete words), never the whole
   sentence or its structure. Report every change as old -> new.
F. AI GATE before Word: stealthwriter_check_ai(project, blocks_file=<unit>) must pass (>= 70). If it
   fails: undo the hand fixes of step E (keep alternatives), scan again; still failing -> report it.
   The orchestrator then runs "Humanize More" automatically (user, 2026-10-20: never wait for the
   user here; max 2 rounds on the current humanized text; alert only if still < 70 after round 2). The scan is free (separate quota) but clears the humanizer
   box, so run it after all alternatives are done.

## STYLE RULES (user, 2026-10-15; apply to the ChatGPT text BEFORE humanizing, see above)
After humanizing only the mechanical fixes in "HUMANIZED TEXT IS FINAL" C are applied;
colons/semicolons/odd grammar that StealthWriter itself produced stay.
- Impersonal, professional voice: no first or second person (I, we, our, us, you, your, let us).
  Rewrite as "This chapter examined…", "Section 8.1.6 showed…", "the reader/practitioner…".
- No em/en dashes in prose; rebuild the sentence so it reads naturally without them.
- No contractions: it's -> it is, don't -> do not, can't -> cannot (possessives like "system's" stay).
- No colons or semicolons in prose: split into two sentences or join with a proper conjunction
  ("because", "and", "while", "such as"). Keep colons only inside math, times or headings.
- Equation references are positional only ("the equation above", "this equation", "the preceding
  expression"), whichever fits the sentence; never "(24)" or "Equation 24".
- Humanizer sentences that make no sense or have flipped meaning: handled ONLY by
  "HUMANIZED TEXT IS FINAL" D and E (alternatives first, else fewest words). Leave small grammar
  quirks, a mid-sentence "however" and odd-but-clear wording alone; never restore ChatGPT's original.
- Symbols in prose are ALWAYS inline LaTeX ($C_q$, $	au_a$, $x^{2}$) so Word shows italic variables
  with real subscripts/superscripts matching the display equation; never plain "Cq", "τa", "x^2".
- Every piecewise or multi-line formula is a display equation ($$ ... egin{cases} ... \end{cases} $$),
  never prose like "Cq = { 1 if Am ≥ τa ..., 0 otherwise" or "left\{beginmatrix ...".
- Layout (docx_writer enforces): one blank line before and after each equation; one blank line
  before each table and after its caption; NO blank line between a table and its caption.

## Do NOT call docx_append.
Return (short): blocks file; headings; contains Chapter Summary?; complete?; figure/table numbers +
captions; display/inline equation counts; humanized/body counts; ChatGPT rule violations; fixes (≤10 lines).

## NO SECTION OR CHAPTER CITATIONS (user, 2026-11-30, STRICT)
Never cite another section or chapter by number (no "Section 1.4.2", "Chapter 2", "see 2.3"), not even one back-reference; "introduced earlier" at most. Chapter Summary is plain prose, not section by section, no numbers. Strip citations from ChatGPT text BEFORE humanizing.

## PERMISSIONS (user, 2026-11-30)
Prefer MCP tools and simple read-only commands that need no approval prompt. If something needs the user (approval, login, decision), say so via bookdev_send at once, exactly what and why.
