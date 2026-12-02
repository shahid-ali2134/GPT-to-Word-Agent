"""Offline test of the AI-RISK GUARDS ported from Kairo (Research Paper Writer Bott) to the book agent,
on book-style text (no citations; inline math, code blocks, captions). No StealthWriter / ChatGPT / Word:
a mock humanizer only, so no credit is spent.

python projects/_proof/ai_guard_test.py
"""
import asyncio
import json
import os
import re
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from tools import ai_risk as ar               # noqa: E402
from tools import post_humanize as ph         # noqa: E402

C = dict(ar.DEFAULTS)
fails = []


def check(name, cond, info=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))
    if not cond:
        fails.append(name)


# ── G1 UNCHANGED: near copies vs ordinary StealthWriter output (book sentences) ──────────────────
NEAR = [
    ("The orchestration layer routes every request to the agent that owns the matching capability.",
     "The orchestration layer routes each request to the agent that owns the matching capability."),
    ("This chapter lays the conceptual and architectural groundwork for that engineering path.",
     "This chapter lays the conceptual and architectural groundwork for that engineering path."),
]
NORMAL = [
    ("The routing layer passes each call on to whichever agent has the capability it needs.",
     "The orchestration layer routes each request to the agent that owns the matching capability."),
    ("Platform teams usually keep model services behind one interface so that a change of provider does not "
     "ripple into every workflow.",
     "Platform teams typically place model services behind a single interface so that switching providers "
     "does not propagate through every workflow."),
    ("Once the queue grows beyond its budget, the scheduler sheds the lowest-priority jobs first.",
     "When the queue exceeds its budget, the scheduler drops the lowest-priority jobs before any others."),
]
for h, o in NEAR:
    check("G1 flags near copy: " + h[:50], len(ar.unchanged(h, o, C)) == 1, ar.overlap(h, o))
for h, o in NORMAL:
    check("G1 passes normal output: " + h[:50], not ar.unchanged(h, o, C), ar.overlap(h, o))
check("G1 thresholds are 0.90 word / 0.80 word-pair", C["unchanged_unigram"] == 0.90 and C["unchanged_bigram"] == 0.80)
DEF = "Here, $x_t$ is the input, $c_t$ the context and $y_t$ the output."
check("math_heavy: a symbol-definition sentence is mostly math (never judged)", ar.math_heavy(DEF, C))
check("math_heavy: one symbol in a long clause is not",
      not ar.math_heavy("The planner keeps a running estimate of the latency budget $b$ and revises it after "
                        "every completed request in the queue.", C))
check("G1 skips mostly-math sentences", not ar.unchanged(DEF, DEF, C))

# ── review: OPENING / COMMA / FIRST_PERSON / MEANING (numbers, symbols) ──────────────────────────
check("first person: we/our found", sorted(set(ph.first_person_words("Here we show our pipeline."))) == ["our", "we"])
check("first person: 'Phase I' / code / math ignored",
      not ph.first_person_words("Phase I covers `us_east` and $I$ the identity."))
check("stacked opening flagged", ar.stacked_opening("To scale inference, in practice, a router is placed first."))
check("plain opening passes", not ar.stacked_opening("A router sits in front of the model pool."))
check("comma interjection flagged", ar.comma_interjection("The cache, however, expires after an hour.") is not None)
blocks = [
    {"type": "heading2", "text": "3.2 Routing"},
    {"type": "body", "humanized": True, "post_fixed": True,
     "text": "To scale inference, in practice, a router is placed first. It serves 40 requests per second.",
     "original": "A router is placed first to scale inference. It serves 40 requests per second."},
    {"type": "body", "humanized": True, "post_fixed": True,
     "text": "Here we report a cost of 0.8 per call for $c$.", "original": "The cost is 0.7 per call for $c_t$."},
    {"type": "body", "humanized": True, "post_fixed": True,
     "text": "The cache, however, expires after an hour.", "original": "The cache expires after an hour."},
    {"type": "code", "text": "def call_model(instructions, history, tools):\n    # we call it\n    pass"},
    {"type": "figure", "number": 3, "caption": "We show the routing path.", "image": "a.png"},
]
fl = ar.review_flags(blocks)
kinds = sorted((f["block"], f["kind"], f["why"][:7]) for f in fl)
check("review flags OPENING, FIRST_PERSON, MEANING numbers+symbols, COMMA; code/captions never reviewed",
      kinds == [(1, "COMMA", "word sq"), (1, "OPENING", "paragra"), (2, "FIRST_PERSON", "first/s"), (2, "MEANING", "numbers"),
                (2, "MEANING", "symbols"), (3, "COMMA", "word sq")], kinds)
t, ch, pr = ph.fix("It's the behaviour of the pipeline — runs 3–5 are modelled.", "x")
check("post fixes: contraction, dash, British -> American",
      t == "It is the behavior of the pipeline, runs 3 to 5 are modeled.", (t, ch))

# ── G2: alternatives guard ───────────────────────────────────────────────────────────────────────
def unit():
    return [{"type": "body", "humanized": True, "post_fixed": True,
             "text": "Early schedulers were simple. Later designs added admission control for agents. "
                     "Tool calls stay costly in deployed agents. Our gate blocks costly tool calls today.",
             "original": "Early schedulers were simple. Later designs added admission control for agents. "
                         "Tool calls remain costly in deployed agents. The gate blocks costly tool calls."}
            for _ in range(3)] + [{"type": "body", "humanized": True, "post_fixed": True,
                                   "text": " ".join(f"Sentence number {k} talks about the topic." for k in range(30)),
                                   "original": "x"}]


S = "Our gate blocks costly tool calls today."
b = unit()
r = ar.apply_alternative(b, 0, S, {"label": "Option 1", "color": "red",
                                   "text": "The gate stops costly tool calls right away."}, post_fix=ph.fix, c=C)
check("G2 red option refused", not r["ok"] and "RED" in r["reason"], r)
r = ar.apply_alternative(b, 0, S, {"label": "Option 1", "color": None,
                                   "text": "The gate stops costly tool calls right away."}, post_fix=ph.fix, c=C)
check("G2 unknown color refused", not r["ok"] and "could not be read" in r["reason"], r)
r = ar.apply_alternative(b, 0, S, {"label": "Option 2", "color": "green",
                                   "text": "Our gate stops the costly calls of tools at once."}, post_fix=ph.fix, c=C)
check("G2 green option WITH first person refused", not r["ok"] and "first person" in r["reason"], r)
r = ar.apply_alternative(b, 0, S, {"label": "Option 3", "color": "green",
                                   "text": "The gate blocks costly tool calls."}, post_fix=ph.fix, c=C)
check("G2 green option that is ChatGPT's own sentence refused (G1)", not r["ok"] and "UNCHANGED" in r["reason"], r)
r = ar.apply_alternative(b, 0, S, {"label": "Option 2", "color": "green",
                                   "text": "Expensive calls to tools are stopped by the gate in practice."},
                         post_fix=ph.fix, c=C)
check("G2 green clean option written + logged", r["ok"] and "Expensive calls" in b[0]["text"]
      and b[0]["alt_choices"][0]["color"] == "green", r)
r = ar.apply_alternative(b, 0, "Tool calls stay costly in deployed agents.",
                         {"label": "Option 1", "color": "green", "text": "Deployed agents still face costly calls."},
                         post_fix=ph.fix, c=C)
check("G2 second pick in the same paragraph -> re-humanize region", not r["ok"] and r.get("rehumanize"), r)
b = [{"type": "body", "humanized": True, "text": " ".join(f"Sentence {k} is here." for k in range(20)),
      "original": "x"}] + [{"type": "body", "humanized": True, "text": "One sentence here.", "original": "x",
                            "alt_choices": [{"old": "a", "new": "b"}]} for _ in range(3)]
g = ar.alt_guard(b, 0, {"color": "green"}, C)
check("G2 unit share cap (~15%) -> re-humanize region", not g["ok"] and g["rehumanize"] and "unit" in g["reason"], g)
# KEEPTOKEN placeholders on the page vs the block's real inline math
def math_unit():
    return [{"type": "body", "humanized": True, "post_fixed": True,
             "text": "Agents call tools often. The budget $B$ caps spend at 92.4% of $C_{max}$ per window. "
                     "The gate is new.",
             "original": "Agents call tools often. The budget $B$ limits spending to 92.4% of $C_{max}$ in each "
                         "window. The gate is new."}] + [
            {"type": "body", "humanized": True, "text": "Filler sentence here.", "original": "x"} for _ in range(10)]


PAGE = "The budget KEEPTOKEN4 caps spend at 92.4% of KEEPTOKEN5 per window."
REAL = "The budget $B$ caps spend at 92.4% of $C_{max}$ per window."
OPT = "Per window, spending is held to 92.4% of KEEPTOKEN5 by the budget KEEPTOKEN4."
WANT = "Per window, spending is held to 92.4% of $C_{max}$ by the budget $B$."
b = math_unit()
r = ar.apply_alternative(b, 0, PAGE, {"label": "Option 2", "color": "green", "text": OPT}, post_fix=ph.fix, c=C)
check("G2 page placeholders mapped to the block's $B$ / $C_{max}$ and written",
      r["ok"] and r["new"] == WANT and r["old"] == REAL and WANT in b[0]["text"] and "KEEPTOKEN" not in b[0]["text"], r)
b = math_unit()
r = ar.apply_alternative(b, 0, REAL, {"label": "Option 2", "color": "green", "text": OPT}, post_fix=ph.fix,
                         c=C, page_sentence=PAGE)
check("G2 real sentence + page form maps the option too", r["ok"] and WANT in b[0]["text"], r)
b = math_unit()
r = ar.apply_alternative(b, 0, PAGE, {"label": "Option 2", "color": "green",
                                      "text": "Per window, spending is held to 90% of KEEPTOKEN5 by KEEPTOKEN4."},
                         post_fix=ph.fix, c=C)
check("G2 option that changes a number refused", not r["ok"], r)

# ── G3 + humanize_blocks end to end with a MOCK StealthWriter (no browser, no credit) ────────────
import tools        # noqa: E402
import mcp_server as ms   # noqa: E402

src = open(os.path.join(ROOT, "mcp_server.py"), encoding="utf-8").read()
check("G3 hand-finish path removed from humanize_blocks",
      'blocks[i]["needs_manual_finish"] = True' not in src and 'blocks[i]["humanized_candidate"] =' not in src)

_tmp = tempfile.mkdtemp(prefix="aiguard_book_")
_P = {"dir": _tmp, "browser": "none", "name": "aiguard_test"}
ms._project = lambda name: dict(_P)
ms._log = lambda *a, **k: None
for _fn in ("_alert", "_note_fixes"):
    setattr(ms, _fn, lambda *a, **k: None)
SENT = []


def _reword(par: str) -> str:
    """Mock humanizer: every other long word reversed (G1 passes), KEEPTOKENs kept."""
    n = [0]

    def f(m):
        n[0] += 1
        w = m.group(1)
        return w if n[0] % 2 or w[0].isupper() else w[::-1].lower()
    return re.sub(r"\b(?!KEEPTOKEN)([A-Za-z]{4,})\b", f, par)


def _mock(drop_until: int = 0, identity: bool = False, extra=""):
    def humanize_text(text, browser_name="", progress=None):
        SENT.append(text)
        out = text.replace("review", "check") if identity else _reword(text)   # near copy
        if len(SENT) <= drop_until:
            out = re.sub(r"\s*KEEPTOKEN\d+", "", out)
        return out.replace("planning", "planning" + extra) if extra else out
    fake = types.ModuleType("tools.stealthwriter_tool")
    fake.humanize_text = humanize_text
    fake.last_human_score, fake.last_mode, fake.last_level = 90, "Ghost 5.2 Pro", 8
    fake.last_humanizations_left = None
    sys.modules["tools.stealthwriter_tool"] = fake
    tools.stealthwriter_tool = fake


def _run_hb(blocks, **kw):
    path = os.path.join(_tmp, "u%d.blocks.json" % len(os.listdir(_tmp)))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(blocks, f)
    SENT.clear()
    res = asyncio.run(ms.humanize_blocks("aiguard_test", path, **kw))
    with open(path, encoding="utf-8") as f:
        return res, json.load(f), path


FILL = " ".join(["Operations teams review capacity dashboards before every planning cycle."] * 30)
MATHP = ("The admission threshold is tuned on recent traffic and written as $\\tau$. The observation window "
         "covers the last ninety minutes and is written as $w$. Overflow capacity is billed at the on-demand "
         "price $p$. Reservations are renewed once per planning horizon.")
CODE = {"type": "code", "text": "def call_model(instructions, history, tools):\n    return client(instructions)"}
UNIT = [{"type": "heading2", "text": "4.1 Admission control"}, {"type": "body", "text": MATHP}, CODE,
        {"type": "equation", "latex": "\\tau = \\mu + 2\\sigma"},
        {"type": "figure", "number": 4, "caption": "Admission control flow.", "image": "x.png"},
        {"type": "body", "text": FILL}]
_mock()
res, out, path = _run_hb(json.loads(json.dumps(UNIT)))
check("one run for the unit; code/caption/heading/equation never sent",
      len(SENT) == 1 and "call_model" not in SENT[0] and "Admission control flow" not in SENT[0]
      and "4.1" not in SENT[0], SENT[:1])
check("math sent as placeholders and restored exactly",
      "KEEPTOKEN0" in SENT[0] and "$\\tau$" not in SENT[0] and out[1].get("humanized")
      and all(x in out[1]["text"] for x in ("$\\tau$", "$w$", "$p$")) and "KEEPTOKEN" not in out[1]["text"],
      out[1]["text"])
check("ChatGPT text kept in 'original'; result has review/unchanged/ready keys",
      out[1]["original"] == MATHP and {"review", "unchanged", "ready", "rehumanized_blocks"} <= set(res), res.keys())
check("mock output is G1-clean and ready", res["ready"] and not res["unchanged"], (res["problems"], res["review"]))
check("code block untouched", out[2] == CODE)

# placeholders lost every time: whole -> sentences -> bigger sentence run -> reported (G3)
_mock(drop_until=99)
res, out, _ = _run_hb([{"type": "body", "text": MATHP}, {"type": "body", "text": FILL}])
check("math placeholders always lost: 3 runs, then reported, never finished by hand",
      len(SENT) == 3 and not out[0].get("humanized") and 0 in res["not_humanized_blocks"]
      and out[0]["text"] == MATHP and "humanized_candidate" not in out[0]
      and "needs_manual_finish" not in out[0], (len(SENT), res["problems"]))

# G3: a small unit is padded with neighbouring paragraphs into a >= 300-word run
_mock()
SMALL = [{"type": "body", "humanized": True, "post_fixed": True, "text": FILL, "original": FILL},
         {"type": "body", "text": "Small leftover paragraph about the planning horizon and its budget."}]
res, out, _ = _run_hb(SMALL)
check("G3 small leftover joined with a neighbour (re-humanized too)",
      len(SENT) == 1 and "Small leftover" in SENT[0] and "Operations" in SENT[0]
      and res["rehumanized_blocks"] == [0], (res["diagnosis"]))

# first person in ChatGPT's text: refused before any run
_mock()
res, out, _ = _run_hb([{"type": "body", "text": "We route each request to the cheapest agent. " + FILL}])
check("first person in ChatGPT's text refused before humanizing", not SENT and res.get("first_person_before"), res)

# G1 + rehumanize="unchanged": a near copy is re-run (padded to >= 300 words), others kept
_mock(identity=True)
res, out, path = _run_hb([{"type": "body", "text": FILL}, {"type": "body", "text": MATHP}])
check("identity output -> UNCHANGED sentences listed, unit not ready", res["unchanged"] and not res["ready"])
_mock()
SENT.clear()
res2 = asyncio.run(ms.humanize_blocks("aiguard_test", path, rehumanize="unchanged"))
out2 = json.load(open(path, encoding="utf-8"))
check("rehumanize='unchanged' re-runs those blocks, ChatGPT's original kept, G1 clean after",
      len(SENT) == 1 and not res2["unchanged"] and out2[0]["original"] == FILL and out2[0].get("rehumanized") == 1
      and out2[0].get("prev_texts"), (res2["problems"][:2], res2["diagnosis"]))
SENT.clear()
res3 = asyncio.run(ms.humanize_blocks("aiguard_test", path, rehumanize="original"))
check("rehumanize='original' sends ChatGPT's text again", len(SENT) == 1 and FILL[:60] in SENT[0], SENT[:1])

# sentence mode: only the mostly-math sentence is kept
_mock()
DEFP = DEF + (" The planner is trained with $k$ neighbours for fifty epochs with early stopping on the "
              "validation loss of the held-out split. Training stops once the validation loss stalls.")
res, out, _ = _run_hb([{"type": "body", "text": DEFP}, {"type": "body", "text": FILL}], sentence_mode=True)
check("sentence mode keeps ONLY the mostly-math sentence; a sentence with one symbol is sent",
      out[0].get("humanized") and out[0].get("kept_sentences") == [DEF] and "$k$" in out[0]["text"]
      and DEF in out[0]["text"] and "KEEPTOKEN" in SENT[0], (out[0].get("kept_sentences"), out[0]["text"][:200]))

# post fixes run automatically after StealthWriter
_mock(extra=" — it's modelled")
res, out, _ = _run_hb([{"type": "body", "text": FILL}])
check("post-humanize mechanical fixes automatic (dash, contraction, spelling)",
      out[0].get("post_fixed") and "—" not in out[0]["text"] and "it's" not in out[0]["text"]
      and "modeled" in out[0]["text"], out[0]["text"][:160])

# validate_blocks guard: UNCHANGED + review flags are errors
g = ms._ai_guard_file(path)
check("validate_blocks guard lists no errors for a clean re-humanized unit", not g["errors"], g["errors"][:2])
bad = os.path.join(_tmp, "bad.blocks.json")
json.dump(blocks, open(bad, "w", encoding="utf-8"))
g = ms._ai_guard_file(bad)
check("validate_blocks guard: OPENING / FIRST_PERSON / MEANING / COMMA are errors",
      all(any(k in e for e in g["errors"]) for k in ("OPENING", "FIRST_PERSON", "MEANING", "COMMA")), g["errors"])

# stealthwriter_alternatives choose= from the file cache (another process read the options)
ms._ALT_CACHE_PATH = os.path.join(_tmp, "alt_cache.json")
apath = os.path.join(_tmp, "alt.blocks.json")
json.dump(math_unit(), open(apath, "w", encoding="utf-8"))
ms._alt_cache_save({ms._alt_key("aiguard_test", PAGE): [
    {"label": "Original", "text": PAGE, "color": None},
    {"label": "Option 1", "text": "Per window the budget caps spend.", "color": "red"},
    {"label": "Option 2", "text": OPT, "color": "green"}]})
r = asyncio.run(ms.stealthwriter_alternatives("aiguard_test", PAGE, blocks_file=apath, block=0, choose="Option 1"))
check("choose= refuses a red option", not r["ok"] and "RED" in r["reason"], r)
r = asyncio.run(ms.stealthwriter_alternatives("aiguard_test", REAL, blocks_file=apath, block=0, choose="Option 2"))
check("choose= writes the green option (real-form sentence, cache from file)",
      r["ok"] and WANT in json.load(open(apath, encoding="utf-8"))[0]["text"], r)

# ── StealthWriter tool: Level selection ported, config level 8 ──────────────────────────────────
sys.modules.pop("tools.stealthwriter_tool", None)
import importlib  # noqa: E402
sw = importlib.import_module("tools.stealthwriter_tool")
check("stealthwriter_tool has the Nov-2026 UI helpers",
      all(hasattr(sw, n) for n in ("_select_level", "_level_on_page", "_level_buttons", "_select_mode_new_ui",
                                   "_model_on_page", "_open_humanizer_if_logged_in", "_failure_snapshot",
                                   "ModelUnavailable")))
check("config stealthwriter.level = 8", json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
      ["stealthwriter"].get("level") == 8)

print()
print("ALL PASS" if not fails else f"{len(fails)} FAILED: {fails}")
sys.exit(1 if fails else 0)
