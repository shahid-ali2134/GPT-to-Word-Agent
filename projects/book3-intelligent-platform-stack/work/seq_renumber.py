"""Refresh the cached numbers of SEQ Figure / SEQ Table caption fields directly in the docx XML,
in document order (what Word's Fields.Update would show). Used when the hidden Word field update
hangs on the large book file (2026-12-02: it ran 36+ minutes without finishing).

  python seq_renumber.py <docx> [--write]

Without --write it only reports which cached numbers are wrong. --write makes a backup
(<docx>.pre_seq.docx next to the project backups folder is the caller's job) and rewrites
word/document.xml only; every other part of the package is copied byte for byte.
"""
import re
import shutil
import sys
import zipfile

FIELD = re.compile(
    r'(<w:instrText[^>]*>\s*SEQ (Figure|Table)\b[^<]*</w:instrText></w:r>\s*'
    r'<w:r>\s*<w:fldChar w:fldCharType="separate"/></w:r>\s*'
    r'<w:r(?:\s[^>]*)?>(?:\s*<w:rPr>.*?</w:rPr>)?\s*<w:t(?:\s[^>]*)?>)(\d+)(</w:t>)',
    re.S)


def main():
    path = sys.argv[1]
    write = "--write" in sys.argv
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf-8")
    total = len(re.findall(r"SEQ (?:Figure|Table)\b", xml))
    count = {"Figure": 0, "Table": 0}
    wrong = []

    def fix(m):
        kind = m.group(2)
        count[kind] += 1
        n = count[kind]
        if int(m.group(3)) != n:
            wrong.append((kind, int(m.group(3)), n))
        return m.group(1) + str(n) + m.group(4)

    new = FIELD.sub(fix, xml)
    matched = count["Figure"] + count["Table"]
    print(f"SEQ fields: {total}, matched: {matched} (Figures {count['Figure']}, Tables {count['Table']})")
    print(f"wrong cached numbers: {len(wrong)}", wrong[:40])
    if matched != total:
        sys.exit("not every SEQ field matched the pattern; nothing written")
    if not write or not wrong:
        return
    tmp = path + ".seqtmp"
    with zipfile.ZipFile(tmp, "w") as out:
        for item in z.infolist():
            data = new.encode("utf-8") if item.filename == "word/document.xml" else z.read(item.filename)
            out.writestr(item, data)
    z.close()
    zipfile.ZipFile(tmp).testzip()
    shutil.move(tmp, path)
    print("written")


if __name__ == "__main__":
    main()
