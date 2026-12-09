"""Generate synthetic hospital bills with known answers for the eval.

Run: uv run python scripts/generate_bills.py
Output: eval/bills.json

Planted errors are chosen from the CMS tables in data/, not by calling the rule tools in
src/billcheck/tools.py, so the benchmark does not just grade the tools against themselves.
"""
import json
import random
from pathlib import Path

import pyarrow.parquet as pq

from billcheck.schemas import LineItem

ROOT = Path(__file__).resolve().parent.parent
SEED = 7

# Our own short descriptions for common ER and outpatient codes (not AMA text).
POOL = {
    "99281": "ER visit, level 1", "99282": "ER visit, level 2", "99283": "ER visit, level 3",
    "99284": "ER visit, level 4", "99285": "ER visit, level 5", "99291": "Critical care, first hour",
    "70450": "CT head, no contrast", "70470": "CT head, with and without contrast",
    "71045": "Chest x-ray, 1 view", "71046": "Chest x-ray, 2 views",
    "71250": "CT chest, no contrast", "71260": "CT chest, with contrast",
    "72125": "CT neck spine, no contrast", "72128": "CT mid-back spine, no contrast",
    "73030": "Shoulder x-ray", "73560": "Knee x-ray, 1-2 views", "73562": "Knee x-ray, 3 views",
    "73610": "Ankle x-ray, 3 views", "74176": "CT abdomen and pelvis, no contrast",
    "74177": "CT abdomen and pelvis, with contrast", "76700": "Abdominal ultrasound, complete",
    "76705": "Abdominal ultrasound, limited", "93005": "ECG tracing", "93010": "ECG reading",
    "93306": "Heart ultrasound, complete", "80048": "Basic metabolic panel",
    "80053": "Comprehensive metabolic panel", "85025": "Complete blood count",
    "85610": "Prothrombin time", "81001": "Urinalysis with microscopy", "36415": "Blood draw",
    "36410": "Blood draw by skilled nurse", "84484": "Troponin test", "83735": "Magnesium test",
    "12001": "Wound repair, up to 2.5 cm", "12002": "Wound repair, 2.6 to 7.5 cm",
    "12011": "Face wound repair, up to 2.5 cm", "29125": "Short arm splint", "29515": "Short leg splint",
    "96360": "IV hydration, first hour", "96365": "IV infusion, first hour", "96372": "Injection",
    "96374": "IV push, single drug", "96375": "IV push, additional drug", "94640": "Nebulizer treatment",
    "90471": "Vaccine administration", "51701": "Bladder catheter",
}
EM = ["99281", "99282", "99283", "99284", "99285"]
# Typical charges for codes that have no Medicare rate in Addendum B
TYPICAL = {"93010": 45, "80048": 90, "80053": 120, "85025": 55, "85610": 40, "81001": 35, "36415": 25,
           "36410": 60, "84484": 110, "83735": 50}
HOSPITALS = ["Riverside Medical Center", "Lakeview Community Hospital", "St. Anselm Regional Hospital",
             "Northgate General", "Harborview Health", "Maple Grove Hospital"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

PAIR = {(r["column1"], r["column2"]): r["modifier_indicator"]
        for r in pq.read_table(ROOT / "data" / "ptp.parquet").to_pylist()
        if r["column1"] in POOL and r["column2"] in POOL}
MUE = {r["code"]: r["mue"] for r in pq.read_table(ROOT / "data" / "mue.parquet").to_pylist() if r["code"] in POOL}
RATE = {r["code"]: r["payment_rate"] for r in pq.read_table(ROOT / "data" / "opps_rates.parquet").to_pylist()
        if r["code"] in POOL and r["payment_rate"]}


# --- building blocks ---

def linked(a, b):
    return (a, b) in PAIR or (b, a) in PAIR


def compatible(code, rows):
    """True if the code is new to the bill and forms no NCCI pair with any code on it."""
    return all(code != r["code"] and not linked(code, r["code"]) for r in rows)


def unit_charge(rng, code, factor=None):
    if code in RATE:
        return RATE[code] * (factor or rng.uniform(1.2, 2.4))
    return TYPICAL[code] * rng.uniform(0.8, 1.3)


def make_row(rng, code, units=None, mods=None, charge=None, tags=()):
    if units is None:
        units = rng.choice([1, 1, 1, 2]) if MUE[code] >= 2 and code not in EM else 1
    return {"code": code, "units": units, "mods": list(mods or []), "date": None, "tags": set(tags),
            "charge": round(charge if charge is not None else unit_charge(rng, code) * units, 2)}


def base_rows(rng):
    rows = [make_row(rng, rng.choice(EM))]
    target = rng.randint(3, 6)
    others = sorted(c for c in POOL if c not in EM)
    rng.shuffle(others)
    for code in others:
        if len(rows) >= target:
            break
        if compatible(code, rows):
            rows.append(make_row(rng, code))
    return rows


def pairs_with(indicator, rows):
    """Pairs of new codes with this modifier indicator that fit on the bill without other pairs."""
    return sorted(p for p, ind in PAIR.items() if ind == indicator and compatible(p[0], rows)
                  and compatible(p[1], rows) and p[0] not in EM and p[1] not in EM)


# --- planted errors: each adds rows and returns the answer label, or None if it does not fit ---

def add_duplicate(rng, rows):
    choices = [i for i, r in enumerate(rows)
               if r["code"] not in EM and MUE[r["code"]] >= 2 and r["units"] == 1 and not r["tags"]]
    if not choices:
        return None
    i = rng.choice(choices)
    rows[i]["tags"].add("dup")
    rows.insert(i + 1, {**rows[i], "mods": [], "tags": {"dup"}})
    return {"kind": "duplicate", "codes": [rows[i]["code"]], "tag": "dup"}


def add_pair(indicator, kind="bundling"):
    def inject(rng, rows):
        options = pairs_with(indicator, rows)
        if not options:
            return None
        c1, c2 = rng.choice(options)
        rows += [make_row(rng, c1, 1, tags=["pair"]), make_row(rng, c2, 1, tags=["pair"])]
        return {"kind": kind, "codes": [c1, c2], "tag": "pair"}
    return inject


def add_units_over(rng, rows):
    options = sorted(c for c in POOL if c not in EM and compatible(c, rows))
    if not options:
        return None
    code = rng.choice(options)
    units = MUE[code] + rng.randint(1, 2)
    rows.append(make_row(rng, code, units, tags=["units"]))
    return {"kind": "units", "codes": [code], "tag": "units"}


def add_high_price(rng, rows):
    choices = [r for r in rows if r["code"] in RATE and r["units"] == 1 and not r["tags"]]
    if not choices:
        return None
    r = rng.choice(choices)
    r["charge"] = round(RATE[r["code"]] * rng.uniform(5, 9), 2)
    r["tags"].add("price")
    return {"kind": "price", "codes": [r["code"]], "tag": "price"}


PLANTED = {"duplicate": add_duplicate, "bundling_never": add_pair(0), "bundling_modifier_missing": add_pair(1),
           "units": add_units_over, "price": add_high_price}


# --- tricky clean bills: look wrong but are not ---

def tricky_modifier_bundle(rng, rows):
    options = pairs_with(1, rows)
    if not options:
        return False
    c1, c2 = rng.choice(options)
    rows += [make_row(rng, c1, 1), make_row(rng, c2, 1, [rng.choice(["59", "XU", "XS"])])]
    return True


def tricky_em_modifier(rng, rows):
    em = rows[0]["code"]
    options = sorted(c1 for (c1, c2), ind in PAIR.items()
                     if c2 == em and ind == 1 and c1 not in EM
                     and all(c1 != r["code"] and (r["code"] == em or not linked(c1, r["code"])) for r in rows))
    if not options:
        return False
    rows.append(make_row(rng, rng.choice(options), 1))
    rows[0]["mods"] = ["25"]
    return True


def tricky_repeat(rng, rows):
    choices = [i for i, r in enumerate(rows) if r["code"] not in EM and MUE[r["code"]] >= 2 and r["units"] == 1]
    if not choices:
        return False
    i = rng.choice(choices)
    rows.insert(i + 1, {**rows[i], "mods": ["76"], "tags": set()})
    return True


def tricky_units_at_limit(rng, rows):
    options = sorted(c for c in POOL if c not in EM and MUE[c] >= 2 and compatible(c, rows))
    if not options:
        return False
    code = rng.choice(options)
    rows.append(make_row(rng, code, MUE[code]))
    return True


def tricky_price_under(rng, rows):
    choices = [r for r in rows if r["code"] in RATE and r["units"] == 1]
    if not choices:
        return False
    r = rng.choice(choices)
    r["charge"] = round(RATE[r["code"]] * 2.9, 2)
    return True


def tricky_unrated_high(rng, rows):
    options = sorted(c for c in TYPICAL if compatible(c, rows))
    if not options:
        return False
    rows.append(make_row(rng, rng.choice(options), 1, charge=rng.uniform(400, 900)))
    return True


def tricky_two_dates(rng, rows):
    choices = [r for r in rows if r["code"] not in EM and MUE[r["code"]] >= 2]
    if not choices:
        return False
    r = rng.choice(choices)
    rows.append({**r, "mods": [], "tags": {"later"}})
    return True


def tricky_bilateral(rng, rows):
    if not compatible("73560", rows):
        return False
    charge = unit_charge(rng, "73560")
    rows += [make_row(rng, "73560", 1, ["LT"], charge), make_row(rng, "73560", 1, ["RT"], charge)]
    return True


TRICKY = {"modifier_bundle": tricky_modifier_bundle, "em_modifier_25": tricky_em_modifier,
          "repeat_modifier_76": tricky_repeat, "units_at_limit": tricky_units_at_limit,
          "price_just_under": tricky_price_under, "unrated_high_charge": tricky_unrated_high,
          "same_code_other_day": tricky_two_dates, "bilateral": tricky_bilateral}


# --- turning rows into a bill ---

def fmt_date(iso, style):
    y, m, d = iso.split("-")
    return {"us": f"{m}/{d}/{y}", "long": f"{MONTHS[int(m) - 1]} {int(d)}, {y}", "iso": iso}[style]


def render(rows, layout, hospital, account, style):
    total = sum(r["charge"] for r in rows)
    money = lambda x: f"${x:,.2f}"
    desc = lambda r: POOL[r["code"]]
    if layout == "columns":
        lines = [f"{hospital} - Itemized Statement", f"Account: {account}",
                 f"Date of service: {fmt_date(rows[0]['date'], style)}", ""]
        for r in rows:
            code = r["code"] + "".join(f"-{m}" for m in r["mods"])
            lines.append(f"{code:<12}{desc(r):<42}{r['units']:>3}  {money(r['charge'])}")
    elif layout == "table":
        lines = [f"{hospital} | Statement of charges | Account {account}",
                 "Date | CPT/HCPCS | Mod | Description | Qty | Amount"]
        for r in rows:
            lines.append(f"{fmt_date(r['date'], style)} | {r['code']} | {','.join(r['mods'])} | {desc(r)} | "
                         f"{r['units']} | {money(r['charge'])}")
    else:
        lines = [hospital, f"Patient account {account}", f"Service date: {fmt_date(rows[0]['date'], style)}", ""]
        for n, r in enumerate(rows, start=1):
            mod = f" (modifier {', '.join(r['mods'])})" if r["mods"] else ""
            lines.append(f"Line {n}: {r['code']}{mod} {desc(r)} - qty {r['units']} - charge {money(r['charge'])}")
    lines += ["", f"Total charges: {money(total)}", "Insurance adjustments: $0.00"]
    return "\n".join(lines)


def finish(rng, bill_id, category, rows, labels, answers_for=None, tricky=None):
    day = rng.randint(1, 28)
    month = rng.choice([10, 11, 12])
    for r in rows:
        if r["date"] is None:
            r["date"] = f"2026-{month:02d}-{day:02d}"
        if "later" in r["tags"]:
            r["date"] = f"2026-{month:02d}-{day + 1:02d}"
    multi_date = len({r["date"] for r in rows}) > 1
    layout = "table" if multi_date else rng.choice(["columns", "table", "narrative"])
    text = render(rows, layout, rng.choice(HOSPITALS), rng.randint(10000, 99999), rng.choice(["us", "long", "iso"]))
    items = [LineItem(line=n, date=r["date"], code=r["code"], description=POOL[r["code"]], units=r["units"],
                      modifiers=r["mods"], charge=r["charge"]).model_dump() for n, r in enumerate(rows, start=1)]
    out_labels, answers = [], {}
    for label in labels:
        lines = [n for n, r in enumerate(rows, start=1) if label["tag"] in r["tags"]]
        out_labels.append({"kind": label["kind"], "codes": label["codes"], "lines": lines})
        if label["kind"] == "duplicate":  # the patient says the service did not happen twice
            answers["duplicate-" + "-".join(f"L{n}" for n in lines)] = False
    return {"id": bill_id, "category": category, "tricky": tricky, "layout": layout, "text": text,
            "items": items, "labels": out_labels, "answers": answers}


def build(rng, bill_id, category, planted=(), tricky=None):
    """Make one bill. Starts over if a planted error or tricky feature does not fit the base bill."""
    for _ in range(200):
        rows = base_rows(rng)
        if tricky:
            if not TRICKY[tricky](rng, rows):
                continue
            return finish(rng, bill_id, category, rows, [], tricky=tricky)
        labels = [PLANTED[kind](rng, rows) for kind in planted]
        if all(labels):
            return finish(rng, bill_id, category, rows, labels)
    raise RuntimeError(f"could not build {bill_id}")


def main():
    rng = random.Random(SEED)
    bills = []
    for n in range(14):
        bills.append(build(rng, f"clean-{n + 1:02d}", "clean"))
    for n, kind in enumerate(list(TRICKY) * 2):
        bills.append(build(rng, f"tricky-{n + 1:02d}", "tricky", tricky=kind))
    for kind in PLANTED:
        for n in range(8):
            bills.append(build(rng, f"{kind}-{n + 1:02d}", "planted", planted=[kind]))
    combos = [rng.sample(list(PLANTED), rng.choice([2, 3])) for _ in range(10)]
    for n, kinds in enumerate(combos):
        bills.append(build(rng, f"combo-{n + 1:02d}", "planted", planted=kinds))

    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / "bills.json").write_text(json.dumps(bills, indent=1))
    print(f"{len(bills)} bills written to eval/bills.json")
    for category in ("clean", "tricky", "planted"):
        group = [b for b in bills if b["category"] == category]
        print(f"  {category}: {len(group)} bills, {sum(len(b['labels']) for b in group)} planted errors")


if __name__ == "__main__":
    main()
