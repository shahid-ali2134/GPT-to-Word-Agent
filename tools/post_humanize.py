"""After StealthWriter: the mechanical fixes HUMANIZED TEXT IS FINAL rule C allows, done
automatically, plus diagnosis of what must NOT be fixed by hand (changed numbers, citations).

fix(text, original) -> (new_text, changes[old -> new], problems[])
Only rule C edits: dashes -> comma / "to" / hyphen, contractions expanded, British -> American
spelling (one word for one word). Never rewords. First-person words are diagnosed, not rewritten.
MINIMAL EDITS (user, 2026-11-17 01:57: "if you will fix each word one by one that will introduce
AI for sure!"): after humanizing, only these mechanical fixes are automatic. A sentence is changed
otherwise only when it is very awkward / unreadable, has a wrong meaning or symbol, or holds a
first-person word, and then only through a GREEN StealthWriter alternative (stealthwriter_alternatives
choose=), never by hand and never word by word.

BOOK AGENT PORT (2026-11-27, from Kairo): books have no citations; MEANING also covers changed
math symbols (inline $...$ spans of ChatGPT's text missing or added after humanizing).
"""
import re

_PROTECT = re.compile(r"\$[^$]+\$|\[\d+(?:\s*[–—-]\s*\d+)?\]")

CONTRACTIONS = {
    "it's": "it is", "doesn't": "does not", "don't": "do not", "didn't": "did not", "can't": "cannot",
    "won't": "will not", "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
    "hasn't": "has not", "haven't": "have not", "hadn't": "had not", "shouldn't": "should not",
    "couldn't": "could not", "wouldn't": "would not", "that's": "that is", "there's": "there is",
    "what's": "what is", "they're": "they are", "they've": "they have", "it'll": "it will",
    "needn't": "need not", "mustn't": "must not", "here's": "here is", "who's": "who is",
}
BRITISH = {
    "behaviour": "behavior", "behaviours": "behaviors", "behavioural": "behavioral", "colour": "color",
    "colours": "colors", "favour": "favor", "favourable": "favorable", "neighbour": "neighbor",
    "neighbours": "neighbors", "neighbouring": "neighboring", "honour": "honor", "labour": "labor",
    "rumour": "rumor", "flavour": "flavor", "vapour": "vapor", "endeavour": "endeavor", "harbour": "harbor",
    "modelling": "modeling", "modelled": "modeled", "labelling": "labeling", "labelled": "labeled",
    "travelling": "traveling", "travelled": "traveled", "cancelled": "canceled", "cancelling": "canceling",
    "signalling": "signaling", "signalled": "signaled", "fuelling": "fueling", "levelling": "leveling",
    "centre": "center", "centres": "centers", "centred": "centered", "fibre": "fiber", "litre": "liter",
    "metre": "meter", "metres": "meters", "towards": "toward", "whilst": "while", "amongst": "among",
    "programme": "program", "programmes": "programs", "defence": "defense", "licence": "license",
    "analogue": "analog", "catalogue": "catalog", "grey": "gray", "ageing": "aging", "artefact": "artifact",
    "artefacts": "artifacts", "judgement": "judgment", "fulfil": "fulfill", "enrol": "enroll",
    "analyse": "analyze", "analysed": "analyzed", "analysing": "analyzing",
    "paralyse": "paralyze", "catalyse": "catalyze", "catalysed": "catalyzed",
    "modeller": "modeler", "modellers": "modelers", "labeller": "labeler", "travellers": "travelers",
    "traveller": "traveler", "counselling": "counseling", "channelled": "channeled",
    "channelling": "channeling", "tunnelling": "tunneling", "totalled": "totaled", "totalling": "totaling",
    "fuelled": "fueled", "levelled": "leveled", "quarrelling": "quarreling", "focussed": "focused",
    "focussing": "focusing", "practise": "practice", "practised": "practiced", "practising": "practicing",
    "offence": "offense", "offences": "offenses", "pretence": "pretense", "aluminium": "aluminum",
    "sulphur": "sulfur", "manoeuvre": "maneuver", "manoeuvres": "maneuvers", "mould": "mold",
    "moulds": "molds", "learnt": "learned", "acknowledgement": "acknowledgment",
    "acknowledgements": "acknowledgments", "theatre": "theater", "calibre": "caliber", "spectre": "specter",
    "sceptical": "skeptical", "sceptic": "skeptic",
}
# -our -> -or (behaviour, colourful, favourite, neighbourhood, honourable, ...); only these stems,
# so four, hour, your, tour, contour, detour, devour, flour, pour, sour stay as they are.
_OUR_RE = re.compile(r"^(behavi|col|fav|neighb|hon|lab|rum|flav|vap|endeav|harb|rig|vig|hum|tum|od|arm|"
                     r"sav|savi|parl|val|splend|ard|clam|cand|ferv)our(s|ed|ing|able|ably|al|ally|ful|ite|"
                     r"ites|ist|ists|hood|hoods|less|er|ers|y)?$")
# -re -> -er (centre, centred, fibres, kilometres, millilitre)
_RE_RE = re.compile(r"^(cent|fib|(?:centi|milli|kilo|nano|micro)?met|(?:milli|centi)?lit|lust|meag|somb|sab)"
                    r"re(s|d)?$")
# -ise words that are CORRECT American English (and every -s/-d/-ing/-r form of them):
# never turned into -ize.
_ISE_KEEP = {"advise", "advertise", "apprise", "arise", "chastise", "circumcise", "comprise", "compromise",
             "concise", "demise", "despise", "devise", "disguise", "enterprise", "excise", "exercise",
             "expertise", "franchise", "improvise", "incise", "merchandise", "noise", "otherwise", "paradise",
             "precise", "premise", "promise", "raise", "revise", "rise", "supervise", "surmise", "surprise",
             "televise", "treatise", "wise", "likewise", "clockwise", "poise", "praise", "cruise", "bruise",
             "guise", "reprise", "sunrise", "uprise", "moonrise", "valise", "mortise", "cerise", "chemise",
             "anise", "remise", "marquise", "elise", "denise", "louise", "porpoise", "tortoise", "turquoise",
             "liaise", "appraise", "denoise", "upraise", "exorcise", "prise", "mise", "misprise"}
_ISE_KEEP_SUFFIX = ("wise", "vise", "prise")   # pairwise, stepwise (not "rise": categorise -> categorize)
_ISE_KEEP_WORDS = {"crises", "irises", "analyses", "paralyses", "lyse", "lysed", "lyses", "lysing"}
_ISE_ENDINGS = ("isationally", "isational", "isations", "isation", "isers", "iser", "ising", "ised",
                "ises", "isable", "ise")
_YSE_ENDINGS = ("ysing", "ysed", "yser", "ysers", "yse")   # "-yses" is left alone (analyses = noun)


def _case(src, dst):
    if src.isupper():
        return dst.upper()
    if src[:1].isupper():
        return dst[:1].upper() + dst[1:]
    return dst


def _keep_ise(base):
    return base in _ISE_KEEP or base.endswith(_ISE_KEEP_SUFFIX)


def _spell(word):
    """One word, British -> American (same capitalization); anything unknown stays as it is."""
    w = word.lower()
    if w in BRITISH:
        return _case(word, BRITISH[w])
    if w in _ISE_KEEP_WORDS:
        return word
    m = _OUR_RE.match(w)
    if m:
        return _case(word, m.group(1) + "or" + (m.group(2) or ""))
    m = _RE_RE.match(w)
    if m:
        return _case(word, m.group(1) + "er" + (m.group(2) or ""))
    for end in _ISE_ENDINGS:
        if w.endswith(end):
            stem = w[:-len(end)]
            # a real -ise -> -ize verb has a consonant before -ise and a stem of 3+ letters
            # (realise, ionise, organise); miser, kaiser, disable, raised, noise do not
            if len(stem) >= 3 and stem[-1] not in "aeiouwy" and not _keep_ise(stem + "ise"):
                return _case(word, stem + "iz" + end[2:])
            return word
    for end in _YSE_ENDINGS:
        if w.endswith(end):
            stem = w[:-len(end)]
            if len(stem) >= 3:
                return _case(word, stem + "yz" + end[2:])
            return word
    return word


# never touched: math, inline code, URLs, file names, citations, LaTeX commands
_SPELL_PROTECT = re.compile(
    r"\$\$.+?\$\$|(?<!\\)\$[^$]+?(?<!\\)\$|`[^`]*`|https?://\S+|www\.\S+|"
    r"\b[\w-]+(?:\.[\w-]+)*\.(?:py|ipynb|png|jpe?g|svg|pdf|csv|tsv|json|txt|docx?|docm|xlsx?|h5|pt|pth|pkl|"
    r"npy|npz|zip|mat|yaml|yml|md|html?)\b|\[\d+(?:\s*[,–—-]\s*\d+)*\]|\\[A-Za-z]+", re.S)


def americanize(text):
    """AMERICAN ENGLISH ALWAYS (user, 2026-10-17): British -> American spelling in prose, one word
    for one word, capitalization kept. Returns (text, ["old -> new", ...])."""
    if not text:
        return text, []
    changes = []
    parts = []
    last = 0
    for m in _SPELL_PROTECT.finditer(text):
        parts.append((text[last:m.start()], True))
        parts.append((m.group(0), False))
        last = m.end()
    parts.append((text[last:], True))

    def sp(m):
        w = m.group(0)
        r = _spell(w)
        if r != w:
            changes.append("%s -> %s" % (w, r))
        return r
    out = "".join(re.sub(r"(?<![\w\\])[A-Za-z]{4,}(?![\w])", sp, s) if prose else s for s, prose in parts)
    return out, changes


# FIRST PERSON (user, 2026-11-17 01:57): "make sure that GPT doesnt give first person sentences";
# after humanizing a first-person sentence is replaced by a GREEN StealthWriter alternative without
# it, never by a hand "fewest words" rewrite (that rebuilt ChatGPT's "This paper proposes ..." verbatim).
# "I" after Table/Phase/Type ... is a Roman numeral, not a pronoun.
_PERSON_RE = re.compile(r"(?<![\w-])(?:(?<!Table )(?<!TABLE )(?<!Phase )(?<!Type )(?<!Stage )(?<!Case )"
                        r"(?<!Class )(?<!Part )(?<!Level )(?<!Tier )(?<!Section )(?<!Group )(?<!Category )"
                        r"(?<!Experiment )(?<!Scenario )(?<!Model )I(?![\w.-])|(?:we|We|WE|our|Our|ours|Ours|"
                        r"ourselves|us|my|My|me|you|You|your|Your)(?![\w-]))")


def first_person_words(text):
    """First/second-person words in prose (math, code and citations ignored)."""
    if not text:
        return []
    t = _SPELL_PROTECT.sub(" ", text)
    return _PERSON_RE.findall(t)


def first_person_sentences(text):
    """Sentences of *text* that hold a first/second-person word."""
    from tools.ai_risk import split_sentences
    return [s for s in split_sentences(text) if first_person_words(s)]


def fix(text, original=""):
    changes, problems = [], []
    keep = {}

    def protect(m):
        k = "\x00%d\x00" % len(keep)
        keep[k] = m.group(0)
        return k

    t = _PROTECT.sub(protect, text)
    # dashes: number ranges -> "to", word–word compounds -> hyphen, clause dashes -> comma
    def rng(m):
        return "%s to %s" % (m.group(1), m.group(2))
    new = re.sub(r"(\d+(?:\.\d+)?%?)\s*[–—]\s*(\d+(?:\.\d+)?%?)", rng, t)
    new = re.sub(r"(?<=[A-Za-z])[–](?=[A-Za-z])", "-", new)
    new = re.sub(r"\s*[—]\s*|\s+[–]\s+", ", ", new)
    if new != t:
        changes.append("dashes -> comma / 'to' / hyphen")
        t = new

    def contr(m):
        w = m.group(0)
        rep = CONTRACTIONS.get(w.lower().replace("’", "'"))
        if rep:
            changes.append("%s -> %s" % (w, rep))
            return _case(w, rep)
        return w
    t = re.sub(r"\b[A-Za-z]+['’](?:t|s|re|ve|ll|d)\b", contr, t)

    t, sp_changes = americanize(t)
    changes += sp_changes
    for k, v in keep.items():
        t = t.replace(k, v)

    fp = first_person_words(t)
    if fp:
        problems.append("first-person word after humanizing: %s -> replace the sentence with a GREEN "
                        "stealthwriter_alternatives option without it (choose=), never by hand"
                        % ", ".join(sorted(set(fp))))
    if original:
        # an interval such as "[0,1]" or "(0, 1)" holds two numbers, not the one number "0,1"
        # (book3 ch05, 2026-12-01: "between 0 and 1" -> "[0,1]" was blocked as a meaning change)
        _iv = lambda s: re.sub(r"([\[(])\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*([\])])", r"\1\2 \3\4", s)
        num = lambda s: sorted(re.findall(r"(?<![\w.])\d+(?:[.,]\d+)*%?", _iv(_PROTECT.sub(" ", s))))
        a, b = num(original), num(t)
        # a number merely repeated (e.g. "90%" written twice) is not a meaning change (capconf r16,
        # 2026-11-17: "lost [], new []" blocked a correct sentence): only lost or new values count
        # "85.74" -> "85.74%" (or back) is the same value with a unit sign (book3 ch13, 2026-12-02)
        a = [x.rstrip("%") for x in a]; b = [x.rstrip("%") for x in b]
        lost = sorted(set(a) - set(b)); added = sorted(set(b) - set(a))
        # the same number written as a word on the other side ("9" -> "nine", "zero and one" ->
        # "0 and 1", "one-half" -> "0.5" or "1/2") is not a meaning change (user 2026-12-01: fix
        # checker false positives in the checker, never with re-runs or hand edits)
        _w = {"0": ["zero"], "1": ["one", "a single"], "2": ["two", "half"], "3": ["three"],
              "4": ["four"], "5": ["five"], "6": ["six"], "7": ["seven"], "8": ["eight"], "9": ["nine"],
              "10": ["ten"], "11": ["eleven"], "12": ["twelve"], "15": ["fifteen"], "20": ["twenty"],
              "0.5": ["one-half", "one half", "half"], "50%": ["half"]}
        # "positive" / "nonzero" / "nonnegative" -> "greater than 0" is the same statement
        for _k in ("positive", "nonzero", "non-zero", "nonnegative", "non-negative", "empty"):
            _w["0"].append(_k)
        _has = lambda s, d: any(re.search(r"\b%s\b" % re.escape(w), s, re.I) for w in _w.get(d, []))
        _p_o, _p_t = _PROTECT.sub(" ", original), _PROTECT.sub(" ", t)
        lost = [d for d in lost if not _has(_p_t, d)]
        added = [d for d in added if not _has(_p_o, d)]
        if lost or added:
            problems.append("numbers changed by StealthWriter (MEANING): lost %s, new %s" % (lost[:6], added[:6]))
        ca = re.findall(r"\[\d+\]", original); cb = re.findall(r"\[\d+\]", t)
        if ca != cb:
            problems.append("citations changed: %s -> %s" % (ca[:8], cb[:8]))
        # book: symbols (inline math) must come back exactly (placeholders are restored mechanically)
        ma = sorted(re.findall(r"\$[^$]+\$", original)); mb = sorted(re.findall(r"\$[^$]+\$", t))
        if ma != mb:
            lost = [x for x in dict.fromkeys(ma) if ma.count(x) > mb.count(x)]
            added = [x for x in dict.fromkeys(mb) if mb.count(x) > ma.count(x)]
            problems.append("symbols changed by StealthWriter (MEANING): lost %s, new %s" % (lost[:6], added[:6]))
    return t, changes, problems
