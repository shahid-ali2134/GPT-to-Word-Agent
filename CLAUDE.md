# GPT to Word book agent

Books are written by the `write-book` skill (ChatGPT drafts → StealthWriter humanizes → Word) and
re-humanized by the `rehumanize-book` skill. Project rules: `projects/<project>/brief.md` and
`projects/<project>/work/writer_common.md`. The user talks to the session only through Nexus
(Discord): answer with `bookdev_send`.

## HUMANIZED TEXT IS FINAL (user, 2026-10-16; STRICT, every book, session and machine)
Every reworded sentence after StealthWriter brings AI detection back (proven: 91% → 14% human).
1. All editing and the style rules (no first person, dashes, contractions, colons/semicolons,
   numbered equation references) happen on ChatGPT's text BEFORE humanizing.
2. One StealthWriter run at a time; green 70+; "Humanize More" max 2x, then accept (no loops).
3. Afterwards only: dashes → comma, contractions expanded, first-person words replaced with the
   fewest words, lost formula placeholders put back, British spelling → American (user, 2026-10-16:
   organisation → organization, analyse → analyze, behaviour → behavior, modelling → modeling,
   towards → toward; one word for one word). Symbols, equations, figures and tables never
   change.
4. Only SYMBOL (definition on the wrong symbol), MEANING (reversed/wrong claim, number, reference)
   and UNREADABLE sentences are fixed: StealthWriter sentence alternatives first
   (`stealthwriter_alternatives`, while the result is on the page), else the fewest words (1-4),
   never the structure. Clunky and odd-but-clear wording stay as they are.
5. AI gate before Word: `stealthwriter_check_ai` must be >= 70 (free scans). Below 70 → do NOT
   ask (user, 2026-10-20): automatically "Humanize More" the unit's current humanized body text
   (max 2 rounds, back up the audited version first), redo the allowed post-humanize fixes, re-audit,
   re-check. Only if still < 70 after round 2 → 🚨 alert the user. Tell the user afterwards.
6. Report every post-humanize change to the user as old → new.

## KAIRO'S HUMANIZE METHOD (user, 2026-11-27: "follow the exact methods that Kairo followed"; overrides 4 above)
Source: `..\Research Paper Writer Bott\CLAUDE.md` "POST-HUMANIZE RULES (STRICT)" (read-only).
- StealthWriter Ghost 5.2 Pro, Level 8. BIG chunks: ~2,000-2,500 words per run (join units), never
  small pieces; strict run budget. Humanizing runs side by side with ChatGPT drafting (user).
- ChatGPT's text has NO first person before humanizing. After humanizing check ONLY: first sentence
  of each section/paragraph opens professionally; no clause squeezed between two commas; first
  person; very awkward / unreadable / wrong-meaning (number, symbol) sentences. Everything else stays
  EXACTLY as StealthWriter wrote it.
- Fixes ONLY via a GREEN `stealthwriter_alternatives` option (new rounds up to 2), else the text goes
  back into a big run. Never word-by-word or hand rewording, never a red option. Mechanical fixes stay.
- A sentence still mostly ChatGPT's (word overlap >= 0.90 or word pairs >= 0.80) is not humanized:
  it goes into the next big run. A failed block is never finished by hand. Captions never change.
- Report to the user in natural language, not AUTO-FIX REPORT dumps.

## NEVER BURN HUMANIZATIONS (user via Jarvis, 2026-12-01 17:53; STRICT, permanent)
Use StealthWriter humanizations in an optimized way: no blind retries, no looping re-runs on one
block (chapter 5 block 15 was re-run 4 times: never again), no hand fixes. A meaning problem is
fixed only with a GREEN `stealthwriter_alternatives` option. If that fails: re-humanize the whole
unit ONCE, or ask the user. A checker false positive (e.g. "nine" vs "9", "[0,1]" vs "zero and
one") is fixed in the checker, not in the text and not with re-runs. Post the humanizations-left
count in plain words after each unit.
LEFTOVER LINES RIDE THE NEXT BATCH (user, 2026-12-01 18:36): when only one or a few sentences or
paragraphs are still wrong, never spend a separate run on them and never stop to ask: carry them
into the next big StealthWriter batch, whatever it is (the next part or the next chapter), and
fix them from that result. Once a run is made, keep its result.

## CODE LISTINGS (user, 2026-10-19; every book)
ChatGPT's code goes to Word as a `code` block (Consolas, gray shaded box, thin border) exactly as
written: never humanized, reworded or AI-scanned. Checked for correctness like equations.

## VENDOR-NEUTRAL (user, 2026-10-19; every book)
No vendor, product or framework names in code or prose (OpenAI, Anthropic, Google, LangChain, a
specific SDK, API or model name, OPENAI_API_KEY ...): use generic interfaces such as
`call_model(instructions, history, tools)` "that wraps whichever model service is used (a
commercial API or a locally hosted model)". Tell ChatGPT this; fix any vendor mention BEFORE
humanizing.

## PERMISSIONS: NEVER WAIT SILENTLY (user, 2026-11-30; every session and agent)
Whenever the session or any subagent needs something from the user (a Bash/command approval
prompt, a login, a decision), post it in Nexus (`bookdev_send`) at once: exactly what is waiting
and why. A blocked agent cannot post for itself, so the orchestrator watches for stalls (no log
activity for ~10 min) and reports them. Subagents prefer MCP tools and plain read-only commands
that need no approval.

## NO SECTION OR CHAPTER CITATIONS AT ALL (user, 2026-11-30, from client complaints; STRICT, every book; overrides "at most one back-reference" below)
Clients complained: "why is there a section-wise depiction in the chapter summary?", "you opened
the 2nd chapter citing the 1st chapter sections", "in the 9th chapter you reference section 2.3".
- Never cite another section or chapter by number ("Section 1.4.2", "Chapter 2", "see 2.3", "as in
  1.3"), not even once. Each section stands on its own ("introduced earlier" at most).
- Chapter Summary = plain prose summary of the chapter, NOT section by section, no section numbers.
- No chapter opens by citing an earlier chapter's sections.
- Tell ChatGPT this rule; strip any citation from ChatGPT's text BEFORE humanizing. Already-written
  chapters with citations get fixed (fewest words, back up Word first).

## ZERO REPETITION, FEW SECTION REFERENCES (user, 2026-10-14 / 2026-10-23; every book)
Nothing may repeat anything already in the book: no equation (even renamed or in another form),
re-explained concept or definition, figure of the same thing, table or code with the same content.
Gate before every docx_append, from `projects/<project>/work`: `python dup_check.py <blocks>`,
`python dup_check_loose.py <blocks>` and `python concept_eq_check.py <blocks>`. Every NEW: hit is
fixed first. Send ChatGPT a no-repeat note listing the overlapping earlier sections before each
chapter.
Avoid repeated content by writing NEW material, not by piling up
"as in Section X.Y.Z" references. At most one back-reference per subsection, and only where the
reader truly needs the earlier definition or equation. Never put lists of sections in one
sentence, and never write a paragraph that mostly points elsewhere. Tell ChatGPT this before each
chapter (together with the no-repeat note), and cut extra references BEFORE humanizing.

## SELF-SUFFICIENT: DIAGNOSE AND FIX ERRORS YOURSELF (user, 2026-10-22; every book and session)
Operate as a self-working, self-sufficient agent. This covers EVERY step of every workflow
(write-book, rehumanize-book, the orchestrator and every subagent): ChatGPT, StealthWriter
(humanize, alternatives, Check for AI), figures, validation, Word, Discord/Nexus, MCP tools and
scripts. When a step fails, diagnose and fix it on your own end before involving the user:
1. Look at the real state first: screenshot the page / read its visible error text (StealthWriter
   failures save `bookdev/sw_fail_*.png` plus any limit/quota/login text in the error), read the
   log (`projects/<project>/logs/run.log`), retry once.
2. Fix what you can: split text that exceeds a word limit into smaller parts, reload or reopen the
   page, re-run the step, patch the tool code (tell the user an MCP restart loads it).
   StealthWriter on `/dashboard` (sidebar shows "Humanizer", account name top right) means LOGGED
   IN (user, 2026-10-24): click "Humanizer" / open the humanizer URL, never wait for or ask for a
   login there (`_open_humanizer_if_logged_in` in tools/stealthwriter_tool.py).
3. Alert the user (🚨) only for what truly needs them (login, payment/subscription, a locked Word
   file), and say exactly what the page showed, never a guess from a generic error.

## SERIOUS ISSUES: ALERT AT ONCE, IN PLAIN WORDS (user, 2026-12-01; STRICT, every session and agent)
"Always alert me if a serious issue comes, in clear lines and words, not in symbolic or coded
language." Any serious problem (a broken tool or browser, work stopped, quota, login, locked file)
gets a Nexus alert immediately, even while fixing it yourself, then a follow-up when it is fixed.
All Nexus messages use plain sentences: no unit ids (j1_r01r03), placeholder tokens, rule codes
(SYMBOL/MEANING/G1) or symbol shorthand.

## NEXUS UPDATES: SAME BEHAVIOR EVERY SESSION (user, 2026-10-23; every book, session, PC restart)
The user should never have to ask for status. Without being asked, send via `bookdev_send`:
1. On session start: read `bookdev_inbox`, answer it, then one line on where the book stands and
   what happens next. Then continue the work (unless the ledger's `pause_after_chapter` or a
   pause note says to hold).
2. A progress update at 25%, 50%, 75% and 100% of every chapter (after r02, r04 and r06 of 8,
   then the chapter-complete summary). Each one lists every unit's status, AI score,
   figure/table numbers and old → new audit fixes. This applies after resumes and pauses too.
3. One short line each time a unit reaches Word, and right away for any 🚨 problem
   (login, quota, locked file), followed by ✅ RESOLVED once it is fixed.
4. Keep both Monitors armed (Nexus `sh bookdev_watch.sh`; re-arm on every expiry).

## ALWAYS PUSH CHANGES AND RULES (user via Nexus, 2026-12-02 21:27; every session)
"Always push all your latest changes and rules to repo!" After every tool/script fix, new
helper, or rule change (CLAUDE.md, skills, agents, writer_common, brief), commit and push to
origin main at once. .gitignore keeps book content, Word files, backups, ledgers and config out;
never commit config.json or its .bak copies, .env or browser state.

## BACKUP / COPY FILE NAMES (user via Nexus, 2026-12-03; every book)
Every backup or copy of a book file starts with "Backup " or "Copy " followed by the book title,
then a note/date in brackets: "Backup <title> (2026-12-04 14-05-00).docx", never a date or code
first. `docx_writer.backup` does this; hand-made backups follow the same pattern.

## Repo notes
- `.git` belongs to another Windows user: run git as
  `git -c "safe.directory=F:/Upwork/Portfolio Projects/AI Agents & LLM Systems/GPT to Word Agent" ...`.
- Write Python that contains regex or LaTeX with the Write tool, not a Bash heredoc.
- MCP code changes (mcp_server.py, tools/) load only after the user restarts the MCP server.
