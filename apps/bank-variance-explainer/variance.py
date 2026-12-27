"""The arithmetic. No AI in this file: every figure in the report is computed here."""
from __future__ import annotations

from dataclasses import dataclass, field

from fdic import DataError

STOCK, FLOW = "balance", "income"

# key, label, type, formula over raw FDIC fields
LINES = [
    ("assets", "Total assets", STOCK, lambda r: r["ASSET"]),
    ("cash", "Cash and balances due", STOCK, lambda r: r["CHBAL"]),
    ("securities", "Securities", STOCK, lambda r: r["SC"]),
    ("loans", "Net loans and leases", STOCK, lambda r: r["LNLSNET"]),
    ("deposits", "Total deposits", STOCK, lambda r: r["DEP"]),
    ("equity", "Total equity", STOCK, lambda r: r["EQTOT"]),
    ("nii", "Net interest income", FLOW, lambda r: r["INTINC"] - r["EINTEXP"]),
    ("nonint_income", "Non-interest income", FLOW, lambda r: r["NONII"]),
    ("nonint_expense", "Non-interest expense", FLOW, lambda r: r["NONIX"]),
    ("provision", "Credit loss provision", FLOW, lambda r: r["ELNATR"]),
    ("net_income", "Net income", FLOW, lambda r: r["NETINC"]),
]
LABELS = {k: label for k, label, _, _ in LINES}

# How the parts add up to a total: (part, sign). Whatever is left is "other".
BRIDGES = {
    "assets": [("loans", 1), ("securities", 1), ("cash", 1)],
    "net_income": [("nii", 1), ("nonint_income", 1), ("nonint_expense", -1), ("provision", -1)],
}
OTHER = {"assets": "Other assets", "net_income": "Tax, securities gains and other"}


@dataclass
class Line:
    key: str
    label: str
    kind: str
    current: float
    prior: float
    material: bool = False
    bridge: list = field(default_factory=list)   # [(label, contribution)]

    @property
    def change(self) -> float:
        return self.current - self.prior

    @property
    def pct(self):
        """None when a percentage would mislead: a zero or negative base."""
        return None if self.prior <= 0 else 100 * self.change / self.prior


def label(date: str) -> str:
    return f"Q{int(date[4:6]) // 3} {date[:4]}"


def previous(date: str) -> str:
    year, month = int(date[:4]), date[4:6]
    prev = {"03": (year - 1, "1231"), "06": (year, "0331"),
            "09": (year, "0630"), "12": (year, "0930")}
    if month not in prev:
        raise DataError(f"{date} is not a quarter end")
    y, md = prev[month]
    return f"{y}{md}"


def parse_quarter(text: str) -> str:
    """'2026Q3' or 'Q3 2026' to '20260930'."""
    t = text.upper().replace(" ", "").replace("-", "")
    q, y = (t[1:2], t[2:]) if t.startswith("Q") else (t[5:], t[:4])
    ends = {"1": "0331", "2": "0630", "3": "0930", "4": "1231"}
    if q not in ends or len(y) != 4 or not y.isdigit():
        raise DataError(f"Write the quarter like 2026Q3, not {text!r}")
    return y + ends[q]


def _need(quarters: dict, date: str, why: str) -> dict:
    if date not in quarters:
        raise DataError(f"{label(date)} is missing. It is needed {why}.")
    return quarters[date]


def single_quarter(quarters: dict, date: str, formula) -> float:
    """Income fields are year to date. Q1 is already one quarter; later ones need a subtraction."""
    ytd = formula(_need(quarters, date, "for the comparison"))
    if date[4:6] == "03":
        return ytd
    before = previous(date)
    return ytd - formula(_need(quarters, before, f"to turn {label(date)} year-to-date income "
                                                 "into a single quarter"))


def analyse(data: dict, quarter: str | None = None, compare: str = "qoq",
            pct: float = 5.0, balance_floor: float = 0.25, income_floor: float = 2.0) -> dict:
    """A line is material when it moves by `pct` percent or more AND by a minimum amount:
    balance_floor % of prior total assets, or income_floor % of the prior quarter's revenue."""
    qs = data["quarters"]
    cur = quarter or max(qs)
    prior = previous(cur) if compare == "qoq" else f"{int(cur[:4]) - 1}{cur[4:]}"
    now, then = _need(qs, cur, "for the comparison"), _need(qs, prior, "for the comparison")

    lines = {}
    for key, name, kind, formula in LINES:
        if kind == STOCK:
            a, b = formula(now), formula(then)
        else:
            a, b = single_quarter(qs, cur, formula), single_quarter(qs, prior, formula)
        lines[key] = Line(key, name, kind, a, b)

    revenue = lines["nii"].prior + lines["nonint_income"].prior
    floors = {STOCK: abs(then["ASSET"]) * balance_floor / 100, FLOW: abs(revenue) * income_floor / 100}
    for ln in lines.values():
        big_pct = ln.pct is None or abs(ln.pct) >= pct
        ln.material = ln.change != 0 and big_pct and abs(ln.change) >= floors[ln.kind]

    for key, parts in BRIDGES.items():
        bridge = [(lines[p].label, sign * lines[p].change) for p, sign in parts]
        bridge.append((OTHER[key], lines[key].change - sum(v for _, v in bridge)))
        lines[key].bridge = bridge

    checks = []
    for date in (prior, cur):
        r = qs[date]
        gap = r["ASSET"] - r["LIAB"] - r["EQTOT"]
        # Reported in thousands, so allow for rounding.
        checks.append((f"{label(date)}: assets = liabilities + equity", abs(gap) <= 2,
                       "balances" if abs(gap) <= 2 else f"out by {money(gap)}"))
        parts = r["CHBAL"] + r["SC"] + r["LNLSNET"]
        checks.append((f"{label(date)}: cash, securities and loans fit within total assets",
                       parts <= r["ASSET"], f"{money(parts)} of {money(r['ASSET'])}"))

    return {"name": data["name"], "cert": data["cert"], "current": label(cur), "prior": label(prior),
            "compare": compare, "lines": lines, "checks": checks,
            "thresholds": {"pct": pct, "balance_floor": balance_floor, "income_floor": income_floor,
                           "balance_amount": floors[STOCK], "income_amount": floors[FLOW]},
            "source": data["source"], "sha256": data["sha256"], "retrieved": data["retrieved"]}


def money(thousands: float) -> str:
    """Thousands of dollars to '$1,234.5m'. Magnitude only; words or a sign carry direction."""
    return f"${abs(thousands) / 1000:,.1f}m"


def signed(thousands: float) -> str:
    return ("+" if thousands > 0 else "-" if thousands < 0 else "") + money(thousands)


def percent(p) -> str:
    return "n/m" if p is None else f"{abs(p):.1f}%"
