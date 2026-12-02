"""Join several unit blocks files into one file for a big StealthWriter run, and split it back.

  python joint.py join  <out.joint.json> <unit1.blocks.json> <unit2.blocks.json> ...
  python joint.py split <in.joint.json>

join writes <out> (a plain blocks list) plus <out>.map.json with each unit's path and block count.
split writes each unit's blocks back to its own file (a backup <unit>.pre_joint.json is kept first).
"""
import json
import os
import shutil
import sys


def body_words(blocks):
    n = 0
    for b in blocks:
        if b.get("type") in ("paragraph", "body"):
            n += len(str(b.get("text", "")).split())
    return n


def join(out, units):
    allb, mp = [], []
    for u in units:
        blocks = json.load(open(u, encoding="utf-8"))
        mp.append({"path": os.path.abspath(u), "count": len(blocks)})
        allb += blocks
    json.dump(allb, open(out, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    json.dump(mp, open(out + ".map.json", "w", encoding="utf-8"), indent=2)
    print(f"joined {len(units)} units, {len(allb)} blocks, ~{body_words(allb)} paragraph words -> {out}")


def split(src):
    allb = json.load(open(src, encoding="utf-8"))
    mp = json.load(open(src + ".map.json", encoding="utf-8"))
    if sum(m["count"] for m in mp) != len(allb):
        sys.exit(f"block count changed: map {sum(m['count'] for m in mp)} vs joint {len(allb)}; not splitting")
    i = 0
    for m in mp:
        part = allb[i:i + m["count"]]
        i += m["count"]
        bak = m["path"].replace(".blocks.json", ".pre_joint.json")
        if not os.path.exists(bak):
            shutil.copy2(m["path"], bak)
        json.dump(part, open(m["path"], "w", encoding="utf-8"), indent=2, ensure_ascii=False)
        print(f"wrote {len(part)} blocks -> {m['path']}")


if __name__ == "__main__":
    if sys.argv[1] == "join":
        join(sys.argv[2], sys.argv[3:])
    elif sys.argv[1] == "split":
        split(sys.argv[2])
