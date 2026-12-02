# Project brief: book3-intelligent-platform-stack

Project-specific settings. Change this file, not code, for a new book.
Set up 2026-11-27 from Book 2's brief (`projects/book2-engineering-intelligent-agents/brief.md`):
every general rule there carries over unless this file says otherwise. Read that brief's sections
"One ChatGPT chat", "ChatGPT rules", "Word layout", "Code listings", "Figures per chapter",
"Figure styles must vary", "Numbering", "Quality bar", "ZERO REPETITION", "Humanization",
"Never trust ChatGPT's output" and "Autonomy": they apply here word for word. Book 2's one-off
history (2.1 redo, 6.4 MCP title, 13.4 Kubernetes decision, ch11 reference thinning) does not.

## Source
- Book title: The Intelligent Platform Stack: Platform Engineering and AIOps for Scalable and
  Resilient Operations
- Book folder (user's catalog): `F:\Upwork\Books\Books of November 2026\Book 1\`
  - Full outline from the user: `The Intelligent Platform Stack Platform Engineering and AIOps for
    Scalable and Resilient Operations.txt` (4 Parts, 15 chapters; titles only, no key points).
  - Chapter outline files: `1.txt` … `15.txt` (split 2026-11-27 in Book 2's format). The file's full
    text is what gets pasted into the outline prompt.
  - Word file: `The Intelligent Platform Stack Platform Engineering and AIOps for Scalable and
    Resilient Operations.docx`, copied from `F:\Upwork\Books\Template of Book Copy This File in
    Folder and Edit this.docx`. Title paragraph set; the template's numbered empty Heading 1 removed
    (same fix as Book 2, else chapter 1 shows as "2"). Original: `backups/template_original.docx`.
- Word document + ChatGPT chat: `config.json` → `projects.book3-intelligent-platform-stack`
  (chat https://chatgpt.com/c/6b09ac34-b1ac-83e8-a0c0-9809b2ff2461; one chat for the whole book).
- Parts (outline): I Foundations of Modern Platform Engineering (ch 1-4), II Developer Platforms,
  Delivery, and Reliability (ch 5-8), III AIOps and Intelligent Operations (ch 9-12), IV Enterprise
  Intelligence, Governance, and Future Platforms (ch 13-15). No Part pages/headings in Word (as Book 2).

## Sections
- SECTIONS FOLLOW THE OUTLINE EXACTLY: chapters 1-14 have 10 sections, chapter 15 has 12. Then a
  Chapter Summary numbered next (2.11, …, 15.13). Small title changes only where really needed,
  each reported to the user as old → new.
- Book overrides for ChatGPT: `work/book3_rules.md` ({SECTION_WORDS} filled in once the user
  confirms the length), then `work/length_rule.md` (adapt its numbers to the same decision).

## Vendor-neutral watch (CLAUDE.md rule)
- Outline titles that name technology: 3.3 Kubernetes, 8.5 OpenTelemetry (open-source projects /
  open standards); 4.5/6.7 GitOps, 14.7 FinOps (practices, fine). Proposed to the user: name them only
  as open-source / open standards, no vendors, clouds, products or commercial tools anywhere.
- High-risk chapters: 3 (clouds, mesh products), 6 (CI/CD tools), 8 (observability products),
  9.8 AIOps Platforms and Toolchains (product names), 13 (model/copilot names), 14 (cloud cost tools).

## Decisions (user via Nexus 2026-11-27 21:20 "Yes GO!")
- GO given: start chapter 1, then run chapters back to back.
- Kubernetes (3.3) and OpenTelemetry (8.5) may be named, only as open-source projects / open
  standards; no vendors, clouds, products or commercial tools anywhere.
- Length not answered explicitly: using the recommended option (a), 25-26 pages per chapter:
  intro ~600, every content section ~1,000 words (~150 per subsection), Chapter Summary ~400
  (`work/length_rule.md`, `work/book3_rules.md` rule 3). Writer unit budgets in writer_common.md
  follow these numbers, not Book 2's. Change if the user picks (b).
- CONCLUDE PROMPT (Book 3, Claude's call 2026-11-27): with 10 sections of ~1,000 words, concluding
  after X.6 would leave chapters near 20 pages. Send `prompts.conclude` once a response containing
  X.8 (X.10 in ch15) is complete; X.9-X.10 (+ summary) are then concise.
- Rules sent 2026-11-27 to the book chat, each answered "Understood.": chatgpt_rules(all),
  work/length_rule.md, work/book3_rules.md.
