"""Print a table of benchmark results: best time per case, and whether results match.

    python3 compare.py results/*.json

The first file that has a case is the reference for its fingerprint.
"""

import json
import sys

reports = [json.load(open(path)) for path in sys.argv[1:]]
cases = []
for report in reports:
    cases += [c for c in report["cases"] if c not in cases]

reference = {}
print(f"{'set-up':<14} {'machine':<8} {'wine':<22} " + " ".join(f"{c:>22}" for c in cases))
for report in reports:
    cells = []
    for case in cases:
        entry = report["cases"].get(case)
        if entry is None:
            cells.append("-")
        elif "error" in entry:
            cells.append("FAILED")
        else:
            finger = entry["fingerprint"]
            ref = reference.setdefault(case, finger)
            if finger == ref:
                tag = "same"
            elif finger["hashes"] == ref["hashes"]:
                tag = "same*"
            else:
                tag = f"DIFF {finger['mean_depth_A'] - ref['mean_depth_A']:+.2f}A"
            rep = "" if entry["repeatable"] else "!"
            cells.append(f"{entry['best']:7.1f}s {tag}{rep}")
    env = report["env"]
    print(
        f"{report['label']:<14} {env['machine']:<8} {str(env['wine'])[:22]:<22} "
        + " ".join(f"{c:>22}" for c in cells)
    )
print(
    "\nsame = identical output to the first set-up; DIFF = mean depth difference; "
    "! = repeats differ"
)
for report in reports:
    for case, entry in report["cases"].items():
        if "error" in entry:
            print(f"{report['label']} {case}: {entry['error'][:300]}")
