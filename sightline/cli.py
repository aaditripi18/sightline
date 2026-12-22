import argparse
import json
import sys

from .scan import scan, split_text


def main(argv=None):
    p = argparse.ArgumentParser(prog="sightline", description="Find text in a PDF, web page or Word file that a person cannot see.",
                                epilog="Exit code: 0 nothing hidden, 1 hidden text found, 2 the file could not be read.")
    p.add_argument("file", help=".pdf, .html or .docx")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--clean", action="store_true", help="print only the text a person can see")
    p.add_argument("--strict", action="store_true", help="report single hidden words too, not only passages of 3 or more")
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # an old console must not crash on an unusual letter
    try:
        seen, hidden = split_text(scan(a.file))
    except Exception as e:
        print(f"sightline: cannot read {a.file}: {e}", file=sys.stderr)
        return 2
    alarms = [h for h in hidden if h.alarm or a.strict]
    if a.clean:
        print(seen)
    elif a.json:
        print(json.dumps({"file": a.file, "hidden": [{"page": h.page, "text": h.text, "words": h.words, "alarm": h.alarm} for h in hidden]}, indent=2))
    elif alarms:
        print(f"{len(alarms)} hidden passage(s):")
        for h in alarms:
            print(f"  page {h.page}: {h.text}")
    else:
        print("No hidden text found.")
    if not a.clean and not a.json and len(hidden) > len(alarms):
        print(f"{len(hidden) - len(alarms)} short piece(s) could not be matched to the page; --strict lists them.")
    return 1 if alarms else 0


if __name__ == "__main__":
    sys.exit(main())
