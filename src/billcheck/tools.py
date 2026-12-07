"""The four rule checks. Only these functions can create flags."""
import os
from collections import defaultdict
from pathlib import Path

import duckdb

from .schemas import Flag, LineItem, ToolResult

DATA = Path(os.environ.get("BILLCHECK_DATA", "data"))
PRICE_MULTIPLE = 3.0  # flag a price when the charge is more than this many times the Medicare rate

# Modifiers that show a service was separate, so NCCI allows a pair with indicator 1
NCCI_MODIFIERS = {"24", "25", "27", "57", "58", "59", "78", "79", "91", "XE", "XP", "XS", "XU", "GG", "GH",
                  "LT", "RT", "LC", "LD", "RC", "LM", "RI", "E1", "E2", "E3", "E4",
                  *(f"F{i}" for i in range(1, 10)), *(f"T{i}" for i in range(1, 10))}
# Modifiers that explain a repeated code on the same day
REPEAT_MODIFIERS = {"76", "77", "91", "59", "XE", "XP", "XS", "XU", "LT", "RT", "50", "58", "78", "79"}

_con = duckdb.connect()
for _name, _file in [("ptp", "ptp"), ("mue", "mue"), ("opps", "opps_rates")]:
    _con.execute(f"CREATE VIEW {_name} AS SELECT * FROM read_parquet('{DATA / _file}.parquet')")


def _query(sql, params):
    return _con.cursor().execute(sql, params).fetchall()


def _marks(values):
    return ",".join("?" * len(values))


def _mods(item):
    return {m.upper() for m in item.modifiers}


def _flag_id(kind, lines):
    return kind + "-" + "-".join(f"L{n}" for n in lines)


def find_duplicates(items: list[LineItem]) -> ToolResult:
    """Same code billed more than once on the same date."""
    groups = defaultdict(list)
    for item in items:
        groups[(item.date, item.code)].append(item)

    flags, cleared = [], []
    for (date, code), group in groups.items():
        if len(group) < 2:
            continue
        mod_sets = {frozenset(_mods(i)) for i in group}
        if len(mod_sets) > 1 or any(_mods(i) & REPEAT_MODIFIERS for i in group):
            cleared.append(f"{code} appears {len(group)} times on {date}, but modifiers show separate services")
            continue
        extra = group[1:]
        name = group[0].description or code
        flags.append(Flag(
            id=_flag_id("duplicate", [i.line for i in group]),
            kind="duplicate",
            lines=[i.line for i in group],
            codes=[code],
            date=date,
            explanation=f"{code} is billed {len(group)} times on {date} with the same modifiers. "
                        "That is only correct if the service really happened more than once.",
            evidence={"source": "the bill itself", "times_billed": len(group)},
            confidence="high",
            amount_at_issue=round(sum(i.charge for i in extra), 2),
            ask_patient=f"Did you receive {name} ({code}) more than once on {date}?",
        ))
    return ToolResult(flags=flags, cleared=cleared)


def check_bundling(items: list[LineItem]) -> ToolResult:
    """Pairs of codes on the same date that NCCI says should not be billed separately."""
    by_date = defaultdict(list)
    for item in items:
        by_date[item.date].append(item)

    flags, cleared = [], []
    for date, group in by_date.items():
        codes = sorted({i.code for i in group})
        if len(codes) < 2:
            continue
        rows = _query(f"SELECT column1, column2, modifier_indicator FROM ptp "
                      f"WHERE column1 IN ({_marks(codes)}) AND column2 IN ({_marks(codes)})", codes + codes)
        for col1, col2, indicator in rows:
            main = next(i for i in group if i.code == col1)
            for bundled in (i for i in group if i.code == col2):
                found = _mods(bundled) & NCCI_MODIFIERS
                if indicator == 1 and found:
                    cleared.append(f"{col2} with {col1} on {date}: modifier {', '.join(sorted(found))} allows the pair")
                    continue
                if indicator == 0:
                    why = "No modifier can make this pair billable together."
                else:
                    why = "It is only allowed with an appropriate modifier, and this line has none."
                flags.append(Flag(
                    id=_flag_id("bundling", [main.line, bundled.line]),
                    kind="bundling",
                    lines=[main.line, bundled.line],
                    codes=[col1, col2],
                    date=date,
                    explanation=f"{col2} is normally included in the payment for {col1} on the same day. {why} "
                                "This breaks Medicare's coding rule (NCCI), which many insurers also follow.",
                    evidence={"source": "NCCI procedure-to-procedure edits, hospital, Q4 2026",
                              "column1": col1, "column2": col2, "modifier_indicator": indicator},
                    confidence="high" if indicator == 0 else "medium",
                    amount_at_issue=bundled.charge,
                ))
    return ToolResult(flags=flags, cleared=cleared)


def check_units(items: list[LineItem]) -> ToolResult:
    """Units above the NCCI medically unlikely edit (MUE) limit for a code."""
    codes = sorted({i.code for i in items})
    limits = {code: (mue, adj) for code, mue, adj in
              _query(f"SELECT code, mue, adjudication FROM mue WHERE code IN ({_marks(codes)})", codes)}

    flags, cleared = [], []
    groups = defaultdict(list)
    for item in items:
        if item.code in limits and limits[item.code][0] > 0:
            # adjudication 1 is a per-line limit; 2 and 3 are per-day limits
            key = (item.date, item.code, item.line if limits[item.code][1] == 1 else None)
            groups[key].append(item)

    for (date, code, _), group in groups.items():
        mue, adj = limits[code]
        units = sum(i.units for i in group)
        if units <= mue:
            continue
        charge = sum(i.charge for i in group)
        flags.append(Flag(
            id=_flag_id("units", [i.line for i in group]),
            kind="units",
            lines=[i.line for i in group],
            codes=[code],
            date=date,
            explanation=f"{code} is billed for {units} units on {date}, but Medicare's limit is {mue} "
                        f"{'per line' if adj == 1 else 'per day'}. This breaks Medicare's unit limit, "
                        "which many insurers also follow.",
            evidence={"source": "NCCI medically unlikely edits, outpatient hospital, Q4 2026",
                      "mue": mue, "billed_units": units, "adjudication": adj},
            confidence="high" if adj == 2 else "medium",
            amount_at_issue=round(charge * (units - mue) / units, 2),
        ))
    return ToolResult(flags=flags, cleared=cleared)


def lookup_medicare_rate(items: list[LineItem], multiple: float = PRICE_MULTIPLE) -> ToolResult:
    """Charges far above the Medicare outpatient rate. A price comparison, not a coding error."""
    codes = sorted({i.code for i in items})
    rates = {code: (status, apc, rate) for code, status, apc, rate in
             _query(f"SELECT code, status, apc, payment_rate FROM opps WHERE code IN ({_marks(codes)})", codes)}

    flags, cleared = [], []
    for item in items:
        status, apc, rate = rates.get(item.code, (None, None, None))
        if rate is None:
            cleared.append(f"{item.code}: no Medicare outpatient rate to compare (status {status or 'not listed'})")
            continue
        per_unit = item.charge / max(item.units, 1)
        if per_unit <= multiple * rate:
            continue
        flags.append(Flag(
            id=_flag_id("price", [item.line]),
            kind="price",
            lines=[item.line],
            codes=[item.code],
            date=item.date,
            explanation=f"Price comparison, not a coding error: {item.code} is charged at ${per_unit:,.2f} per unit, "
                        f"{per_unit / rate:.1f} times the national Medicare outpatient rate of ${rate:,.2f}. "
                        "Hospitals often charge more than Medicare pays, so this is a reason to ask for a lower price.",
            evidence={"source": "Medicare OPPS Addendum B, October 2026", "medicare_rate": rate,
                      "status": status, "apc": apc, "charge_per_unit": round(per_unit, 2)},
            confidence="low",
            amount_at_issue=round(item.charge - rate * item.units, 2),
        ))
    return ToolResult(flags=flags, cleared=cleared)
