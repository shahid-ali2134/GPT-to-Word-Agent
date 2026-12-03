"""Whole-book AI scan text (user, 2026-12-04): export the book as it is in Word now and write
book_scan/chNN.txt (body prose only, inline math as symbols, paragraphs separated by blank
lines) for stealthwriter_check_ai(text_file="work/book_scan/chNN.txt"). Read only: the Word
file is never changed.

  python book_scan_text.py <docx>
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "book_scan")
PH = re.compile(r"\[\[M\d+\]\]")


def main(docx):
    tmp = os.path.join(HERE, "book_scan_export")
    shutil.rmtree(tmp, ignore_errors=True)
    subprocess.run([sys.executable, os.path.join(HERE, "style_cleanup.py"), "export", docx, tmp],
                   check=True, capture_output=True)
    os.makedirs(OUT, exist_ok=True)
    total = 0
    for f in sorted(os.listdir(tmp)):
        m = re.fullmatch(r"ch(\d+)\.json", f)
        if not m:
            continue
        entries = json.load(open(os.path.join(tmp, f), encoding="utf-8"))
        paras = [PH.sub(lambda mm: (e.get("math") or {}).get(mm.group(0)[2:-2], ""), e["text"])
                 for e in entries if e["kind"] == "body"]
        paras = [p for p in paras if p.strip()]
        words = sum(len(p.split()) for p in paras)
        total += words
        open(os.path.join(OUT, f"ch{m.group(1)}.txt"), "w", encoding="utf-8").write("\n\n".join(paras))
        print(f"ch{m.group(1)}: {words} words, {len(paras)} paragraphs")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"total {total} words")


if __name__ == "__main__":
    main(sys.argv[1])
