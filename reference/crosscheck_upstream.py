"""Compare this reference with the Atomicals reference indexer (atomicals-electrumx)
on every case marked upstream=True, with all Bitcoin upgrades treated as active.

Box-only developer check. It imports upstream code from a local clone and does not
copy it:

    git clone https://github.com/atomicals/atomicals-electrumx  (tested at 8df2374)
    pip install cbor2 krock32 "aiorpcX>=0.23,<0.24" attrs
    ATOMICALS_ELECTRUMX=/path/to/clone python crosscheck_upstream.py
"""
import os
import sys

try:
    import warnings
    warnings.filterwarnings("ignore")
    import merkletools  # noqa: F401  (pip install --no-deps merkletools==1.0.3; its sha3 import is optional)
except ImportError:
    sys.exit("merkletools is needed for the dmitem checks: pip install --no-deps merkletools==1.0.3")
sys.path.insert(0, os.environ.get("ATOMICALS_ELECTRUMX", "../../atomicals-electrumx"))

from electrumx.lib import atomicals_blueprint_builder as bb  # noqa: E402
from electrumx.lib import util_atomicals as ua  # noqa: E402

import cases  # noqa: E402
import cbor_strict  # noqa: E402
import datomicals as d  # noqa: E402


def _payload(case):
    """The case's payload; routing cases carry strict CBOR (decoded as an indexer would)."""
    if "cbor_payload" in case:
        return d.decode_payload(cbor_strict.dumps(case["cbor_payload"]))
    return case.get("payload")


class _Out:
    def __init__(self, value, script):
        self.value = value
        self.pk_script = script


class _Tx:
    def __init__(self, outs):
        self.outputs = outs


class _Log:
    def __getattr__(self, _):
        return lambda *a, **k: None


def upstream_transfer(case):
    kinds = {}
    spent = {}
    for idx, items in case["inputs"].items():
        spent[idx] = []
        for aid, kind, units in items:
            raw = d.parse_compact_id(aid)
            kinds[raw] = kind
            spent[idx].append({"atomical_id": raw, "data_value": {"sat_value": units, "atomical_value": units}})
    outs = [_Out(x["value"], bytes.fromhex(x["script"])) for x in case["outputs"]]
    op = case.get("op")
    ops = {"op": op, "input_index": 0, "payload": _payload(case) or {}} if op else {}
    b = bb.AtomicalsTransferBlueprintBuilder(_Log(), spent, ops, b"\x00" * 32, _Tx(outs),
                                             lambda i, c: {"type": kinds[i]}, True, True)
    res = {}
    sealed = []
    for oi, v in b.get_nft_output_blueprint().outputs.items():
        for raw in v["atomicals"]:
            if op == "sl":
                sealed.append(d.compact_id(raw))
            else:
                res.setdefault(oi, {})[d.compact_id(raw)] = 1
    for oi, v in b.get_ft_output_blueprint().outputs.items():
        for raw, info in v["atomicals"].items():
            if info.atomical_value > 0:
                res.setdefault(oi, {})[d.compact_id(raw)] = info.atomical_value
    return {str(k): dict(sorted(v.items())) for k, v in sorted(res.items())}, sorted(sealed)


def ours_transfer(case):
    inputs = {i: [d.HeldAtomical(a, k, u) for a, k, u in items] for i, items in case["inputs"].items()}
    outs = [d.TxOut(x["value"], bytes.fromhex(x["script"])) for x in case["outputs"]]
    r = d.transfer(inputs, outs, case.get("op"), _payload(case))
    return r.as_json()["outputs"], sorted(r.sealed)


def main():
    bad = 0
    n = 0
    for c in cases.TRANSFERS:
        if not c["upstream"]:
            continue
        n += 1
        u, ours = upstream_transfer(c), ours_transfer(c)
        if u != ours:
            bad += 1
            print("MISMATCH", c["name"], "\n  upstream", u, "\n  ours    ", ours)
    for m in cases.MOD_HISTORIES:
        n += 1
        hist = [{"tx_num": i, "data": __import__("copy").deepcopy(x)} for i, x in enumerate(m["updates"])]
        u = ua.calculate_latest_state_from_mod_history(hist)
        if u != d.fold_state(m["updates"]):
            bad += 1
            print("MISMATCH mod", m["name"], u, d.fold_state(m["updates"]))
    txid_raw = d.txid_internal(cases.BITWORK_TXID)
    for rule in cases.BITWORK_RULES:
        if rule == "0000\n" or rule == "0" * 64 + ".1":  # deviations A13/A14 (newline; upstream IndexError)
            continue
        n += 1
        vs, parts = ua.is_valid_bitwork_string(rule)
        uvalid = vs is not None
        umatch = uvalid and ua.is_proof_of_work_prefix_match(txid_raw, parts["prefix"], parts["ext"])
        ovalid = d.parse_bitwork(rule) is not None
        omatch = d.bitwork_matches(cases.BITWORK_TXID, rule)
        if (uvalid, bool(umatch)) != (ovalid, omatch):
            bad += 1
            print("MISMATCH bitwork", repr(rule), (uvalid, umatch), (ovalid, omatch))
    for p in cases.PERPETUAL:
        n += 1
        u = ua.calculate_expected_bitwork(p["vec"], p["mints"], p["max_mints"], p["inc"], p["start"])
        o = d.perpetual_expected_bitwork(p["vec"], p["mints"], p["max_mints"], p["inc"], p["start"])
        nu = ua.get_next_bitwork_full_str(p["vec"], len(u.split(".")[0]))
        no = d.perpetual_next_bitwork(p["vec"], o)
        if (u, nu) != (o, no):
            bad += 1
            print("MISMATCH perpetual", p, (u, nu), (o, no))
    fn = {"ticker": (ua.is_valid_ticker_string, d.valid_ticker), "realm": (ua.is_valid_realm_string_name, d.valid_realm),
          "subname": (ua.is_valid_subrealm_string_name, d.valid_subname)}
    for kind, name in cases.NAMES:
        if name.endswith("\n"):
            continue  # same trailing-newline deviation
        n += 1
        if bool(fn[kind][0](name)) != fn[kind][1](name):
            bad += 1
            print("MISMATCH name", kind, repr(name))
    for case in cases.dmitem_cases():
        n += 1
        u = ua.validate_merkle_proof_dmint(case["root"], case["name"], case["bitworkc"], case["bitworkr"],
                                           case["main"], d.sha256d(case["main_bytes"]).hex(), case["proof"])[0]
        o = d.verify_dmitem(case["root"], case["name"], case["bitworkc"], case["bitworkr"],
                            case["main"], case["main_bytes"], case["proof"]) is not None
        if u != o:
            bad += 1
            print("MISMATCH dmitem", case["label"], u, o)
    print(f"{n - bad}/{n} cases agree with atomicals-electrumx")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
