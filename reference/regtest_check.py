"""Broadcast real Datomicals commit and reveal transactions on a throwaway Dogecoin Core
regtest node with standardness enforced, and record the results in
../vectors/regtest.json.

    DOGECOIND=/path/to/dogecoin-1.14.9/bin/dogecoind python regtest_check.py

It starts its own node in a fresh temporary datadir on ports 28444/28445, never
touches another node, and stops the node when done. Keys are derived from fixed
labels; txids change on every run because the wallet funds the commits.
"""
import base64
import hashlib
import json
import os
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.request

import cbor2
import coincurve

import datomicals as d

DOGECOIND = os.environ.get("DOGECOIND", "dogecoind")
RPC_PORT = 28445
P2P_PORT = 28444
FEE = 2_000_000  # 0.02 DOGE, above 1.14.9's 0.01 DOGE/kB recommended minimum for these sizes
COIN = 100_000_000


# ---- legacy transaction encoding -------------------------------------------------

def varint(n):
    if n < 0xFD:
        return bytes([n])
    if n <= 0xFFFF:
        return b"\xfd" + struct.pack("<H", n)
    return b"\xfe" + struct.pack("<I", n)


def ser_tx(version, ins, outs, locktime=0):
    b = struct.pack("<i", version) + varint(len(ins))
    for txid, vout, script_sig, seq in ins:
        b += d.txid_internal(txid) + struct.pack("<I", vout) + varint(len(script_sig)) + script_sig + struct.pack("<I", seq)
    b += varint(len(outs))
    for value, spk in outs:
        b += struct.pack("<q", value) + varint(len(spk)) + spk
    return b + struct.pack("<I", locktime)


def txid_of(raw):
    return d.txid_hex(d.sha256d(raw))


SIGHASH_ALL = 0x01
SIGHASH_ANYONECANPAY = 0x80


def legacy_sighash(version, ins, outs, n, script_code, hashtype):
    if hashtype & SIGHASH_ANYONECANPAY:
        tmp = [(ins[n][0], ins[n][1], script_code, ins[n][3])]
    else:
        tmp = [(t, v, script_code if i == n else b"", s) for i, (t, v, _, s) in enumerate(ins)]
    return d.sha256d(ser_tx(version, tmp, outs) + struct.pack("<I", hashtype))


def sign(priv, digest, hashtype):
    return priv.sign(digest, hasher=None) + bytes([hashtype])  # coincurve gives low-S DER


# ---- node ------------------------------------------------------------------------

class Node:
    def __init__(self):
        self.dir = tempfile.mkdtemp(prefix="datomicals-regtest-")
        self.auth = "Basic " + base64.b64encode(b"dt:dt-regtest-only").decode()
        self.proc = subprocess.Popen([
            DOGECOIND, "-regtest", f"-datadir={self.dir}", f"-port={P2P_PORT}", f"-rpcport={RPC_PORT}",
            "-rpcuser=dt", "-rpcpassword=dt-regtest-only", "-listen=0", "-server=1", "-txindex=1",
            "-acceptnonstdtxn=0", "-printtoconsole=0"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            try:
                self.rpc("getblockcount")
                return
            except Exception:
                time.sleep(0.5)
        raise RuntimeError("node did not start")

    def rpc(self, method, *params):
        req = urllib.request.Request(f"http://127.0.0.1:{RPC_PORT}/", json.dumps(
            {"jsonrpc": "1.0", "id": 1, "method": method, "params": list(params)}).encode(),
            {"Authorization": self.auth, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.loads(r.read())
        except urllib.error.HTTPError as e:
            res = json.loads(e.read())
        if res.get("error"):
            raise RPCError(res["error"]["message"])
        return res["result"]

    def stop(self):
        try:
            self.rpc("stop")
            self.proc.wait(timeout=60)
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


class RPCError(Exception):
    pass


# ---- helpers ---------------------------------------------------------------------

def key(label):
    priv = coincurve.PrivateKey(hashlib.sha256(label.encode()).digest())
    return priv, priv.public_key.format(compressed=True)


def fund(node, outputs, bitworkc=None, max_tries=20_000):
    """Build the commit from a wallet coin. outputs: [(value, scriptPubKey)].
    With bitworkc, vary nSequence on the wallet input and re-sign until the txid matches."""
    utxo = max(node.rpc("listunspent", 1), key=lambda u: u["amount"])
    change = node.rpc("getnewaddress")
    total_in = round(utxo["amount"] * COIN)
    change_spk = bytes.fromhex(node.rpc("validateaddress", change)["scriptPubKey"])
    outs = list(outputs) + [(total_in - sum(v for v, _ in outputs) - FEE, change_spk)]
    tries = 0
    for seq in range(0xFFFFFFFE, 0xFFFFFFFE - max_tries, -1):
        tries += 1
        raw = ser_tx(1, [(utxo["txid"], utxo["vout"], b"", seq)], outs)
        signed = node.rpc("signrawtransaction", raw.hex())["hex"]
        txid = txid_of(bytes.fromhex(signed))
        if bitworkc is None or d.bitwork_matches(txid, bitworkc):
            return signed, txid, tries
    raise RuntimeError("bitworkc not found")


def reveal(commit_txid, parts, out_spk, out_value, bitworkr=None, max_tries=200_000):
    """parts: [(vout, value, priv, pub, pushes)] with parts[0] the envelope input.
    Continuations sign ALL|ANYONECANPAY first; input 0 signs ALL and is re-signed while
    grinding bitworkr (its nSequence changes)."""
    outs = [(out_value, out_spk)]
    base = [(commit_txid, v, b"", 0xFFFFFFFF) for v, _, _, _, _ in parts]
    redeems = [d.build_committed_redeem(pub, pushes) for _, _, _, pub, pushes in parts]

    def script_sig(i, sig):
        return b"".join(d.push(p) for p in parts[i][4]) + d.push(sig) + d.push(redeems[i])

    sigs = {}
    for i in range(1, len(parts)):
        ht = SIGHASH_ALL | SIGHASH_ANYONECANPAY
        sigs[i] = sign(parts[i][2], legacy_sighash(1, base, outs, i, redeems[i], ht), ht)
    tries = 0
    for seq in range(0xFFFFFFFF, 0xFFFFFFFF - max_tries, -1):
        tries += 1
        ins = list(base)
        ins[0] = (commit_txid, parts[0][0], b"", seq)
        s0 = sign(parts[0][2], legacy_sighash(1, ins, outs, 0, redeems[0], SIGHASH_ALL), SIGHASH_ALL)
        full = [(t, v, script_sig(0, s0) if i == 0 else script_sig(i, sigs[i]), s) for i, (t, v, _, s) in enumerate(ins)]
        raw = ser_tx(1, full, outs)
        txid = txid_of(raw)
        if bitworkr is None or d.bitwork_matches(txid, bitworkr):
            return raw.hex(), txid, tries
    raise RuntimeError("bitworkr not found")


def parse_reveal(node, txid):
    tx = node.rpc("getrawtransaction", txid, 1)
    found = []
    for i, vin in enumerate(tx["vin"]):
        prev = node.rpc("getrawtransaction", vin["txid"], 1)
        spk = bytes.fromhex(prev["vout"][vin["vout"]]["scriptPubKey"]["hex"])
        env = d.parse_envelope_scriptsig(bytes.fromhex(vin["scriptSig"]["hex"]), spk)
        found.append(None if env is None else {"input": i, "op": env.op, "chunks": len(env.chunks)})
    return tx, found


def main():
    node = Node()
    results = {"spec": "datomicals regtest", "node": node.rpc("getnetworkinfo")["subversion"],
               "flags": "-regtest -acceptnonstdtxn=0", "cases": []}
    try:
        node.rpc("generate", 101)
        spk_out = bytes.fromhex(node.rpc("validateaddress", node.rpc("getnewaddress"))["scriptPubKey"])

        # 1. single-input NFT reveal with bitworkc on the commit and bitworkr on the reveal
        priv, pub = key("datomicals regtest key 1")
        payload = cbor2.dumps({"args": {"bitworkc": "ab", "bitworkr": "cd", "nonce": 1, "time": 1764500000},
                               "text": "much wow"}, canonical=True)
        pushes = d.envelope_pushes("nft", d.chunk_payload(payload, [520]))
        redeem = d.build_committed_redeem(pub, pushes)
        commit_hex, commit_txid, ctries = fund(node, [(COIN, d.p2sh_script(redeem))], bitworkc="ab")
        node.rpc("sendrawtransaction", commit_hex)
        node.rpc("generate", 1)
        rev_hex, rev_txid, rtries = reveal(commit_txid, [(0, COIN, priv, pub, pushes)], spk_out, COIN - FEE, bitworkr="cd")
        accepted = node.rpc("sendrawtransaction", rev_hex) == rev_txid
        node.rpc("generate", 1)
        tx, found = parse_reveal(node, rev_txid)
        results["cases"].append({
            "name": "nft mint, bitworkc ab, bitworkr cd", "commit_txid": commit_txid, "commit_tries": ctries,
            "reveal_txid": rev_txid, "reveal_tries": rtries, "accepted": accepted,
            "confirmations": tx.get("confirmations"), "reveal_hex": rev_hex, "reveal_size": len(rev_hex) // 2,
            "script_sig_len": len(tx["vin"][0]["scriptSig"]["hex"]) // 2, "parsed": found,
            "atomical_id": d.compact_id(d.atomical_id_bytes(d.txid_internal(commit_txid), 0)),
            "bitworkc_ok": d.bitwork_matches(commit_txid, "ab"), "bitworkr_ok": d.bitwork_matches(rev_txid, "cd")})

        # 2. multi-input reveal: envelope plus continuations, payload about 3.6 KB
        big = cbor2.dumps({"args": {"nonce": 2, "time": 1764500000}, "text": ("such wow " * 400).strip()}, canonical=True)
        pieces = d.chunk_payload(big, [520] * 8)
        groups = [pieces[i:i + 2] for i in range(0, len(pieces), 2)]  # two 520-byte chunks fit one scriptSig
        parts_spec = []
        for n, g in enumerate(groups):
            p, P = key(f"datomicals regtest key 2.{n}")
            ps = d.envelope_pushes("nft" if n == 0 else "+", g)
            parts_spec.append((p, P, ps, d.build_committed_redeem(P, ps)))
        commit_hex, commit_txid, _ = fund(node, [(COIN, d.p2sh_script(r)) for _, _, _, r in parts_spec])
        node.rpc("sendrawtransaction", commit_hex)
        node.rpc("generate", 1)
        parts = [(i, COIN, p, P, ps) for i, (p, P, ps, _) in enumerate(parts_spec)]
        rev_hex, rev_txid, _ = reveal(commit_txid, parts, spk_out, len(parts) * COIN - FEE)
        accepted = node.rpc("sendrawtransaction", rev_hex) == rev_txid
        node.rpc("generate", 1)
        tx, found = parse_reveal(node, rev_txid)
        joined = b"".join(c for g in groups for c in g)
        results["cases"].append({
            "name": f"nft mint split over {len(groups)} inputs (op + continuations)", "commit_txid": commit_txid,
            "reveal_txid": rev_txid, "accepted": accepted, "confirmations": tx.get("confirmations"),
            "payload_len": len(big), "payload_reassembled": joined == big,
            "reveal_size": len(rev_hex) // 2,
            "script_sig_lens": [len(v["scriptSig"]["hex"]) // 2 for v in tx["vin"]], "parsed": found,
            "atomical_id": d.compact_id(d.atomical_id_bytes(d.txid_internal(commit_txid), 0))})

        # 3. too much in one input: scriptSig over 1650 bytes is not standard
        p, P = key("datomicals regtest key 3")
        big3 = cbor2.dumps({"text": "x" * 1600}, canonical=True)
        ps = d.envelope_pushes("nft", d.chunk_payload(big3, [520] * 4))
        r = d.build_committed_redeem(P, ps)
        commit_hex, commit_txid, _ = fund(node, [(COIN, d.p2sh_script(r))])
        node.rpc("sendrawtransaction", commit_hex)
        node.rpc("generate", 1)
        rev_hex, rev_txid, _ = reveal(commit_txid, [(0, COIN, p, P, ps)], spk_out, COIN - FEE)
        try:
            node.rpc("sendrawtransaction", rev_hex)
            err = None
        except RPCError as e:
            err = str(e)
        results["cases"].append({"name": "single input with a 1.6 KB payload is rejected as non-standard",
                                 "script_sig_len": sum(len(d.push(x)) for x in ps) + 73 + len(d.push(r)),
                                 "rejected": err is not None, "error": err})

        # 4. reveal output below the 0.001 DOGE hard dust limit is rejected
        p, P = key("datomicals regtest key 4")
        ps = d.envelope_pushes("nft", [cbor2.dumps({"args": {"nonce": 4}}, canonical=True)])
        r = d.build_committed_redeem(P, ps)
        commit_hex, commit_txid, _ = fund(node, [(COIN, d.p2sh_script(r))])
        node.rpc("sendrawtransaction", commit_hex)
        node.rpc("generate", 1)
        rev_hex, _, _ = reveal(commit_txid, [(0, COIN, p, P, ps)], spk_out, 99_999)
        try:
            node.rpc("sendrawtransaction", rev_hex)
            err = None
        except RPCError as e:
            err = str(e)
        results["cases"].append({"name": "reveal output of 99,999 koinu (below hard dust) is rejected",
                                 "rejected": err is not None, "error": err})
    finally:
        node.stop()
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "vectors", "regtest.json")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(results, indent=2) + "\n")
    for c in results["cases"]:
        print({k: v for k, v in c.items() if k != "reveal_hex"})


if __name__ == "__main__":
    main()
