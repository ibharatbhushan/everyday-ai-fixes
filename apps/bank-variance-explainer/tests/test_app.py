import io
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app
import commentary
import fdic
import report
import variance


@pytest.fixture
def data():
    return fdic.load_file(ROOT / "sample_data.json")


@pytest.fixture
def a(data):
    return variance.analyse(data)


def test_year_to_date_income_becomes_single_quarters(data, a):
    raw = data["quarters"]
    assert a["lines"]["net_income"].current == raw["20260930"]["NETINC"] - raw["20260630"]["NETINC"] == 39400
    # Q1 has nothing to subtract, and Q4 of the year before needs its own Q3.
    q1 = variance.analyse(data, "20260331")
    assert q1["lines"]["net_income"].current == 51300
    assert q1["lines"]["net_income"].prior == 50200


def test_missing_quarter_is_an_error_not_a_wrong_number(data):
    del data["quarters"]["20260331"]
    with pytest.raises(fdic.DataError, match="Q1 2026 is missing"):
        variance.analyse(data)


def test_materiality_needs_both_percent_and_amount(a):
    material = {k for k, ln in a["lines"].items() if ln.material}
    assert material == {"cash", "loans", "provision", "net_income"}
    assert not a["lines"]["assets"].material      # large in dollars, small in percent


def test_bridges_add_up(a):
    for key in variance.BRIDGES:
        ln = a["lines"][key]
        assert sum(v for _, v in ln.bridge) == pytest.approx(ln.change)


def test_balance_check_catches_a_filing_that_does_not_add_up(data):
    data["quarters"]["20260930"]["LIAB"] += 5000
    assert [ok for _, ok, _ in variance.analyse(data)["checks"]].count(False) == 1


def test_negative_base_has_no_percentage(data):
    for d in ("20260331", "20260630"):
        data["quarters"][d]["NETINC"] = -1000 if d == "20260331" else -9000
    ln = variance.analyse(data)["lines"]["net_income"]
    assert ln.pct is None and variance.percent(ln.pct) == "n/m"


def test_template_passes_its_own_check(data):
    for q in ("20260331", "20260630", "20260930"):
        r = variance.analyse(data, q, pct=0, balance_floor=0, income_floor=0)
        for ln in r["lines"].values():
            if ln.change:
                assert commentary.check(commentary.template(ln, r), ln, r) == []


GOOD = "Net loans and leases rose $940.0m (7.5%), from $12,480.0m in Q2 2026 to $13,420.0m in Q3 2026."


@pytest.mark.parametrize("text, expected", [
    (GOOD.replace("7.5%", "8.5%"), "figure not in this line's facts"),
    (GOOD.replace("$940.0m", "$520.0m"), "figure not in this line's facts"),   # real figure, wrong line
    (GOOD.replace("$940.0m", "$0.9bn"), "figure not in this line's facts"),
    (GOOD.replace("rose", "fell"), "wrong way"),
    (GOOD.replace("Q2 2026", "Q1 2026"), "wrong period"),
    (GOOD[:-1] + " due to seasonal demand.", "cause"),
    ("Net loans and leases rose $940.0m, from $13,420.0m to $12,480.0m.", "swaps"),
    ("Net loans and leases rose 7.5%.", "does not state the change"),
    ("", "no commentary"),
])
def test_check_rejects(a, text, expected):
    ln = a["lines"]["loans"]
    assert commentary.check(GOOD, ln, a) == []
    assert any(expected in p for p in commentary.check(text, ln, a))


def test_rejected_draft_is_replaced_and_recorded(a):
    draft = json.loads((ROOT / "sample_draft.json").read_text())
    notes = {n["key"]: n for n in commentary.write(a, draft, "sample")}
    assert not notes["cash"]["problems"]
    for k in ("loans", "provision", "net_income"):
        assert notes[k]["problems"] and notes[k]["rejected"] == draft[k]
        assert commentary.check(notes[k]["text"], a["lines"][k], a) == []


def test_bank_name_is_not_sent_to_the_model(a):
    assert a["name"] not in commentary.prompt(a)[0]


def test_report_escapes_model_text(a):
    notes = commentary.write(a, {"loans": "<script>alert(1)</script>"}, "x")
    assert "<script>" not in report.to_html(a, notes, "x")


def test_live_request_and_parsing(monkeypatch):
    raw = (ROOT / "sample_data.json").read_bytes()
    seen = []

    def fake(req, timeout):
        seen.append(req.full_url)
        return io.BytesIO(raw)

    monkeypatch.setattr(fdic.urllib.request, "urlopen", fake)
    assert len(fdic.load_live(628)["quarters"]) == 5
    assert "filters=CERT%3A628" in seen[0]


def test_command_line(tmp_path, capsys):
    out = tmp_path / "r"
    assert app.main(["--out", str(out)]) == 0
    assert out.with_suffix(".html").exists() and out.with_suffix(".md").exists()
    assert app.main(["--draft", str(ROOT / "sample_draft.json"), "--out", str(out)]) == 1
    assert "Draft rejected, Credit loss provision" in capsys.readouterr().out
    assert app.main(["--quarter", "soon"]) == 2
    assert app.main(["--quarter", "2019Q1"]) == 2
