"""opendataloader-pdf: text with every safety filter on, against text with them all off. What is missing was judged hidden."""
import sys, json, time, difflib, tempfile
from pathlib import Path
from collections import Counter

import opendataloader_pdf as odl


def texts(paths, **options):
    made, t = {}, time.perf_counter()
    for folder in {Path(p).parent for p in paths}:  # files in different folders share names
        out, some = tempfile.mkdtemp(), [p for p in paths if Path(p).parent == folder]
        odl.convert(input_path=some, output_dir=out, format="text", quiet=True, include_header_footer=True, **options)
        made |= {p: Path(out) / (Path(p).stem + ".txt") for p in some}
    return made, time.perf_counter() - t


if __name__ == "__main__":
    paths = json.load(open(sys.argv[2]))
    off, _ = texts(paths, content_safety_off="all")
    on, seconds = texts(paths, filter_hidden_text="on")
    with open(sys.argv[3], "w", encoding="utf-8") as out:
        for p in paths:
            if not (off[p].exists() and on[p].exists()):
                out.write(json.dumps(dict(file=p, seconds=0, error="no output", findings=[])) + "\n")
                continue
            a, b = off[p].read_text(encoding="utf-8").split(), on[p].read_text(encoding="utf-8").split()
            missing, gone = Counter(a) - Counter(b), []  # words that only moved do not count
            for op, i, j, _, _ in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
                if op in ("delete", "replace"):
                    words = []
                    for w in a[i:j]:
                        if missing[w] > 0:
                            missing[w] -= 1
                            words.append(w)
                    if words:
                        gone.append(" ".join(words))
            out.write(json.dumps(dict(file=p, seconds=seconds / len(paths), findings=[dict(text=g, severity="removed", kind="removed", page=None) for g in gone])) + "\n")
