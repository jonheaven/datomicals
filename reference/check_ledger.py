"""Replay ../vectors/ledger.json through reference/ledger.py and compare every
expected snapshot. Exits 1 on any difference. Other implementations should do
the same with their own indexer and canonical snapshot."""
import json
import os
import sys

from ledger import Ledger


def main() -> int:
    path = os.path.join(os.path.dirname(__file__), "..", "vectors", "ledger.json")
    doc = json.load(open(path))
    bad = 0
    for sc in doc["scenarios"]:
        led = Ledger(sc["activation"])
        for n, st in enumerate(sc["steps"]):
            if st.get("rewind"):
                led.rewind()
            else:
                led.process_block(st["block"])
            if "expect" in st and json.loads(json.dumps(led.snapshot())) != st["expect"]:
                print(f"FAIL {sc['name']} step {n}: {st.get('note', '')}")
                bad += 1
        print(f"{'ok ' if not bad else '   '}{sc['name']}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
