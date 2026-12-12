"""Write ../vectors/ledger.json: block-by-block scenarios for the stateful rules
(spec §9-§13, §18), with the expected canonical state after each step.

    python gen_ledger.py && python check_ledger.py

Txids are synthetic (chosen so bitwork cases are easy to read). Scripts are real:
every reveal scriptSig is `"atom" <op> <chunks> <sig> <redeem>` with a 72-byte
placeholder signature, and every commit output is P2SH of that redeem.
"""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict, List, Optional

import cbor_strict
import datomicals as d
from ledger import Ledger

ACT = 1000
PK = bytes([2]) + bytes([0x11]) * 32
SIG = bytes([0x30]) * 71 + b"\x01"


def tid(label: str, prefix: str = "") -> str:
    h = hashlib.sha256(label.encode()).hexdigest()
    return (prefix + h)[:64]


def p2pkh(n: int) -> str:
    return "76a914" + bytes([n]) * 20 .hex() + "88ac" if False else "76a914" + (bytes([n]) * 20).hex() + "88ac"


def env_for(op: str, payload: bytes, chunk: int = 520, pk: bytes = PK):
    chunks = [payload[i:i + chunk] for i in range(0, len(payload), chunk)]
    pushes = d.envelope_pushes(op, chunks)
    redeem = d.build_committed_redeem(pk, pushes)
    ss = b"".join(d.push(p) for p in pushes) + d.push(SIG) + d.push(redeem)
    return ss.hex(), d.p2sh_script(redeem).hex()


class Sc:
    """Scenario builder."""

    def __init__(self, name: str, note: str):
        self.name, self.note = name, note
        self.steps: List[Dict[str, Any]] = []
        self.led = Ledger(ACT)
        self.h = ACT - 1
        self.pending: List[Dict[str, Any]] = []
        self.funding = 0

    def fund(self) -> str:
        self.funding += 1
        return f"{tid(self.name + 'fund' + str(self.funding))}:0"

    def tx(self, txid: str, inputs: List[tuple], outputs: List[tuple]) -> Dict[str, Any]:
        t = {"txid": txid, "inputs": [{"prev": p, "script_sig": s} for p, s in inputs],
             "outputs": [{"value": v, "script": s} for v, s in outputs]}
        self.pending.append(t)
        return t

    def commit(self, label: str, op: str, payload_obj: Any, value: int = 10_000_000, prefix: str = "",
               raw: Optional[bytes] = None, chunk: int = 520, extra_outputs: int = 0) -> Dict[str, Any]:
        payload = raw if raw is not None else cbor_strict.dumps(payload_obj)
        ss, spk = env_for(op, payload, chunk)
        txid = tid(self.name + label, prefix)
        outs = [(value, spk)] + [(value, spk) for _ in range(extra_outputs)]
        self.tx(txid, [(self.fund(), "")], outs)
        return {"txid": txid, "ss": ss, "spk": spk, "payload": payload}

    def reveal(self, label: str, c: Dict[str, Any], outputs: List[tuple], extra_inputs: List[tuple] = (),
               prefix: str = "", vout: int = 0) -> Dict[str, Any]:
        return self.tx(tid(self.name + label, prefix), [(f"{c['txid']}:{vout}", c["ss"])] + list(extra_inputs), outputs)

    def mine(self, note: str = "", height: Optional[int] = None) -> None:
        self.h = height if height is not None else self.h + 1
        blk = {"height": self.h, "hash": tid(f"{self.name}block{self.h}{len(self.steps)}"), "txs": self.pending}
        self.pending = []
        self.led.process_block(blk)
        self.steps.append({"block": blk, "note": note, "expect": self.led.snapshot()})

    def empty(self, n: int) -> None:
        for _ in range(n):
            self.mine()
        # keep vectors small: only the last of a run of empty blocks needs an expectation
        for s in self.steps[-n:-1]:
            s.pop("expect", None)

    def rewind(self, note: str = "") -> None:
        self.led.rewind()
        self.h = self.led.height
        self.steps.append({"rewind": True, "note": note, "expect": self.led.snapshot()})

    def out(self) -> Dict[str, Any]:
        return {"name": self.name, "note": self.note, "activation": ACT, "steps": self.steps}


def P(n: int) -> str:
    return p2pkh(n)


def scenarios() -> List[Dict[str, Any]]:
    out = []

    # 1 ------------------------------------------------------------------ NFT mint, transfer, reorg
    s = Sc("nft-basic", "NFT mint on output 0, default transfer, reorg undo")
    c = s.commit("c1", "nft", {"args": {"nonce": 1}, "meta": {"name": "first"}})
    s.mine("commit")
    r = s.reveal("r1", c, [(1_000_000, P(1))])
    s.mine("reveal mints NFT number 0 on r1:0")
    s.tx(tid("nft-basic-move"), [(f"{r['txid']}:0", "")], [(500_000, P(2)), (400_000, P(3))])
    s.mine("plain spend moves the NFT to output 0")
    s.rewind("reorg the move: NFT back on r1:0")
    s.tx(tid("nft-basic-move2"), [(s.fund(), ""), (f"{r['txid']}:0", "")], [(500_000, P(2)), (400_000, P(3))])
    s.mine("NFT on input 1 is the first NFT input, so it goes to output 0")
    out.append(s.out())

    # 2 ------------------------------------------------------------------ envelope gates
    s = Sc("envelope-gates", "prevout check, activation, reveal window, op on input 1, continuation cap")
    s.h = ACT - 2
    early = s.commit("early", "nft", {"args": {"nonce": 1}})
    s.mine("commit below activation", height=ACT - 1)
    good = s.commit("good", "nft", {"args": {"nonce": 2}})
    mism = s.commit("mism", "nft", {"args": {"nonce": 3}})
    # point mism's commit output at a different P2SH hash
    s.pending[-1]["outputs"][0]["script"] = "a914" + "42" * 20 + "87"
    late = s.commit("late", "nft", {"args": {"nonce": 4}})
    on1 = s.commit("on1", "nft", {"args": {"nonce": 5}})
    s.mine("activation block: commits recorded")
    s.reveal("r-early", early, [(1_000_000, P(1))])
    s.reveal("r-mism", mism, [(1_000_000, P(1))])
    s.tx(tid("envelope-gates-on1"), [(s.fund(), ""), (f"{on1['txid']}:0", on1["ss"])], [(1_000_000, P(1))])
    s.mine("early commit, mismatched prevout and op-on-input-1 are all ignored")
    s.reveal("r-good", good, [(1_000_000, P(1))])
    s.mine("good reveal mints")
    s.reveal("r-late", late, [(1_000_000, P(1))])
    s.mine("reveal 1001 blocks after its commit: ignored", height=ACT + 1001)
    out.append(s.out())

    # 3 ------------------------------------------------------------------ continuation inputs
    s = Sc("continuations", "payload spread over inputs 0..2; a foreign commit stops collection")
    big = cbor_strict.dumps({"args": {"nonce": 9}, "text": "such wow " * 300})
    parts = [big[:1000], big[1000:2000], big[2000:]]
    pushes0 = d.envelope_pushes("nft", [parts[0][:520], parts[0][520:]])
    pushes1 = d.envelope_pushes("+", [parts[1][:520], parts[1][520:]])
    pushes2 = d.envelope_pushes("+", [parts[2][:520], parts[2][520:]] if len(parts[2]) > 520 else [parts[2]])
    def mk(pushes):
        red = d.build_committed_redeem(PK, pushes)
        return (b"".join(d.push(p) for p in pushes) + d.push(SIG) + d.push(red)).hex(), d.p2sh_script(red).hex()
    (ss0, k0), (ss1, k1), (ss2, k2) = mk(pushes0), mk(pushes1), mk(pushes2)
    ct = tid("cont-commit")
    s.tx(ct, [(s.fund(), "")], [(1_000_000, k0), (1_000_000, k1), (1_000_000, k2)])
    ct2 = tid("cont-commit-foreign")
    s.tx(ct2, [(s.fund(), "")], [(1_000_000, k0), (1_000_000, k1), (1_000_000, k2)])
    s.mine("one commit tx with three P2SH outputs (and a second, foreign one)")
    s.tx(tid("cont-reveal"), [(f"{ct}:0", ss0), (f"{ct}:1", ss1), (f"{ct}:2", ss2)], [(1_000_000, P(1))])
    s.tx(tid("cont-reveal-bad"), [(f"{ct2}:0", ss0), (f"{ct}:1", "")], [(1_000_000, P(1))])
    s.tx(tid("cont-reveal-foreign"), [(f"{ct2}:1", ss1)], [(1_000_000, P(1))])
    s.mine("3-input payload mints; a payload cut short is invalid CBOR, so no op")
    out.append(s.out())

    # 4 ------------------------------------------------------------------ bitwork and strict CBOR
    s = Sc("bitwork-cbor", "bitworkc/bitworkr met and not met; strict CBOR refusals")
    ok = s.commit("ok", "nft", {"args": {"bitworkc": "ab", "bitworkr": "cd1.8"}}, prefix="ab")
    bad = s.commit("bad", "nft", {"args": {"bitworkc": "ab"}}, prefix="ac")
    badr = s.commit("badr", "nft", {"args": {"bitworkr": "cd1.8"}})
    tag = s.commit("tag", "nft", None, raw=bytes.fromhex("a1646d657461c074323031332d30332d32315432303a30343a30305a"))
    nonmin = s.commit("nonmin", "nft", None, raw=bytes.fromhex("a16461726773a1656e6f6e636518 05".replace(" ", "")))
    s.mine("commits")
    s.reveal("ok-r", ok, [(1_000_000, P(1))], prefix="cd18")
    s.reveal("bad-r", bad, [(1_000_000, P(1))])
    s.reveal("badr-r", badr, [(1_000_000, P(1))], prefix="cd17")
    s.reveal("tag-r", tag, [(1_000_000, P(1))])
    s.reveal("nonmin-r", nonmin, [(1_000_000, P(1))])
    s.mine("only the met bitwork mints; tag and non-shortest integer payloads are not operations")
    out.append(s.out())

    # 5 ------------------------------------------------------------------ realms first-is-first
    s = Sc("realms", "commit order decides; window, vout 0 and bitworkc rules")
    a = s.commit("a", "nft", {"args": {"request_realm": "doge", "bitworkc": "0000"}}, prefix="0000")
    s.mine("A commits doge")
    b = s.commit("b", "nft", {"args": {"request_realm": "doge", "bitworkc": "0000"}}, prefix="0000")
    nobw = s.commit("nobw", "nft", {"args": {"request_realm": "nobw", "bitworkc": "000"}}, prefix="0000")
    v1 = s.commit("v1", "nft", {"args": {"request_realm": "vout", "bitworkc": "0000"}}, prefix="0000", extra_outputs=1)
    s.mine("B commits doge later")
    s.reveal("b-r", b, [(1_000_000, P(2))])
    s.reveal("nobw-r", nobw, [(1_000_000, P(2))])
    s.reveal("v1-r", v1, [(1_000_000, P(2))], vout=1)
    s.mine("B reveals first: B is the candidate (pending)")
    s.reveal("a-r", a, [(1_000_000, P(1))])
    s.mine("A reveals: earlier commit, A becomes the candidate; B stays an NFT without the name")
    s.reveal("b2", s.commit("b2", "nft", {"args": {"request_realm": "doge", "bitworkc": "0000"}}, prefix="0000"), [(1_000_000, P(3))])
    s.mine("a third claim with a later commit is invalid")
    late = s.commit("late", "nft", {"args": {"request_realm": "late", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    s.empty(30)
    s.reveal("late-r", late, [(1_000_000, P(1))])
    s.mine("doge verified; a realm revealed 31 blocks after its commit is invalid")
    out.append(s.out())

    # 6 ------------------------------------------------------------------ dft / dmt
    s = Sc("dft-dmt", "deploy, wait for the ticker, mint to the cap")
    dep = s.commit("dep", "dft", {"args": {"request_ticker": "wow", "bitworkc": "0000", "mint_amount": 1_000_000,
                                           "mint_height": 0, "max_mints": 2}}, prefix="0000")
    s.mine()
    s.reveal("dep-r", dep, [(1_000_000, P(1))])
    m0 = s.commit("m0", "dmt", {"args": {"mint_ticker": "wow"}})
    s.mine("deploy revealed (ticker pending); same-block commit for a mint")
    s.reveal("m0-r", m0, [(1_000_000, P(1))])
    s.mine("mint while the ticker is pending fails")
    s.empty(30)
    ms = [s.commit(f"m{i}", "dmt", {"args": {"mint_ticker": "wow"}}) for i in range(1, 5)]
    s.mine("ticker verified")
    s.reveal("m1-r", ms[0], [(1_000_000, P(4))])
    s.reveal("m2-r", ms[1], [(999_999, P(4))])
    s.reveal("m3-r", ms[2], [(1_000_000, P(5))])
    s.reveal("m4-r", ms[3], [(1_000_000, P(6))])
    s.mine("mint 1 ok, wrong amount fails, mint 2 ok, then the cap is reached")
    out.append(s.out())

    # 7 ------------------------------------------------------------------ ft transfers
    s = Sc("ft-transfers", "direct ft, default fill, y split, z custom, burns")
    f = s.commit("f", "ft", {"args": {"request_ticker": "much", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    fr = s.reveal("f-r", f, [(3_000_000, P(1))])
    s.mine("3,000,000 units on output 0")
    t1 = s.tx(tid("ft-t1"), [(f"{fr['txid']}:0", "")], [(1_000_000, P(2)), (1_500_000, P(3)), (100_000, P(4))])
    s.mine("default fill: 1,000,000 + 1,500,000 + 100,000; 400,000 burned")
    fid = f"{f['txid']}i0"
    y = s.commit("y", "y", {fid: 1_000_000})
    z = s.commit("z", "z", {fid: {"1": 600_000, "0": 100_000}})
    s.mine()
    s.tx(tid("ft-y"), [(f"{y['txid']}:0", y["ss"]), (f"{t1['txid']}:1", "")], [(1_000_000, P(5)), (2_000_000, P(6))])
    s.tx(tid("ft-z"), [(f"{z['txid']}:0", z["ss"]), (f"{t1['txid']}:0", "")], [(500_000, P(7)), (900_000, P(8))])
    s.mine("y skips 1,000,000 koinu of outputs; z colours 100,000 on 0 and 600,000 on 1")
    out.append(s.out())

    # 8 ------------------------------------------------------------------ subrealms and 0xD3 payments
    s = Sc("subrealms", "direct claim, rule claim paid with 0xD3, payment window")
    pr = s.commit("pr", "nft", {"args": {"request_realm": "pups", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    prr = s.reveal("pr-r", pr, [(1_000_000, P(1))])
    s.mine()
    rid = f"{pr['txid']}i0"
    pay_spk = P(9)
    rules = {"subrealms": {"rules": [{"p": "[a-z]{3,10}", "o": {pay_spk: {"v": 5_000_000}}}]}}
    md = s.commit("md", "mod", rules)
    s.mine()
    s.tx(tid("sub-mod"), [(f"{md['txid']}:0", md["ss"]), (f"{prr['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("realm holder publishes rules (state)")
    s.empty(30)
    dc = s.commit("dc", "nft", {"args": {"request_subrealm": "alpha", "parent_realm": rid, "claim_type": "direct"}})
    rc = s.commit("rc", "nft", {"args": {"request_subrealm": "beta", "parent_realm": rid, "claim_type": "rule"}})
    rc2 = s.commit("rc2", "nft", {"args": {"request_subrealm": "gamma", "parent_realm": rid, "claim_type": "rule"}})
    bad = s.commit("bad", "nft", {"args": {"request_subrealm": "x", "parent_realm": rid, "claim_type": "rule"}})
    s.mine()
    held = f"{tid('sub-mod')}:0"
    s.tx(tid("sub-dc-r"), [(f"{dc['txid']}:0", dc["ss"]), (held, "")], [(1_000_000, P(1)), (1_000_000, P(1))])
    s.reveal("rc-r", rc, [(1_000_000, P(2))])
    s.reveal("rc2-r", rc2, [(1_000_000, P(3))])
    s.reveal("bad-r", bad, [(1_000_000, P(3))])
    s.mine("direct claim is paid by the parent; rule claims wait for payment; 'x' matches no rule")
    beta = f"{rc['txid']}i0"
    s.tx(tid("sub-pay"), [(s.fund(), "")], [(5_000_000, pay_spk), (0, d.payment_marker_script(0x70, d.parse_compact_id(beta)).hex())])
    s.mine("beta paid")
    s.empty(150)
    gamma = f"{rc2['txid']}i0"
    s.tx(tid("sub-pay-late"), [(s.fund(), "")], [(5_000_000, pay_spk), (0, d.payment_marker_script(0x70, d.parse_compact_id(gamma)).hex())])
    s.mine("gamma's payment is too late; beta verified, gamma has no holder")
    out.append(s.out())

    # 9 ------------------------------------------------------------------ mod / evt / sl / x / dat
    s = Sc("state-ops", "mod folding, events, seal, splat, dat")
    n1 = s.commit("n1", "nft", {"args": {}, "color": "red", "deep": {"a": 1}})
    n2 = s.commit("n2", "nft", {"args": {"i": True}, "color": "blue"})
    s.mine()
    r1 = s.reveal("n1-r", n1, [(1_000_000, P(1))])
    r2 = s.reveal("n2-r", n2, [(1_000_000, P(1))])
    s.mine()
    m = s.commit("m", "mod", {"color": "green", "deep": {"b": 2}})
    e = s.commit("e", "evt", {"msg": "hello"})
    s.mine()
    mt = s.tx(tid("st-mod"), [(f"{m['txid']}:0", m["ss"]), (f"{r1['txid']}:0", ""), (f"{r2['txid']}:0", "")],
              [(1_000_000, P(1)), (1_000_000, P(1))])
    s.mine("mod: n1 'color' replaced, 'deep' merged; n2 is immutable and unchanged")
    et = s.tx(tid("st-evt"), [(f"{e['txid']}:0", e["ss"]), (f"{mt['txid']}:0", "")], [(1_000_000, P(1))])
    x = s.commit("x", "x", {})
    s.mine("event recorded")
    xt = s.tx(tid("st-x"), [(f"{x['txid']}:0", x["ss"]), (f"{et['txid']}:0", ""), (f"{mt['txid']}:1", "")],
              [(1_000_000, P(4)), (1_000_000, P(5))])
    sl = s.commit("sl", "sl", {})
    dt = s.commit("dt", "dat", {"note": "on chain"})
    s.mine("splat: each NFT to its own output, by id order")
    s.tx(tid("st-sl"), [(f"{sl['txid']}:0", sl["ss"]), (f"{xt['txid']}:0", "")], [(1_000_000, P(6))])
    s.reveal("dt-r", dt, [(1_000_000, P(6))])
    s.mine("seal: the NFT is on no output and stays sealed; dat stored")
    out.append(s.out())

    # 10 ----------------------------------------------------------------- container items
    s = Sc("dmitems", "container with dmint, item with a Merkle proof, bitwork-only rule")
    cn = s.commit("cn", "nft", {"args": {"request_container": "pix", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    cr = s.reveal("cn-r", cn, [(1_000_000, P(1))])
    s.mine()
    img = b"\x89PNG fake item"
    leaf_a = d.dmitem_leaf("item1", None, None, "image.png", img)
    leaf_b = d.dmitem_leaf("item2", None, None, "image.png", b"other")
    root, proofs = d.merkle_tree([leaf_a, leaf_b])
    dm = {"dmint": {"v": "1", "mint_height": 0, "merkle": root.hex(), "rules": [{"p": "item[0-9]+", "bitworkc": "any"}]}}
    mc = s.commit("mc", "mod", dm)
    s.mine()
    s.tx(tid("dm-mod"), [(f"{mc['txid']}:0", mc["ss"]), (f"{cr['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("container publishes dmint")
    cid = f"{cn['txid']}i0"
    it = s.commit("it", "nft", {"args": {"request_dmitem": "item1", "parent_container": cid, "main": "image.png",
                                          "proof": proofs[0]}, "image.png": img})
    itbad = s.commit("itbad", "nft", {"args": {"request_dmitem": "item2", "parent_container": cid, "main": "image.png",
                                               "proof": proofs[0]}, "image.png": b"other"})
    s.mine()
    s.reveal("it-r", it, [(1_000_000, P(2))])
    s.reveal("itbad-r", itbad, [(1_000_000, P(2))])
    s.mine("item1 valid (bitwork 'any' rule counts as paid); item2 with item1's proof fails")
    s.empty(30)
    out.append(s.out())

    # 11 ----------------------------------------------------------------- perpetual dft
    s = Sc("perpetual", "md=1 bitwork vector rises with the mint count")
    dep = s.commit("dep", "dft", {"args": {"request_ticker": "perp", "bitworkc": "0000", "mint_amount": 100_000,
                                           "mint_height": 0, "max_mints": 1, "md": 1, "bv": "abcd", "bci": 16,
                                           "bcs": 64}}, prefix="0000")
    s.mine()
    s.reveal("dep-r", dep, [(100_000, P(1))])
    s.mine()
    s.empty(30)
    p0 = s.commit("p0", "dmt", {"args": {"mint_ticker": "perp"}}, prefix="abcd")
    p1 = s.commit("p1", "dmt", {"args": {"mint_ticker": "perp"}}, prefix="abcd0")
    p2 = s.commit("p2", "dmt", {"args": {"mint_ticker": "perp"}}, prefix="abcd")
    s.mine()
    s.reveal("p0-r", p0, [(100_000, P(2))])
    s.reveal("p1-r", p1, [(100_000, P(2))])
    s.reveal("p2-r", p2, [(100_000, P(2))])
    s.mine("mint 0 needs 'abcd'; mint 1 needs 'abcd0'; the third only meets 'abcd' and fails")
    out.append(s.out())

    # 12 ----------------------------------------------------------------- value conventions and request_* rules
    s = Sc("args-rules", "falsy means not set, booleans are not integers, stray request_* fields, dmt vout 0, mint replaces transferred units")
    e_bw = s.commit("e-bw", "nft", {"args": {"bitworkc": ""}})
    z_bw = s.commit("z-bw", "nft", {"args": {"bitworkc": 0, "bitworkr": False}})
    i_bw = s.commit("i-bw", "nft", {"args": {"bitworkc": 5}})
    i1 = s.commit("i1", "nft", {"args": {"i": 0}, "v": "a"})
    i_one = s.commit("i-one", "nft", {"args": {"i": 1}})
    tk = s.commit("tk", "nft", {"args": {"request_ticker": "nope"}})
    rl = s.commit("rl", "dft", {"args": {"request_realm": "nope", "bitworkc": "0000", "mint_amount": 1_000_000,
                                          "mint_height": 0, "max_mints": 5}}, prefix="0000")
    two = s.commit("two", "dft", {"args": {"request_ticker": "two", "request_realm": "two", "bitworkc": "0000",
                                           "mint_amount": 1_000_000, "mint_height": 0, "max_mints": 5}}, prefix="0000")
    bt = s.commit("bt", "dft", {"args": {"request_ticker": "bool", "bitworkc": "0000", "mint_amount": True,
                                          "mint_height": 0, "max_mints": 5}}, prefix="0000")
    fl = s.commit("fl", "dft", {"args": {"request_ticker": "flt", "bitworkc": "0000", "mint_amount": 1_000_000.0,
                                          "mint_height": 0, "max_mints": 5}}, prefix="0000")
    dep = s.commit("dep", "dft", {"args": {"request_ticker": "sum", "bitworkc": "0000", "mint_amount": 1_000_000,
                                           "mint_height": 0, "max_mints": 5}}, prefix="0000")
    s.mine("commits")
    s.reveal("e-bw-r", e_bw, [(1_000_000, P(1))])
    s.reveal("z-bw-r", z_bw, [(1_000_000, P(1))])
    s.reveal("i-bw-r", i_bw, [(1_000_000, P(1))])
    i1r = s.reveal("i1-r", i1, [(1_000_000, P(1))])
    s.reveal("i-one-r", i_one, [(1_000_000, P(1))])
    s.reveal("tk-r", tk, [(1_000_000, P(1))])
    s.reveal("rl-r", rl, [(1_000_000, P(1))])
    s.reveal("two-r", two, [(1_000_000, P(1))])
    s.reveal("bt-r", bt, [(1_000_000, P(1))])
    s.reveal("fl-r", fl, [(1_000_000, P(1))])
    s.reveal("dep-r", dep, [(1_000_000, P(1))])
    s.mine("'' and 0 are not set (mint); 5 is set and malformed (no mint); i=0 is not set (a mutable NFT); i=1 is set but not true (no mint); "
           "request_ticker on nft, request_realm on dft, two request_* fields, a boolean or float amount: no mint")
    m = s.commit("m", "mod", {"v": "b"})
    s.mine()
    s.tx(tid("args-mod"), [(f"{m['txid']}:0", m["ss"]), (f"{i1r['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("mod applies to the i=0 NFT")
    s.empty(30)
    m1 = s.commit("m1", "dmt", {"args": {"mint_ticker": "sum"}})
    v1 = s.commit("v1", "dmt", {"args": {"mint_ticker": "sum"}}, extra_outputs=1)
    s.mine("ticker verified")
    m1r = s.reveal("m1-r", m1, [(1_000_000, P(2))])
    s.reveal("v1-r", v1, [(1_000_000, P(2))], vout=1)
    s.mine("dmt from commit vout 0 mints; from vout 1 it does not")
    m2 = s.commit("m2", "dmt", {"args": {"mint_ticker": "sum"}})
    s.mine()
    s.reveal("m2-r", m2, [(1_000_000, P(3))], extra_inputs=[(f"{m1r['txid']}:0", "")])
    s.mine("a dmt reveal that also spends 1,000,000 units of the same token: the mint replaces them on output 0, as upstream (they are burned)")
    out.append(s.out())

    # 13 ----------------------------------------------------------------- continuation cap
    s = Sc("continuation-cap", "input 0 plus 63 continuations is read; the 64th continuation is not")
    def cont_set(label, n_inputs):
        size, k = 12, 0
        while True:
            body = cbor_strict.dumps({"args": {"nonce": n_inputs}, "t": "x" * k})
            if len(body) == size * n_inputs:
                break
            k += 1
        parts = [body[i * size:(i + 1) * size] for i in range(n_inputs)]
        assert all(parts) and b"".join(parts) == body
        sigs, spks = [], []
        for j, part in enumerate(parts):
            pushes = d.envelope_pushes("nft" if j == 0 else "+", [part])
            red = d.build_committed_redeem(PK, pushes)
            sigs.append((b"".join(d.push(q) for q in pushes) + d.push(SIG) + d.push(red)).hex())
            spks.append(d.p2sh_script(red).hex())
        ctx = tid("cap-commit-" + label)
        s.tx(ctx, [(s.fund(), "")], [(200_000, k) for k in spks])
        return ctx, sigs
    c64, s64 = cont_set("64", 64)
    c65, s65 = cont_set("65", 65)
    s.mine("two commit txs: 64 and 65 P2SH outputs")
    s.tx(tid("cap-reveal-64"), [(f"{c64}:{j}", ss) for j, ss in enumerate(s64)], [(1_000_000, P(1))])
    s.tx(tid("cap-reveal-65"), [(f"{c65}:{j}", ss) for j, ss in enumerate(s65)], [(1_000_000, P(1))])
    s.mine("64 inputs: the payload is whole and mints; 65 inputs: the last piece is not read, the CBOR is cut short, no op")
    out.append(s.out())

    # 14 ----------------------------------------------------------------- rule details
    s = Sc("rule-details", "rule bitwork is a string match; a rule with no outputs and no bitwork is refused; "
           "token payments; dmint and rules read at different heights")
    pr = s.commit("pr", "nft", {"args": {"request_realm": "rules", "bitworkc": "0000"}}, prefix="0000")
    ft = s.commit("ft", "ft", {"args": {"request_ticker": "pay", "bitworkc": "0000"}}, prefix="0000")
    dd = s.commit("dd", "dft", {"args": {"request_ticker": "minty", "bitworkc": "0000", "mint_amount": 1_000_000,
                                         "mint_height": 0, "max_mints": 10}}, prefix="0000")
    cn = s.commit("cn", "nft", {"args": {"request_container": "late", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    prr = s.reveal("pr-r", pr, [(1_000_000, P(1))])
    ftr = s.reveal("ft-r", ft, [(5_000_000, P(7))])
    s.reveal("dd-r", dd, [(1_000_000, P(1))])
    cnr = s.reveal("cn-r", cn, [(1_000_000, P(1))])
    s.mine()
    rid, fid = f"{pr['txid']}i0", f"{ft['txid']}i0"
    rules = {"subrealms": {"rules": [
        {"p": "a[a-z]+", "bitworkc": "0000"},
        {"p": "b[a-z]+"},
        {"p": "t[a-z]+", "o": {P(9): {"v": 1_000_000, "id": fid}}},
        {"p": "m[a-z]+", "o": {P(9): {"v": 1_000_000, "id": f"{dd['txid']}i0"}}},
    ]}}
    md = s.commit("md", "mod", rules)
    s.mine()
    s.tx(tid("rd-mod"), [(f"{md['txid']}:0", md["ss"]), (f"{prr['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("rules published")
    s.empty(30)
    a_eq = s.commit("a-eq", "nft", {"args": {"request_subrealm": "abc", "parent_realm": rid, "claim_type": "rule",
                                             "bitworkc": "0000"}}, prefix="00000")
    a_ne = s.commit("a-ne", "nft", {"args": {"request_subrealm": "axy", "parent_realm": rid, "claim_type": "rule",
                                             "bitworkc": "00000"}}, prefix="00000")
    b_free = s.commit("b-free", "nft", {"args": {"request_subrealm": "bcd", "parent_realm": rid, "claim_type": "rule"}})
    t_ok = s.commit("t-ok", "nft", {"args": {"request_subrealm": "tok", "parent_realm": rid, "claim_type": "rule"}})
    t_low = s.commit("t-low", "nft", {"args": {"request_subrealm": "tlow", "parent_realm": rid, "claim_type": "rule"}})
    t_mnt = s.commit("t-mnt", "nft", {"args": {"request_subrealm": "mnt", "parent_realm": rid, "claim_type": "rule"}})
    s.mine()
    s.reveal("a-eq-r", a_eq, [(1_000_000, P(2))])
    s.reveal("a-ne-r", a_ne, [(1_000_000, P(2))])
    s.reveal("b-free-r", b_free, [(1_000_000, P(2))])
    s.reveal("t-ok-r", t_ok, [(1_000_000, P(2))])
    s.reveal("t-low-r", t_low, [(1_000_000, P(2))])
    s.reveal("t-mnt-r", t_mnt, [(1_000_000, P(2))])
    s.mine("'abc' declares bitworkc '0000' as the rule says: paid by bitwork; 'axy' declares '00000' (stronger, but a "
           "different string): invalid; 'bcd' matches a rule with no outputs and no bitwork: invalid")
    tok, tlow = f"{t_ok['txid']}i0", f"{t_low['txid']}i0"
    p1 = s.tx(tid("rd-pay-ok"), [(f"{ftr['txid']}:0", "")],
              [(1_000_000, P(9)), (4_000_000, P(7)), (0, d.payment_marker_script(0x70, d.parse_compact_id(tok)).hex())])
    p2 = s.tx(tid("rd-pay-low"), [(f"{p1['txid']}:1", "")],
              [(400_000, P(9)), (3_600_000, P(7)), (0, d.payment_marker_script(0x70, d.parse_compact_id(tlow)).hex())])
    mc = s.commit("mc", "dmt", {"args": {"mint_ticker": "minty"}})
    s.mine("token payments: 1,000,000 units moved onto the payee output pays 'tok'; 400,000 units do not pay 'tlow'")
    abc = d.parse_compact_id(f"{a_eq['txid']}i0")
    s.tx(tid("rd-pay-two"), [(f"{p2['txid']}:1", "")],
         [(1_000_000, P(9)), (2_600_000, P(7)), (0, d.payment_marker_script(0x70, abc).hex()),
          (0, d.payment_marker_script(0x70, d.parse_compact_id(tlow)).hex())])
    s.reveal("mc-r", mc, [(1_000_000, P(9)), (0, d.payment_marker_script(0x70, d.parse_compact_id(f"{t_mnt['txid']}i0")).hex())])
    s.mine("only the first marker counts: it names 'abc' (paid by bitwork), so 1,000,000 units do not pay 'tlow'; "
           "a dmt minting 1,000,000 units onto the payee output does not pay 'mnt': only units the transfer moved count")
    s.empty(30)
    # container whose dmint arrives in the same block as an item commit
    cid = f"{cn['txid']}i0"
    img = b"late item"
    leaf = d.dmitem_leaf("late1", None, None, "image.png", img)
    root, proofs = d.merkle_tree([leaf, d.dmitem_leaf("late2", None, None, "image.png", b"x")])
    dmc = s.commit("dmc", "mod", {"dmint": {"v": "1", "mint_height": 0, "merkle": root.hex(),
                                            "rules": [{"p": "late[0-9]", "bitworkc": "any"}]}})
    s.mine()
    s.tx(tid("rd-dm"), [(f"{dmc['txid']}:0", dmc["ss"]), (f"{cnr['txid']}:0", "")], [(1_000_000, P(1))])
    early = s.commit("early", "nft", {"args": {"request_dmitem": "late1", "parent_container": cid, "main": "image.png",
                                               "proof": proofs[0]}, "image.png": img})
    s.mine("dmint published in the same block as an item commit")
    ontime = s.commit("ontime", "nft", {"args": {"request_dmitem": "late1", "parent_container": cid, "main": "image.png",
                                                 "proof": proofs[0]}, "image.png": img})
    s.reveal("early-r", early, [(1_000_000, P(3))])
    s.mine("the early item sees the dmint (read at reveal-1) but not the rules (read at commit-1): invalid")
    s.reveal("ontime-r", ontime, [(1_000_000, P(3))])
    s.mine("an item committed after the dmint block is valid")
    s.empty(30)
    out.append(s.out())

    # 15 ----------------------------------------------------------------- 0xD3: first marker only, payment reorg
    s = Sc("payment-markers", "only the first 0xD3 marker in a transaction is read; a payment undone by a reorg")
    pr = s.commit("pr", "nft", {"args": {"request_realm": "pays", "bitworkc": "0000"}}, prefix="0000")
    s.mine()
    prr = s.reveal("pr-r", pr, [(1_000_000, P(1))])
    s.mine()
    rid = f"{pr['txid']}i0"
    pay_spk = P(9)
    md = s.commit("md", "mod", {"subrealms": {"rules": [{"p": "[a-z]{3,10}", "o": {pay_spk: {"v": 5_000_000}}}]}})
    s.mine()
    s.tx(tid("pm-mod"), [(f"{md['txid']}:0", md["ss"]), (f"{prr['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("realm holder publishes a 5 DOGE rule")
    s.empty(30)
    cands = {n: s.commit(n, "nft", {"args": {"request_subrealm": n, "parent_realm": rid, "claim_type": "rule"}})
             for n in ("one", "two", "three")}
    s.mine()
    for n, c in cands.items():
        s.reveal(n + "-r", c, [(1_000_000, P(2))])
    s.mine("three rule claims wait for payment")
    sid = {n: f"{c['txid']}i0" for n, c in cands.items()}
    mk_marker = lambda cid: d.payment_marker_script(0x70, d.parse_compact_id(cid)).hex()
    s.tx(tid("pm-two-markers"), [(s.fund(), "")],
         [(5_000_000, pay_spk), (0, mk_marker(sid["one"])), (0, mk_marker(sid["two"]))])
    s.mine("one 5 DOGE payment with markers for 'one' then 'two': only the first marker is read, so only 'one' is paid")
    s.tx(tid("pm-first-invalid"), [(s.fund(), "")],
         [(5_000_000, pay_spk), (0, mk_marker(rid)), (0, mk_marker(sid["two"]))])
    s.mine("the first marker names the realm itself (not a candidate): no payment, and the second marker is not read")
    s.tx(tid("pm-after-dogetag"), [(s.fund(), "")],
         [(0, "6a" + "04" + b"wow!".hex()), (5_000_000, pay_spk), (0, mk_marker(sid["two"]))])
    s.mine("an ordinary Dogetag OP_RETURN before the marker is not a marker: 'two' is paid")
    s.rewind("reorg the block that paid 'two': 'two' is unpaid again, 'one' stays paid")
    s.mine("the replacement block has no payment")
    s.tx(tid("pm-two-again"), [(s.fund(), "")], [(5_000_000, pay_spk), (0, mk_marker(sid["two"]))])
    s.mine("'two' paid again in a later block")
    s.empty(30)
    out.append(s.out())

    # 16 ----------------------------------------------------------------- name races: same-block tie, reorg
    s = Sc("name-races", "same-block commits are ordered by tx index; a multi-block reorg restores the runner-up")
    tb = s.commit("tie-b", "nft", {"args": {"request_realm": "tie", "bitworkc": "0000"}}, prefix="0000")
    ta = s.commit("tie-a", "nft", {"args": {"request_realm": "tie", "bitworkc": "0000"}}, prefix="0000")
    s.mine("two commits for 'tie' in one block: tie-b at tx index 0, tie-a at tx index 1")
    s.reveal("tie-a-r", ta, [(1_000_000, P(1))])
    s.reveal("tie-b-r", tb, [(1_000_000, P(2))])
    s.mine("both reveal in one block (tie-a first): tie-b wins on the commit's tx index, not the reveal order")
    ra = s.commit("race-a", "nft", {"args": {"request_realm": "race", "bitworkc": "0000"}}, prefix="0000")
    s.mine("A commits 'race'")
    rb = s.commit("race-b", "nft", {"args": {"request_realm": "race", "bitworkc": "0000"}}, prefix="0000")
    s.mine("B commits 'race' one block later")
    s.reveal("race-b-r", rb, [(1_000_000, P(2))])
    s.mine("B reveals first: B is the candidate")
    s.reveal("race-a-r", ra, [(1_000_000, P(1))])
    s.mine("A reveals: A's earlier commit takes the name")
    s.mine()
    s.mine()
    s.rewind("reorg, depth 1")
    s.rewind("reorg, depth 2")
    s.rewind("reorg, depth 3: A's reveal is gone, B is the candidate again")
    s.empty(31)
    out.append(s.out())

    # 17 ----------------------------------------------------------------- adversarial envelopes
    s = Sc("envelope-adversarial", "continuation gap, unrelated P2SH input, continuation order chosen at reveal, "
           "non-minimal push re-encoded after signing")
    def part(op, chunks):
        pushes = d.envelope_pushes(op, chunks)
        red = d.build_committed_redeem(PK, pushes)
        return (b"".join(d.push(q) for q in pushes) + d.push(SIG) + d.push(red)).hex(), d.p2sh_script(red).hex()
    whole = cbor_strict.dumps({"args": {"nonce": 17}})
    g0, g2 = part("nft", [whole]), part("+", [bytes.fromhex("00")])
    gap = tid("adv-gap-commit")
    s.tx(gap, [(s.fund(), "")], [(1_000_000, g0[1]), (1_000_000, g2[1]), (1_000_000, g2[1])])
    nogap = tid("adv-nogap-commit")
    s.tx(nogap, [(s.fund(), "")], [(1_000_000, g0[1]), (1_000_000, g2[1])])
    other = tid("adv-other-commit")
    s.tx(other, [(s.fund(), "")], [(1_000_000, g2[1])])
    m = s.commit("m-target", "nft", {"args": {"nonce": 18}})
    s.mine("commits; input-0 part is a whole CBOR map, the '+' part adds one byte")
    s.tx(tid("adv-gap"), [(f"{gap}:0", g0[0]), (s.fund(), ""), (f"{gap}:2", g2[0])], [(1_000_000, P(1))])
    s.tx(tid("adv-nogap"), [(f"{nogap}:0", g0[0]), (f"{nogap}:1", g2[0])], [(1_000_000, P(1))])
    s.mine("gap: collection stops at the plain input 1, payload is input 0 alone and mints; "
           "no gap: the '+' byte is joined, trailing bytes, no op")
    s.tx(tid("adv-foreign"), [(f"{m['txid']}:0", m["ss"]), (f"{other}:0", g2[0])], [(1_000_000, P(4))])
    s.mine("input 1 is a valid '+' envelope from another commit tx: not joined, the payload is input 0 alone and mints")
    n = s.commit("n", "nft", {"args": {}})
    hdr = bytes.fromhex("a1646c69737482")  # {"list": [ ... 2 items
    o0, o1, o2 = part("mod", [hdr]), part("+", [cbor_strict.dumps("one")]), part("+", [cbor_strict.dumps("two")])
    mc = tid("adv-order-commit")
    s.tx(mc, [(s.fund(), "")], [(1_000_000, o0[1]), (1_000_000, o1[1]), (1_000_000, o2[1])])
    s.mine()
    nr = s.reveal("n-r", n, [(1_000_000, P(5))])
    s.mine()
    s.tx(tid("adv-order"), [(f"{mc}:0", o0[0]), (f"{mc}:2", o2[0]), (f"{mc}:1", o1[0]), (f"{nr['txid']}:0", "")],
         [(1_000_000, P(5))])
    s.mine("the committer spends the continuation outputs in the order 0, 2, 1: the state is ['two', 'one'] "
           "(each part is fixed at commit time; the order and subset are chosen at reveal, by the committer only)")
    nm = s.commit("nonmin", "nft", {"args": {"nonce": 19}})
    s.mine()
    ss = bytes.fromhex(nm["ss"])
    assert ss[:5] == b"\x04atom"
    s.reveal("nonmin-r", {**nm, "ss": ("4c04" + ss[1:].hex())}, [(1_000_000, P(6))])
    s.mine("'atom' re-pushed with OP_PUSHDATA1 (valid script, MINIMALDATA is only a relay rule): not an envelope, nothing mints")
    out.append(s.out())

    # 18 ----------------------------------------------------------------- rules that follow upstream (1.0)
    s = Sc("upstream-match", "ticker bitwork for ft, args.i, empty request names, events on immutable NFTs, "
           "the first FT of an event")

    def order_differs(k: int) -> bool:
        a, b = tid(s.name + f"fa{k}", "0000"), tid(s.name + f"fb{k}", "0000")
        return (a < b) != (d.parse_compact_id(a + "i0") < d.parse_compact_id(b + "i0"))

    k = next(k for k in range(200) if order_differs(k))
    free = s.commit("free", "ft", {"args": {"request_ticker": "free"}})
    weak = s.commit("weak", "ft", {"args": {"request_ticker": "weak", "bitworkc": "000"}}, prefix="000")
    im = s.commit("im", "nft", {"args": {"i": True}, "v": 1})
    mu = s.commit("mu", "nft", {"args": {"i": 0}, "v": 2})
    i_one = s.commit("i-one", "nft", {"args": {"i": 1}})
    i_str = s.commit("i-str", "nft", {"args": {"i": "yes"}})
    e_realm = s.commit("e-realm", "nft", {"args": {"request_realm": ""}})
    e_cont = s.commit("e-cont", "nft", {"args": {"request_container": ""}})
    fa = s.commit(f"fa{k}", "ft", {"args": {"request_ticker": "aaa", "bitworkc": "0000"}}, prefix="0000")
    fb = s.commit(f"fb{k}", "ft", {"args": {"request_ticker": "bbb", "bitworkc": "0000"}}, prefix="0000")
    s.mine("commits")
    for lbl, c in (("free", free), ("weak", weak), ("i-one", i_one), ("i-str", i_str), ("e-realm", e_realm), ("e-cont", e_cont)):
        s.reveal(lbl + "-r", c, [(1_000_000, P(1))])
    imr = s.reveal("im-r", im, [(1_000_000, P(1))])
    mur = s.reveal("mu-r", mu, [(1_000_000, P(1))])
    far = s.reveal("fa-r", fa, [(1_000_000, P(1))])
    fbr = s.reveal("fb-r", fb, [(1_000_000, P(1))])
    s.mine("an ft with no bitworkc or with 3 digits claims no ticker (no mint); i=1 and i='yes' are set but not true "
           "(no mint); i=0 is not set (a mutable NFT); an empty request_realm or request_container (no mint)")
    mg = s.tx(tid("um-merge"), [(f"{far['txid']}:0", ""), (f"{fbr['txid']}:0", "")], [(2_000_000, P(2))])
    ev = s.commit("ev", "evt", {"msg": "both"})
    s.mine("both tokens land on one output: the second finds no output after the first, so both fill from output 0")
    s.tx(tid("um-evt"), [(f"{ev['txid']}:0", ev["ss"]), (f"{mg['txid']}:0", ""), (f"{imr['txid']}:0", ""),
                          (f"{mur['txid']}:0", "")], [(2_000_000, P(3)), (1_000_000, P(4)), (1_000_000, P(5))])
    s.mine("the event goes on the mutable NFT but not the immutable one, and on the FT that is first in 36-byte id "
           "order (here not the first in compact-id text order)")
    out.append(s.out())

    # 19 ----------------------------------------------------------------- md null (1.1.1)
    s = Sc("md-null", "a dft deploy with md null is fixed mode, as upstream; md false (a boolean) and md 2 are invalid")
    base = {"bitworkc": "0000", "mint_amount": 1_000_000, "mint_height": 0, "max_mints": 3}
    deps = {t: s.commit(t, "dft", {"args": {"request_ticker": t, "md": md, **base}}, prefix="0000")
            for t, md in (("mdnull", None), ("mdzero", 0), ("mdfalse", False), ("mdtwo", 2))}
    s.mine("commits")
    for t, c in deps.items():
        s.reveal(t + "-r", c, [(1_000_000, P(1))])
    s.mine("md null and md 0 deploy in fixed mode; md false and md 2 are invalid (no atomical, no ticker)")
    s.empty(30)
    mn = s.commit("mn", "dmt", {"args": {"mint_ticker": "mdnull"}})
    s.mine("ticker verified")
    s.reveal("mn-r", mn, [(1_000_000, P(2))])
    s.mine("a dmt mints the md-null ticker like any fixed-mode ticker")
    out.append(s.out())

    # 20 ----------------------------------------------------------------- the NAME_WINDOW boundary (1.1.1)
    s = Sc("name-boundary", "a verified ticker is displaced at age exactly NAME_WINDOW by a claim whose commit shares "
           "its block with a lower tx index; later transactions in that block see the new candidate")
    dft_args = {"request_ticker": "edge", "bitworkc": "0000", "mint_amount": 1_000_000, "mint_height": 0, "max_mints": 10}
    eb = s.commit("eb", "dft", {"args": dict(dft_args, nonce=1)}, prefix="0000")
    ea = s.commit("ea", "dft", {"args": dict(dft_args, nonce=2)}, prefix="0000")
    s.mine("block c: both commits for 'edge'; B has tx index 0, A tx index 1")
    s.reveal("ea-r", ea, [(1_000_000, P(1))])
    s.mine("A reveals first: A is the candidate (pending)")
    s.empty(27)
    m1 = s.commit("m1", "dmt", {"args": {"mint_ticker": "edge", "nonce": 1}})
    m2 = s.commit("m2", "dmt", {"args": {"mint_ticker": "edge", "nonce": 2}})
    s.mine("block c+29: two dmt commits")
    s.reveal("m1-r", m1, [(1_000_000, P(4))])
    s.reveal("eb-r", eb, [(1_000_000, P(2))])
    s.reveal("m2-r", m2, [(1_000_000, P(5))])
    s.mine("block c+30: A is verified and the first dmt mints A's token; B reveals at age 30 with the earlier commit "
           "key and displaces A; B is verified at once, so the second dmt mints B's token")
    s.mine("block c+31: B holds the ticker for good")
    out.append(s.out())

    # 21 ----------------------------------------------------------------- payments need a verified parent (1.1.1)
    s = Sc("parent-verified", "a subrealm payment counts only while the parent is the verified candidate for its name, "
           "as upstream; a payment recorded before the parent is displaced stands")
    hb = s.commit("hb", "nft", {"args": {"request_realm": "host", "bitworkc": "0000", "nonce": 1}}, prefix="0000")
    ha = s.commit("ha", "nft", {"args": {"request_realm": "host", "bitworkc": "0000", "nonce": 2}}, prefix="0000")
    so = s.commit("so", "nft", {"args": {"request_realm": "solo", "bitworkc": "0000"}}, prefix="0000")
    s.mine("block c: realm commits; for 'host', B has tx index 0 and A tx index 1")
    har = s.reveal("ha-r", ha, [(1_000_000, P(1))])
    sor = s.reveal("so-r", so, [(1_000_000, P(1))])
    s.mine("A and 'solo' reveal: both candidates are pending")
    aid, sid = f"{ha['txid']}i0", f"{so['txid']}i0"
    pay = P(9)
    rules = {"subrealms": {"rules": [{"p": "[a-z]+", "o": {pay: {"v": 2_000_000}}}]}}
    ma, ms = s.commit("ma", "mod", rules), s.commit("ms", "mod", rules)
    s.mine()
    s.tx(tid("pv-mod-a"), [(f"{ma['txid']}:0", ma["ss"]), (f"{har['txid']}:0", "")], [(1_000_000, P(1))])
    s.tx(tid("pv-mod-s"), [(f"{ms['txid']}:0", ms["ss"]), (f"{sor['txid']}:0", "")], [(1_000_000, P(1))])
    s.mine("both pending realms publish paid rules")
    claims = {n: s.commit(n, "nft", {"args": {"request_subrealm": n, "parent_realm": p, "claim_type": "rule"}})
              for n, p in (("early", aid), ("edge", aid), ("after", aid), ("one", sid))}
    s.mine()
    for n, c in claims.items():
        s.reveal(n + "-r", c, [(1_000_000, P(2))])
    s.mine("four rule claims: three under A, one under 'solo' (rule claims do not need a verified parent)")
    cid = {n: f"{c['txid']}i0" for n, c in claims.items()}
    mk = lambda c: d.payment_marker_script(0x70, d.parse_compact_id(c)).hex()
    s.tx(tid("pv-pay-early"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["early"]))])
    s.tx(tid("pv-pay-one"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["one"]))])
    s.mine("payments for 'early' and 'one' while both parents are pending: not recorded")
    s.empty(23)
    s.tx(tid("pv-pay-edge"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["edge"]))])
    s.reveal("hb-r", hb, [(1_000_000, P(3))])
    s.tx(tid("pv-pay-after"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["after"]))])
    s.tx(tid("pv-pay-one2"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["one"]))])
    s.mine("block c+30: 'edge' is paid while A is the verified candidate; B's reveal (earlier commit key) then "
           "displaces A, so the payment for 'after' is not recorded; 'solo' is verified, so 'one' is paid now")
    s.tx(tid("pv-pay-early2"), [(s.fund(), "")], [(2_000_000, pay), (0, mk(cid["early"]))])
    s.mine("A no longer holds 'host': a new payment for 'early' is not recorded; 'edge' stays paid")
    s.empty(3)
    out.append(s.out())

    # 22 ----------------------------------------------------------------- rule-set scope, o cap, init state (1.1.1)
    s = Sc("rule-sets", "a rules object is valid or not as a whole; a rule with no outputs and no bitwork fails only "
           "the claims it matches first; o holds at most 64 entries; every atomical (an FT too) starts from init")
    pay = P(9)
    any_rules = {"rules": [{"p": "[a-z]+", "bitworkc": "any"}]}
    realm_rules = {
        "free": [{"p": "a[a-z]*"}, {"p": "[b-z][a-z]*", "o": {pay: {"v": 1_000_000}}}],
        "falsy": [{"p": "[a-z]+", "bitworkc": "", "o": {pay: {"v": 1_000_000}}}],
        "upper": [{"p": "[a-z]+", "o": {pay.upper(): {"v": 1_000_000}}}],
        "capa": [{"p": "[a-z]+", "o": {f"00{i:02x}": {"v": 1} for i in range(64)}}],
        "capb": [{"p": "[a-z]+", "o": {f"00{i:02x}": {"v": 1} for i in range(65)}}],
    }
    parents = {r: s.commit(r, "nft", {"args": {"request_realm": r, "bitworkc": "0000"}, "subrealms": {"rules": rl}},
                           prefix="0000") for r, rl in realm_rules.items()}
    parents["ftpar"] = s.commit("ftpar", "dft", {"args": {"request_ticker": "ftpar", "bitworkc": "0000", "mint_amount": 1_000_000,
                                                          "mint_height": 0, "max_mints": 5}, "subrealms": any_rules}, prefix="0000")
    parents["adel"] = s.commit("adel", "nft", {"args": {}, "$a": 1, "subrealms": any_rules})
    parents["atrue"] = s.commit("atrue", "nft", {"args": {}, "$a": True, "subrealms": any_rules})
    s.mine("parents commit with rules in their payload: the payload minus args is each one's init state")
    for r, c in parents.items():
        s.reveal(r + "-r", c, [(1_000_000, P(1))])
    s.mine("parents revealed: realms free, falsy, upper, capa, capb; the dft 'ftpar'; two plain NFTs")
    pid = {r: f"{c['txid']}i0" for r, c in parents.items()}
    subs = [("free", "abc"), ("free", "bob"), ("falsy", "abc"), ("upper", "abc"), ("capa", "abc"), ("capb", "abc"),
            ("ftpar", "kid"), ("adel", "kid"), ("atrue", "kid")]
    cl = {(p, n): s.commit(f"{p}-{n}", "nft", {"args": {"request_subrealm": n, "parent_realm": pid[p], "claim_type": "rule"}})
          for p, n in subs}
    s.mine()
    for (p, n), c in cl.items():
        s.reveal(f"{p}-{n}-r", c, [(1_000_000, P(2))])
    s.mine("'abc' under free matches the free rule first: invalid; 'bob' matches the paid rule: a candidate; "
           "falsy (bitworkc ''), upper (an upper-case o key) and capb (65 o entries) have no valid rules: invalid; "
           "capa (64 entries) is valid; the dft's init rules work; an init with $a 1 folds to nothing; $a true is a set")
    s.empty(27)
    s.tx(tid("rs-pay-bob"), [(s.fund(), "")],
         [(1_000_000, pay), (0, d.payment_marker_script(0x70, d.parse_compact_id(f"{cl[('free', 'bob')]['txid']}i0")).hex())])
    s.mine("'free' is verified, so the payment for 'bob' is recorded")
    s.empty(3)
    out.append(s.out())

    # 23 ----------------------------------------------------------------- zero-value outputs (1.1.1)
    s = Sc("zero-value", "a zero-value spendable output is used with 0 units and records nothing; an nft on a "
           "zero-value input moves under z")
    n = s.commit("n", "nft", {"args": {"nonce": 23}})
    nid = f"{n['txid']}i0"
    fa = s.commit("fa", "ft", {"args": {"request_ticker": "zva", "bitworkc": "0000"}}, prefix="0000")
    fb = s.commit("fb", "ft", {"args": {"request_ticker": "zvb", "bitworkc": "0000"}}, prefix="0000")
    zc = s.commit("z", "z", {nid: {"1": 1}})
    s.mine("commits")
    nr = s.reveal("n-r", n, [(0, P(1))])
    far = s.reveal("fa-r", fa, [(1_000_000, P(1))])
    fbr = s.reveal("fb-r", fb, [(500_000, P(1))])
    s.mine("an nft minted onto a zero-value output 0; two direct fts")
    s.tx(tid("zv-ft"), [(f"{far['txid']}:0", ""), (f"{fbr['txid']}:0", "")], [(1_000_000, P(2)), (0, P(3))])
    s.mine("zva fills output 0; zvb starts at output 1, worth 0: it is used with 0 units, so there is no fallback "
           "and zvb's 500,000 units burn; nothing is recorded on output 1")
    s.tx(tid("zv-z"), [(f"{zc['txid']}:0", zc["ss"]), (f"{nr['txid']}:0", "")], [(1_000_000, P(4)), (1_000_000, P(5))])
    s.mine("z moves the nft from its zero-value input to output 1 (upstream burns it)")
    out.append(s.out())

    # 24 ----------------------------------------------------------------- empty payloads (1.1.1)
    s = Sc("empty-payload", "an empty payload is invalid while input 1 spends an output of the same commit transaction, "
           "so a miner cannot empty a payload by re-encoding a continuation push")

    def part2(op, chunks):
        pushes = d.envelope_pushes(op, chunks)
        red = d.build_committed_redeem(PK, pushes)
        return (b"".join(d.push(q) for q in pushes) + d.push(SIG) + d.push(red)).hex(), d.p2sh_script(red).hex()
    whole = cbor_strict.dumps({"args": {"nonce": 24}})
    e0, e1 = part2("nft", []), part2("+", [whole])
    cts = {k: tid("ep-commit-" + k) for k in ("honest", "cut", "plain", "alone")}
    s.tx(cts["honest"], [(s.fund(), "")], [(1_000_000, e0[1]), (1_000_000, e1[1])])
    s.tx(cts["cut"], [(s.fund(), "")], [(1_000_000, e0[1]), (1_000_000, e1[1])])
    s.tx(cts["plain"], [(s.fund(), "")], [(1_000_000, e0[1]), (1_000_000, P(7))])
    s.tx(cts["alone"], [(s.fund(), "")], [(1_000_000, e0[1])])
    s.mine("commits: the 'nft' part for input 0 carries no chunk; the whole payload is in a '+' part")
    ss1 = bytes.fromhex(e1[0])
    assert ss1[:5] == b"\x04atom"
    s.tx(tid("ep-honest"), [(f"{cts['honest']}:0", e0[0]), (f"{cts['honest']}:1", e1[0])], [(1_000_000, P(1))])
    s.tx(tid("ep-cut"), [(f"{cts['cut']}:0", e0[0]), (f"{cts['cut']}:1", "4c04" + ss1[1:].hex())], [(1_000_000, P(1))])
    s.tx(tid("ep-plain"), [(f"{cts['plain']}:0", e0[0]), (f"{cts['plain']}:1", "")], [(1_000_000, P(1))])
    s.tx(tid("ep-alone"), [(f"{cts['alone']}:0", e0[0]), (s.fund(), "")], [(1_000_000, P(1))])
    s.mine("honest: input 1 completes the payload and it mints; cut: input 1's 'atom' push was re-encoded "
           "(OP_PUSHDATA1), collection stops and the payload would be empty: invalid; plain: input 1 spends the commit "
           "transaction's other output, the payload is empty: invalid; alone: input 1 comes from elsewhere, the empty "
           "payload means {} and a plain nft mints")
    out.append(s.out())

    return out


def main() -> None:
    doc = {"spec": "datomicals ledger", "version": "1.1.1",
           "note": "Apply each step in order to a fresh indexer with the given activation height. "
                   "A step is a block or a rewind of the tip block. 'expect' is the canonical snapshot "
                   "(reference/ledger.py Ledger.snapshot) after that step.",
           "scenarios": scenarios()}
    path = os.path.join(os.path.dirname(__file__), "..", "vectors", "ledger.json")
    with open(path, "w") as f:
        json.dump(doc, f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"wrote {path}: {len(doc['scenarios'])} scenarios")


if __name__ == "__main__":
    main()
