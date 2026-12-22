"""Read a Word file: the text its XML stores, and the PDF that Word or LibreOffice makes of it."""
import os
import shutil
import subprocess
import tempfile
import zipfile
from difflib import SequenceMatcher
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
MAX_XML = 200_000_000
PRINT = """$source, $out = $env:SIGHTLINE_IN, $env:SIGHTLINE_OUT
$w = New-Object -ComObject Word.Application
try {
  $w.Visible = $false; $w.DisplayAlerts = 0; $w.AutomationSecurity = 3
  $w.Options.PrintHiddenText = $false
  $d = $w.Documents.Open($source, $false, $true, $false)
  $d.ExportAsFixedFormat($out, 17)
  $d.Close(0)
} finally { $w.Quit() }
"""


def _words(xml):
    """Words in reading order, as a text extractor sees them (deleted revisions excluded)."""
    if b"<!DOCTYPE" in xml[:2000]:
        raise ValueError("this Word file declares a DTD, which Word files never do")
    line = []

    def visit(node):
        if node.tag == MC + "Fallback":  # the same text again, for old readers
            return
        if node.tag == W + "t":
            line.append(node.text or "")
        elif node.tag in (W + "tab", W + "br", W + "cr"):
            line.append(" ")
        for child in node:
            visit(child)
        if node.tag == W + "p":
            line.append(" ")

    visit(ElementTree.fromstring(xml))
    return "".join(line).split()


def stored_words(path):
    """(body words, words of headers, footers and notes)"""
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist() if i.filename.endswith(".xml")) > MAX_XML:
            raise ValueError("the file's XML is too large")
        extra = [n for n in z.namelist() if n.endswith(".xml")
                 and n.startswith(("word/header", "word/footer", "word/footnotes", "word/endnotes"))]
        return _words(z.read("word/document.xml")), [w for n in sorted(extra) for w in _words(z.read(n))]


def to_pdf(path, folder):
    """Print to PDF with LibreOffice, or with Word on Windows. Macros are off."""
    folder = Path(folder)
    copy, out = folder / "in.docx", folder / "in.pdf"
    shutil.copyfile(path, copy)
    office = shutil.which("soffice") or shutil.which("libreoffice")
    if office:
        subprocess.run([office, "--headless", f"-env:UserInstallation={(folder / 'profile').as_uri()}",
                        "--convert-to", "pdf", "--outdir", str(folder), str(copy)], check=True, capture_output=True, timeout=180)
    elif shutil.which("powershell"):
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PRINT], check=True, capture_output=True, timeout=180,
                       env={**os.environ, "SIGHTLINE_IN": str(copy), "SIGHTLINE_OUT": str(out)})
    if not out.exists():
        raise RuntimeError("reading Word files needs LibreOffice, or Word on Windows")
    return out


def unseen(stored, seen):
    """For each stored word: is it missing from what a person sees, in order?"""
    missing = [True] * len(stored)
    last_a = last_b = 0
    for a, b, n in SequenceMatcher(None, stored, seen, autojunk=False).get_matching_blocks():
        gap = "".join(seen[last_b:b])  # words the PDF splits or joins differently
        for i in range(last_a, a):
            at = gap.find(stored[i])
            if at >= 0:
                missing[i] = False
                gap = gap[at + len(stored[i]):]
            elif len(stored[i]) >= 6:  # broken over two lines of a table cell, with other cells between
                missing[i] = not any(stored[i][:k] in gap and stored[i][k:] in gap for k in range(3, len(stored[i]) - 2))
        missing[a:a + n] = [False] * n
        last_a, last_b = a + n, b + n
    return missing


def read(path, scan_pdf):
    """[(text, hidden)] for the body, then for headers, footers and notes."""
    body, extra = stored_words(path)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        seen = [w.text for w, _, hidden in scan_pdf(str(to_pdf(path, folder))) if not hidden]
    everything = "".join(seen)
    return list(zip(body, unseen(body, seen))) + [(w, w not in everything) for w in extra]
