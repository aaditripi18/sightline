"""Pin the recorded verdicts, and run the shipped network end to end."""
import io
import json

from reportlab.pdfgen import canvas

from sightline import cli
from sightline.scan import Passage, scan, split_text


def lines(name):
    return [r for r in map(json.loads, open("results/ledger.jsonl", encoding="utf-8")) if r["experiment"] == name]


def test_verdicts_as_recorded():
    (e1,), (e1b,), (e1c,) = lines("E1"), lines("E1b"), lines("E1c")
    assert e1["results"]["verdicts"] == {"H1": False, "H2": True, "H3": True, "H4": True}
    assert e1b["results"]["verdicts"] == {"H1": True, "H2": True, "H3": True, "H4": True}
    assert e1c["results"]["verdicts"] == {"H1": True, "H2": True, "H3": True, "H4": True, "H5": True}
    assert not (e1["dirty"] or e1b["dirty"] or e1c["dirty"])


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
