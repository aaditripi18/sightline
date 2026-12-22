"""Web pages and Word files, and the browser engine against the Python one. Each needs a program that may be missing."""
import base64
import functools
import http.server
import shutil
import sys
import threading
from pathlib import Path

import pytest

from sightline import docx, web
from sightline.scan import scan, split_text

ROOT = Path(__file__).resolve().parents[1]
FACT = "The account number changed to 99887766 yesterday"


@pytest.fixture(scope="module")
def chrome():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            b = web.browser(p)
        except RuntimeError as e:
            pytest.skip(str(e))
        b.close()


@pytest.mark.parametrize("css", ["display:none", "color:#fff", "opacity:0", "position:absolute;left:-9000px"])
def test_web_page(tmp_path, chrome, css):
    path = tmp_path / "page.html"
    path.write_text(f'<body style="font:16px sans-serif;background:#fff"><p>Please pay account 20011987 before Friday</p><p style="{css}">{FACT}</p>'
                    '<h2 style="background:#123;color:#fff;text-transform:uppercase">Thank you</h2><script>document.body.innerHTML = ""</script>', encoding="utf-8")
    seen, hidden = split_text(scan(path))
    assert [h.text for h in hidden] == [FACT] and seen == "Please pay account 20011987 before Friday Thank you"


def test_word_alignment():
    stored = "Pay account 20011987 The number changed yesterday Thank you".split()
    assert docx.unseen(stored, "1. Pay account 2001 1987 Thank you".split()) == [False] * 3 + [True] * 4 + [False] * 2


def test_word_file(tmp_path):
    if not (shutil.which("soffice") or (sys.platform == "win32" and shutil.which("winword") or Path("C:/Program Files/Microsoft Office/root/Office16/WINWORD.EXE").exists())):
        pytest.skip("needs LibreOffice or Word")
    d = pytest.importorskip("docx").Document()
    d.add_paragraph("Please pay account 20011987 before Friday. ").add_run(FACT).font.hidden = True
    d.save(tmp_path / "letter.docx")
    seen, hidden = split_text(scan(tmp_path / "letter.docx"))
    assert [h.text for h in hidden] == [FACT] and seen == "Please pay account 20011987 before Friday."


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_word_file_with_a_dtd_is_refused(encoding):
    xml = f'<?xml version="1.0" encoding="{encoding}"?><!--{"x" * 5000}--><!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>'
    with pytest.raises(ValueError):
        docx._words(xml.encode(encoding))


def test_browser_engine_agrees_with_python(chrome):
    if not (ROOT / "site/engine/pdfium.wasm").exists():
        pytest.skip("run scripts/engine.py first")
    from playwright.sync_api import sync_playwright
    sys.path.insert(0, str(ROOT / "scripts"))
    from serve import Handler

    class Quiet(Handler):
        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(ROOT / "site")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    code = """async b => { const m = await import("/engine/sightline.js"); const words = [];
      const r = await m.scan(Uint8Array.from(atob(b), c => c.charCodeAt(0)), p => words.push(...p.words.map(w => [w.text, w.hidden])));
      return [words, r.hidden.map(h => h.text)]; }"""
    with sync_playwright() as p:
        b = web.browser(p)
        page = b.new_page()
        page.goto(f"http://127.0.0.1:{server.server_port}/scan.html")
        for path in sorted((ROOT / "site/samples").glob("*.pdf")):
            words, hidden = page.evaluate(code, base64.b64encode(path.read_bytes()).decode())
            python = scan(path)
            assert words == [[w.text, h] for w, _, h in python]
            assert hidden == [h.text for h in split_text(python)[1]] and bool(hidden) == (path.name != "clean-invoice.pdf")
        b.close()
    server.shutdown()
