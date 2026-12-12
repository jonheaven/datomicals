"""Generate ../vectors/*.json from the reference code.

    pip install cbor2 coincurve
    python gen_vectors.py          # writes the files
    python check_vectors.py        # recomputes and compares

Keys and test ids are derived from fixed labels with sha256 so every run is the same.
They are test values, not mainnet keys or atomicals.
"""
import hashlib
import json
import os

import cbor2
import coincurve

import cases
import cbor_strict
import datomicals as d

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "vectors")


def h(b: bytes) -> str:
    return b.hex()


def test_key(label: str):
    priv = coincurve.PrivateKey(hashlib.sha256(label.encode()).digest())
    return priv, priv.public_key.format(compressed=True)


def cbor(obj) -> bytes:
    return cbor2.dumps(obj, canonical=True)


def envelope_vectors():
    _, pub = test_key("datomicals vector key 1")
    big_text = ("such wow " * 140).strip()  # 1259 bytes of text, spans three chunks
    payloads = [
        ("nft realm mint", "nft", {"args": {"request_realm": "suchwow", "bitworkc": "0000", "nonce": 1, "time": 1764500000}}),
        ("dft deploy (DARC-20)", "dft", {"args": {"request_ticker": "wow", "mint_amount": 100_000_000, "mint_height": 0,
                                                  "max_mints": 21_000, "mint_bitworkc": "1234", "bitworkc": "8888", "nonce": 7, "time": 1764500000},
                                         "meta": {"name": "Wow", "description": "test ticker"}}),
        ("dmt mint", "dmt", {"args": {"mint_ticker": "wow", "nonce": 3, "time": 1764500000}}),
        ("mod update", "mod", {"links": {"web": "https://example.org"}}),
        ("custom colour z", "z", {cases.A: {"0": 250_000, "1": 750_000}}),
        ("nft with a large text field", "nft", {"args": {"nonce": 9, "time": 1764500000}, "text": big_text}),
    ]
    out = []
    for name, op, obj in payloads:
        payload = cbor(obj)
        chunks = d.chunk_payload(payload, [d.MAX_SCRIPT_ELEMENT_SIZE] * 8)
        pushes = d.envelope_pushes(op, chunks)
        redeem = d.build_committed_redeem(pub, pushes)
        sig_len = 72  # DER + sighash byte, worst case with low S
        script_sig_len = sum(len(d.push(p)) for p in pushes) + 1 + sig_len + len(d.push(redeem))
        out.append({
            "name": name, "op": op, "pubkey": h(pub),
            "payload_cbor": h(payload), "payload_len": len(payload),
            "pushes_hex": [h(p) for p in pushes],
            "redeem_hex": h(redeem), "redeem_len": len(redeem),
            "p2sh_hash160": h(d.hash160(redeem)),
            "p2sh_script": h(d.p2sh_script(redeem)),
            "address_mainnet": d.p2sh_address(redeem, d.P2SH_VERSION_MAINNET),
            "address_testnet": d.p2sh_address(redeem, d.P2SH_VERSION_TESTNET),
            "script_sig_len_max": script_sig_len,
            "standard": script_sig_len <= d.MAX_STANDARD_SCRIPTSIG,
        })
    # Doginals committed-envelope vectors (committed-envelope.vectors.json):
    # the same builder must reproduce them byte for byte.
    doginals = []
    for pk, pushes_hex in [
        ("021111111111111111111111111111111111111111111111111111111111111111",
         ["6f7264", "01", "746578742f706c61696e3b636861727365743d7574662d38", "", "7361746f7368692e646f6765"]),
        ("021111111111111111111111111111111111111111111111111111111111111111",
         ["6f7264", "01", "6170706c69636174696f6e2f6a736f6e", "",
          "7b2270223a22646e73222c226f70223a22726567222c226e616d65223a227361746f7368692e646f6765222c22626974776f726b63223a2230303030227d"]),
    ]:
        redeem = d.build_committed_redeem(bytes.fromhex(pk), [bytes.fromhex(x) for x in pushes_hex])
        doginals.append({"pubkey": pk, "pushes_hex": pushes_hex, "redeem_hex": h(redeem), "p2sh_hash160": h(d.hash160(redeem))})
    # Parsing: scriptSig = pushes, sig, redeem. The parser does not check the signature
    # (script execution in a valid block did), so a fixed placeholder is used here.
    sig = bytes.fromhex("30" + "44" + "02" + "20" + "11" * 32 + "02" + "20" + "22" * 32) + b"\x01"
    v = out[0]
    pushes = [bytes.fromhex(x) for x in v["pushes_hex"]]
    redeem = bytes.fromhex(v["redeem_hex"])
    good = b"".join(d.push(p) for p in pushes) + d.push(sig) + d.push(redeem)
    p2sh = d.p2sh_script(redeem)
    swapped = list(pushes)
    swapped[2] = cbor({"args": {"request_realm": "muchwow", "bitworkc": "0000", "nonce": 1, "time": 1764500000}})
    classic = bytes([33]) + pub + bytes([0xAD]) + bytes([0x75] * len(pushes)) + bytes([0x51])  # OP_DROP lock
    parse_cases = [
        ("bound envelope, P2SH prevout", good, p2sh),
        ("prevout is not P2SH of the redeem", good, bytes.fromhex("76a914" + "00" * 20 + "88ac")),
        ("payload changed after the commit", b"".join(d.push(p) for p in swapped) + d.push(sig) + d.push(redeem), p2sh),
        ("unbound OP_DROP lock is ignored", b"".join(d.push(p) for p in pushes) + d.push(sig) + d.push(classic), d.p2sh_script(classic)),
        ("Doginals ord envelope is not an atom envelope",
         b"".join(d.push(bytes.fromhex(x)) for x in doginals[0]["pushes_hex"]) + d.push(sig) + d.push(bytes.fromhex(doginals[0]["redeem_hex"])),
         d.p2sh_script(bytes.fromhex(doginals[0]["redeem_hex"]))),
        ("non-minimal push", bytes([0x4C, 4]) + b"atom" + good[5:], p2sh),
    ]
    parsed = []
    for name, ss, prev in parse_cases:
        env = d.parse_envelope_scriptsig(ss, prev)
        parsed.append({"name": name, "script_sig": h(ss), "prevout_script": h(prev),
                       "result": None if env is None else {"op": env.op, "chunks_hex": [h(c) for c in env.chunks]}})
    return {"spec": "datomicals envelope", "builds": out, "doginals_committed_envelope": doginals, "parse": parsed}


def id_vectors():
    commit_display = "4b4a7d3d6e1f0c2b9a8877665544332211ffeeddccbbaa009988776655443322"
    internal = d.txid_internal(commit_display)
    ids = []
    for vout in (0, 1, 100000):
        raw = d.atomical_id_bytes(internal, vout)
        ids.append({"commit_txid": commit_display, "vout": vout, "id36": h(raw), "compact": d.compact_id(raw)})
    bad = [commit_display + "i100001", commit_display.upper() + "i0", commit_display + "i01",
           commit_display + "i-1", commit_display[:-2] + "i0", commit_display + "i", commit_display + "i0\n",
           # spec 1.1.1 Appendix A, A29: upstream's int() reads these; here they are not compact ids
           commit_display + "i+1", commit_display + "i 1", commit_display + "i1_0", commit_display[:63] + "Ai0"]
    return {"spec": "datomicals ids", "ids": ids,
            "invalid_compact": [{"compact": b, "valid": d.parse_compact_id(b) is not None} for b in bad]}


def bitwork_vectors():
    txid = cases.BITWORK_TXID
    rules = []
    for r in cases.BITWORK_RULES:
        p = d.parse_bitwork(r)
        e = {"rule": r, "valid": p is not None}
        if p:
            e["matches"] = d.bitwork_matches(txid, r)
            e["expected_tries"] = d.bitwork_expected_tries(r)
        rules.append(e)
    perp = []
    for c in cases.PERPETUAL + [dict(vec="0000", mints=0, max_mints=10_000, inc=1, start=64)]:
        exp = d.perpetual_expected_bitwork(c["vec"], c["mints"], c["max_mints"], c["inc"], c["start"])
        ok, which = d.perpetual_txid_ok(txid, c["vec"], c["mints"], c["max_mints"], c["inc"], c["start"])
        perp.append(dict(c, expected=exp, next=d.perpetual_next_bitwork(c["vec"], exp), txid_ok=ok, matched=which))
    return {"spec": "datomicals bitwork", "txid": txid, "rules": rules, "perpetual": perp}


def payload_vectors():
    good = cbor({"args": {"request_ticker": "wow", "mint_amount": 100000}, "meta": {"name": "Wow"}})
    out = []
    for name, hx in cases.PAYLOADS:
        raw = good if hx is None else bytes.fromhex(hx)
        try:
            obj = d.decode_payload(raw)
            out.append({"name": name, "cbor": h(raw), "valid": True, "decoded": obj})
        except d.PayloadError as e:
            out.append({"name": name, "cbor": h(raw), "valid": False, "error": str(e).split(":")[0]})
    return {"spec": "datomicals payload", "cases": out}


def transfer_vectors():
    out = []
    for c in cases.TRANSFERS:
        inputs = {i: [d.HeldAtomical(a, k, u) for a, k, u in items] for i, items in c["inputs"].items()}
        outs = [d.TxOut(x["value"], bytes.fromhex(x["script"])) for x in c["outputs"]]
        extra = {}
        payload = c.get("payload")
        if "cbor_payload" in c:
            raw = cbor_strict.dumps(c["cbor_payload"])
            payload = d.decode_payload(raw)
            extra["payload_cbor"] = h(raw)
        r = d.transfer(inputs, outs, c.get("op"), payload)
        out.append({"name": c["name"], "upstream_equal": c["upstream"],
                    "inputs": {str(k): v for k, v in c["inputs"].items()}, "outputs": c["outputs"],
                    "op": c.get("op"), "payload": payload, **extra, "result": r.as_json()})
    return {"spec": "datomicals transfers", "ids": {"A": cases.A, "B": cases.B, "N1": cases.N1, "N2": cases.N2},
            "cases": out}


def mod_vectors():
    out = []
    for m in cases.MOD_HISTORIES:
        e = {"name": m["name"], "updates": m["updates"]}
        if m.get("cbor"):
            # JSON readers may not tell 1.0 from 1: these cases also carry each update as strict CBOR
            e["updates_cbor"] = [h(cbor_strict.dumps(u)) for u in m["updates"]]
        e["state"] = d.fold_state(m["updates"])
        out.append(e)
    return {"spec": "datomicals mod state",
            "note": "Each list is folded in order from the empty state; the first entry plays the part of init (spec §12.1).",
            "cases": out}


def name_vectors():
    fn = {"ticker": d.valid_ticker, "realm": d.valid_realm, "subname": d.valid_subname}
    names = [{"kind": k, "name": n, "valid": fn[k](n)} for k, n in cases.NAMES]
    rules = []
    for p, tests in cases.RULE_PATTERNS:
        ok = d.valid_rule_pattern(p)
        rules.append({"pattern": p, "valid": ok, "matches": {t: d.rule_matches(p, t) for t in tests} if ok else None})
    I1, I2, I3 = cases.N1, cases.N2, cases.N3
    status = []
    for name, cands, cur in [
        ("single claim inside the window", [(1000, 5, 0, I1)], 1029),
        ("single claim after the window", [(1000, 5, 0, I1)], 1030),
        ("earlier commit wins even if revealed later", [(1001, 0, 0, I2), (1000, 9, 0, I1)], 1100),
        ("same block: lower tx index wins", [(1000, 9, 0, I2), (1000, 3, 0, I1)], 1100),
    ]:
        st, lead = d.name_status(cands, cur)
        status.append({"name": name, "candidates": [list(c) for c in cands], "height": cur, "status": st, "leader": lead})
    sub = []
    for name, cands, cur in [
        ("paid, first, after name window", [(1000, 1, 0, I1, True)], 1030),
        ("paid, inside name window", [(1000, 1, 0, I1, True)], 1010),
        ("unpaid, waiting", [(1000, 1, 0, I1, False)], 1040),
        ("first expired unpaid, second paid", [(1000, 1, 0, I1, False), (1010, 1, 0, I2, True)], 1150),
        ("first unpaid in window, second paid", [(1000, 1, 0, I1, False), (1001, 1, 0, I2, True)], 1100),
        ("all expired unpaid", [(1000, 1, 0, I1, False), (1001, 1, 0, I3, False)], 1200),
    ]:
        st, lead = d.subname_status(cands, cur)
        sub.append({"name": name, "candidates": [list(c) for c in cands], "height": cur, "status": st, "leader": lead})
    return {"spec": "datomicals names", "constants": {"NAME_WINDOW": d.NAME_WINDOW, "SUBNAME_PAYMENT_WINDOW": d.SUBNAME_PAYMENT_WINDOW},
            "names": names, "rule_patterns": rules, "name_status": status, "subname_status": sub}


def payment_vectors():
    parent = d.parse_compact_id(cases.N1)
    out = []
    for kind, code in (("subrealm", d.PAYMENT_KIND_SUBREALM), ("dmitem", d.PAYMENT_KIND_DMITEM)):
        s = d.payment_marker_script(code, parent)
        out.append({"kind": kind, "for": cases.N1, "script": h(s), "len": len(s), "parsed": d.parse_payment_marker(s)[0]})
    bad = [
        ("Atomicals BTC marker (ASCII atom)", bytes.fromhex("6a0461746f6d0170") + d.push(parent)),
        ("unknown version", bytes([0x6A, 39, 0xD3, 0x02, 0x70]) + parent),
        ("unknown kind", bytes([0x6A, 39, 0xD3, 0x01, 0x71]) + parent),
        ("Dunes code 0xD0", bytes([0x6A, 39, 0xD0, 0x01, 0x70]) + parent),
    ]
    return {"spec": "datomicals payment marker", "markers": out,
            "not_markers": [{"name": n, "script": h(s), "parsed": d.parse_payment_marker(s)} for n, s in bad],
            "note": "Every marker is also a Dogetag (any non-empty OP_RETURN). Classification there is unchanged."}


def fingerprint_vectors():
    prev = None
    blocks = []
    for n in range(3):
        bh = d.sha256d(f"test block {n}".encode())
        txids = [d.sha256d(f"test tx {n}.{i}".encode()) for i in range(n)]
        fp = d.block_fingerprint(bh, prev, txids)
        blocks.append({"block_hash": d.txid_hex(bh), "prev_fingerprint": None if prev is None else h(prev),
                       "op_txids": [d.txid_hex(t) for t in txids], "fingerprint": h(fp)})
        prev = fp
    return {"spec": "datomicals block fingerprint", "note": "hashes are internal byte order inside the hash. block_hash and op_txids are shown in display order; prev_fingerprint and fingerprint are the hash bytes as computed (internal order), as ledger.json and the /block API show them", "blocks": blocks}


def dmitem_vectors():
    root, _ = cases.dmitem_tree()
    out = []
    for c in cases.dmitem_cases():
        res = d.verify_dmitem(c["root"], c["name"], c["bitworkc"], c["bitworkr"], c["main"], c["main_bytes"], c["proof"])
        out.append({"label": c["label"], "request_dmitem": c["name"], "bitworkc": c["bitworkc"], "bitworkr": c["bitworkr"],
                    "main": c["main"], "main_bytes": h(c["main_bytes"]), "main_hash": h(d.sha256d(c["main_bytes"])),
                    "proof": c["proof"], "valid": res is not None, "committed_bitwork": list(res) if res else None})
    leaves = [{"name": n, "bitworkc": cc or "any", "bitworkr": r or "any",
               "leaf_string": f"{n}:{cc or 'any'}:{r or 'any'}:image.png:{h(d.sha256d(b))}",
               "leaf": h(d.dmitem_leaf(n, cc, r, "image.png", b))} for n, cc, r, b in cases.DMITEMS]
    return {"spec": "datomicals container items", "merkle_root": root, "leaves": leaves, "claims": out}


def build():
    return {
        "envelope.json": envelope_vectors(),
        "ids.json": id_vectors(),
        "bitwork.json": bitwork_vectors(),
        "payload.json": payload_vectors(),
        "transfers.json": transfer_vectors(),
        "mod.json": mod_vectors(),
        "names.json": name_vectors(),
        "payment-marker.json": payment_vectors(),
        "fingerprint.json": fingerprint_vectors(),
        "dmitems.json": dmitem_vectors(),
    }


def dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, obj in build().items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(dump(obj))
        print("wrote", name)
