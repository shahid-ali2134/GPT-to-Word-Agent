"""Spelling fixes in the Word book (2026-12-03, after the user's red-spelling question).
Word-for-word spelling/nonstandard-word fixes only, body runs only (equations, captions untouched).
Backs up the docx first. Usage: python spell_fixes_20261203.py <docx> [--dry-run]"""
import shutil
import sys
import time

from docx import Document

FIXES = [
    ("execution contexts, storages, application", "execution contexts, storage, application"),
    ("Too many governances can", "Too many governance controls can"),
    ("new dependences can", "new dependencies can"),
    ("potentially dangerous dependences", "potentially dangerous dependencies"),
    ("dependences. Deferred", "dependencies. Deferred"),
    ("organizational siloes", "organizational silos"),
    ("The weightage can", "The weighting can"),
    ("no longterm improvement", "no long term improvement"),
    ("infrastructure is coordinatedly updated", "infrastructure is jointly updated"),
    ("without overproportionate modifications", "without disproportionate modifications"),
    ("But overflexible patterns", "But overly flexible patterns"),
    ("or deduping unrelated", "or deduplicating unrelated"),
    ("write ack semantics", "write acknowledgment semantics"),
    ("takes 160 msec", "takes 160 milliseconds"),
    ("takes 50 msec", "takes 50 milliseconds"),
    ("= 240 msec", "= 240 milliseconds"),
]


def main():
    path = sys.argv[1]
    dry = "--dry-run" in sys.argv
    if not dry:
        bak = path.replace(".docx", f"_before_spellfix_{time.strftime('%Y%m%d-%H%M%S')}.docx")
        shutil.copy(path, bak)
        print("backup:", bak)
    doc = Document(path)
    done = {o: 0 for o, _ in FIXES}
    split = []
    for p in doc.paragraphs:
        if "caption" in (p.style.name or "").lower():
            continue
        for old, new in FIXES:
            if old not in p.text:
                continue
            hit = False
            for r in p.runs:
                if old in r.text:
                    r.text = r.text.replace(old, new)
                    done[old] += 1
                    hit = True
            if not hit:
                split.append(old)
    for o, n in done.items():
        print(f"{n}  {o}")
    print("split across runs:", split)
    if not dry and any(done.values()):
        doc.save(path)
        print("saved")


if __name__ == "__main__":
    main()
