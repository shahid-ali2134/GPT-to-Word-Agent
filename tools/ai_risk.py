"""AI-RISK GUARDS (user, 2026-11-17: "see what caused AI in those sentences and make sure this
doesnt happen again!"). Turnitin flagged sentences that StealthWriter had left (nearly) as ChatGPT
wrote them, hand-finished text, red alternatives and post-humanize rebuilds (captions stay never humanized:
user, 2026-11-17 01:57). This module holds the offline checks; mcp_server.py wires them into humanize_blocks,
validate_blocks, stealthwriter_alternatives, paper_append, paper_ai_scan and paper_health.

BOOK AGENT PORT (2026-11-27): ported from Kairo (Research Paper Writer Bott). Books have no citations,
so tools/cite_align.py is not ported (citation placement / sequence checks dropped); MEANING also
flags changed math symbols. The book wires G1, G2, G3 and the review into humanize_blocks,
validate_blocks and stealthwriter_alternatives; the G6/G7 helpers (regions, gate) are kept unused.

G1 unchanged(): every humanized sentence is aligned to ChatGPT's original sentences (one sentence,
   or two neighbours when StealthWriter merged them) and its word-unigram / word-bigram overlap is
   measured. unigram >= UNI or bigram >= BI -> "UNCHANGED" (StealthWriter barely touched it).
   check_edit(): a post-humanize edit (first-person fix, "fewest words", an alternative) whose
   result pushes a sentence back over the threshold is flagged too.
G2 alt_guard(): StealthWriter alternatives: a red pick is refused, at most ALT_PER_PARA picks per
   paragraph and ALT_SHARE of a unit's sentences; above that the region is re-humanized.
G6 regions(): the saved paper cut into ~500-900-word regions per section for the final scan.

Thresholds (config.json "ai_guard", optional; defaults below) were tuned on the Turnitin evidence
of 2026-11-17 (tinyfd, cnnbreak, ipidef; hypergvm/cfsensor = 0% AI as negative controls), see
projects/_proof/ai_guard_test.py.
"""
import hashlib
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DEFAULTS = {
    "enabled": True,
    # Tuned 2026-11-17 on 464 first-pass humanized sentences of 5 papers (ChatGPT original vs
    # StealthWriter Ghost output, math-free, >= 5 words): unigram p50 0.67 / p90 0.84 / p95 0.90,
    # bigram p50 0.42 / p90 0.68 / p95 0.79. Turnitin-flagged near copies: "The experimental
    # protocol divides the 2,205 cycles ..." 0.94/0.88, "PromptGuard combined filtering with
    # semantic validation [14]." 1.00/1.00. 0.90/0.80 catches both with margin and flags only the
    # top ~5% of normal output (0.85/0.70 would flag ~10%, i.e. ordinary light rewording).
    "unchanged_unigram": 0.90,     # share of the humanized sentence's words that are ChatGPT's
    "unchanged_bigram": 0.80,      # share of its word pairs that are ChatGPT's
    "min_words": 5,                # shorter sentences are not judged (too few words to tell)
    # MOSTLY MATH (math_heavy, 2026-11-17): the only sentences that stay as ChatGPT wrote them
    "math_words_per_span": 6,      # <= this many plain words per inline-math span
    "math_char_share": 0.25,       # ... or math is at least this share of the characters
    "small_run_words": 300,        # G3: a leftover run below this is padded with neighbouring paragraphs
    "alt_per_paragraph": 1,        # StealthWriter alternatives picked per paragraph
    "alt_share": 0.15,             # ... and per unit (share of its sentences)
    "gate_min_score": 70,          # V2 "Check for AI" gate
    "region_min_words": 500,       # final region scan (paper_ai_scan)
    "region_max_words": 900,
}


def cfg() -> dict:
    out = dict(DEFAULTS)
    try:
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            out.update((json.load(f) or {}).get("ai_guard") or {})
    except Exception:
        pass
    return out


# ── text handling ─────────────────────────────────────────────────────────────

_ABBR = r"(?:et al|e\.g|i\.e|Fig|Figs|Eq|Eqs|Ref|Refs|Sec|vs|cf|approx|resp|No|Vol|pp|Dr|Prof|etc)"
_ABBR_RE = re.compile(r"\b(" + _ABBR + r")\.", re.I)
_SPLIT_RE = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9$\\])")
_MATH_RE = re.compile(r"\$\$.+?\$\$|(?<!\\)\$[^$\n]+?(?<!\\)\$", re.S)
_CITE_RE = re.compile(r"\[\d+(?:\s*[,–—-]\s*\d+)*\]")
_NUM_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*%?")
_WORD_RE = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")


def split_sentences(text: str) -> list:
    """Sentences of a paragraph; "et al.", "Fig.", "e.g." and decimals do not end a sentence."""
    if not text:
        return []
    t = re.sub(r"\s+", " ", text.strip())
    t = _ABBR_RE.sub(lambda m: m.group(1).replace(".", "\x01") + "\x01", t)
    t = re.sub(r"(?<=\d)\.(?=\d)", "\x01", t)
    out = [s.replace("\x01", ".").strip() for s in _SPLIT_RE.split(t)]
    return [s for s in out if s]


def has_math(sentence: str) -> bool:
    return bool(_MATH_RE.search(sentence or ""))


def math_heavy(sentence: str, c: dict | None = None) -> bool:
    """CITATION SENTENCES ARE HUMANIZED (2026-11-17, capconf): only a sentence that is MOSTLY math
    (symbol definitions such as "Here, $D_t$ is ..., $N$ is ... and $c_i$ is ...") stays as ChatGPT
    wrote it. Mostly math = at most `math_words_per_span` plain words per inline-math span, or math
    is at least `math_char_share` of the sentence's characters. A sentence with one symbol in a
    long clause, with citations or with "et al." is NOT mostly math: it is humanized and judged by G1."""
    s = sentence or ""
    spans = _MATH_RE.findall(s)
    if not spans:
        return False
    c = c or DEFAULTS
    rest = _CITE_RE.sub(" ", _MATH_RE.sub(" ", s))
    words = len(_WORD_RE.findall(rest.lower()))
    mchars = sum(len(x) for x in spans)
    total = mchars + len(re.sub(r"\s+", "", rest))
    return (words <= c.get("math_words_per_span", 6) * len(spans)
            or mchars >= c.get("math_char_share", 0.25) * max(total, 1))


# "et al." in italics/bold is plain text for StealthWriter, never a KEEPTOKEN placeholder (2026-11-17,
# capconf joint2: "Chaisiri KEEPTOKEN8 optimized" was the placeholder StealthWriter dropped in runs 1
# and 2, and four italic "et al." made a literature-review paragraph look "all math", so it was kept
# verbatim). The markup is put back after the run (restore_etal).
_ETAL_SPAN_RE = re.compile(r"(\*{1,3})(et\s+al\.?)\1")


def is_etal_span(span: str) -> bool:
    return bool(_ETAL_SPAN_RE.fullmatch((span or "").strip()))


def plain_etal(text: str) -> str:
    """'*et al.*' -> 'et al.' (the form sent to StealthWriter)."""
    return _ETAL_SPAN_RE.sub(lambda m: m.group(2), text or "")


def restore_etal(text: str, ref: str) -> str:
    """Put the italic/bold markup of "et al." back as *ref* (the text that was sent) had it."""
    m = _ETAL_SPAN_RE.search(ref or "")
    if not m or not text:
        return text
    form = m.group(0)
    return re.sub(r"(?<![*\w])et\s+al\.?(?![*\w])", lambda _m: form, text)


def tokens(sentence: str) -> list:
    """Words of a sentence for the overlap: math -> one MATH token, a citation -> CITE, numbers kept,
    markdown and punctuation dropped, lower case."""
    s = _MATH_RE.sub(" mathtok ", sentence or "")
    s = _CITE_RE.sub(" citetok ", s)
    s = re.sub(r"[*_`]", " ", s).lower().replace("’", "'")
    return _WORD_RE.findall(s)


def _bigrams(tok: list) -> list:
    return list(zip(tok, tok[1:]))


def _multiset_hit(a: list, b: list) -> int:
    pool = {}
    for x in b:
        pool[x] = pool.get(x, 0) + 1
    hit = 0
    for x in a:
        if pool.get(x):
            pool[x] -= 1
            hit += 1
    return hit


def overlap(h: str, o: str) -> tuple:
    """(unigram, bigram) overlap of humanized sentence *h* with original text *o*: the share of h's
    words (multiset) and of h's word pairs found in o, divided by the LONGER of the two so a
    sentence that only kept half of a long original is not called unchanged."""
    ht, ot = tokens(h), tokens(o)
    if not ht or not ot:
        return 0.0, 0.0
    uni = _multiset_hit(ht, ot) / max(len(ht), len(ot))
    hb, ob = _bigrams(ht), _bigrams(ot)
    bi = _multiset_hit(hb, ob) / max(len(hb), len(ob)) if hb and ob else uni
    return round(uni, 3), round(bi, 3)


def _candidates(orig_sents: list) -> list:
    """One original sentence, or two neighbours (StealthWriter sometimes merges two into one)."""
    out = [(i, s) for i, s in enumerate(orig_sents)]
    out += [(i, orig_sents[i] + " " + orig_sents[i + 1]) for i in range(len(orig_sents) - 1)]
    return out


def best_match(sentence: str, orig_sents: list) -> dict:
    best = {"original": "", "unigram": 0.0, "bigram": 0.0, "index": None}
    for i, cand in _candidates(orig_sents):
        uni, bi = overlap(sentence, cand)
        if (bi, uni) > (best["bigram"], best["unigram"]):
            best = {"original": cand, "unigram": uni, "bigram": bi, "index": i}
    return best


def is_unchanged(uni: float, bi: float, c: dict | None = None) -> bool:
    c = c or cfg()
    return uni >= c["unchanged_unigram"] or bi >= c["unchanged_bigram"]


def unchanged(humanized: str, original: str, c: dict | None = None, kept: list | None = None) -> list:
    """G1: humanized sentences StealthWriter left (nearly) as ChatGPT wrote them.
    EVERY sentence is judged, INCLUDING sentences kept verbatim because they hold citations or a
    math symbol (2026-11-17, capconf: sentence mode kept 5 of the intro's citation sentences as
    ChatGPT wrote them and G1 skipped them). Only MOSTLY-math sentences (math_heavy: symbol
    definitions, which are never humanized) and sentences shorter than min_words are not judged.
    *kept* is accepted for compatibility; a kept sentence that is not mostly math is judged.
    Returns [{"sentence", "original", "unigram", "bigram"}]."""
    c = c or cfg()
    if not humanized or not original:
        return []
    osents = [s for s in split_sentences(original)]
    out = []
    for s in split_sentences(humanized):
        if math_heavy(s, c) or len(tokens(s)) < c["min_words"]:
            continue
        m = best_match(s, osents)
        if is_unchanged(m["unigram"], m["bigram"], c):
            out.append({"sentence": s, "original": m["original"],
                        "unigram": m["unigram"], "bigram": m["bigram"]})
    return out


def sentence_scores(humanized: str, original: str) -> list:
    """Every humanized sentence with its best overlap (for reports and threshold tuning)."""
    osents = split_sentences(original)
    return [dict(sentence=s, **{k: v for k, v in best_match(s, osents).items() if k != "index"})
            for s in split_sentences(humanized)]


def check_edit(before: str, after: str, original: str, c: dict | None = None) -> list:
    """G1 for edits AFTER humanizing (first-person fix, fewest words, an alternative): sentences of
    *after* that are UNCHANGED against ChatGPT's *original* although the same sentence in *before*
    was not (the edit rebuilt ChatGPT's wording, e.g. "we propose" -> "This paper proposes")."""
    c = c or cfg()
    was = {x["sentence"] for x in unchanged(before, original, c)}
    return [dict(x, edit=True) for x in unchanged(after, original, c) if x["sentence"] not in was]


# ── blocks files ──────────────────────────────────────────────────────────────

def hkey(b: dict) -> str | None:
    """Which field of a block is humanized: body text only (captions, keywords, references, table
    cells, headings and equations are never humanized)."""
    return "text" if b.get("type") == "body" else None


def horig(b: dict) -> str:
    return b.get("original", "") if b.get("type") == "body" else ""


MATH_ONLY_NOTE = "every sentence contains math"


def never_humanized(b: dict, c: dict | None = None) -> list:
    """Sentences of a body block marked "kept as written" (math only) that are NOT mostly math: the
    old check called "*et al.*" or a citation math, so a whole literature-review paragraph went into
    Word as ChatGPT wrote it (capconf joint2 block 4). They count as UNCHANGED."""
    c = c or cfg()
    if (hkey(b) != "text" or b.get("humanized") or b.get("humanize") is not False
            or MATH_ONLY_NOTE not in str(b.get("humanize_note") or "")):
        return []
    return [s for s in split_sentences(b.get("text", ""))
            if not math_heavy(s, c) and len(tokens(s)) >= c["min_words"]]


def blocks_unchanged(blocks: list, c: dict | None = None) -> list:
    """G1 over a blocks file: [{"block", ...}] for every humanized body text, and every sentence of a
    "math only" block that is not mostly math (never humanized)."""
    c = c or cfg()
    out = []
    for i, b in enumerate(blocks):
        k = hkey(b)
        for s in never_humanized(b, c):
            out.append({"sentence": s, "original": s, "unigram": 1.0, "bigram": 1.0, "block": i,
                        "never_humanized": True})
        if not k or not b.get("humanized"):
            continue
        if b.get("unchanged_accepted"):
            continue
        for x in unchanged(b.get(k, ""), horig(b), c, kept=b.get("kept_sentences")):
            out.append(dict(x, block=i))
    return out


def text_hash(blocks: list) -> str:
    """Hash of everything a V2 scan of the blocks file reads (its body text)."""
    parts = [b.get("text") for b in blocks if b.get("type") == "body"]
    return hashlib.sha1("\n\n".join(p or "" for p in parts).encode("utf-8")).hexdigest()[:16]


def humanized_any(blocks: list) -> bool:
    return any(b.get("humanized") for b in blocks)


# ── G2: StealthWriter alternatives ────────────────────────────────────────────

def alt_guard(blocks: list, block: int, option: dict | None, c: dict | None = None) -> dict:
    """May this alternative be written into block *block*? {"ok", "reason", "rehumanize"}.
    Red -> refused (ask new rounds); no color read -> refused (cannot prove it is green);
    over the per-paragraph / per-unit cap -> re-humanize the region instead."""
    c = c or cfg()
    color = (option or {}).get("color")
    if color == "red":
        return {"ok": False, "rehumanize": False,
                "reason": "StealthWriter marks this option RED (high AI impact): ask new_rounds for a "
                          "green one, or re-humanize the region"}
    if color != "green":
        return {"ok": False, "rehumanize": False,
                "reason": "the option's color could not be read, so it cannot be proven green; "
                          "use new_rounds or re-humanize the region"}
    b = blocks[block]
    per_para = len(b.get("alt_choices") or [])
    if per_para >= c["alt_per_paragraph"]:
        return {"ok": False, "rehumanize": True,
                "reason": f"block {block} already has {per_para} alternative(s) (cap "
                          f"{c['alt_per_paragraph']} per paragraph): re-humanize the region in a bigger run"}
    n_sent = sum(len(split_sentences(b2.get(hkey(b2) or "", "") or "")) for b2 in blocks if hkey(b2))
    n_alt = sum(len(b2.get("alt_choices") or []) for b2 in blocks)
    cap = max(1, int(c["alt_share"] * n_sent))
    if n_alt + 1 > cap:
        return {"ok": False, "rehumanize": True,
                "reason": f"{n_alt} alternatives already in this unit of {n_sent} sentences (cap "
                          f"{cap} = {int(c['alt_share'] * 100)}%): re-humanize the region in a bigger run"}
    return {"ok": True, "rehumanize": False, "reason": ""}


def replace_sentence(text: str, old: str, new: str) -> str | None:
    """Put *new* in place of sentence *old* (whitespace-insensitive); None when not found once."""
    if text.count(old) == 1:
        return text.replace(old, new)
    pat = r"\s+".join(re.escape(w) for w in old.split())
    hits = list(re.finditer(pat, text))
    if len(hits) != 1:
        return None
    return text[:hits[0].start()] + new + text[hits[0].end():]


# ── G6: regions for the final scan ────────────────────────────────────────────

def regions(paras: list, c: dict | None = None) -> list:
    """paras = [(section, text)] in paper order -> [{"section", "text", "words", "paras"}]: each
    section's paragraphs packed into regions of region_min..region_max words (a short section is
    joined with the next one so no region is scanned below the minimum unless the paper ends)."""
    c = c or cfg()
    lo, hi = c["region_min_words"], c["region_max_words"]
    out, cur, cur_sec, cur_words = [], [], [], 0

    def flush():
        nonlocal cur, cur_sec, cur_words
        if cur:
            out.append({"section": " + ".join(dict.fromkeys(cur_sec)), "text": "\n\n".join(cur),
                        "words": cur_words, "paras": len(cur)})
        cur, cur_sec, cur_words = [], [], 0

    prev = None
    for sec, text in paras:
        w = len(text.split())
        if cur and sec != prev and cur_words >= lo:
            flush()
        if cur and cur_words + w > hi and cur_words >= lo:
            flush()
        cur.append(text)
        cur_sec.append(sec)
        cur_words += w
        prev = sec
    if cur and out and cur_words < lo // 2 and out[-1]["words"] + cur_words <= hi + lo // 2:
        last = out.pop()   # a tiny tail joins the previous region
        cur = [last["text"]] + cur
        cur_sec = last["section"].split(" + ") + cur_sec
        cur_words += last["words"]
    flush()
    return out


def scan_regions(regs: list, scanner, original_sentences: list, c: dict | None = None) -> dict:
    """Run *scanner(text) -> {"ok", "score", ...}* (stealthwriter_check_ai's check_for_ai, V2) on every
    region and G1 against *original_sentences* (all ChatGPT originals of the paper's humanized
    text). Returns {"regions": [...], "problems": [...], "passed": bool}."""
    c = c or cfg()
    pool = [s for s in original_sentences if not math_heavy(s, c)]
    res, problems = [], []
    for n, r in enumerate(regs, 1):
        try:
            sc = scanner(r["text"]) or {}
        except Exception as e:     # a scan failure is reported, never a fake score
            sc = {"ok": False, "error": f"{type(e).__name__}: {e}"[:200]}
        un = []
        if pool:
            for s in split_sentences(r["text"].replace("\n\n", " ")):
                if len(tokens(s)) < c["min_words"]:
                    continue
                m = best_match(s, pool)
                if is_unchanged(m["unigram"], m["bigram"], c):
                    un.append({"sentence": s, "original": m["original"],
                               "unigram": m["unigram"], "bigram": m["bigram"]})
        score = sc.get("score") if sc.get("ok") else None
        item = {"region": n, "section": r["section"], "words": r["words"], "score": score,
                "scanner": sc.get("scanner"), "ok": bool(sc.get("ok")), "unchanged": un,
                "text": r["text"]}
        if not sc.get("ok"):
            item["error"] = sc.get("error") or sc.get("message") or "scan failed"
            problems.append(f"region {n} ({r['section']}): scan failed: {item['error']}")
        elif score is None or score < c["gate_min_score"]:
            problems.append(f"region {n} ({r['section']}, {r['words']} words): AI check {score}% "
                            f"< {c['gate_min_score']}: re-humanize this region (big chunk)")
        if un:
            problems.append(f"region {n} ({r['section']}): {len(un)} UNCHANGED sentence(s), e.g. "
                            f"{un[0]['sentence'][:90]!r}")
        res.append(item)
    return {"regions": res, "problems": problems, "passed": not problems}


# ── POST-HUMANIZE REVIEW: exactly what the user asked to look at, nothing else ─
# User, 2026-11-17 01:57-01:58: "Only make minor or those changes that make the sentence very very
# awkward, or unable to understand, if you will fix each word one by one that will introduce AI for
# sure!"; "i already gave you some important things to see like one between two commas kind of
# sentences, first sentence of each section and all, otherwise rely more on stealth writer
# sentences please!". The checker flags ONLY:
#   OPENING      the first sentence of a paragraph with a stacked comma lead-in (a clause squeezed
#                between two commas before the main clause: "To improve X, in this paper, Y is ...");
#   FIRST_PERSON a first/second-person word;
#   MEANING      numbers or citations StealthWriter changed (post_humanize.fix diagnoses them).
# Very awkward / unreadable / wrong-meaning sentences are judged by the reader (section-auditor),
# not by a word-level checker. Every fix goes through a GREEN StealthWriter alternative (choose=),
# new alternatives up to 2 times, then the whole unit/region is re-humanized in one big run.

_LEAD_RE = re.compile(r"^(?:To|In|With|For|By|As|Although|Though|While|When|Since|Because|Given|"
                      r"Unlike|Despite|Following|Based|Using|Through|Under|After|Before|Due|Owing|"
                      r"Compared|Building|Motivated|Inspired|Specifically|Moreover|Furthermore|However|"
                      r"Therefore|Thus|Hence|Additionally|Overall|Consequently|Accordingly)\b")


def stacked_opening(sentence: str) -> bool:
    """True for a stacked comma lead-in: two or more commas before the main clause, the first
    clause an introductory one (To/In/With/However ...), e.g. "To improve X, in this paper, Y is
    proposed, which ..." or "However, in edge settings, the model ..."."""
    s = _CITE_RE.sub("", _MATH_RE.sub("X", sentence or "")).strip()
    if not _LEAD_RE.match(s):
        return False
    parts = s.split(",")
    if len(parts) < 3:
        return False
    # 2026-11-30: "In the previous expression X is A, X is B, and X is C" is a list of symbol
    # definitions whose main clause is already in the first piece, not a stacked lead-in
    if re.search(r"\bX (?:is|are|denotes|represents|stands for)\b", parts[0]):
        return False
    # 2026-12-01: "In this case, X is A, Y is B" / "For effective planning, it is essential to ..." /
    # "For SLA management, the contracts need to be defined, ...": the second piece already holds
    # the main clause (a finite verb), so nothing is squeezed between the commas. A real stacked
    # lead-in has a verbless second piece ("To improve X, in this paper, Y is proposed").
    if re.search(r"\b(?:is|are|was|were|denotes|denote|represents|represent|stands for|counts|"
                 r"need|needs|must|should|can|may|requires|require|has|have)\b", parts[1]):
        return False
    # 2026-12-02: "In the move toward X, a reliable connection between A, B and C must be ...": the
    # second piece opens the main clause's subject (an article + noun phrase that continues into a
    # list), so nothing is squeezed between the commas. A real stacked lead-in has a prepositional
    # or adverbial second piece ("in this paper", "in edge settings").
    # "In this case, X, Y and Z indicate ...": the second piece is a math symbol of the subject list
    if re.match(r"\s*X\b", parts[1]):
        return False
    if re.match(r"\s*(?:a|an|the|this|these|that|those|each|every|such)\s+\w+", parts[1], re.I) \
            and not re.match(r"\s*(?:the|this|that)\s+(?:case|paper|work|study|setting|context|chapter|section)\b",
                             parts[1], re.I):
        return False
    # the first two comma pieces are both short lead-in clauses (not a list of nouns in the subject)
    return len(parts[0].split()) <= 14 and len(parts[1].split()) <= 8


# COMMA INTERJECTION (user, 2026-11-17 03:50, ipidef: "When they interact with untrusted documents,
# however, retrieved content, and tools' responses, ..." / "..., all simultaneously, unlike previous
# approaches." -> "i told you not to use such sentences with one word between commas"): a discourse
# word or short adverbial squeezed between two commas ANYWHERE in a sentence, not only in openings.
# List items between commas ("accuracy, latency, and energy") are not flagged: only this vocabulary.
_INTERJ = (r"however|therefore|thus|hence|moreover|furthermore|also|consequently|indeed|notably|"
           r"importantly|additionally|accordingly|instead|meanwhile|nevertheless|nonetheless|"
           r"specifically|similarly|likewise|overall|in turn|in addition|in particular|in fact|"
           r"in contrast|in practice|in this case|as a result|for example|for instance|of course|"
           r"at the same time|on the other hand|by contrast|by extension|as such|"
           r"(?:all )?simultaneously|all at once|together|too|again|still|then|first|second|finally")
_COMMA_INTERJ_RE = re.compile(r",\s*(?:" + _INTERJ + r")\s*,", re.I)


def comma_interjection(sentence: str):
    """The squeezed word/phrase (e.g. ', however,') inside a sentence, else None."""
    s = _CITE_RE.sub("", _MATH_RE.sub("X", sentence or ""))
    m = _COMMA_INTERJ_RE.search(s)
    return m.group(0) if m else None


def review_flags(blocks: list, post_fix=None) -> list:
    """The post-humanize review of a blocks file: [{"block", "kind", "sentence", "why"}] with kind
    OPENING / FIRST_PERSON / MEANING, for humanized body text only (captions, keywords, references,
    table cells, headings and equations are never humanized and never reviewed here)."""
    if post_fix is None:
        from tools.post_humanize import fix as post_fix
    from tools.post_humanize import first_person_words
    out = []
    for i, b in enumerate(blocks):
        if b.get("type") != "body" or not b.get("humanized"):
            continue
        sents = split_sentences(b.get("text", ""))
        if sents and stacked_opening(sents[0]):
            out.append({"block": i, "kind": "OPENING", "sentence": sents[0],
                        "why": "paragraph opens with a stacked comma lead-in (clause between two commas)"})
        for s in sents:
            ci = comma_interjection(s)
            if ci:
                out.append({"block": i, "kind": "COMMA", "sentence": s,
                            "why": "word squeezed between two commas: %r" % ci.strip()})
            fp = first_person_words(s)
            if fp:
                out.append({"block": i, "kind": "FIRST_PERSON", "sentence": s,
                            "why": "first/second person: " + ", ".join(sorted(set(fp)))})
        if b.get("original"):
            _t, _c, probs = post_fix(b["text"], b["original"])
            for pr in probs:
                if pr.startswith(("numbers changed", "citations changed", "symbols changed")):
                    out.append({"block": i, "kind": "MEANING", "sentence": "", "why": pr})
    return out


# ── G3: no hand-finish, small leftovers ride in a bigger run ──────────────────

def pad_small_run(blocks: list, todo: list, min_words: int) -> list:
    """G3: a leftover run of fewer than *min_words* words (a block that failed whole mode) is never
    finished by hand; it is joined with its neighbouring humanizable paragraphs, nearest first, until
    the run reaches *min_words* (or the file has no more). Returns the extra block indices to
    re-send with it (they are re-humanized: their current text goes in, ChatGPT's original stays)."""
    todo = set(todo)
    words = sum(len((blocks[i].get(hkey(blocks[i]) or "", "") or "").split()) for i in todo)
    extra = []
    if words >= min_words:
        return extra
    cand = [i for i, b in enumerate(blocks) if i not in todo and hkey(b) == "text"
            and b.get("humanize") is not False and (b.get("text") or "").strip()]
    centre = sorted(todo)
    cand.sort(key=lambda i: min(abs(i - t) for t in centre) if centre else i)
    for i in cand:
        if words >= min_words:
            break
        extra.append(i)
        words += len(blocks[i]["text"].split())
    return sorted(extra)


def mark_rehumanize(blocks: list, idx: list, why: str) -> list:
    """Prepare already-humanized blocks for another run (G1 UNCHANGED, G3 padding, G7 red unit):
    the current text is sent again, ChatGPT's original stays in "original"."""
    done = []
    for i in idx:
        b = blocks[i]
        k = hkey(b)
        if not k:
            continue
        if never_humanized(b):     # a block wrongly kept as "math only": now humanized for real
            b.pop("humanize", None)
            b.pop("humanize_note", None)
            b["rehumanized"] = int(b.get("rehumanized") or 0) + 1
            b["rehumanize_why"] = why
            done.append(i)
            continue
        if not b.get("humanized"):
            continue
        b.pop("humanized", None)
        b.pop("post_fixed", None)
        b.setdefault("prev_texts", []).append(b.get(k, ""))
        b["rehumanized"] = int(b.get("rehumanized") or 0) + 1
        b["rehumanize_why"] = why
        b.pop("alt_choices", None)          # a new run replaces the alternatives picked before
        b.pop("unchanged_accepted", None)
        done.append(i)
    return done


# ── G2: placeholders on the StealthWriter page vs the real text in the blocks file ──
# humanize_blocks sends citations and inline math as KEEPTOKEN<n> placeholders (n numbered over the
# whole run), so the sentence and its alternatives on the page carry placeholders while the blocks
# file holds the real "[15]" / "$x$" (seen live 2026-11-17, ipidef). The same protection as
# humanize_blocks (mcp_server._PROTECT_RE / _KEEP_RE, passed in) maps them back.

KEEP_RE = re.compile(r"keep\s*token\s*(\d+)", re.I)   # = mcp_server._KEEP_RE
_PROTECT_DEFAULT = None


def protect_re():
    """Default protection regex, as mcp_server humanize_blocks (book: inline math / markup,
    blocks.INLINE_RE; no citations)."""
    global _PROTECT_DEFAULT
    if _PROTECT_DEFAULT is None:
        from tools import blocks as blk
        _PROTECT_DEFAULT = blk.INLINE_RE
    return _PROTECT_DEFAULT


def _placeholder_pattern(sentence: str) -> str:
    """Regex for *sentence* (placeholder form) over a protected text: any KEEPTOKEN number matches
    (captured), whitespace is flexible."""
    rx = []
    for piece in re.split(r"(KEEPTOKEN\d+|\s+)", sentence.strip()):
        if not piece:
            continue
        if piece.isspace():
            rx.append(r"\s*")
        elif piece.startswith("KEEPTOKEN"):
            rx.append(r"\s*KEEPTOKEN(\d+)\s*")
        else:
            rx.append(re.escape(piece))
    return "".join(rx)


def resolve_placeholders(block_text: str, sentence: str, option_text: str, page_sentence: str = "",
                         protect=None, keep=None) -> dict:
    """Map StealthWriter's KEEPTOKEN placeholders to the block's real inline math, and put the block
    sentence's citations into the option.

    Since 2026-11-17 19:15 citations are not sent to StealthWriter (tools/cite_align.py): the page
    sentence and its options are citation-free; the block's sentence (with its [n]) is found through
    its citation-free form, and its citations are re-inserted into the option (reinsert_sentence;
    an unclear placement refuses the option). Page sentences of the older form (citations as
    KEEPTOKENs) are still mapped.

    *sentence*: the target as passed by the caller (page form, or the real form from the blocks
    file); *page_sentence*: the page form (e.g. the "Original" option) used when *sentence* is the
    real form. Returns {"ok", "sentence" (real form, as in the block), "text" (option with real
    spans and citations), "mapped" {placeholder: span}, "reason"}."""
    protect = protect or protect_re()
    keep = keep or KEEP_RE
    sentence = re.sub(r"\s+", " ", (sentence or "").strip())
    option_text = re.sub(r"\s+", " ", (option_text or "").strip())
    block_text = block_text or ""
    plain_block = block_text          # book: no citations to strip

    def with_cites(plain_sent):       # book: the sentence as it stands in the block
        ps = re.sub(r"\s+", " ", plain_sent or "").strip()
        return ps if ps and ps in block_text else None

    def finish(real, text, mapped):
        text = re.sub(r"[ \t]{2,}", " ", restore_etal(text, block_text))
        return {"ok": True, "sentence": real, "text": text,
                "mapped": {f"KEEPTOKEN{n}": s for n, s in mapped.items()}}

    if keep.search(sentence):
        src = sentence
    elif page_sentence and keep.search(page_sentence):
        src = re.sub(r"\s+", " ", page_sentence.strip())
    else:
        if keep.search(option_text):
            return {"ok": False, "reason": "the option has placeholders but the sentence has none to map "
                                           "them to: pass the sentence exactly as on the StealthWriter page"}
        real = sentence
        if real not in block_text:
            cand = restore_etal(sentence, block_text)   # page form "et al." -> the block's form
            real = cand if cand in block_text else (with_cites(cand) or cand)
        if real not in block_text:   # page form before the mechanical fixes (It's -> It is, British -> US)
            try:
                from tools.post_humanize import fix as _ph_fix
                mech = _ph_fix(sentence)[0]
                if mech in block_text:
                    real = mech
            except Exception:
                pass
        return finish(real, option_text, {})
    src = keep.sub(lambda m: f"KEEPTOKEN{m.group(1)}", src)
    if keep.search(sentence):
        def protect_text(t):
            spans = []

            def repl(m):
                if is_etal_span(m.group(0)):      # "et al." is sent as plain text, never a placeholder
                    return plain_etal(m.group(0))
                spans.append(m.group(0))
                return f"KEEPTOKEN{len(spans) - 1}"
            return protect.sub(repl, t), spans

        real = None
        for form in ("old",):              # book: the block text is the page form (no citations)
            prot, spans = protect_text(plain_block if form == "plain" else block_text)
            hits = list(re.finditer(_placeholder_pattern(src), prot))
            if len(hits) != 1:
                continue
            h = hits[0]
            r = restore_etal(keep.sub(lambda m: spans[int(m.group(1))], prot[h.start():h.end()].strip()),
                             block_text)
            real = r if form == "old" else (with_cites(r) or (r if r in block_text else None))
            if real is not None:
                ordered = [spans[int(g)] for g in h.groups()]
                break
        if real is None:
            return {"ok": False, "reason": "sentence (placeholder form) not found exactly once in the block; "
                                           "pass the sentence exactly as on the StealthWriter page"}
    else:
        real = sentence
        spans_all = [m.group(0) for m in protect.finditer(sentence) if not is_etal_span(m.group(0))]
        ordered = spans_all
    nums = [int(n) for n in keep.findall(src)]
    if len(nums) != len(ordered):
        return {"ok": False, "reason": f"the page sentence has {len(nums)} placeholder(s) but the block's "
                                       f"sentence has {len(ordered)} math span(s)"}
    mapped = {}
    for n, s in zip(nums, ordered):
        if mapped.get(n, s) != s:
            return {"ok": False, "reason": f"placeholder {n} stands for two different spans"}
        mapped[n] = s
    unknown = sorted({int(n) for n in keep.findall(option_text)} - set(mapped))
    if unknown:
        return {"ok": False, "reason": f"the option has placeholder(s) {unknown} that are not in the sentence"}
    return finish(real, keep.sub(lambda m: mapped[int(m.group(1))], option_text), mapped)


def marker_problems(original: str, new: str) -> list:
    """Every citation, number and inline-math span of *original* must be in *new* exactly as often
    (once, for a span that occurs once), and *new* adds none and keeps no placeholder."""
    def items(s):
        cites = [re.sub(r"\s+", "", x) for x in _CITE_RE.findall(s)]
        maths = [re.sub(r"\s+", " ", x) for x in _MATH_RE.findall(s)]
        rest = _CITE_RE.sub(" ", _MATH_RE.sub(" ", s))
        return {"citation": cites, "inline math": maths, "number": _NUM_RE.findall(rest)}
    out = []
    if KEEP_RE.search(new or ""):
        out.append("placeholder left in the new sentence: %s" % KEEP_RE.search(new).group(0))
    a, b = items(original or ""), items(new or "")
    for kind in a:
        for x in sorted(set(a[kind]) | set(b[kind])):
            na, nb = a[kind].count(x), b[kind].count(x)
            if na != nb:
                out.append(f"{kind} {x}: {na} in the original sentence, {nb} in the new one")
    return out


# ── G2: write a chosen alternative into the blocks file ───────────────────────

def apply_alternative(blocks: list, block: int, sentence: str, option: dict, post_fix=None,
                      c: dict | None = None, page_sentence: str = "", protect=None, keep=None) -> dict:
    """G2 + G1 for a StealthWriter sentence alternative: refuses red / unknown color / over the cap,
    and refuses a pick that leaves the sentence UNCHANGED against ChatGPT's original or changes its
    citations or numbers. KEEPTOKEN placeholders in *sentence* / the option are mapped to the
    block's real citations and inline math first (resolve_placeholders), and the written sentence
    is verified to hold every citation, number and math span of the old one exactly once
    (marker_problems). On success the block text is updated in place, the pick is logged in the
    block's "alt_choices", and {"ok": True, "old", "new"} is returned."""
    c = c or cfg()
    if not 0 <= block < len(blocks):
        return {"ok": False, "reason": f"block {block} does not exist"}
    g = alt_guard(blocks, block, option, c)
    if not g["ok"]:
        return {"ok": False, "reason": g["reason"], "rehumanize": g["rehumanize"]}
    b = blocks[block]
    k = hkey(b)
    if not k:
        return {"ok": False, "reason": f"block {block} is not body text"}
    rp = resolve_placeholders(b.get(k, ""), sentence, option.get("text") or "", page_sentence,
                              protect, keep)
    if not rp["ok"]:
        return {"ok": False, "reason": rp["reason"]}
    sentence = rp["sentence"]
    new_sent = rp["text"]
    if not new_sent:
        return {"ok": False, "reason": "empty alternative"}
    fixes = []
    if post_fix:
        new_sent, fixes, probs = post_fix(new_sent, sentence)
        probs = [p for p in probs if not p.startswith("first-person")]   # own message below
        if any(p.startswith("numbers changed") for p in probs):
            # 2026-11-30 (book3 ch01 r09): an option that DROPS a number StealthWriter itself added
            # ("5 levels", "range 1-5" for ChatGPT's "five", "one to five") restores the meaning:
            # allowed when every dropped number is absent from ChatGPT's original paragraph and the
            # option adds no number of its own.
            _num = lambda s: set(re.findall(r"(?<![\w.])\d+(?:[.,]\d+)*%?", re.sub(r"\$[^$]+\$", " ", s)))
            o_n, s_n, n_n = _num(horig(b) or ""), _num(sentence), _num(new_sent)
            if n_n <= s_n and not ((s_n - n_n) & o_n):
                probs = [p for p in probs if not p.startswith("numbers changed")]
            # 2026-12-01 (book3 ch07): an option that PUTS BACK a number of ChatGPT's paragraph that
            # StealthWriter had dropped ("0.08%") restores the meaning: allowed when every added number
            # is in ChatGPT's original and no number of ChatGPT's original is dropped.
            elif (n_n - s_n) <= o_n and not ((s_n - n_n) & o_n):
                probs = [p for p in probs if not p.startswith("numbers changed")]
        if probs:
            return {"ok": False, "reason": "alternative changes meaning markers: " + "; ".join(probs)}
    elif re.findall(r"\[\d+\]", new_sent) != re.findall(r"\[\d+\]", sentence):
        return {"ok": False, "reason": "alternative changes the citations"}
    from tools.post_humanize import first_person_words
    fp = first_person_words(new_sent)
    if fp:   # user, 2026-11-17 01:57: a GREEN alternative WITHOUT first person
        return {"ok": False, "reason": "the alternative has first person (%s): pick another green one, "
                "or new_rounds (max 2), then re-humanize the whole unit" % ", ".join(sorted(set(fp)))}
    ci = comma_interjection(new_sent)
    if ci:   # user, 2026-11-17 03:50: never one word between two commas
        return {"ok": False, "reason": "the alternative squeezes %r between two commas: pick another green "
                "one, or new_rounds (max 2), then re-humanize" % ci.strip()}
    if stacked_opening(new_sent) and split_sentences(b.get(k, ""))[:1] == [sentence.strip()]:
        return {"ok": False, "reason": "the alternative opens the paragraph with a stacked comma lead-in"}
    before = b.get(k, "")
    after = replace_sentence(before, sentence.strip(), new_sent)
    if after is None:
        return {"ok": False, "reason": "sentence not found exactly once in the block; pass the "
                                       "sentence as it stands in the blocks file"}
    bad = check_edit(before, after, horig(b), c)
    if bad:
        return {"ok": False, "reason": "the alternative is UNCHANGED against ChatGPT's original "
                f"(unigram {bad[0]['unigram']}, bigram {bad[0]['bigram']}): pick another or re-humanize",
                "unchanged": bad}
    # written sentence and paragraph: every citation / number / math span of the old one exactly once
    mp = marker_problems(sentence, new_sent) + [f"paragraph: {x}" for x in marker_problems(before, after)]
    if mp:   # same 2026-11-30 exemption: dropping a number StealthWriter added (not in ChatGPT's text)
        _num = lambda s: set(re.findall(r"(?<![\w.])\d+(?:[.,]\d+)*%?", re.sub(r"\$[^$]+\$", " ", s)))
        _o = _num(horig(b) or "")
        mp = [x for x in mp if not (re.search(r"number (\S+): \d+ in the original sentence, 0 in the new",
                                              x) and re.search(r"number (\S+):", x).group(1) not in _o)]
        # 2026-12-01 (book3 ch07): putting BACK a number of ChatGPT's paragraph that StealthWriter
        # dropped ("Table 82" -> "as shown below") restores the meaning
        mp = [x for x in mp if not (re.search(r"number (\S+): 0 in the original sentence, 1 in the new",
                                              x) and re.search(r"number (\S+):", x).group(1) in _o)]
    if mp:
        return {"ok": False, "reason": "the alternative changes citations/numbers/math: " + "; ".join(mp)}
    b[k] = after
    b.setdefault("alt_choices", []).append({"old": sentence.strip(), "new": new_sent,
                                            "label": option.get("label"), "color": option.get("color"),
                                            "fixes": fixes})
    return {"ok": True, "old": sentence.strip(), "new": new_sent, "fixes": fixes}


# ── G7: the per-unit AI gate (paper_append) ───────────────────────────────────

def gate_path(blocks_path: str) -> str:
    return re.sub(r"\.json$", "", blocks_path) + ".ai_gate.json"


def load_gate(blocks_path: str) -> dict:
    try:
        with open(gate_path(blocks_path), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"scans": [], "rehumanized": []}


def save_gate(blocks_path: str, gate: dict):
    with open(gate_path(blocks_path), "w", encoding="utf-8") as f:
        json.dump(gate, f, ensure_ascii=False, indent=1)


def _now() -> str:
    import time
    return time.strftime("%Y-%m-%d %H:%M:%S")


def record_scan(blocks_path: str, blocks: list, result: dict, min_score: int):
    g = load_gate(blocks_path)
    results = result.get("results") or []
    g.setdefault("scans", []).append({
        "time": _now(), "hash": text_hash(blocks), "scores": result.get("scores") or [],
        "ok": bool(result.get("ok")), "passed": bool(result.get("passed")), "min_score": min_score,
        "errors": [r.get("error") for r in results if not r.get("ok")],
        "scanner": [r.get("scanner") for r in results]})
    save_gate(blocks_path, g)


def record_rehumanize(blocks_path: str, idx: list, why: str):
    g = load_gate(blocks_path)
    g.setdefault("rehumanized", []).append({"time": _now(), "blocks": idx, "why": why})
    save_gate(blocks_path, g)


def gate_decision(blocks: list, gate: dict, c: dict | None = None) -> dict:
    """G7: may this unit go into Word? {"ok", "reason", "note", "unchanged"}.
    - no humanized text -> ok (references, tables ...);
    - any UNCHANGED sentence (G1) -> refused: re-humanize those blocks (rehumanize="unchanged");
    - the latest V2 scan must be of the CURRENT text (every edit after humanizing needs a re-scan);
    - green -> ok; red -> refused until the unit was re-humanized once more AFTER a red scan and
      scanned again, then accepted WITH A NOTE (V2 is harsh on short texts; never "accept as is");
    - scan limit reached -> deferred to the final region scan (paper_ai_scan), with a note."""
    c = c or cfg()
    if not c.get("enabled", True) or not humanized_any(blocks):
        return {"ok": True, "reason": "", "note": ""}
    un = blocks_unchanged(blocks, c)
    if un:
        return {"ok": False, "unchanged": un,
                "reason": f"{len(un)} UNCHANGED sentence(s) (StealthWriter left them as ChatGPT wrote "
                          f"them), e.g. block {un[0]['block']}: {un[0]['sentence'][:90]!r}. Re-humanize "
                          "them in a bigger run: humanize_blocks(rehumanize=\"unchanged\"), or pick a GREEN "
                          "stealthwriter_alternatives option that passes (choose=)."}
    flags = [f for f in review_flags(blocks)
             if not (f["kind"] == "OPENING" and int(blocks[f["block"]].get("rehumanized") or 0) >= 2)]
    if flags:
        f = flags[0]
        return {"ok": False, "review": flags,
                "reason": f"{len(flags)} review flag(s) ({', '.join(sorted({x['kind'] for x in flags}))}), "
                          f"e.g. block {f['block']} {f['kind']}: {f['why']} {f['sentence'][:80]!r}. Fix only "
                          "with a GREEN stealthwriter_alternatives option (choose=; new_rounds up to 2), "
                          "else re-humanize the whole unit (humanize_blocks rehumanize=\"original\" for "
                          "first person, \"all\" otherwise)."}
    missing_fix = [i for i, b in enumerate(blocks) if b.get("humanized") and not b.get("post_fixed")]
    if missing_fix:
        return {"ok": False, "reason": f"blocks {missing_fix}: the post-humanize mechanical fixes never "
                                       "ran (hand-set text?): run validate_blocks first"}
    h = text_hash(blocks)
    scans = gate.get("scans") or []
    cur = [s for s in scans if s.get("hash") == h]
    if not cur:
        return {"ok": False, "reason": "no V2 'Check for AI' scan of the CURRENT text: run "
                                       "stealthwriter_check_ai(blocks_file=...) (every edit after "
                                       "humanizing needs a re-scan)"}
    last = cur[-1]
    if last.get("passed"):
        return {"ok": True, "reason": "", "note": f"AI gate passed: {last.get('scores')}"}
    errs = " ".join(str(e) for e in (last.get("errors") or []) if e)
    if not last.get("ok") and re.search(r"SCAN_QUOTA|scans? left|limit|quota", errs, re.I):
        return {"ok": True, "deferred": True, "reason": "",
                "note": f"AI gate DEFERRED (scan limit: {errs[:120]}); the final region scan "
                        "(paper_ai_scan) must cover this unit"}
    if not last.get("ok"):
        return {"ok": False, "reason": f"the last scan failed ({errs[:160]}): scan again"}
    first_red = next((s["time"] for s in scans if s.get("ok") and not s.get("passed")), None)
    rerun = [r for r in (gate.get("rehumanized") or []) if first_red and r["time"] >= first_red]
    if rerun and last["time"] >= rerun[-1]["time"]:
        return {"ok": True, "accepted_red": True, "reason": "",
                "note": f"AI gate red after one bigger re-run ({last.get('scores')} < "
                        f"{last.get('min_score')}); accepted with a note, G1 clean. The final region "
                        "scan re-checks it in a big chunk"}
    return {"ok": False, "reason": f"AI check {last.get('scores')} < {last.get('min_score')}: never "
                                   "accepted as is. Re-humanize the unit once more in a bigger run "
                                   "(humanize_blocks(rehumanize=\"all\")), re-scan; still red then -> "
                                   "accepted with a note"}


# ── G6: the final region scan, read by paper_health ───────────────────────────

def ai_scan_problems(scan: dict | None, docx_mtime: float | None, c: dict | None = None) -> list:
    """paper_health's view of work/ai_scan.json: missing / older than the Word file / any region below
    the gate or with UNCHANGED sentences (unless accepted after one re-run) / legacy-model regions."""
    c = c or cfg()
    if not c.get("enabled", True):
        return []
    if not scan:
        return ["final region AI scan not run: paper_ai_scan(project) before delivery"]
    out = []
    if docx_mtime and scan.get("docx_mtime") and docx_mtime > float(scan["docx_mtime"]) + 1:
        out.append("final region AI scan is older than the Word file: run paper_ai_scan again")
    for r in scan.get("regions") or []:
        if r.get("accepted"):
            continue
        tag = f"region {r.get('region')} ({r.get('section')})"
        if not r.get("ok"):
            out.append(f"{tag}: AI scan failed ({str(r.get('error'))[:100]})")
        elif r.get("score") is None or r["score"] < c["gate_min_score"]:
            out.append(f"{tag}: AI check {r.get('score')}% < {c['gate_min_score']}: re-humanize this "
                       "region in a big chunk, then paper_ai_scan again")
        if r.get("unchanged"):
            out.append(f"{tag}: {len(r['unchanged'])} UNCHANGED sentence(s): re-humanize the region")
        if r.get("legacy"):
            out.append(f"{tag}: humanized on a Legacy model (Pro outage): re-run it on Ghost 5.2 Pro")
    return out


def accept_after_rerun(prev: dict | None, regions_now: list, docx_mtime: float | None) -> None:
    """G6/G7 at the paper end: a region that was a problem in the previous scan, whose paper changed
    since (it was re-humanized), and that is still red now is accepted WITH A NOTE (one bigger re-run,
    never "accept as is"). Legacy regions are never accepted this way. Marks regions_now in place."""
    if not prev or not docx_mtime or float(prev.get("docx_mtime") or 0) >= docx_mtime:
        return
    lim = prev.get("min_score") or DEFAULTS["gate_min_score"]
    prev_bad = {r.get("section") for r in prev.get("regions") or []
                if (r.get("ok") and (r.get("score") or 0) < lim) or r.get("unchanged") or r.get("accepted")}
    for r in regions_now:
        bad_now = (r.get("score") or 0) < lim or r.get("unchanged")
        if bad_now and r.get("section") in prev_bad and r.get("ok") and not r.get("legacy"):
            r["accepted"] = True
            r["note"] = ("still flagged after one bigger re-run of this region: accepted with a note "
                         "(tell the user)")
