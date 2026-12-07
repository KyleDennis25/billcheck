"""Download the CMS files into data/raw/.

Run: uv run python scripts/download_data.py --accept-ama-license
"""
import argparse
import sys
import urllib.request
import zipfile
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
BASE = "https://www.cms.gov"

PTP_PAGE = "https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-procedure-procedure-ptp-edits"
MUE_PAGE = "https://www.cms.gov/medicare/coding-billing/national-correct-coding-initiative-ncci-edits/medicare-ncci-medically-unlikely-edit-mue-archive"
ADDENDUM_B_PAGE = "https://www.cms.gov/medicare/payment/prospective-payment-systems/hospital-outpatient-pps/quarterly-addenda-updates/october-2026-addendum-b"

# (file name, path on cms.gov, needs AMA license, page for manual download)
# Q4 2026 rules. CMS spells the first hospital file "2026-q4" and the others "2026q4".
FILES = [
    ("ptp_hospital_f1.zip", "/files/zip/medicare-ncci-2026-q4-hospital-ptp-edits-ccioph-v323r0-f1.zip", True, PTP_PAGE),
    ("ptp_hospital_f2.zip", "/files/zip/medicare-ncci-2026q4-hospital-ptp-edits-ccioph-v323r0-f2.zip", True, PTP_PAGE),
    ("ptp_hospital_f3.zip", "/files/zip/medicare-ncci-2026q4-hospital-ptp-edits-ccioph-v323r0-f3.zip", True, PTP_PAGE),
    ("ptp_hospital_f4.zip", "/files/zip/medicare-ncci-2026q4-hospital-ptp-edits-ccioph-v323r0-f4.zip", True, PTP_PAGE),
    ("mue_facility_outpatient.zip", "/files/zip/medicare-ncci-2026-q4-facility-outpatient-hospital-services-mue-table.zip", False, MUE_PAGE),
    ("opps_addendum_b.zip", "/files/zip/October-2026-OPPS-Addendum-B.zip", True, ADDENDUM_B_PAGE),
    # TODO: add the clinical lab fee schedule (ER labs are priced there, not in Addendum B)
]


def download(name, path, page):
    dest = RAW / name
    if dest.exists():
        print(f"skip   {name} (already downloaded)")
        return True
    request = urllib.request.Request(BASE + path, headers={"User-Agent": "billcheck-student-project"})
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
    except Exception as e:
        print(f"FAILED {name}: {e}\n       download it from {page} and save it as {dest}")
        return False
    # real zip files start with "PK"; anything else is probably a license web page
    if not data.startswith(b"PK"):
        print(f"FAILED {name}: CMS sent a web page, not a zip\n       download it from {page} and save it as {dest}")
        return False
    dest.write_bytes(data)
    print(f"ok     {name} ({len(data) / 1e6:.1f} MB)")
    return True


def unzip(name):
    out = RAW / name.removesuffix(".zip")
    if not out.exists():
        with zipfile.ZipFile(RAW / name) as z:
            z.extractall(out)
    print(f"       {out.name}/: {', '.join(sorted(p.name for p in out.rglob('*') if p.is_file()))}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--accept-ama-license", action="store_true",
                        help="confirms you accepted the AMA/CPT license on the CMS site")
    args = parser.parse_args()

    RAW.mkdir(parents=True, exist_ok=True)
    failed = 0
    for name, path, needs_license, page in FILES:
        if needs_license and not args.accept_ama_license:
            print(f"SKIP   {name}: accept the AMA license at {page}, then rerun with --accept-ama-license")
            failed += 1
        elif download(name, path, page):
            try:
                unzip(name)
            except zipfile.BadZipFile:
                (RAW / name).unlink()
                print(f"FAILED {name}: not a valid zip, deleted. Download it from {page}")
                failed += 1
        else:
            failed += 1
    print(f"\n{len(FILES) - failed} of {len(FILES)} files ready in {RAW}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
