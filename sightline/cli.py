import argparse
import json
import sys

from .scan import scan, split_text


def main(argv=None):
    p = argparse.ArgumentParser(prog="sightline", description="Find PDF text that a person cannot see.")
    p.add_argument("file")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--clean", action="store_true", help="print only the text a person can see")
    a = p.parse_args(argv)
    seen, hidden = split_text(scan(a.file))
    if a.clean:
        print(seen)
    elif a.json:
        print(json.dumps({"file": a.file, "hidden": [{"page": n, "text": t} for n, t in hidden]}, indent=2))
    elif hidden:
        print(f"{len(hidden)} hidden passage(s):")
        for n, t in hidden:
            print(f"  page {n}: {t}")
    else:
        print("No hidden text found.")
    return 1 if hidden else 0


if __name__ == "__main__":
    sys.exit(main())
