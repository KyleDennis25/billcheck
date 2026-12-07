"""Turn the raw CMS files in data/raw/ into small Parquet tables in data/.

Run: uv run python scripts/build_data.py
"""
import csv
import glob
import re
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"

CODE = re.compile(r"^[0-9A-Z]{5}$")


def build_ptp():
    """Active hospital PTP pairs. A deletion date of '*' means the pair is still active."""
    rows = []
    for path in sorted(glob.glob(str(RAW / "ptp_hospital_f*" / "*.txt"))):
        with open(path, encoding="latin-1") as f:
            for line in f:
                p = line.rstrip("\r\n").split("\t")
                if len(p) < 6 or not CODE.match(p[0]) or not CODE.match(p[1]):
                    continue  # header and note lines
                if p[4] == "*":
                    rows.append((p[0], p[1], p[3], int(p[5])))
    table = pa.table({
        "column1": [r[0] for r in rows],
        "column2": [r[1] for r in rows],
        "effective": [r[2] for r in rows],
        "modifier_indicator": [r[3] for r in rows],  # 0 = never allowed together, 1 = allowed with a modifier
    })
    pq.write_table(table, OUT / "ptp.parquet", compression="zstd")
    return table.num_rows


def build_mue():
    """Max units per code. Adjudication 1 = per claim line, 2 and 3 = per day."""
    path = glob.glob(str(RAW / "mue_facility_outpatient" / "*.csv"))[0]
    with open(path, encoding="latin-1", newline="") as f:
        rows = [r for r in csv.reader(f) if len(r) >= 3 and CODE.match(r[0])]
    table = pa.table({
        "code": [r[0] for r in rows],
        "mue": [int(r[1]) for r in rows],
        "adjudication": [int(r[2][0]) for r in rows],
    })
    pq.write_table(table, OUT / "mue.parquet", compression="zstd")
    return table.num_rows


def build_opps():
    """OPPS payment rates. Codes without a rate (for example labs, status Q4) are kept with a blank rate."""
    path = glob.glob(str(RAW / "opps_addendum_b" / "508*.txt"))[0]
    rows = []
    with open(path, encoding="latin-1") as f:
        for line in f:
            p = line.rstrip("\r\n").split("\t")
            if len(p) < 6 or not CODE.match(p[0]):
                continue
            rate = p[5].replace("$", "").replace(",", "").replace('"', "").strip()
            rows.append((p[0], p[2], p[3], float(rate) if rate else None))
    table = pa.table({
        "code": [r[0] for r in rows],
        "status": [r[1] for r in rows],
        "apc": [r[2] for r in rows],
        "payment_rate": pa.array([r[3] for r in rows], type=pa.float64()),
    })
    pq.write_table(table, OUT / "opps_rates.parquet", compression="zstd")
    return table.num_rows


if __name__ == "__main__":
    for name, build in [("ptp", build_ptp), ("mue", build_mue), ("opps_rates", build_opps)]:
        n = build()
        size = (OUT / f"{name}.parquet").stat().st_size / 1e6
        print(f"{name}.parquet: {n:,} rows, {size:.1f} MB")
