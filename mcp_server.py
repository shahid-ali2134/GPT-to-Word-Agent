"""
MCP server exposing the book-writing tools to Claude Code.

Claude is the orchestrator (see .claude/skills/write-book/SKILL.md). This
server only provides small, deterministic tools: talk to ChatGPT, humanize,
convert/validate blocks, write and read back the Word document, and keep a
progress ledger. It makes no workflow decisions.

All browser and Word work runs on ONE dedicated thread, because Playwright's
sync API and COM objects must stay on the thread that created them.
"""

import sys

# The MCP protocol owns stdout. The existing tools print progress, so route
# every print() to stderr and hand the real stdout to the MCP transport.
_PROTOCOL_STDOUT = sys.stdout
sys.stdout = sys.stderr

import asyncio  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from io import TextIOWrapper  # noqa: E402

import anyio  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.server.stdio import stdio_server  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from tools import blocks as blk  # noqa: E402
from tools import docx_writer  # noqa: E402

CONFIG_PATH = os.path.join(ROOT, "config.json")
PROJECTS_DIR = os.path.join(ROOT, "projects")


def _init_worker():
    try:
        import pythoncom
        pythoncom.CoInitialize()
    except Exception:
        pass


_worker = ThreadPoolExecutor(max_workers=1, initializer=_init_worker)
_state = {"chat_open_for": None}

mcp = FastMCP("book-agent")


async def _run(fn, *args, **kwargs):
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_worker, lambda: fn(*args, **kwargs))


# ── Project helpers ───────────────────────────────────────────────────────────

def _config() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return json.load(f)


def _project(name: str) -> dict:
    projects = _config().get("projects", {})
    if name not in projects:
        raise ValueError(f"Project '{name}' not in config.json. Known: {sorted(projects)}")
    p = dict(projects[name])
    p.pop("outlines", None)
    p.pop("section_outlines", None)
    p["name"] = name
    p["dir"] = os.path.join(PROJECTS_DIR, name)
    os.makedirs(p["dir"], exist_ok=True)
    return p


def _path(project: dict, rel: str) -> str:
    return rel if os.path.isabs(rel) else os.path.join(project["dir"], rel)


def _log(project: dict, msg: str):
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, file=sys.stderr)
    log_dir = os.path.join(project["dir"], "logs")
    os.makedirs(log_dir, exist_ok=True)
    with open(os.path.join(log_dir, "run.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _ledger_path(project: dict) -> str:
    return os.path.join(project["dir"], "ledger.json")


def _ledger(project: dict) -> dict:
    path = _ledger_path(project)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {"chapters": {}, "figures": {}}


def _save_ledger(project: dict, ledger: dict):
    tmp = _ledger_path(project) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, indent=2, ensure_ascii=False)
    os.replace(tmp, _ledger_path(project))


def _load_blocks(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _save_blocks(path: str, data: list[dict]):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def _ends_cleanly(text: str) -> bool:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return bool(lines) and bool(re.search(r"[.!?)\]\"'”’`$|]$|^#", lines[-1]))


# ── Auto-diagnose / auto-fix reporting (Nexus) ─────────────────────────────
# Small fixes are recorded and sent as one AUTO-FIX REPORT per unit
# (bookdev_report); serious problems ping the owner at once. Messaging must
# never break a tool, so failures here are only logged.

def _note_fixes(where: str, fixes: list[str]):
    try:
        from tools import bookdev
        bookdev.note_fixes(where, fixes)
    except Exception as e:
        print(f"note_fixes failed: {e}", file=sys.stderr)


def _alert(title: str, lines: list[str]):
    try:
        from tools import bookdev
        bookdev.alert(title, lines)
    except Exception as e:
        print(f"alert failed: {e}", file=sys.stderr)


_CHATGPT_TROUBLE_RE = re.compile(
    r"you'?ve reached (?:the|your)|usage (?:cap|limit)|limit for (?:gpt|this model)|"
    r"something went wrong|network error|unusual activity|log in to continue|session (?:has )?expired",
    re.I)


async def _autofix_file(p: dict, path: str, where: str) -> list[str]:
    """Run the automatic block repairs on a blocks file (numbering from Word)."""
    from tools import autofix
    blocks = _load_blocks(path)
    doc = await _run(docx_writer.inspect, p["word_file_path"], 0)
    blocks, fixes = autofix.fix_blocks(blocks, doc.get("next_figure_number"),
                                       doc.get("next_table_number"))
    if fixes:
        _save_blocks(path, blocks)
        _note_fixes(where, fixes)
    return fixes


# ── Status / ledger ───────────────────────────────────────────────────────────

@mcp.tool()
async def project_status(project: str) -> dict:
    """Project settings, the progress ledger, and a summary of the Word document
    (counts of figures/tables/equations already in it and the next numbers Word
    will assign). Call this first in every session."""
    p = _project(project)
    doc = await _run(docx_writer.inspect, p["word_file_path"], 5)
    return {
        "project": project,
        "project_dir": p["dir"],
        "chat_url": p.get("chat_url"),
        "word_file_path": p["word_file_path"],
        "brief_exists": os.path.exists(os.path.join(p["dir"], "brief.md")),
        "ledger": _ledger(p),
        "document": doc,
    }


@mcp.tool()
async def ledger_update(project: str, chapter: str, fields: dict, section: str = "") -> dict:
    """Merge *fields* into the ledger entry for a chapter, or for one section
    of it when *section* is given (e.g. chapter "1", section "1.3").
    Use to record status, plan, notes, and issues needing the user."""
    p = _project(project)
    ledger = _ledger(p)
    ch = ledger["chapters"].setdefault(str(chapter), {"sections": {}})
    target = ch["sections"].setdefault(section, {}) if section else ch
    target.update(fields)
    target["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _save_ledger(p, ledger)
    return {"ok": True, "entry": target}


# ── ChatGPT ───────────────────────────────────────────────────────────────────

def _ensure_chat(p: dict, force: bool = False) -> str:
    """Open the book's single ChatGPT chat (config.json chat_url). One chat per
    book on purpose: ChatGPT keeps full context, so nothing gets repeated."""
    from tools.browser_tool import navigate_to_chat
    if _state["chat_open_for"] == p["name"] and not force:
        return "already open"
    result = navigate_to_chat(p["chat_url"], p.get("browser", "chrome"), progress=lambda m: _log(p, m))
    if result.lower().startswith(("warning", "error")):
        raise RuntimeError(result)
    _state["chat_open_for"] = p["name"]
    return result


_STOP_SELECTORS = 'button[data-testid="stop-button"], button[aria-label="Stop generating"], button[aria-label="Stop streaming"]'


def _wait_until_stable(p: dict, quiet_sec: int = 20, max_sec: int = 3000) -> None:
    """Long book chats get slow. Before reading a reply, wait until ChatGPT's
    stop button is gone and the reply text has not changed for *quiet_sec*."""
    from tools import browser_tool
    page = browser_tool._page
    if not page or page.is_closed():
        return
    deadline = time.time() + max_sec
    last, stable_since, last_report = None, time.time(), time.time()
    while time.time() < deadline:
        try:
            generating = page.locator(_STOP_SELECTORS).count() > 0
            text = browser_tool._extract_last_response(page)
        except Exception:
            generating, text = True, last
        if generating or text != last:
            last, stable_since = text, time.time()
        elif time.time() - stable_since >= quiet_sec:
            return
        if time.time() - last_report > 60:
            _log(p, f"still generating ({len(text or '')} chars so far)")
            last_report = time.time()
        page.wait_for_timeout(3_000)
    _log(p, "warning: reply still changing after max wait")


@mcp.tool()
async def chatgpt_open(project: str, new_chapter: bool = False) -> dict:
    """Open the book's ChatGPT chat (waits for login if needed).
    new_chapter=True also resets the per-chapter figure download cache."""
    p = _project(project)

    def work():
        from tools.browser_tool import clear_figure_src_cache
        msg = _ensure_chat(p, force=True)
        if new_chapter:
            clear_figure_src_cache()
        return msg

    return {"ok": True, "chat_url": p["chat_url"], "message": await _run(work)}


@mcp.tool()
async def chatgpt_send(project: str, save_as: str, prompt: str = "", prompt_file: str = "") -> dict:
    """Send a prompt to ChatGPT, wait for the full reply, save it as markdown.

    save_as: path relative to the project dir, e.g. "work/ch01/1.3.response.md".
    prompt_file: send a file's contents instead of *prompt* (relative to project dir).
    Returns the reply text plus `ends_cleanly` (False suggests truncation)."""
    p = _project(project)
    if prompt_file:
        with open(_path(p, prompt_file), encoding="utf-8") as f:
            prompt = f.read()
    if not prompt.strip():
        raise ValueError("Empty prompt.")

    diagnosis: list[str] = []

    def work():
        from tools.browser_tool import get_last_response, send_message
        _ensure_chat(p)
        _log(p, f"chatgpt_send -> {save_as} ({len(prompt)} chars)")
        started = time.time()
        try:
            status = send_message(prompt, progress=lambda m: _log(p, m))
            if status.lower().startswith("error"):
                raise RuntimeError(status)
        except Exception as e:
            # Usually a stale page: reopen the chat and send once more.
            diagnosis.append(f"send failed ({str(e)[:120]}) -> reopened the chat and resent")
            _ensure_chat(p, force=True)
            status = send_message(prompt, progress=lambda m: _log(p, m))
            if status.lower().startswith("error"):
                raise RuntimeError(status)
        _wait_until_stable(p)
        reply_text = get_last_response()
        if not _ends_cleanly(reply_text):
            # A long reply can pause mid-stream; give it time and read again.
            _wait_until_stable(p, quiet_sec=60)
            again = get_last_response()
            if len(again) > len(reply_text):
                diagnosis.append(f"reply looked cut off -> waited and re-read "
                                 f"({len(reply_text)} -> {len(again)} chars)")
                reply_text = again
        seconds = round(time.time() - started)
        _log(p, f"chatgpt_send <- {len(reply_text)} chars in {seconds}s")
        return status, reply_text, seconds

    try:
        status, reply, seconds = await _run(work)
    except Exception as e:
        _alert("ChatGPT send failed", [f"{save_as}: {str(e)[:200]}",
                                       "Check the ChatGPT window (login or limit?)."])
        raise
    out = _path(p, save_as)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(reply)
    trouble = _CHATGPT_TROUBLE_RE.search(reply[-600:]) if len(reply) < 3000 else None
    if trouble or not reply.strip():
        _alert("ChatGPT problem", [f"{save_as}: reply says {trouble.group(0)!r}" if trouble
                                   else f"{save_as}: empty reply", "Check the ChatGPT window."])
    _note_fixes(save_as, diagnosis)
    return {"status": status, "saved_to": out, "chars": len(reply), "seconds": seconds,
            "ends_cleanly": _ends_cleanly(reply), "diagnosis": diagnosis, "response": reply}


@mcp.tool()
async def chatgpt_read_last(project: str, save_as: str) -> dict:
    """Read the latest ChatGPT reply without sending anything (for recovery)."""
    p = _project(project)

    def work():
        from tools.browser_tool import get_last_response
        _ensure_chat(p)
        _wait_until_stable(p)
        return get_last_response()

    reply = await _run(work)
    out = _path(p, save_as)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(reply)
    return {"saved_to": out, "chars": len(reply), "ends_cleanly": _ends_cleanly(reply), "response": reply}


@mcp.tool()
async def chatgpt_rules(project: str, topic: str = "all", send: bool = False, save_as: str = "") -> dict:
    """The user's formatting rules (the Discord /instruct presets) and the exact
    chapter prompts used by /writecompletechapter, read live from agent_core.py.
    These are the single source of truth: never paraphrase them.

    topic: all | headings | prose | equations | length | figures | tables |
           norepeat | summary | conclude
    send=True sends the rule text to ChatGPT verbatim (save_as required)."""
    import agent_core as ac
    if topic not in ac.FORMATTING_INSTRUCTIONS:
        raise ValueError(f"Unknown topic. Choose from {sorted(ac.FORMATTING_INSTRUCTIONS)}")
    text = ac.FORMATTING_INSTRUCTIONS[topic]
    prompts = {
        "outline": ac.OUTLINE_PROMPT_TEMPLATE,
        "intro": ac.INTRO_PROMPT_TEMPLATE,
        "continue": ac.CONTINUE_PROMPT,
        "complete_truncated": ac.COMPLETE_TRUNCATED_PROMPT,
        "conclude": ac.CONCLUDE_CHAPTER_PROMPT,
        "draw_figure": "Draw figure {n} please!",
    }
    result = {"topic": topic, "rules": text, "prompts": prompts}
    if send:
        if not save_as:
            raise ValueError("save_as is required when send=True.")
        result["reply"] = await chatgpt_send(project, save_as=save_as, prompt=text)
    return result


@mcp.tool()
async def chatgpt_draw_figure(project: str, number: int, prompt: str = "", gpt_number: int = 0) -> dict:
    """Ask ChatGPT to draw figure *number* and download the image.

    number: the figure's number in the book (= Word's caption number; names the file).
    gpt_number: the number ChatGPT used for it, if different (the block's "gpt_number").
    prompt defaults to "Draw figure <gpt_number or number> please!". For a redraw, pass a specific
    prompt describing exactly what to fix. Each attempt is saved as a new file.
    Returns the image path, size, and `duplicate_of` if identical to an earlier figure.
    View the image with the Read tool before accepting it."""
    p = _project(project)
    fig_dir = os.path.join(p["dir"], "figures")
    os.makedirs(fig_dir, exist_ok=True)
    attempt = 1
    while os.path.exists(os.path.join(fig_dir, f"fig_{number:03d}_v{attempt}.png")):
        attempt += 1
    save_path = os.path.join(fig_dir, f"fig_{number:03d}_v{attempt}.png")
    text = prompt.strip() or f"Draw figure {gpt_number or number} please!"

    def work():
        from tools.browser_tool import (download_last_generated_image, get_message_count,
                                        send_message, snapshot_existing_figure_srcs)
        _ensure_chat(p)
        baseline = get_message_count()
        snapshot_existing_figure_srcs()
        _log(p, f"figure {number}: requesting (attempt {attempt})")
        send_message(text, allow_retry=False, progress=lambda m: _log(p, m))
        return download_last_generated_image(save_path, progress=lambda m: _log(p, m),
                                             baseline_msg_count=baseline)

    diagnosis = []
    try:
        ok = await _run(work)
    except Exception as e:
        ok = False
        diagnosis.append(f"draw failed ({str(e)[:120]})")
    if not ok or not os.path.exists(save_path):
        # The image is often in the chat but missed by the scan: look for a new one
        # (content not matching any figure file saved so far) before asking again.
        def recover():
            import hashlib
            from tools.browser_tool import _finalize_image, fetch_recent_chat_images
            known = set()
            for f in os.listdir(fig_dir):
                with open(os.path.join(fig_dir, f), "rb") as fh:
                    known.add(hashlib.sha1(fh.read()).hexdigest())
            for data in fetch_recent_chat_images():
                if hashlib.sha1(data).hexdigest() not in known:
                    with open(save_path, "wb") as fh:
                        fh.write(data)
                    return bool(_finalize_image(save_path))  # normalize to PNG
            return False
        try:
            if await _run(recover):
                ok = True
                diagnosis.append(f"figure {number}: image was in the chat but the download missed it "
                                 "-> recovered it from the chat (no new request)")
        except Exception as e:
            diagnosis.append(f"figure {number}: chat image recovery failed ({str(e)[:100]})")
    if not ok or not os.path.exists(save_path):
        # Not in the chat at all: reopen the chat and ask again once.
        diagnosis.append(f"figure {number}: no new image in the chat -> reopened the chat and asked again")
        text = f"Please draw figure {gpt_number or number} again as an image."

        def reopen():
            _ensure_chat(p, force=True)
        try:
            await _run(reopen)
            ok = await _run(work)
        except Exception as e:
            ok = False
            diagnosis.append(f"retry failed ({str(e)[:120]})")
    if not ok or not os.path.exists(save_path):
        _alert(f"Figure {number} could not be downloaded",
               diagnosis + ["Check the ChatGPT window (image limit or login?)."])
        return {"ok": False, "number": number, "diagnosis": diagnosis,
                "message": "Image could not be downloaded after an automatic retry. "
                "Check the ChatGPT window."}
    info = blk.image_info(save_path)
    dup = None
    for n, f in _ledger(p).get("figures", {}).items():
        if f.get("sha1") == info.get("sha1") and int(n) != number:
            dup = int(n)
    if dup:
        diagnosis.append(f"figure {number}: image is identical to figure {dup}; redraw it")
    _note_fixes(f"figure {number}", diagnosis)
    return {"ok": True, "number": number, "image": save_path, **info, "duplicate_of": dup,
            "diagnosis": diagnosis}


# ── Blocks ────────────────────────────────────────────────────────────────────

@mcp.tool()
async def markdown_to_blocks(project: str, markdown_file: str, out_file: str) -> dict:
    """Convert a saved ChatGPT markdown reply into a blocks JSON file, then validate.
    Read and edit the JSON file directly to fix anything."""
    p = _project(project)
    with open(_path(p, markdown_file), encoding="utf-8") as f:
        md = f.read()
    blocks = blk.markdown_to_blocks(md)
    out = _path(p, out_file)
    _save_blocks(out, blocks)
    fixes = await _autofix_file(p, out, out_file)
    blocks = _load_blocks(out)
    return {"saved_to": out, "blocks": len(blocks), "autofix": fixes,
            "validation": blk.validate_blocks(blocks)}


@mcp.tool()
async def autofix_blocks(project: str, blocks_file: str) -> dict:
    """Auto-diagnose and repair a blocks file: broken LaTeX escapes / control
    characters, equation labels and \\tag{}, LaTeX that won't convert to Word math,
    ChatGPT wrappers/chatter/"Placement:" leftovers, curly quotes, stray spaces,
    and figure/table numbers that don't continue from Word's (renumbered, with the
    prose references remapped). Each fix is listed and queued for the user's
    AUTO-FIX report. Run after edits; docx_append also runs it before writing."""
    p = _project(project)
    path = _path(p, blocks_file)
    fixes = await _autofix_file(p, path, blocks_file)
    return {"autofix": fixes, "validation": blk.validate_blocks(_load_blocks(path))}


@mcp.tool()
async def validate_blocks(project: str, blocks_file: str) -> dict:
    """Validate a blocks file: equations convert to Word math (unnumbered, no
    numbered references), tables are rectangular with captions, figures have
    images, figure/table numbers continue exactly from Word's caption count, no
    leftover markdown, placeholders or ChatGPT chatter, plus grammar-smell
    warnings. Errors must be fixed before docx_append will write.
    AI-RISK GUARDS (ported from Kairo, 2026-11-27): the post-humanize mechanical fixes are run on
    any humanized text that missed them (G3: hand-set text); every sentence UNCHANGED against
    ChatGPT's original (G1) and every review flag (OPENING / COMMA / FIRST_PERSON / MEANING) is an
    error."""
    p = _project(project)
    guard = _ai_guard_file(_path(p, blocks_file))
    blocks = _load_blocks(_path(p, blocks_file))
    report = blk.validate_blocks(blocks)
    report["errors"] += guard["errors"]
    report["warnings"] += guard["warnings"]
    if guard["post_fixes"]:
        report["post_fixes_applied"] = guard["post_fixes"]
    doc = await _run(docx_writer.inspect, p["word_file_path"], 0)
    report["errors"] += blk.check_numbering(blocks, doc.get("next_figure_number", 1),
                                            doc.get("next_table_number", 1))
    report["word_next_figure"] = doc.get("next_figure_number", 1)
    report["word_next_table"] = doc.get("next_table_number", 1)
    return report


_KEEP_RE = re.compile(r"keep\s*token\s*(\d+)", re.I)
_PROTECT_RE = blk.INLINE_RE   # book: inline math and bold/italic spans (no citations)


_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")


@mcp.tool()
async def humanize_blocks(project: str, blocks_file: str, max_tokens_per_paragraph: int = 6,
                          sentence_mode: bool = False, max_words_per_run: int = 4900,
                          auto: bool = True, rehumanize: str = "", single_pass: bool = False) -> dict:
    """Humanize body paragraphs through StealthWriter, in as few runs as the
    plan's word limit allows (max_words_per_run, default 4,900; plan limit 5,000).

    single_pass=True (2026-12-01): only the first pass runs. A block that failed is NOT re-run
    in a small follow-up run (that run replaces the big result on the page, so its sentence
    alternatives are lost); it is reported in not_humanized_blocks and rides the next big batch.
    StealthWriter model = config stealthwriter.mode (Ghost 5.2 Pro) at Level stealthwriter.level
    (8), both confirmed on the page before the run.

    Inline math and bold/italic spans are swapped for KEEPTOKEN placeholders first and restored
    afterwards, so equations are never altered. Paragraphs with more than
    *max_tokens_per_paragraph* spans (or every one when sentence_mode=True) are humanized sentence
    by sentence instead: every sentence is sent in chunks with its neighbours (with its math
    placeholders); only MOSTLY-math sentences (ai_risk.math_heavy) stay as they are.
    Blocks with "humanize": false, or already humanized, are skipped (code, captions, headings,
    equations and tables are never humanized). The original text is kept in each block's
    "original" field for review.

    auto=True (default) diagnoses and fixes small failures itself, and lists
    what it did in `diagnosis`:
    - every run starts on a freshly reloaded humanizer page (no stale result);
    - a run that errors or times out, or comes back with the wrong paragraph
      count, is retried once;
    - a paragraph whose placeholders were lost is re-sent in sentence mode, and a
      paragraph sentence mode could not handle is re-sent whole; a paragraph whose
      placeholders sentence mode lost goes once more in sentence mode inside a bigger run,
      then is reported (never finished by hand);
    - a paragraph in which every sentence is MOSTLY math is left as written
      (math is never humanized), marked "humanize": false and listed in
      math_only_blocks;
    - quota exhausted / model unavailable: stops at once and `problems` starts with "QUOTA" /
      "MODEL_UNAVAILABLE".
    Whatever still fails is listed in not_humanized_blocks / problems.

    AI-RISK GUARDS (ported from Kairo 2026-11-27; tools/ai_risk.py):
    - After StealthWriter the mechanical fixes run automatically (tools/post_humanize.py: dashes,
      contractions, British -> American) and are queued for the AUTO-FIX report as old -> new.
    - REVIEW: `review` flags ONLY a paragraph's stacked comma opening (OPENING), a word squeezed
      between two commas (COMMA), first/second person (FIRST_PERSON) and changed numbers/symbols
      (MEANING). Each is fixed only with a GREEN stealthwriter_alternatives option (choose=;
      new_rounds up to 2), else the whole unit is re-humanized (rehumanize="all", or "original"
      for first person). Nothing else is touched.
    - G3 NO HAND-FINISH: a block that failed is re-sent in the next pass; a leftover under ~300
      words is joined with its neighbouring paragraphs (re-humanized too) so it rides in a bigger
      run. Nothing is ever finished by hand from a candidate.
    - G1 UNCHANGED: every humanized sentence is compared with ChatGPT's original (word overlap
      >= 0.90 or word-pair overlap >= 0.80 = UNCHANGED); they are listed in `unchanged` and the
      unit is not `ready`. Fix: call again with rehumanize="unchanged".
    - rehumanize: "" (default) | "unchanged" (only blocks with UNCHANGED sentences, padded to a
      >= 300-word run) | "all" (every humanized block, from its current text) | "original" (every
      humanized block, re-run FROM ChatGPT's original text) | "3,5" (block indices). ChatGPT's
      original always stays in "original".
    - FIRST PERSON: ChatGPT text with first/second person is refused before any run (ask ChatGPT
      to rewrite those sentences first)."""
    from tools import ai_risk
    acfg = ai_risk.cfg()
    p = _project(project)
    path = _path(p, blocks_file)
    blocks = _load_blocks(path)
    small_run = int(acfg.get("small_run_words") or _MIN_RETRY_WORDS)

    # FIRST PERSON BEFORE HUMANIZING: ChatGPT's text goes in clean, or nothing is humanized
    from tools.post_humanize import first_person_sentences
    fp_in = [(i, s) for i, b in enumerate(blocks)
             if b["type"] == "body" and not b.get("humanized") and b.get("humanize") is not False
             and not b.get("rehumanized") for s in first_person_sentences(b.get("text", ""))]
    if fp_in:
        return {"humanized": 0, "ok": False, "first_person_before": [
                    {"block": i, "sentence": s} for i, s in fp_in],
                "message": f"{len(fp_in)} sentence(s) of ChatGPT's text use first/second person. Nothing "
                           "was humanized: ask ChatGPT to rewrite those sentences in the third person "
                           "(or fix them in the blocks file BEFORE humanizing), then humanize."}

    rehumanized: list[int] = []
    if rehumanize.strip():
        r = rehumanize.strip().lower()
        if r == "unchanged":
            sel = sorted({u["block"] for u in ai_risk.blocks_unchanged(blocks, acfg)})
        elif r in ("all", "original"):
            sel = [i for i, b in enumerate(blocks) if b.get("humanized") or ai_risk.never_humanized(b, acfg)]
        else:
            sel = [int(x) for x in re.findall(r"\d+", r)]
        if sel:
            sel += ai_risk.pad_small_run(blocks, sel, small_run)    # a bigger run, never a line or two
            rehumanized = ai_risk.mark_rehumanize(blocks, sorted(set(sel)), f"rehumanize={rehumanize}")
            if r == "original":   # a fresh run from ChatGPT's (first-person-free) text
                for i in rehumanized:
                    if blocks[i].get("original"):
                        blocks[i]["text"] = blocks[i]["original"]
            if rehumanized:
                _save_blocks(path, blocks)
                ai_risk.record_rehumanize(path, rehumanized, f"rehumanize={rehumanize}")

    modes: dict[int, str] = {}
    for i, b in enumerate(blocks):
        # captions are NEVER humanized; code blocks are not "body"
        if b["type"] != "body" or b.get("humanized") or b.get("humanize") is False:
            continue
        n_spans = sum(1 for m in blk.INLINE_RE.finditer(b["text"]) if not ai_risk.is_etal_span(m.group(0)))
        modes[i] = "sentences" if sentence_mode or n_spans > max_tokens_per_paragraph else "whole"
    if not modes:
        return {"humanized": 0, "message": "No eligible body paragraphs."}

    tried: dict[int, set] = {i: set() for i in modes}
    diagnosis, problems, math_only = [], [], []
    done, runs, all_spans = 0, 0, {}
    _done = lambda i: blocks[i].get("humanized")
    lost_sent: set = set()
    # pass 1: whole (or sentences); pass 2: the other mode; pass 3: a block whose placeholders
    # sentence mode lost goes once more in sentence mode inside a BIGGER run ("sentences_big");
    # still lost -> reported as not humanized (G3: never finished by hand)
    for _pass in range(3 if auto and not single_pass else 1):
        todo = {i: m for i, m in modes.items() if not _done(i) and m not in tried[i]}
        if not todo:
            break
        # User's rule: never spend a whole StealthWriter run on a line or two. G3: and NEVER finish
        # a failed block by hand: a small leftover is joined with its neighbouring paragraphs,
        # which are re-humanized too.
        min_run = small_run * (2 if "sentences_big" in todo.values() else 1)
        words = sum(len((blocks[i].get(ai_risk.hkey(blocks[i]) or "text") or "").split()) for i in todo)
        if words < min_run:
            extra = ai_risk.mark_rehumanize(blocks, ai_risk.pad_small_run(blocks, list(todo), min_run),
                                            "G3: joined a small leftover run")
            if extra:
                for i in extra:
                    todo[i] = modes[i] = "whole"
                    tried.setdefault(i, set())
                rehumanized += extra
                _save_blocks(path, blocks)
                ai_risk.record_rehumanize(path, extra, "G3: joined a small leftover run")
                diagnosis.append(f"blocks {sorted(set(todo) - set(extra))}: only {words} words -> joined "
                                 f"with neighbouring paragraphs {extra} into one bigger run (never "
                                 "finished by hand)")
            elif _pass > 0:
                diagnosis.append(f"blocks {sorted(todo)}: only {words} words left and no neighbouring "
                                 "paragraph to join -> retried alone (never finished by hand)")
        res = await _humanize_pass(p, path, blocks, todo, max_words_per_run, auto,
                                   diagnosis, problems)
        done += res["done"]
        runs += res["runs"]
        all_spans.update(res["spans"])
        lost_sent |= res["lost"]
        for i, m in todo.items():
            tried[i].add(m)
        if res["quota"] or not auto:
            break
        for i, m in todo.items():
            if _done(i):
                continue
            if m == "sentences_big":
                continue      # reported below as not humanized (never finished by hand)
            other = "sentences" if m == "whole" else "whole"
            if other not in tried[i] and _pass < 1:
                why = ("placeholders lost or run failed" if m == "whole"
                       else "no sentence to send or run failed")
                diagnosis.append(f"block {i}: {m} mode failed ({why}) -> retrying in {other} mode")
                modes[i] = other
            elif i in res["lost"] and "sentences_big" not in tried[i]:
                diagnosis.append(f"block {i}: sentence mode lost math placeholders -> retrying "
                                 "in sentence mode inside a bigger run (never finished by hand)")
                modes[i] = "sentences_big"
    for i in sorted(lost_sent):
        if not _done(i):
            problems.append(f"block {i}: StealthWriter lost math placeholders in every retry "
                            "(whole / sentence mode / bigger sentence-mode run) -> NOT humanized (G3: never "
                            "finished by hand); it rides in the next big humanize run")

    if auto and not any(pr.startswith(("QUOTA", "MODEL_UNAVAILABLE")) for pr in problems):
        for i in modes:
            b = blocks[i]
            if b.get("humanized") or b["type"] != "body":
                continue
            # only MOSTLY-math sentences count (ai_risk.math_heavy)
            sents = ai_risk.split_sentences(b["text"])
            if sents and all(ai_risk.math_heavy(s, acfg) for s in sents):
                b["humanize"] = False
                b["humanize_note"] = ai_risk.MATH_ONLY_NOTE + " (mostly math); kept as written"
                math_only.append(i)
        if math_only:
            diagnosis.append(f"blocks {math_only}: every sentence is mostly math -> kept as written")
            _save_blocks(path, blocks)

    # AUTO-FIX after StealthWriter (mechanical edits only) + AUTO-DIAGNOSE meaning problems
    post_changes, post_problems = _post_fix_blocks(blocks)
    if post_changes or post_problems:
        _save_blocks(path, blocks)
    if post_changes:
        diagnosis.append(f"after StealthWriter: {len(post_changes)} mechanical fix(es)")
        _note_fixes(f"{blocks_file} after humanize", post_changes)
    if post_problems:
        problems += post_problems
        _alert("Humanized text needs a meaning fix", [blocks_file] + post_problems[:6] +
               ["Fix only with a GREEN stealthwriter_alternatives option (choose=), new alternatives "
                "up to 2 times, else re-humanize the whole unit. Never by hand."])
    not_humanized = [i for i, b in enumerate(blocks) if b["type"] == "body"
                     and not b.get("humanized") and b.get("humanize") is not False]
    # G1 UNCHANGED: sentences StealthWriter left as ChatGPT wrote them
    unchanged = ai_risk.blocks_unchanged(blocks, acfg)
    accepted_unchanged = []
    for u in unchanged:   # after two bigger re-runs a sentence that still will not change is accepted, noted
        b = blocks[u["block"]]
        if int(b.get("rehumanized") or 0) >= 2:
            b.setdefault("unchanged_accepted", []).append(u["sentence"])
            accepted_unchanged.append(u)
    if accepted_unchanged:
        _save_blocks(path, blocks)
        unchanged = [u for u in unchanged if u not in accepted_unchanged]
        _note_fixes(f"{blocks_file} sentence kept after two re-runs", [
            f"block {u['block']}: {u['sentence'][:120]} (StealthWriter would not change it in two "
            "bigger runs; accepted with this note)" for u in accepted_unchanged[:4]])
    if unchanged:
        problems += [f"UNCHANGED block {u['block']} (unigram {u['unigram']}, bigram {u['bigram']}): "
                     f"{u['sentence'][:120]}" for u in unchanged]
        diagnosis.append(f"G1: {len(unchanged)} sentence(s) UNCHANGED against ChatGPT's text -> the unit "
                         "is not ready: humanize_blocks(rehumanize=\"unchanged\")")
    # POST-HUMANIZE REVIEW: only openings, squeezed commas, first person, meaning
    review = ai_risk.review_flags(blocks)
    first_person = [f for f in review if f["kind"] == "FIRST_PERSON"]
    if review:
        diagnosis.append(f"review: {len(review)} flag(s) ({', '.join(sorted({f['kind'] for f in review}))}) "
                         "-> GREEN alternatives only (choose=, new_rounds up to 2), else rehumanize=\"all\"")
    if rehumanized:
        diagnosis.append(f"re-humanized blocks {sorted(set(rehumanized))} (ChatGPT's original kept)")
    _note_fixes(f"{blocks_file} humanize", diagnosis)
    if any(pr.startswith("QUOTA") for pr in problems):
        _alert("StealthWriter quota used up", [f"{blocks_file}: humanizing stopped.",
                                               "Work waits until the quota resets or you log in again."])
    elif not_humanized:
        _alert("Paragraphs still not humanized", [f"{blocks_file}: blocks {not_humanized}"]
               + problems[:3])
    try:
        from tools import stealthwriter_tool
        left = stealthwriter_tool.last_humanizations_left
        left = left - 1 if isinstance(left, int) and left > 0 else left  # the last run used one
    except Exception:
        left = None
    if isinstance(left, int) and 0 < left <= 10:
        _alert("StealthWriter humanizations running low", [f"{left} left after {blocks_file}."])
    return {"humanized": done, "runs": runs, "humanizations_left": left,
            "problems": problems, "diagnosis": diagnosis,
            "math_only_blocks": math_only,
            "kept_original_blocks": [i for i in modes if i in not_humanized],
            "not_humanized_blocks": not_humanized,
            "unchanged": unchanged, "first_person": first_person, "review": review,
            "rehumanized_blocks": sorted(set(rehumanized)),
            "ready": not unchanged and not not_humanized and not review,
            "spans": all_spans if problems else {},
            "validation": blk.validate_blocks(blocks)}


def _post_fix_blocks(blocks: list) -> tuple[list, list]:
    """Mechanical post-humanize fixes (dashes, contractions, American spelling) + meaning diagnosis
    (numbers, symbols) on every humanized body text that has not had them yet. G3: it ALWAYS runs,
    also on text a session set by hand (validate_blocks calls it)."""
    from tools.post_humanize import fix as _post_fix
    changes, problems = [], []
    for i, b in enumerate(blocks):
        if b.get("type") == "body" and b.get("humanized") and not b.get("post_fixed"):
            new, ch, pr = _post_fix(b["text"], b.get("original", ""))
            if ch:
                b["text"] = new
                changes += [f"block {i}: {c}" for c in ch]
            problems += [f"block {i}: {x}" for x in pr]
            b["post_fixed"] = True
    return changes, problems


def _ai_guard_file(path: str) -> dict:
    """G1 + G3 + review on a blocks file (validate_blocks): runs the post-humanize fixes that never
    ran (hand-set text) and lists UNCHANGED sentences and review flags as errors."""
    from tools import ai_risk
    blocks = _load_blocks(path)
    changes, problems = _post_fix_blocks(blocks)
    if changes or problems:
        _save_blocks(path, blocks)
        if changes:
            _note_fixes(f"{os.path.basename(path)} post-humanize fixes (were missing)", changes)
    errors = [f"block {u['block']}: UNCHANGED against ChatGPT's text (unigram {u['unigram']}, "
              f"bigram {u['bigram']}): {u['sentence'][:110]} -> humanize_blocks(rehumanize=\"unchanged\") "
              "or a GREEN alternative (stealthwriter_alternatives choose=)"
              for u in ai_risk.blocks_unchanged(blocks)]
    warnings = [f"block {i}: was finished by hand (needs_manual_finish); G1 checked it"
                for i, b in enumerate(blocks) if b.get("needs_manual_finish")]
    # the post-humanize review flags exactly: OPENING, COMMA, FIRST_PERSON, MEANING
    for f in ai_risk.review_flags(blocks):
        line = (f"block {f['block']}: {f['kind']}: {f['why']}" + (f": {f['sentence'][:110]}" if f["sentence"] else "")
                + " -> GREEN alternative (stealthwriter_alternatives choose=, new_rounds up to 2), "
                "else the whole unit: humanize_blocks(rehumanize="
                + ("\"original\")" if f["kind"] == "FIRST_PERSON" else "\"all\")"))
        if f["kind"] == "OPENING" and int(blocks[f["block"]].get("rehumanized") or 0) >= 2:
            warnings.append(line + " [kept after two re-runs]")
        else:
            errors.append(line)
    return {"errors": errors, "warnings": warnings + problems, "post_fixes": changes}


_MAX_TOKEN_REPAIRS = 2
_MIN_RETRY_WORDS = 300  # no second StealthWriter run for fewer words than this


def _repair_tokens(sent: str, got: str, expected: list[int]):
    """Put lost or doubled KEEPTOKEN placeholders back into StealthWriter's output.

    Duplicates and unknown numbers are dropped; a missing placeholder is inserted
    after the word that preceded it in the text that was sent, if that word is
    still present. Returns (fixed_text, notes), or None when more than
    _MAX_TOKEN_REPAIRS placeholders need repair or one cannot be placed."""
    seen, notes = set(), []

    def keep_first(m):
        n = int(m.group(1))
        if n not in expected:
            notes.append(f"dropped unknown placeholder {n}")
            return ""
        if n in seen:
            notes.append(f"dropped duplicate of formula {n}")
            return ""
        seen.add(n)
        return f"KEEPTOKEN{n}"

    text = _KEEP_RE.sub(keep_first, got)
    for n in expected:
        if n in seen:
            continue
        m = re.search(rf"([A-Za-z]+)\W*KEEPTOKEN{n}(?!\d)", sent)
        before = m.group(1) if m else None
        hits = list(re.finditer(rf"\b{re.escape(before)}\b", text)) if before else []
        if len(hits) != 1:
            return None
        pos = hits[0].end()
        text = text[:pos] + f" KEEPTOKEN{n}" + text[pos:]
        notes.append(f"formula {n} re-inserted after '{before}'")
    if not notes or len(notes) > _MAX_TOKEN_REPAIRS:
        return None
    return re.sub(r"[ \t]{2,}", " ", text), notes


def _save_lost_placeholders(path: str, block: int, mode: str, sent: str, got: str):
    """Keep what was sent and what StealthWriter returned when placeholders were lost."""
    try:
        with open(path.replace(".json", "") + ".lost_placeholders.txt", "a", encoding="utf-8") as f:
            f.write(f"=== {time.strftime('%Y-%m-%d %H:%M:%S')} block {block} ({mode})\nSENT: {sent}\n"
                    f"GOT:  {got}\n\n")
    except Exception:
        pass


async def _humanize_pass(p, path, blocks, modes, max_words_per_run, auto, diagnosis, problems):
    """One humanize pass over the blocks in *modes* ({index: "whole"|"sentences"|"sentences_big"})."""
    # plans[i] = list of segments [protected_text, target_index_or_None]
    plans: dict[int, list] = {}
    locals_: dict[int, dict] = {}
    protected, spans = [], []
    from tools import ai_risk
    for i, mode in sorted(modes.items()):   # book order (neighbours padded in by G3 stay in place)
        local: dict[int, str] = {}

        def repl(m):
            if ai_risk.is_etal_span(m.group(0)):   # plain "et al." for StealthWriter (markup restored)
                return ai_risk.plain_etal(m.group(0))
            idx = len(spans)
            spans.append(m.group(0))
            local[idx] = m.group(0)
            return f"KEEPTOKEN{idx}"

        text = _PROTECT_RE.sub(repl, blocks[i][ai_risk.hkey(blocks[i]) or "text"])
        locals_[i] = local
        if mode == "whole":
            plans[i] = [[text, len(protected)]]
            protected.append(text)
            continue
        # SENTENCE MODE (Kairo 2026-11-17): every sentence goes to StealthWriter with its math
        # placeholders, joined with its neighbours into one chunk; only a MOSTLY-math sentence
        # (ai_risk.math_heavy: symbol definitions) stays as ChatGPT wrote it.
        segs, run = [], []
        for s in _SENTENCE_SPLIT_RE.split(text):
            if ai_risk.math_heavy(_KEEP_RE.sub(lambda m: spans[int(m.group(1))], s)):
                if run:
                    segs.append([" ".join(run), len(protected)])
                    protected.append(" ".join(run))
                    run = []
                segs.append([s, None])
            else:
                run.append(s)
        if run:
            segs.append([" ".join(run), len(protected)])
            protected.append(" ".join(run))
        if any(t is not None for _, t in segs):
            plans[i] = segs

    result = {"done": 0, "runs": 0, "quota": False, "lost": set(),
              "spans": {f"KEEPTOKEN{i}": s for i, s in enumerate(spans)}}
    if not protected:
        return result

    # StealthWriter's plan limit is 5,000 words per run: send batches well under it.
    batches, cur, cur_words = [], [], 0
    for idx, text in enumerate(protected):
        words = len(text.split())
        if cur and cur_words + words > max_words_per_run:
            batches.append(cur)
            cur, cur_words = [], 0
        cur.append(idx)
        cur_words += words
    if cur:
        batches.append(cur)
    result["runs"] = len(batches)

    paras: list = [None] * len(protected)
    _sw = _config().get("stealthwriter") or {}
    run_model = _sw.get("mode_override") or ""   # replaced by the model confirmed on the page
    for n, batch in enumerate(batches, 1):
        joined = "\n\n".join(protected[k] for k in batch)

        def work(joined=joined, n=n, batch=batch):
            from tools.stealthwriter_tool import humanize_text
            _log(p, f"humanize run {n}/{len(batches)}: {len(batch)} paragraph(s), "
                    f"{len(joined.split())} words")
            return humanize_text(joined, browser_name=p.get("browser", "chrome"),
                                 progress=lambda m: _log(p, m))

        attempts = 2 if auto else 1
        for a in range(attempts):
            last = a + 1 == attempts
            try:
                out_text = await _run(work)
            except Exception as e:
                msg = str(e)
                if "QUOTA" in msg:
                    problems.append(f"QUOTA: {msg}")
                    result["quota"] = True
                    break
                if "MODEL_UNAVAILABLE" in msg:   # SW UI 2026-11: model down, stop (no retry)
                    problems.append(msg)
                    result["quota"] = True   # same stop path as a used-up quota
                    _alert("StealthWriter model unavailable", [f"{msg[:300]}",
                           "Nothing was humanized and no credit was spent. The user decides: "
                           "wait (config stealthwriter.unavailable_wait_min) or a temporary "
                           "stealthwriter.mode_override."])
                    break
                if not last:
                    diagnosis.append(f"run {n}: {type(e).__name__}: {msg[:150]} -> reloading and retrying")
                    continue
                problems.append(f"run {n}: {type(e).__name__}: {msg[:200]}")
                break
            if out_text.strip() == joined.strip():
                problems.append(f"run {n}: StealthWriter returned the original text "
                                "(human score below threshold after 'Humanize More')")
                break
            out = [x.strip() for x in re.split(r"\n\s*\n", out_text.strip()) if x.strip()]
            if len(out) != len(batch):
                raw = path.replace(".json", "") + f".humanized_raw_run{n}.txt"
                with open(raw, "w", encoding="utf-8") as f:
                    f.write(out_text)
                if not last:
                    diagnosis.append(f"run {n}: paragraph count mismatch (sent {len(batch)}, "
                                     f"got {len(out)}) -> reloading and retrying")
                    continue
                problems.append(f"run {n}: paragraph count mismatch (sent {len(batch)}, got "
                                f"{len(out)}); raw output saved to {raw}")
                break
            for k, para in zip(batch, out):
                paras[k] = para
            try:
                from tools import stealthwriter_tool
                sc = stealthwriter_tool.last_human_score
                run_model = stealthwriter_tool.last_mode or run_model
                diagnosis.append(f"run {n}: model {stealthwriter_tool.last_mode}, "   # SW UI 2026-11
                                 f"level {stealthwriter_tool.last_level}")
                diagnosis.append(f"run {n}: human score {sc}%" if sc is not None else
                                 f"run {n}: human score could not be read (page text saved to "
                                 "bookdev/sw_score_debug.txt)")
            except Exception:
                pass
            break
        if result["quota"]:
            break

    restore = lambda s: _KEEP_RE.sub(lambda m: spans[int(m.group(1))], s)
    for i, segs in plans.items():
        if any(t is not None and paras[t] is None for _, t in segs):
            continue
        whole = modes[i] == "whole"
        if whole:
            para = paras[segs[0][1]]
            found = [int(n) for n in _KEEP_RE.findall(para)]
            if sorted(found) != sorted(locals_[i]):
                # User's rule: don't spend another humanization on a paragraph
                # where StealthWriter only dropped or doubled a formula or two.
                fixed = _repair_tokens(segs[0][0], para, sorted(locals_[i]))
                if fixed is None:
                    # G3: NO HAND-FINISH. The block goes into the next, bigger run instead of a
                    # "humanized_candidate" finished by hand.
                    blocks[i].pop("humanized_candidate", None)
                    _save_lost_placeholders(path, i, "whole", segs[0][0], para)
                    diagnosis.append(f"block {i}: placeholders lost -> re-sent in the next bigger run "
                                     "(never finished by hand)")
                    continue
                para, notes = fixed
                blocks[i]["math_repaired"] = notes
                diagnosis.append(f"block {i}: StealthWriter changed {len(notes)} formula "
                                 f"placeholder(s) -> repaired in place, no re-run ({'; '.join(notes)})")
            new_text = restore(para)
        else:
            # sentence mode sends math sentences with their placeholders: every segment must bring
            # its placeholders back (repaired like whole mode, else the block failed: G3)
            outs, notes_all, failed = [], [], False
            for s, t in segs:
                if t is None:
                    outs.append(s)
                    continue
                got = paras[t]
                want = sorted(int(n) for n in _KEEP_RE.findall(s))
                if sorted(int(n) for n in _KEEP_RE.findall(got)) != want:
                    fixed = _repair_tokens(s, got, want)
                    if fixed is None:
                        _save_lost_placeholders(path, i, "sentences", s, got)
                        failed = True
                        break
                    got, notes = fixed
                    notes_all += notes
                outs.append(got)
            if failed:
                result["lost"].add(i)
                diagnosis.append(f"block {i}: sentence mode lost math placeholders -> not written "
                                 "(never finished by hand)")
                continue
            if notes_all:
                blocks[i]["math_repaired"] = notes_all
                diagnosis.append(f"block {i}: StealthWriter changed {len(notes_all)} placeholder(s) in "
                                 f"sentence mode -> repaired in place ({'; '.join(notes_all)})")
            new_text = " ".join(restore(x) for x in outs)
            kept = [restore(s) for s, t in segs if t is None]
            blocks[i].pop("kept_sentences", None)
            if kept:   # MOSTLY-math sentences sentence mode left as written (math is never humanized)
                blocks[i]["kept_sentences"] = kept
        new_text = ai_risk.restore_etal(new_text, blocks[i][ai_risk.hkey(blocks[i]) or "text"])
        if run_model:
            blocks[i]["sw_model"] = run_model
        # ChatGPT's original is kept across re-runs (rehumanize sends the current text again)
        blocks[i].setdefault("original", blocks[i]["text"])
        blocks[i]["text"] = new_text
        blocks[i]["humanized"] = True
        blocks[i].pop("needs_manual_finish", None)
        result["done"] += 1

    _save_blocks(path, blocks)
    return result


# ── Nexus (Discord now, WhatsApp later) ────────────────────────────────────

@mcp.tool()
async def bookdev_send(message: str) -> dict:
    """Nexus: reply to the owner on Discord (default) or WhatsApp
    (BOOKDEV_CHANNEL=whatsapp in .env). Long text is split into several
    messages. Use it to answer the owner's Nexus messages and for stop
    conditions (quota, login, locked Word file)."""
    from tools import bookdev
    return await asyncio.to_thread(bookdev.send, message)  # not on the browser/Word thread


@mcp.tool()
async def bookdev_report(title: str) -> dict:
    """Nexus: send all automatic fixes recorded since the last report as one
    "🛠️ AUTO-FIX REPORT" message (call after each unit is written to Word).
    Sends nothing when there were no fixes. Serious problems are pinged at once
    by the tools themselves."""
    from tools import bookdev
    return await asyncio.to_thread(bookdev.report_fixes, title)


@mcp.tool()
async def bookdev_inbox(mark_read: bool = True) -> dict:
    """Nexus: the owner's messages not yet read, oldest first. The listener
    must be running (python bookdev_discord.py, or the WhatsApp webhook)."""
    from tools import bookdev
    msgs = bookdev.inbox(mark_read)
    return {"messages": msgs, "count": len(msgs), "channel": bookdev.channel()}


@mcp.tool()
async def stealthwriter_open(project: str) -> dict:
    """Open StealthWriter so the user can log in (after logout / quota reset)."""
    p = _project(project)

    def work():
        from tools.stealthwriter_tool import open_stealthwriter_for_login
        return open_stealthwriter_for_login(p.get("browser", "chrome"), progress=lambda m: _log(p, m))

    return {"message": await _run(work)}


@mcp.tool()
async def stealthwriter_check_ai(project: str, blocks_file: str = "", text: str = "",
                                 text_file: str = "", min_score: int = 70) -> dict:
    """AI gate (user, 2026-10-16): StealthWriter "Check for AI" on the final body
    text of a blocks file (inline math shown as its symbols, like the reader sees
    it), or on *text*. Free scan (separate quota from humanizations). passed =
    score >= min_score. text_file = a plain-text file (paragraphs separated by
    blank lines) relative to the project folder. Run it AFTER the sentence alternatives are done: it clears
    the humanizer box. Texts over 4,900 words are scanned in parts."""
    p = _project(project)
    if blocks_file:
        blocks = _load_blocks(_path(p, blocks_file))
        paras = [blk.INLINE_RE.sub(lambda m: blk.unicode_fallback(m.group("math") or m.group("dmath"))
                                   if (m.group("math") or m.group("dmath")) else m.group(0), b["text"])
                 for b in blocks if b.get("type") == "body" and b.get("text")]
        paras = [re.sub(r"[*$]", "", t) for t in paras]
    else:
        if text_file:
            with open(_path(p, text_file), encoding="utf-8") as f:
                text = f.read()
        paras = [x for x in re.split(r"\n\s*\n", text) if x.strip()]
    parts, cur = [], []
    for t in paras:
        if cur and len(" ".join(cur + [t]).split()) > 4900:
            parts.append(cur)
            cur = []
        cur.append(t)
    if cur:
        parts.append(cur)

    def work():
        from tools.stealthwriter_tool import check_for_ai
        return [check_for_ai("\n\n".join(c), progress=lambda m: _log(p, m)) for c in parts]

    results = await _run(work)
    scores = [r.get("score") for r in results]
    ok = all(r.get("ok") for r in results)
    return {"ok": ok, "scores": scores, "passed": ok and all(s >= min_score for s in scores),
            "results": results}


@mcp.tool()
async def stealthwriter_alternatives(project: str, sentence: str, new_rounds: int = 0,
                                     blocks_file: str = "", block: int = -1, choose: str = "") -> dict:
    """StealthWriter's free sentence alternatives for ONE sentence of the last
    humanized result (still on the page right after humanize_blocks). Use it only
    for a flagged sentence (review: OPENING / COMMA / FIRST_PERSON / MEANING, or SYMBOL /
    UNREADABLE), never for every red sentence. new_rounds: extra 'New alternatives' clicks, max 2.
    Returns the options with their green/red dot (each option's `color`). Costs no credit.

    ALTERNATIVES GUARD (G2, ported from Kairo 2026-11-27):
    - choose="Option 2" (a label, or its 1-based index among the options read last) with
      blocks_file + block writes that option into the blocks file in place of *sentence* and logs
      it in the block's "alt_choices". *sentence* may be the page form (KEEPTOKEN placeholders) or
      the real form from the blocks file: placeholders are mapped to the block's real inline math,
      and the written sentence must keep every number and math span of the old one exactly once.
      Choosing does not touch the page: it uses the options read by the previous call for the same
      sentence (kept in bookdev/sw_alt_cache.json, so choose= also works from work/mcp_cli.py).
    - Refused: a RED option, an option whose color could not be read, first person, a word
      squeezed between two commas, a pick that leaves the sentence UNCHANGED against ChatGPT's
      original (G1) or changes numbers/symbols, and more than 1 pick per paragraph or ~15% of the
      unit's sentences: then `rehumanize` is true and the region goes into a bigger
      humanize_blocks(rehumanize=...) run instead.
    Never write an alternative into the blocks file by hand; then re-scan (stealthwriter_check_ai)."""
    p = _project(project)
    from tools import ai_risk
    key = re.sub(r"\s+", " ", sentence.strip())
    cache = _alt_cache_load()

    if choose:
        opts = cache.get(_alt_key(project, key))
        page_key = key
        if not opts and blocks_file and block >= 0:
            # sentence passed in its real form ($x$) while the options were read for the page
            # form (KEEPTOKEN placeholders): find the cached page sentence that maps onto it
            try:
                bt = _load_blocks(_path(p, blocks_file))[block]
                btext = bt.get(ai_risk.hkey(bt) or "text", "")
            except Exception:
                btext = ""
            for ck, o2 in cache.items():
                proj, _, k2 = ck.partition("\x1f")
                if proj != project or not _KEEP_RE.search(k2):
                    continue
                rp = ai_risk.resolve_placeholders(btext, k2, "", protect=_PROTECT_RE, keep=_KEEP_RE)
                if rp["ok"] and re.sub(r"\s+", " ", rp["sentence"]) == key:
                    opts, page_key = o2, k2
                    break
        if not opts:
            return {"ok": False, "error": "no alternatives read for this sentence yet: call without "
                                          "choose first"}
        c = choose.strip()
        pick = next((o for o in opts if (o.get("label") or "").lower() == c.lower()), None)
        if pick is None and c.isdigit() and 1 <= int(c) <= len(opts):
            pick = opts[int(c) - 1]
        if pick is None or pick.get("label") == "Original":
            return {"ok": False, "error": f"no option {choose!r} (or it is the Original)",
                    "options": opts}
        if not blocks_file or block < 0:
            return {"ok": False, "error": "choose needs blocks_file and block"}
        path = _path(p, blocks_file)
        blocks = _load_blocks(path)
        from tools.post_humanize import fix as _post_fix
        # KEEPTOKEN placeholders (page) -> the block's real inline math, same protection as
        # humanize_blocks; the written sentence is verified (marker_problems)
        orig_opt = next((o for o in opts if o.get("label") == "Original"), {})
        page_sentence = page_key if _KEEP_RE.search(page_key) else (orig_opt.get("text") or "")
        res = ai_risk.apply_alternative(blocks, block, sentence, pick, post_fix=_post_fix,
                                        page_sentence=page_sentence, protect=_PROTECT_RE, keep=_KEEP_RE)
        if not res["ok"]:
            if res.get("rehumanize"):
                _note_fixes(f"{blocks_file} alternatives", [f"block {block}: {res['reason']}"])
            return dict(res, chosen=pick)
        _save_blocks(path, blocks)
        _note_fixes(f"{blocks_file} alternative (block {block})",
                    [f"{res['old']} -> {res['new']} ({pick.get('label')}, {pick.get('color')})"])
        return dict(res, chosen=pick, next="report old -> new to the user, then re-scan with "
                                           "stealthwriter_check_ai(blocks_file=...)")

    def work():
        from tools.stealthwriter_tool import sentence_alternatives
        return sentence_alternatives(sentence, new_rounds, progress=lambda m: _log(p, m))

    res = await _run(work)
    opts = [o for o in (res.get("options") or []) if isinstance(o, dict)]
    if opts:
        cache[_alt_key(project, key)] = opts
        _alt_cache_save(cache)
        for o in opts:
            o["allowed"] = o.get("label") != "Original" and o.get("color") == "green"
        if not any(o.get("color") for o in opts):
            res["colors_read"] = False
            res["guard_note"] = ("StealthWriter's option colors could not be read (the dot has no "
                                 "green/red class or color), so no option can be proven green and "
                                 "choose= refuses all: re-humanize the region instead")
    return res


# (project, sentence) -> options read last (G2 choose=). Kept in a file so a choose= call from
# another process (work/mcp_cli.py, or after an MCP restart) finds the options the MCP read.
_ALT_CACHE_PATH = os.path.join(ROOT, "bookdev", "sw_alt_cache.json")


def _alt_key(project: str, sentence: str) -> str:
    return f"{project}\x1f{sentence}"


def _alt_cache_load() -> dict:
    try:
        with open(_ALT_CACHE_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _alt_cache_save(cache: dict):
    try:
        os.makedirs(os.path.dirname(_ALT_CACHE_PATH), exist_ok=True)
        items = list(cache.items())[-200:]   # the last 200 sentences are plenty
        with open(_ALT_CACHE_PATH, "w", encoding="utf-8") as f:
            json.dump(dict(items), f, ensure_ascii=False, indent=1)
    except Exception as e:
        print(f"alt cache save failed: {e}", file=sys.stderr)


# ── Word ──────────────────────────────────────────────────────────────────────

@mcp.tool()
async def docx_append(project: str, blocks_file: str, chapter: str, section: str,
                      force: bool = False) -> dict:
    """Validate, back up the Word file, append the blocks, and mark the section
    as written in the ledger. Refuses if validation has errors, or if the
    section is already written (pass force=True only to deliberately re-append)."""
    p = _project(project)
    ledger = _ledger(p)
    sec = ledger["chapters"].get(str(chapter), {}).get("sections", {}).get(section, {})
    if sec.get("status") == "written" and not force:
        return {"ok": False, "message": f"Section {section} is already written "
                f"({sec.get('written_at')}). Use force=True to append again."}

    fixes = await _autofix_file(p, _path(p, blocks_file), f"{chapter}/{section}")
    blocks = _load_blocks(_path(p, blocks_file))
    report = blk.validate_blocks(blocks)
    if report["errors"]:
        return {"ok": False, "message": "Validation errors. Nothing written.", "autofix": fixes, **report}

    word = p["word_file_path"]
    before = await _run(docx_writer.inspect, word, 0)
    numbering = blk.check_numbering(blocks, before.get("next_figure_number", 1),
                                    before.get("next_table_number", 1))
    if numbering:
        return {"ok": False, "message": "Caption numbers don't match Word. Nothing written.",
                "errors": numbering}

    def work():
        bk = docx_writer.backup(word, os.path.join(p["dir"], "backups"))
        # Word may hold the file briefly (or the user has it open): wait and retry.
        for attempt in range(4):
            try:
                return bk, docx_writer.append_blocks(blocks, word)
            except PermissionError:
                if attempt == 3:
                    raise RuntimeError(f"'{word}' is open in Word or locked. Ask the user to close it, then retry.")
                _log(p, f"Word file locked; retrying in 20 s ({attempt + 1}/3)")
                time.sleep(20)

    try:
        bk, msg = await _run(work)
    except RuntimeError as e:
        _alert("Word file is locked", [f"Could not write {chapter}/{section} after 1 minute of retries.",
                                       "Close the book in Word so writing can continue."])
        raise
    figs = [b for b in blocks if b["type"] == "figure"]
    for f in figs:
        info = blk.image_info(f["image"])
        ledger["figures"][str(f["number"])] = {"image": f["image"], "sha1": info.get("sha1"),
                                               "chapter": str(chapter), "section": section,
                                               "caption": f.get("caption", "")}
    ch = ledger["chapters"].setdefault(str(chapter), {"sections": {}})
    ch["sections"].setdefault(section, {}).update({
        "status": "written",
        "written_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "blocks_file": _path(p, blocks_file),
        "backup_before": bk,
        "figures": [f["number"] for f in figs],
        "stats": report["stats"],
    })
    _save_ledger(p, ledger)
    _log(p, f"docx_append {chapter}/{section}: {msg}")
    after = await _run(docx_writer.inspect, word, 12)
    n_tables = sum(1 for b in blocks if b["type"] == "table")
    mismatch = []
    if after.get("figure_captions") != before.get("figure_captions", 0) + len(figs):
        mismatch.append(f"Word now has {after.get('figure_captions')} figure captions, expected "
                        f"{before.get('figure_captions', 0) + len(figs)}")
    if after.get("table_captions") != before.get("table_captions", 0) + n_tables:
        mismatch.append(f"Word now has {after.get('table_captions')} table captions, expected "
                        f"{before.get('table_captions', 0) + n_tables}")
    if mismatch:
        _alert("Word check failed after writing", [f"{chapter}/{section}"] + mismatch
               + [f"Backup before this write: {bk}"])
    return {"ok": not mismatch, "message": msg, "backup": bk, "warnings": report["warnings"],
            "autofix": fixes, "post_write_mismatch": mismatch, "document": after}


@mcp.tool()
async def docx_inspect(project: str, tail: int = 25) -> dict:
    """Read back the Word document: counts of figures, tables, equations, all
    headings, and the last *tail* paragraphs. Use to verify after writing."""
    p = _project(project)
    return await _run(docx_writer.inspect, p["word_file_path"], tail)


@mcp.tool()
async def docx_health(project: str) -> dict:
    """Auto-diagnose the whole Word file (run at each chapter end): caption
    numbering, Figure/Table references past the last caption, numbered equation
    references, leftover LaTeX/markdown/ChatGPT text, duplicate headings.
    Auto-fixes chapters that don't start on a new page (backup first).
    Problems are pinged to the user on Nexus."""
    from tools import doc_health
    p = _project(project)
    word = p["word_file_path"]
    await _run(docx_writer.backup, word, os.path.join(p["dir"], "backups"))
    res = await _run(doc_health.check, word, True)
    _note_fixes("Word file", res["fixes"])
    if res["problems"]:
        _alert("Word file check found problems", res["problems"][:10])
    return res


@mcp.tool()
async def docx_restore(project: str, backup_file: str) -> dict:
    """Restore the Word document from a backup made by docx_append (undo).
    The current file is itself backed up first."""
    import shutil
    p = _project(project)
    src = _path(p, backup_file)
    if not os.path.exists(src):
        bdir = os.path.join(p["dir"], "backups")
        files = sorted(os.listdir(bdir), key=lambda f: os.path.getmtime(os.path.join(bdir, f)))
        return {"ok": False, "message": "Backup not found.", "available": files[-10:]}
    word = p["word_file_path"]
    safety = docx_writer.backup(word, os.path.join(p["dir"], "backups"))
    shutil.copy2(src, word)
    return {"ok": True, "restored_from": src, "previous_saved_as": safety}


# ── Entry point ───────────────────────────────────────────────────────────────

async def _main():
    out = anyio.wrap_file(TextIOWrapper(_PROTOCOL_STDOUT.buffer, encoding="utf-8"))
    async with stdio_server(stdout=out) as (read_stream, write_stream):
        await mcp._mcp_server.run(read_stream, write_stream,
                                  mcp._mcp_server.create_initialization_options())


if __name__ == "__main__":
    from tools import bookdev as _bookdev
    _bookdev.start_listener_watchdog()  # Nexus goes online with the session
    anyio.run(_main)
