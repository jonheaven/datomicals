"""Stateful reference indexer for Datomicals (spec §9-§13, §18).

This is the executable form of the processing order in spec §18. It reads
abstract blocks (txids given, scripts as hex) so vectors can exercise every
rule without signing real transactions. Script execution is assumed to have
happened (the block was accepted); the indexer only checks what spec §4.3 says.

    led = Ledger(activation=100)
    led.process_block({"height": 100, "hash": "..", "txs": [tx, ...]})
    led.snapshot()            # canonical JSON state, compared by vectors/ledger.json

A tx is {"txid": <display hex>, "inputs": [{"prev": "<txid>:<vout>", "script_sig": hex}],
"outputs": [{"value": int, "script": hex}]}. The first tx of a block is treated as
any other; give it no inputs to model a coinbase.
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional, Tuple

import datomicals as d

REQUEST_KEYS = ("request_realm", "request_subrealm", "request_container", "request_ticker", "request_dmitem")
COMMIT_KEEP = d.GENERAL_REVEAL_WINDOW + 200


def falsy(v: Any) -> bool:
    """Python truthiness as upstream uses it for optional fields (spec §5.3)."""
    return v is None or v is False or (isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0) \
        or v == "" or v == b"" or v == [] or v == {}


def is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def opt(args: Dict[str, Any], k: str) -> Any:
    v = args.get(k)
    return None if falsy(v) else v


def valid_rules(obj: Any) -> Optional[List[Dict[str, Any]]]:
    """Spec §10.6. Returns the rule list, or None when the rules object is unusable."""
    if not isinstance(obj, dict):
        return None
    rules = obj.get("rules")
    if not isinstance(rules, list) or not 1 <= len(rules) <= 100:
        return None
    for r in rules:
        if not isinstance(r, dict) or not d.valid_rule_pattern(r.get("p")):
            return None
        for bk in ("bitworkc", "bitworkr"):
            if bk in r and r[bk] is not None and r[bk] != "any" and d.parse_bitwork(r[bk]) is None:
                return None
        if "o" in r and r["o"] is not None:
            o = r["o"]
            # 1 to MAX_RULE_OUTPUTS entries (spec 1.1.1 §10.6)
            if not isinstance(o, dict) or not o or len(o) > d.MAX_RULE_OUTPUTS:
                return None
            for script_hex, req in o.items():
                if not isinstance(script_hex, str) or len(script_hex) % 2 or len(script_hex) == 0 \
                        or any(ch not in "0123456789abcdef" for ch in script_hex):
                    return None
                if not isinstance(req, dict) or not is_int(req.get("v")) or req["v"] < 0:
                    return None
                if "id" in req and req["id"] is not None and d.parse_compact_id(req["id"]) is None:
                    return None
    return rules


def valid_dmint(obj: Any) -> Optional[Dict[str, Any]]:
    """Spec §10.7."""
    if not isinstance(obj, dict) or obj.get("v") != "1":
        return None
    if not is_int(obj.get("mint_height")) or obj["mint_height"] < 0:
        return None
    m = obj.get("merkle")
    if not isinstance(m, str) or len(m) != 64 or any(c not in "0123456789abcdef" for c in m):
        return None
    if "immutable" in obj and not isinstance(obj["immutable"], bool):
        return None
    if valid_rules(obj) is None:
        return None
    return obj


class Ledger:
    def __init__(self, activation: int = 0):
        self.activation = activation
        self.commits: Dict[Tuple[str, int], Tuple[int, int, bytes]] = {}
        self.utxos: Dict[Tuple[str, int], Dict[str, Any]] = {}
        self.atomicals: Dict[str, Dict[str, Any]] = {}   # compact id -> record
        self.next_number = 0
        self.names: Dict[Tuple[str, str], List[Tuple[int, int, int, str]]] = {}
        self.subnames: Dict[Tuple[str, str, str], List[Dict[str, Any]]] = {}
        self.payments: Dict[str, Dict[str, Any]] = {}
        self.mods: Dict[str, List[Tuple[int, int, Dict[str, Any]]]] = {}
        self.events: Dict[str, List[Tuple[int, int, Dict[str, Any]]]] = {}
        self.mint_counts: Dict[str, int] = {}
        self.dat: Dict[str, Dict[str, Any]] = {}
        self.fps: Dict[int, Tuple[bytes, List[str]]] = {}
        self.txlog: Dict[str, Dict[str, Any]] = {}
        self.height = -1
        self._undo: List[Tuple[int, Dict[str, Any]]] = []

    # ------------------------------------------------------------------ state helpers
    def _state_copy(self) -> Dict[str, Any]:
        return copy.deepcopy({k: v for k, v in self.__dict__.items() if k != "_undo"})

    def rewind(self) -> None:
        """Undo the tip block (spec §13)."""
        h, st = self._undo.pop()
        undo = self._undo
        self.__dict__.update(st)
        self._undo = undo

    def state_at(self, aid: str, height: int) -> Dict[str, Any]:
        """Folded state of `aid` after block `height` (init then mods in chain order)."""
        rec = self.atomicals.get(aid)
        if rec is None:
            return {}
        ups = [rec["init"]] if rec["reveal_height"] <= height else []
        ups += [p for (h, _, p) in self.mods.get(aid, []) if h <= height]
        return d.fold_state(ups)

    def name_status(self, kind: str, name: str, height: int):
        return d.name_status(self.names.get((kind, name), []), height)

    def _paid(self, cand: Dict[str, Any], height: int) -> bool:
        if cand["init"] in ("parent", "bitwork"):
            return True
        p = self.payments.get(cand["id"])
        return p is not None and p["height"] <= height

    def subname_status(self, kind: str, parent: str, name: str, height: int):
        cands = [(c["key"][0], c["key"][1], c["key"][2], c["id"], self._paid(c, height))
                 for c in self.subnames.get((kind, parent, name), [])]
        return d.subname_status(cands, height)

    def parent_verified(self, rec: Dict[str, Any], height: int) -> bool:
        """Spec 1.1.1 §10.5 step 2.5: the candidate's parent resolves to a verified name at
        `height`. An item's parent is a container that is the verified candidate for its name. A
        subrealm's parent is a realm that is the verified candidate for its name, or a subrealm that
        is the verified candidate under its own parent, which must resolve the same way."""
        item = rec["subtype"] == "dmitem"
        pid = rec["parent"]
        while True:
            p = self.atomicals.get(pid)
            if p is None or p["name"] is None:
                return False
            if item:
                return p["subtype"] == "container" and self.name_status("container", p["name"], height) == ("verified", pid)
            if p["subtype"] == "realm":
                return self.name_status("realm", p["name"], height) == ("verified", pid)
            if p["subtype"] != "subrealm":
                return False
            if self.subname_status("subrealm", p["parent"], p["name"], height) != ("verified", pid):
                return False
            pid = p["parent"]

    # ------------------------------------------------------------------ blocks
    def process_block(self, block: Dict[str, Any]) -> None:
        height = block["height"]
        self._undo.append((height, self._state_copy()))
        self.height = height
        if height < self.activation:
            return
        for ti, tx in enumerate(block["txs"]):
            for vo, out in enumerate(tx["outputs"]):
                spk = bytes.fromhex(out["script"])
                if len(spk) == 23 and spk[0] == 0xA9 and spk[1] == 20 and spk[22] == 0x87:
                    self.commits[(tx["txid"], vo)] = (height, ti, spk[2:22])
        for k in [k for k, v in self.commits.items() if v[0] <= height - COMMIT_KEEP]:
            del self.commits[k]
        fp_txids: List[str] = []
        for ti, tx in enumerate(block["txs"]):
            if self._process_tx(tx, ti, height):
                fp_txids.append(tx["txid"])
        prev = self.fps.get(height - 1, (None, []))[0] if height > self.activation else None
        fp = d.block_fingerprint(d.txid_internal(block["hash"]), prev, [d.txid_internal(t) for t in fp_txids])
        self.fps[height] = (fp, fp_txids)

    # ------------------------------------------------------------------ envelope (spec §4.3, §4.4)
    def read_envelope(self, tx: Dict[str, Any], height: int):
        ins = tx["inputs"]
        if not ins:
            return None
        e0 = d.parse_envelope_scriptsig(bytes.fromhex(ins[0]["script_sig"]), None)
        if e0 is None or e0.op == d.OP_CONTINUATION or not e0.signed_all():
            return None
        ptxid, pvout = ins[0]["prev"].split(":")
        c = self.commits.get((ptxid, int(pvout)))
        if c is None or c[2] != d.hash160(e0.redeem):
            return None
        if c[0] < self.activation or height - c[0] > d.GENERAL_REVEAL_WINDOW:
            return None
        chunks = list(e0.chunks)
        for j in range(1, min(len(ins), 1 + d.MAX_CONTINUATIONS)):
            ej = d.parse_envelope_scriptsig(bytes.fromhex(ins[j]["script_sig"]), None)
            if ej is None or ej.op != d.OP_CONTINUATION:
                break
            jt, jv = ins[j]["prev"].split(":")
            if jt != ptxid:
                break
            cj = self.commits.get((jt, int(jv)))
            if cj is None or cj[2] != d.hash160(ej.redeem):
                break
            chunks += ej.chunks
        payload = b"".join(chunks)
        # Spec 1.1.1 §4.4: an empty payload while input 1 spends an output of the same commit
        # transaction is invalid, whatever input 1's scriptSig. Otherwise a miner could re-encode a
        # push of input 1 so that collection stops there and the payload becomes {}.
        if not payload and len(ins) > 1 and ins[1]["prev"].split(":")[0] == ptxid:
            return None
        return {"op": e0.op, "payload": payload, "commit_txid": ptxid, "commit_vout": int(pvout),
                "commit_height": c[0], "commit_tx_index": c[1]}

    # ------------------------------------------------------------------ one transaction (spec §18)
    def _process_tx(self, tx: Dict[str, Any], ti: int, height: int) -> bool:
        txid = tx["txid"]
        outs = [d.TxOut(o["value"], bytes.fromhex(o["script"])) for o in tx["outputs"]]
        # 1. atomicals on the inputs
        held: Dict[int, List[d.HeldAtomical]] = {}
        in_value: Dict[int, int] = {}
        for i, inp in enumerate(tx["inputs"]):
            pt, pv = inp["prev"].split(":")
            u = self.utxos.pop((pt, int(pv)), None)
            if u:
                held[i] = [d.HeldAtomical(a, self.atomicals[a]["type"], n) for a, n in sorted(u["atoms"].items())]
                in_value[i] = u["value"]
        # 2. envelope and payload
        env = self.read_envelope(tx, height)
        op, payload, recognised = None, None, False
        if env is not None:
            try:
                payload = d.decode_payload(env["payload"])
                op, recognised = env["op"], True
            except d.PayloadError:
                pass
        log: Dict[str, Any] = {"height": height, "tx_index": ti}
        if recognised:
            log["op"] = op
        minted: Dict[int, Dict[str, int]] = {}
        # 3. mints
        if op in ("nft", "ft", "dft", "dmt"):
            res = self._mint(op, payload, env, tx, ti, height, outs, held, in_value)
            log["mint"] = res
            if res.get("ok") and res.get("units"):
                minted.setdefault(0, {})[res["id"]] = res["units"]
        # 4. state ops on the NFTs that move
        moving_nfts = sorted({h.id for l in held.values() for h in l if h.kind == "NFT"}, key=d.parse_compact_id)
        if op == "mod":
            for a in moving_nfts:
                r = self.atomicals[a]
                if not r["immutable"] and r["sealed"] is None:
                    self.mods.setdefault(a, []).append((height, ti, copy.deepcopy(payload)))
        elif op == "evt":
            # as upstream: not on immutable NFTs
            for a in moving_nfts:
                if not self.atomicals[a]["immutable"]:
                    self.events.setdefault(a, []).append((height, ti, copy.deepcopy(payload)))
        elif op == "dat":
            aid = f"{env['commit_txid']}i{env['commit_vout']}"
            self.dat[aid] = {"height": height, "txid": txid, "payload": payload}
        # 5. transfers
        tr = d.transfer(held, outs, op if op in ("x", "y", "z", "sl") else None, payload if op in ("y", "z") else None)
        if op == "evt":
            # the first FT: inputs in order, then 36-byte id order (upstream's FIFO list), and only
            # when this transfer puts FT units on an output
            fts = [a for i in sorted(held) for a in sorted({h.id for h in held[i] if h.kind == "FT"}, key=d.parse_compact_id)]
            placed = any(self.atomicals[a]["type"] == "FT" for o in tr.outputs.values() for a in o)
            if fts and placed:
                self.events.setdefault(fts[0], []).append((height, ti, copy.deepcopy(payload)))
        for a in tr.sealed:
            self.atomicals[a]["sealed"] = {"height": height, "txid": txid}
        new_atoms: Dict[int, Dict[str, int]] = {}
        for i, m in tr.outputs.items():
            for a, n in m.items():
                new_atoms.setdefault(i, {})[a] = new_atoms.get(i, {}).get(a, 0) + n
        for i, m in minted.items():
            for a, n in m.items():
                # As upstream: the mint's entry replaces any units of the same token that the
                # transfer put on output 0 (only a dmt can collide). Those units are burned.
                new_atoms.setdefault(i, {})[a] = n
        for i, m in new_atoms.items():
            # NFT entries carry 1; FT entries carry units
            self.utxos[(txid, i)] = {"value": outs[i].value, "script": outs[i].script.hex(), "atoms": m}
        if tr.burned:
            log["burned"] = dict(sorted(tr.burned.items()))
        # 6. payments (0xD3)
        # token payments count what the transfer moved there, not what a dmt minted (§10.5)
        paid = self._payments(tx, height, op, tr.outputs)
        if paid:
            log["payments"] = paid
        touched = recognised or bool(held) or bool(paid)
        if touched:
            self.txlog[txid] = log
        return touched

    # ------------------------------------------------------------------ mints (spec §9, §10)
    def _mint(self, op, payload, env, tx, ti, height, outs, held, in_value) -> Dict[str, Any]:
        def fail(reason: str) -> Dict[str, Any]:
            return {"ok": False, "reason": reason}

        args = payload.get("args", {})
        ch, cti, cv = env["commit_height"], env["commit_tx_index"], env["commit_vout"]
        commit_txid, reveal_txid = env["commit_txid"], tx["txid"]
        aid = f"{commit_txid}i{cv}"
        if not outs or d.is_op_return(outs[0].script):
            return fail("output 0 missing or OP_RETURN")
        bwc, bwr = opt(args, "bitworkc"), opt(args, "bitworkr")
        if bwc is not None and not d.bitwork_matches(commit_txid, bwc):
            return fail("bitworkc not met")
        if bwr is not None and not d.bitwork_matches(reveal_txid, bwr):
            return fail("bitworkr not met")
        reqs = [k for k in REQUEST_KEYS if opt(args, k) is not None]
        if len(reqs) > 1:
            return fail("more than one request_*")
        req = reqs[0] if reqs else None
        immutable = args.get("i") is True
        if op in ("nft", "ft", "dft") and not falsy(args.get("i")) and not immutable:
            return fail("args.i is set but not true")
        parents = opt(args, "parents")
        if parents is not None:
            if not isinstance(parents, dict):
                return fail("parents not a map")
            for pid, minv in parents.items():
                if d.parse_compact_id(pid) is None or not is_int(minv) or minv < 0:
                    return fail("bad parents entry")
                total = sum(in_value[i] for i, l in held.items() if any(h.id == pid for h in l))
                if not any(h.id == pid for l in held.values() for h in l) or total < minv:
                    return fail("parent not spent")
        is_name = req is not None
        if is_name:
            if height - ch > d.NAME_WINDOW:
                return fail("name reveal too late")
            if cv != 0:
                return fail("name commit not at vout 0")

        def need_name_bitwork() -> bool:
            p = d.parse_bitwork(bwc) if bwc is not None else None
            return p is not None and len(p[0]) >= d.NAME_MIN_BITWORKC_PREFIX

        rec: Dict[str, Any] = {
            "id": aid, "type": "NFT", "subtype": None, "number": None,
            "commit_height": ch, "commit_tx_index": cti, "reveal_height": height, "reveal_tx_index": ti,
            "reveal_txid": reveal_txid, "immutable": immutable, "sealed": None, "name": None, "parent": None,
            "init": {k: v for k, v in payload.items() if k != "args"}, "args": args,
        }
        key = (ch, cti, cv)
        units = 0
        after: List = []   # state writes once the mint is certain

        if op == "nft":
            if any(args.get(k) == "" for k in ("request_realm", "request_subrealm", "request_container", "request_dmitem")):
                return fail("empty request_* name")
            if req == "request_ticker":
                return fail("request_ticker on nft")
            if req in ("request_realm", "request_container"):
                kind = "realm" if req == "request_realm" else "container"
                name = args[req]
                ok = d.valid_realm(name) if kind == "realm" else d.valid_subname(name)
                if not ok:
                    return fail("invalid name")
                if immutable:
                    return fail("immutable name")
                if not need_name_bitwork():
                    return fail("name needs bitworkc >= 4 hex digits")
                if any(c[:3] < key for c in self.names.get((kind, name), [])):
                    return fail("earlier commit already claims the name")
                rec["subtype"], rec["name"] = kind, name
                after.append(("name", kind, name))
            elif req in ("request_subrealm", "request_dmitem"):
                kind = "subrealm" if req == "request_subrealm" else "dmitem"
                name = args[req]
                if not d.valid_subname(name):
                    return fail("invalid name")
                if kind == "subrealm" and immutable:
                    return fail("immutable subrealm")
                pkey = "parent_realm" if kind == "subrealm" else "parent_container"
                parent = args.get(pkey)
                if d.parse_compact_id(parent) is None or parent not in self.atomicals:
                    return fail("parent is not an atomical")
                init = None
                rule = None
                if kind == "subrealm" and args.get("claim_type") == "direct":
                    if not any(h.id == parent for l in held.values() for h in l):
                        return fail("direct claim without the parent on an input")
                    init = "parent"
                elif kind == "subrealm" and args.get("claim_type") != "rule":
                    return fail("claim_type must be direct or rule")
                else:
                    if kind == "dmitem":
                        dm = valid_dmint(self.state_at(parent, height - 1).get("dmint"))
                        if dm is None:
                            return fail("container has no valid dmint")
                        if ch < dm["mint_height"] or height < dm["mint_height"]:
                            return fail("before container mint_height")
                        if dm.get("immutable") and not immutable:
                            return fail("container needs immutable items")
                        main = args.get("main")
                        blob = payload.get(main) if isinstance(main, str) and main != "args" else None
                        if isinstance(blob, dict) and isinstance(blob.get("$d"), (bytes, bytearray)):
                            blob = blob["$d"]
                        if not isinstance(blob, (bytes, bytearray)) or not blob:
                            return fail("main is not a byte string field")
                        combo = d.verify_dmitem(dm["merkle"], name, bwc, bwr, main, bytes(blob), args.get("proof"))
                        if combo is None:
                            return fail("proof does not reach merkle")
                        rules = valid_rules(self.state_at(parent, ch - d.RULES_DELAY).get("dmint"))
                    else:
                        rules = valid_rules(self.state_at(parent, ch - d.RULES_DELAY).get("subrealms"))
                    if rules is None:
                        return fail("parent has no valid rules")
                    rule = next((r for r in rules if d.rule_matches(r["p"], name)), None)
                    if rule is None:
                        return fail("no rule matches")
                    rc, rr = rule.get("bitworkc"), rule.get("bitworkr")
                    if rc not in (None, "any") and bwc != rc:
                        return fail("rule bitworkc not met")
                    if rr not in (None, "any") and bwr != rr:
                        return fail("rule bitworkr not met")
                    if rule.get("o"):
                        init = None
                    elif rc is not None or rr is not None:
                        init = "bitwork"
                    else:
                        return fail("rule has no outputs and no bitwork")
                st, _ = self.subname_status(kind, parent, name, height)
                if st in ("verified", "pending_previous_candidate_payment"):
                    return fail("name already taken")
                rec["subtype"], rec["name"], rec["parent"] = kind, name, parent
                after.append(("sub", kind, parent, name, init, rule))
        elif op in ("ft", "dft"):
            if req != "request_ticker":
                return fail("ft/dft needs request_ticker and nothing else")
            name = args["request_ticker"]
            if not d.valid_ticker(name):
                return fail("invalid ticker")
            if immutable:
                return fail("immutable ft")
            rec["type"] = "FT"
            # every ticker claim needs bitworkc, the direct ft too (upstream's is_name_type_require_bitwork)
            if not need_name_bitwork():
                return fail("name needs bitworkc >= 4 hex digits")
            if op == "dft":
                ma, mh, mm = args.get("mint_amount"), args.get("mint_height"), args.get("max_mints")
                if not is_int(ma) or not d.DFT_MINT_AMOUNT_MIN <= ma <= d.DFT_MINT_AMOUNT_MAX:
                    return fail("bad mint_amount")
                if not is_int(mh) or not 0 <= mh <= d.DFT_MINT_HEIGHT_MAX:
                    return fail("bad mint_height")
                if not is_int(mm) or not 1 <= mm <= d.DFT_MAX_MINTS_MAX:
                    return fail("bad max_mints")
                mbc, mbr = opt(args, "mint_bitworkc"), opt(args, "mint_bitworkr")
                for b in (mbc, mbr):
                    if b is not None and d.parse_bitwork(b) is None:
                        return fail("bad mint bitwork")
                md = args.get("md")
                dft = {"mint_amount": ma, "mint_height": mh, "max_mints": mm, "mint_bitworkc": mbc,
                       "mint_bitworkr": mbr, "mode": "fixed"}
                if md is not None and not (is_int(md) and md in (0, 1)):
                    return fail("bad md")
                if md == 1:
                    bv = args.get("bv")
                    bci, bri = args.get("bci", 0), args.get("bri", 0)
                    bcs, brs = args.get("bcs", 64), args.get("brs", 64)
                    if not isinstance(bv, str) or len(bv) < 4 or len(bv) > 64 or any(c not in "0123456789abcdef" for c in bv):
                        return fail("bad bv")
                    for x in (bci, bri):
                        if not is_int(x) or not 0 <= x <= 64:
                            return fail("bad increment")
                    if bci == 0 and bri == 0:
                        return fail("perpetual needs an increment")
                    if bci and (not is_int(bcs) or not 64 <= bcs <= 256):
                        return fail("bad bcs")
                    if bri and (not is_int(brs) or not 64 <= brs <= 256):
                        return fail("bad brs")
                    if mbc is not None or mbr is not None:
                        return fail("perpetual with mint bitwork")
                    if mm > d.DFT_PERPETUAL_MAX_MINTS_MAX:
                        return fail("perpetual max_mints too high")
                    maxg = args.get("maxg")
                    if maxg is not None and (not is_int(maxg) or not 1 <= maxg <= d.DFT_MAX_MINTS_MAX):
                        return fail("bad maxg")
                    dft.update({"mode": "perpetual", "bv": bv, "bci": bci, "bri": bri, "bcs": bcs, "brs": brs,
                                "maxg": maxg})
                    dft["max_supply"] = ma * maxg if maxg is not None else None
                else:
                    dft["max_supply"] = ma * mm
                rec["subtype"], rec["dft"] = "decentralized", dft
            else:
                rec["subtype"] = "direct"
                units = outs[0].value
            if any(c[:3] < key for c in self.names.get(("ticker", name), [])):
                return fail("earlier commit already claims the ticker")
            rec["name"] = name
            after.append(("name", "ticker", name))
        elif op == "dmt":
            return self._dmt(args, env, tx, height, outs, bwc, bwr)
        # ---- success
        rec["number"] = self.next_number
        self.next_number += 1
        self.atomicals[aid] = rec
        for a in after:
            if a[0] == "name":
                self.names.setdefault((a[1], a[2]), []).append((ch, cti, cv, aid))
            else:
                _, kind, parent, name, init, rule = a
                self.subnames.setdefault((kind, parent, name), []).append(
                    {"key": key, "id": aid, "init": init, "rule": rule})
        return {"ok": True, "id": aid, "number": rec["number"], "units": units if rec["type"] == "FT" else 1}

    def _dmt(self, args, env, tx, height, outs, bwc, bwr) -> Dict[str, Any]:
        def fail(reason):
            return {"ok": False, "reason": reason}
        t = args.get("mint_ticker")
        if not d.valid_ticker(t):
            return fail("bad mint_ticker")
        st, lead = self.name_status("ticker", t, height)
        if st != "verified" or self.atomicals[lead].get("subtype") != "decentralized":
            return fail("ticker not verified or not a dft")
        dft = self.atomicals[lead]["dft"]
        ch = env["commit_height"]
        if height < dft["mint_height"] or ch < dft["mint_height"]:
            return fail("before mint_height")
        if env["commit_vout"] != 0:
            return fail("dmt commit not at vout 0")
        count = self.mint_counts.get(lead, 0)
        cap = dft["maxg"] if dft["mode"] == "perpetual" else dft["max_mints"]
        if cap is not None and count >= cap:
            return fail("fully minted")
        if outs[0].value != dft["mint_amount"]:
            return fail("output 0 value != mint_amount")
        if dft["mode"] == "perpetual":
            if dft["bci"]:
                ok, _ = d.perpetual_txid_ok(env["commit_txid"], dft["bv"], count, dft["max_mints"], dft["bci"], dft["bcs"])
                if not ok:
                    return fail("perpetual bitworkc not met")
            if dft["bri"]:
                ok, _ = d.perpetual_txid_ok(tx["txid"], dft["bv"], count, dft["max_mints"], dft["bri"], dft["brs"])
                if not ok:
                    return fail("perpetual bitworkr not met")
        else:
            if dft["mint_bitworkc"] is not None and not d.bitwork_matches(env["commit_txid"], dft["mint_bitworkc"]):
                return fail("mint_bitworkc not met")
            if dft["mint_bitworkr"] is not None and not d.bitwork_matches(tx["txid"], dft["mint_bitworkr"]):
                return fail("mint_bitworkr not met")
        self.mint_counts[lead] = count + 1
        return {"ok": True, "id": lead, "units": dft["mint_amount"], "mint_index": count}

    # ------------------------------------------------------------------ payments (spec §10.5)
    def _payments(self, tx, height, op, moved) -> List[Dict[str, Any]]:
        if op == "y":
            return []
        done = []
        # Only the first output that is a payment marker is read (upstream
        # get_atomical_id_for_payment_marker_if_found). Later markers are ignored,
        # so one transaction pays for at most one candidate.
        marker = None
        for out in tx["outputs"]:
            marker = d.parse_payment_marker(bytes.fromhex(out["script"]))
            if marker is not None:
                break
        for m in [marker] if marker is not None else []:
            kind, id36 = m
            cid = d.compact_id(id36)
            if cid in self.payments:
                continue
            rec = self.atomicals.get(cid)
            if rec is None or rec["subtype"] != kind:
                continue
            cand = next((c for c in self.subnames.get((kind, rec["parent"], rec["name"]), []) if c["id"] == cid), None)
            if cand is None or cand["init"] is not None or not cand["rule"] or not cand["rule"].get("o"):
                continue
            if height > cand["key"][0] + d.SUBNAME_PAYMENT_WINDOW:
                continue
            ok = True
            for script_hex, req in cand["rule"]["o"].items():
                need, tok = req["v"], req.get("id")
                hit = False
                for i, o2 in enumerate(tx["outputs"]):
                    if o2["script"] != script_hex:
                        continue
                    have = moved.get(i, {}).get(tok, 0) if tok else o2["value"]
                    if have >= need:
                        hit = True
                        break
                if not hit:
                    ok = False
                    break
            # the parent must resolve to a verified realm or container now (as upstream)
            if ok and self.parent_verified(rec, height):
                self.payments[cid] = {"height": height, "txid": tx["txid"]}
                done.append(cid)
        return done

    # ------------------------------------------------------------------ canonical snapshot
    def snapshot(self) -> Dict[str, Any]:
        h = self.height
        atoms = {}
        for aid, r in sorted(self.atomicals.items()):
            a = {"number": r["number"], "type": r["type"], "subtype": r["subtype"]}
            if r["name"] is not None:
                a["name"] = r["name"]
            if r["parent"] is not None:
                a["parent"] = r["parent"]
            if r["sealed"] is not None:
                a["sealed"] = r["sealed"]["height"]
            if r["type"] == "FT" and r["subtype"] == "decentralized":
                a["mints"] = self.mint_counts.get(aid, 0)
            st = self.state_at(aid, h)
            if self.mods.get(aid):
                a["state"] = _jsonable(st)
            if self.events.get(aid):
                a["events"] = len(self.events[aid])
            atoms[aid] = a
        utxos = {f"{t}:{v}": dict(sorted(u["atoms"].items())) for (t, v), u in sorted(self.utxos.items())}
        names = {}
        for (kind, name) in sorted(self.names):
            st, lead = self.name_status(kind, name, h)
            names[f"{kind}:{name}"] = {"status": st, "id": lead}
        for (kind, parent, name) in sorted(self.subnames):
            st, lead = self.subname_status(kind, parent, name, h)
            names[f"{kind}:{parent}:{name}"] = {"status": st, "id": lead}
        out = {"height": h, "atomicals": atoms, "utxos": utxos, "names": names,
               "payments": {k: v["height"] for k, v in sorted(self.payments.items())},
               "dat": sorted(self.dat)}
        if h in self.fps:
            out["fingerprint"] = self.fps[h][0].hex()
        return out


def _jsonable(v: Any) -> Any:
    if isinstance(v, (bytes, bytearray)):
        return {"$b": bytes(v).hex()}
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [_jsonable(x) for x in v]
    return v
