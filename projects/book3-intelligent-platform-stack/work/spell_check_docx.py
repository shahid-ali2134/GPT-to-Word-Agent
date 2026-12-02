"""Spelling scan of a Word book's prose (Normal/body paragraphs and headings; equations, tables,
code and captions are skipped). Reports unknown words with counts and a sample paragraph, plus
British spellings. Read-only. Usage: python spell_check_docx.py <docx> [out.txt]"""
import collections
import re
import sys

from docx import Document
from spellchecker import SpellChecker

BRITISH = re.compile(r"\b\w+(?:isation|isations|ising|ised|ise|yse|ysed|ysing|our|ours|elling|elled|"
                     r"lling|tre|tres|ogue)\b", re.I)
BR_OK = {"our", "ours", "four", "hour", "hours", "your", "yours", "pour", "tour", "sour", "flour",
         "otherwise", "precise", "concise", "rise", "arise", "raise", "wise", "noise", "promise",
         "exercise", "advise", "devise", "comprise", "compromise", "enterprise", "expertise",
         "surprise", "revise", "supervise", "premise", "franchise", "merchandise", "disguise",
         "improvise", "televise", "chastise", "excise", "paradise", "likewise", "clockwise",
         "concise", "incise", "despise", "cruise", "bruise", "poise", "praise", "guise", "anise",
         "arising", "rising", "raising", "raised", "risen", "arised", "advised", "devised", "revised",
         "comprised", "compromised", "supervised", "surprised", "promised", "exercised", "praised",
         "analyse", "catalogue", "dialogue", "travelling", "modelling", "labelling", "signalling",
         "fuelling", "cancelling", "controlling", "controlled", "polling", "rolling", "scrolling",
         "pulling", "selling", "telling", "spelling", "falling", "calling", "filling", "killing",
         "willing", "billing", "drilling", "installing", "stalling", "enrolling", "patrolling",
         "compelling", "excelling", "propelling", "dispelling", "rebelling", "upselling",
         "throttling", "spilling", "fulfilling", "tolling", "dwelling", "swelling", "yelling",
         "distilling", "instilling", "centre", "metre", "litre", "theatre", "fibre", "behaviour",
         "colour", "favour", "honour", "labour", "neighbour", "rumour", "flavour", "harbour",
         "vapour", "vigour", "humour", "armour", "endeavour", "tumour", "odour", "glamour",
         "parlour", "savour", "valour", "rigour", "ardour", "candour", "clamour", "splendour"}
AMERICAN_OK = {"controlling", "controlled", "polling", "rolling", "scrolling", "pulling", "selling",
               "telling", "spelling", "falling", "calling", "filling", "killing", "willing",
               "billing", "drilling", "installing", "stalling", "enrolling", "patrolling",
               "compelling", "excelling", "propelling", "dispelling", "rebelling", "upselling",
               "spilling", "fulfilling", "tolling", "dwelling", "swelling", "yelling", "distilling",
               "instilling", "throttling", "four", "hour", "hours", "your", "yours", "pour", "tour",
               "sour", "flour", "our", "ours", "otherwise", "precise", "concise", "rise", "arise",
               "raise", "wise", "noise", "promise", "exercise", "advise", "devise", "comprise",
               "compromise", "enterprise", "expertise", "surprise", "revise", "supervise",
               "premise", "franchise", "merchandise", "disguise", "improvise", "televise",
               "chastise", "excise", "paradise", "likewise", "clockwise", "incise", "despise",
               "cruise", "bruise", "poise", "praise", "guise", "anise", "arising", "rising",
               "raising", "raised", "risen", "advised", "devised", "revised", "comprised",
               "compromised", "supervised", "surprised", "promised", "exercised", "praised",
               "dialogue", "catalogue"}
WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*[A-Za-z]|[A-Za-z]")
MATH = re.compile(r"\$[^$]*\$")


def main():
    path = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else None
    doc = Document(path)
    sp = SpellChecker()
    unknown = collections.Counter()
    sample = {}
    british = collections.Counter()
    bsample = {}
    chapter = 0
    for p in doc.paragraphs:
        style = p.style.name if p.style is not None else ""
        text = MATH.sub(" ", p.text or "")
        if style == "Heading 1":
            chapter += 1
        low = style.lower()
        if not text.strip() or "caption" in low or "code" in low or "toc" in low:
            continue
        for w in WORD.findall(text):
            if any(c.isupper() for c in w[1:]) or len(w) < 3:
                continue  # acronyms, CamelCase, symbols
            for part in w.split("-"):
                lw = part.lower().strip("'")
                if len(lw) < 3:
                    continue
                if lw.endswith("'s"):
                    lw = lw[:-2]
                if sp.unknown([lw]):
                    unknown[lw] += 1
                    sample.setdefault(lw, (chapter, text.strip()[:160]))
        for m in BRITISH.finditer(text):
            lw = m.group(0).lower()
            if lw in AMERICAN_OK:
                continue
            if lw.endswith(("isation", "isations", "ising", "ised", "yse", "ysed", "ysing", "our",
                            "ours", "elling", "elled", "tre", "tres")) or lw in BR_OK:
                if lw in sp and lw.replace("our", "or") not in sp and lw.endswith(("our", "ours")):
                    continue
                british[lw] += 1
                bsample.setdefault(lw, (chapter, text.strip()[:160]))
    lines = [f"UNKNOWN WORDS: {len(unknown)} distinct, {sum(unknown.values())} total"]
    for w, n in unknown.most_common():
        ch, s = sample[w]
        lines.append(f"{n:4d}  {w:28s} ch{ch:02d}  {s}")
    lines.append("")
    lines.append(f"BRITISH CANDIDATES: {len(british)} distinct")
    for w, n in british.most_common():
        ch, s = bsample[w]
        lines.append(f"{n:4d}  {w:28s} ch{ch:02d}  {s}")
    txt = "\n".join(lines)
    if out:
        open(out, "w", encoding="utf-8").write(txt)
    print(txt[:200])


if __name__ == "__main__":
    main()
