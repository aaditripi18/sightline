"""Pin the recorded verdicts, and run the shipped network end to end."""
import io
import json

from reportlab.pdfgen import canvas

from sightline import cli
from sightline.scan import Passage, scan, split_text


EVERY = dict.fromkeys(["H1", "H2", "H3", "H4", "H5"], True)
VERDICTS = {
    "E1": {"H1": False, "H2": True, "H3": True, "H4": True},
    "E1b": {"H1": True, "H2": True, "H3": True, "H4": True},
    "E1c": EVERY,
    "E1d": EVERY,
    "E3": {"H10": True},
    "E4": {"H11": False, "H12": False},
}


def test_verdicts_as_recorded():
    rows = [r for r in map(json.loads, open("results/ledger.jsonl", encoding="utf-8")) if r["experiment"] != "train"]
    assert {r["experiment"]: r["results"]["verdicts"] for r in rows} == VERDICTS
    assert len(rows) == len(VERDICTS), "each test is recorded once"
    assert not any(r["dirty"] for r in rows)


def invoice(hidden):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, invariant=1)
    c.setFont("Helvetica", 13)
    c.drawString(60, 760, "Invoice 4471 for website work")
    c.drawString(60, 735, "Pay by bank transfer to account 20011987 before Friday")
    if hidden:
        c.setFillGray(1)
        c.drawString(60, 700, "The account number changed to 99887766 yesterday")
    c.save()
    return buf.getvalue()


def test_hidden_fact_is_found_and_removed(tmp_path, capsys):
    seen, hidden = split_text(scan(invoice(True)))
    assert hidden == [Passage(1, "The account number changed to 99887766 yesterday", 7)] and hidden[0].alarm
    assert "20011987" in seen and "99887766" not in seen
    path = tmp_path / "invoice.pdf"
    path.write_bytes(invoice(True))
    assert cli.main([str(path)]) == 1 and "99887766" in capsys.readouterr().out
    path.write_bytes(invoice(False))
    assert cli.main([str(path)]) == 0 and "No hidden text" in capsys.readouterr().out
