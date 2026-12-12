"""Datomicals reference helpers (Python 3.10+).

Original code written for this repository. It follows the rules in ../spec.md and
the behaviour of the Atomicals reference indexer (atomicals-electrumx, MIT) where the
spec says the rule is unchanged. Nothing here is copied from atomicals-electrumx.

Dependencies: none beyond the standard library (cbor_strict.py implements the §5.1 CBOR profile).
This module is a reference for test vectors, not an indexer: it holds no database,
does no networking and does not verify signatures (a confirmed block already did).
"""
from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cbor_strict

# ---------------------------------------------------------------------------
# Constants (spec §3)
# ---------------------------------------------------------------------------

MARKER = b"atom"
ACTIVATION_HEIGHT_MAINNET = 6_479_550   # chosen 2026-11-30 at tip 6,479,481 at 19:26 UTC
MAX_CONTINUATIONS = 63                  # input 0 + at most 63 '+' inputs
OPS_MINT = {"nft", "ft", "dft", "dmt"}
OPS_ALL = {"nft", "ft", "dft", "dmt", "dat", "mod", "evt", "sl", "x", "y", "z"}
OP_CONTINUATION = "+"

GENERAL_REVEAL_WINDOW = 1000      # Atomicals: 100 blocks (10-minute blocks)
NAME_WINDOW = 30                  # Atomicals: 3 blocks
SUBNAME_PAYMENT_WINDOW = 150      # Atomicals: 15 blocks
NAME_MIN_BITWORKC_PREFIX = 4
RULES_DELAY = 1                   # rules are read as of commit_height - 1
MAX_RULE_OUTPUTS = 64             # entries in one rule's `o` map (spec 1.1.1 §10.6); upstream has no cap

DFT_MINT_AMOUNT_MIN = 100_000             # 0.001 DOGE, the hard dust limit
DFT_MINT_AMOUNT_MAX = 1_000_000_000_000   # 10,000 DOGE
DFT_MAX_MINTS_MAX = 21_000_000
DFT_PERPETUAL_MAX_MINTS_MAX = 100_000
DFT_MINT_HEIGHT_MAX = 100_000_000

MAX_SCRIPT_ELEMENT_SIZE = 520
MAX_STANDARD_SCRIPTSIG = 1650
P2SH_VERSION_MAINNET = 0x16
P2SH_VERSION_TESTNET = 0xC4

PAYMENT_CODE = 0xD3
PAYMENT_VERSION = 0x01
PAYMENT_KIND_SUBREALM = 0x70  # 'p'
PAYMENT_KIND_DMITEM = 0x64    # 'd'

OP_0 = 0x00
OP_PUSHDATA1 = 0x4C
OP_PUSHDATA2 = 0x4D
OP_PUSHDATA4 = 0x4E
OP_1NEGATE = 0x4F
OP_1 = 0x51
OP_16 = 0x60
OP_RETURN = 0x6A
OP_EQUAL = 0x87
OP_EQUALVERIFY = 0x88
OP_HASH160 = 0xA9
OP_CHECKSIGVERIFY = 0xAD


# ---------------------------------------------------------------------------
# Hashes and encodings
# ---------------------------------------------------------------------------

def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def sha256d(b: bytes) -> bytes:
    return sha256(sha256(b))


def hash160(b: bytes) -> bytes:
    return hashlib.new("ripemd160", sha256(b)).digest()


_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def base58check(version: int, payload: bytes) -> str:
    raw = bytes([version]) + payload
    raw += sha256d(raw)[:4]
    n = int.from_bytes(raw, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = _B58[r] + out
    pad = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * pad + out


def txid_hex(txid_internal: bytes) -> str:
    """Display order (what explorers print) from internal byte order."""
    return txid_internal[::-1].hex()


def txid_internal(txid_display: str) -> bytes:
    return bytes.fromhex(txid_display)[::-1]


# ---------------------------------------------------------------------------
# Script pushes
# ---------------------------------------------------------------------------

def push(data: bytes) -> bytes:
    """Minimal push (SCRIPT_VERIFY_MINIMALDATA), as a scriptSig or redeem literal."""
    n = len(data)
    if n == 0:
        return bytes([OP_0])
    if n == 1 and 1 <= data[0] <= 16:
        return bytes([OP_1 + data[0] - 1])
    if n == 1 and data[0] == 0x81:
        return bytes([OP_1NEGATE])
    if n <= 75:
        return bytes([n]) + data
    if n <= 255:
        return bytes([OP_PUSHDATA1, n]) + data
    if n <= MAX_SCRIPT_ELEMENT_SIZE:
        return bytes([OP_PUSHDATA2]) + n.to_bytes(2, "little") + data
    raise ValueError("push larger than 520 bytes")


def parse_pushes(script: bytes) -> Optional[List[bytes]]:
    """Return the data of every push, or None if the script is not push-only or
    any push is not minimally encoded."""
    out: List[bytes] = []
    i = 0
    while i < len(script):
        op = script[i]
        i += 1
        if op == OP_0:
            data = b""
        elif 1 <= op <= 75:
            data = script[i:i + op]
            if len(data) != op:
                return None
            i += op
        elif op == OP_PUSHDATA1:
            if i + 1 > len(script):
                return None
            n = script[i]
            data = script[i + 1:i + 1 + n]
            if len(data) != n:
                return None
            i += 1 + n
        elif op == OP_PUSHDATA2:
            if i + 2 > len(script):
                return None
            n = int.from_bytes(script[i:i + 2], "little")
            data = script[i + 2:i + 2 + n]
            if len(data) != n:
                return None
            i += 2 + n
        elif op == OP_PUSHDATA4:
            return None  # never minimal for <= 520 bytes; never standard
        elif op == OP_1NEGATE:
            data = b"\x81"
        elif OP_1 <= op <= OP_16:
            data = bytes([op - OP_1 + 1])
        else:
            return None
        if len(data) > MAX_SCRIPT_ELEMENT_SIZE:
            return None  # above the 520-byte element limit: not a valid push (dogex does the same)
        out.append(data)
    # minimality: re-encode and compare
    if b"".join(push(d) for d in out) != script:
        return None
    return out


# ---------------------------------------------------------------------------
# Committed lock (the Doginals committed envelope, spec §4.2)
# ---------------------------------------------------------------------------

def redeem_literal_check(data: bytes) -> bytes:
    if len(data) <= 20:
        return push(data) + bytes([OP_EQUALVERIFY])
    return bytes([OP_HASH160, 20]) + hash160(data) + bytes([OP_EQUALVERIFY])


def build_committed_redeem(pubkey33: bytes, pushes: Sequence[bytes]) -> bytes:
    if len(pubkey33) != 33 or pubkey33[0] not in (2, 3):
        raise ValueError("compressed public key required")
    r = bytes([33]) + pubkey33 + bytes([OP_CHECKSIGVERIFY])
    for p in reversed(pushes):
        r += redeem_literal_check(p)
    r += bytes([OP_1])
    if len(r) > MAX_SCRIPT_ELEMENT_SIZE:
        raise ValueError(f"redeem script {len(r)} bytes > 520")
    return r


def redeem_binds(redeem: bytes, pushes: Sequence[bytes]) -> bool:
    """Shape check: redeem is exactly the committed lock for these pushes, with any
    compressed key."""
    if len(redeem) < 36 or redeem[0] != 33 or redeem[1] not in (2, 3) or redeem[34] != OP_CHECKSIGVERIFY:
        return False
    try:
        expect = build_committed_redeem(redeem[1:34], pushes)
    except ValueError:
        return False
    return expect == redeem


def p2sh_script(redeem: bytes) -> bytes:
    return bytes([OP_HASH160, 20]) + hash160(redeem) + bytes([OP_EQUAL])


def p2sh_address(redeem: bytes, version: int = P2SH_VERSION_MAINNET) -> str:
    return base58check(version, hash160(redeem))


def envelope_pushes(op: str, chunks: Sequence[bytes]) -> List[bytes]:
    return [MARKER, op.encode()] + list(chunks)


def chunk_payload(payload: bytes, sizes: Sequence[int]) -> List[bytes]:
    out, i = [], 0
    for s in sizes:
        if i >= len(payload):
            break
        out.append(payload[i:i + s])
        i += s
    if i < len(payload):
        raise ValueError("sizes do not cover payload")
    return out


@dataclass
class Envelope:
    op: str
    chunks: List[bytes]
    redeem: bytes
    sig: bytes = b""

    def signed_all(self) -> bool:
        """Spec §4.3 rule 6 (input 0 only): the hash-type byte is exactly 0x01."""
        return self.sig[-1:] == b"\x01"


def parse_envelope_scriptsig(script_sig: bytes, prevout_script: Optional[bytes]) -> Optional[Envelope]:
    """Spec §4.3. prevout_script is the scriptPubKey being spent (needed for the
    P2SH check); pass None only in tests that skip it."""
    pushes = parse_pushes(script_sig)
    if pushes is None or len(pushes) < 4:
        return None
    redeem, env = pushes[-1], pushes[:-2]
    if env[0] != MARKER:
        return None
    try:
        op = env[1].decode("ascii")
    except UnicodeDecodeError:
        return None
    if op not in OPS_ALL and op != OP_CONTINUATION:
        return None
    if not redeem_binds(redeem, env):
        return None
    if prevout_script is not None and prevout_script != p2sh_script(redeem):
        return None
    return Envelope(op=op, chunks=env[2:], redeem=redeem, sig=pushes[-2])


# ---------------------------------------------------------------------------
# Payload (spec §5)
# ---------------------------------------------------------------------------

class PayloadError(ValueError):
    pass


def _contains_bytes(v: Any) -> bool:
    if isinstance(v, (bytes, bytearray)):
        return True
    if isinstance(v, dict):
        return any(_contains_bytes(k) or _contains_bytes(x) for k, x in v.items())
    if isinstance(v, list):
        return any(_contains_bytes(x) for x in v)
    return False


def decode_payload(payload: bytes) -> Dict[str, Any]:
    """Spec §5: one item in the §5.1 strict CBOR profile, a map with text keys,
    args/meta/ctx/init maps, no byte strings in meta/ctx."""
    if len(payload) == 0:
        return {}
    try:
        obj = cbor_strict.loads(payload)
    except cbor_strict.CborError as e:
        msg = str(e)
        if msg in ("trailing bytes after CBOR item", "duplicate map key"):
            raise PayloadError(msg) from None
        raise PayloadError(f"malformed CBOR: {msg}") from None
    if not isinstance(obj, dict):
        raise PayloadError("payload is not a map")
    for name in ("meta", "args", "ctx", "init"):
        if name in obj and not isinstance(obj[name], dict):
            raise PayloadError(f"{name} is not a map")
    for name in ("meta", "ctx"):
        if name in obj and _contains_bytes(obj[name]):
            raise PayloadError(f"{name} contains a byte string")
    return obj


def atomical_id_bytes(commit_txid_internal: bytes, vout: int) -> bytes:
    return commit_txid_internal + vout.to_bytes(4, "little")


def compact_id(id36: bytes) -> str:
    return f"{txid_hex(id36[:32])}i{int.from_bytes(id36[32:], 'little')}"


_COMPACT_RE = re.compile(r"[0-9a-f]{64}i(0|[1-9][0-9]{0,5})")


def parse_compact_id(s: Any) -> Optional[bytes]:
    # fullmatch: with re.match, "$" would also accept a trailing newline (as in Appendix A13)
    if not isinstance(s, str) or not _COMPACT_RE.fullmatch(s):
        return None
    n = int(s[65:])
    if n > 100000:
        return None
    return txid_internal(s[:64]) + n.to_bytes(4, "little")


# ---------------------------------------------------------------------------
# Bitwork (spec §8)
# ---------------------------------------------------------------------------

_BW_PREFIX = re.compile(r"^[0-9a-f]{1,64}$")
_BW_EXT = re.compile(r"[0-9]{1,2}")  # decimal, value 0..15 (upstream int() also takes "+1", " 1"; those are rejected here)


def parse_bitwork(s: Any) -> Optional[Tuple[str, int]]:
    if not isinstance(s, str) or s.count(".") > 1:
        return None
    parts = s.split(".")
    prefix = parts[0]
    if not _BW_PREFIX.fullmatch(prefix):
        return None
    ext = 0
    if len(parts) == 2:
        if not _BW_EXT.fullmatch(parts[1]):
            return None
        ext = int(parts[1])
        if ext > 15:
            return None
        if ext and len(prefix) == 64:  # no digit left to compare (upstream raises IndexError)
            return None
    return prefix, ext


def bitwork_matches(txid_display: str, rule: str) -> bool:
    p = parse_bitwork(rule)
    if p is None:
        return False
    prefix, ext = p
    if not txid_display.startswith(prefix):
        return False
    if ext == 0:
        return True
    if len(prefix) >= 64:
        return False
    return int(txid_display[len(prefix)], 16) >= ext


def bitwork_expected_tries(rule: str) -> Optional[float]:
    p = parse_bitwork(rule)
    if p is None:
        return None
    prefix, ext = p
    return 16 ** len(prefix) * 16 / (16 - ext)


def bitwork_from_target(vec: str, target: int) -> str:
    """Perpetual-mode target (in 1/16 hex digits) -> bitwork string."""
    if target < 16:
        raise ValueError("target < 16")
    padded = vec.ljust(32, "0")
    full, rem = divmod(target, 16)
    prefix = padded[:full] if full < 32 else padded
    return f"{prefix}.{rem}" if rem else prefix


def perpetual_expected_bitwork(vec: str, mints_so_far: int, max_mints: int, inc: int, start: int) -> str:
    if not 64 <= start <= 256 or not 1 <= max_mints <= DFT_PERPETUAL_MAX_MINTS_MAX or not 1 <= inc <= 64:
        raise ValueError("bad perpetual parameters")
    return bitwork_from_target(vec, start + (mints_so_far // max_mints) * inc)


def perpetual_next_bitwork(vec: str, current: str) -> str:
    prefix, _ = parse_bitwork(current)  # type: ignore[misc]
    padded = vec.ljust(32, "0")
    return padded if len(prefix) >= 31 else padded[:len(prefix) + 1]


def perpetual_txid_ok(txid_display: str, vec: str, mints_so_far: int, max_mints: int, inc: int, start: int) -> Tuple[bool, Optional[str]]:
    need = perpetual_expected_bitwork(vec, mints_so_far, max_mints, inc, start)
    if bitwork_matches(txid_display, need):
        return True, need
    nxt = perpetual_next_bitwork(vec, need)
    if bitwork_matches(txid_display, nxt):
        return True, nxt
    return False, None


# ---------------------------------------------------------------------------
# Names (spec §10)
# ---------------------------------------------------------------------------

_TICKER = re.compile(r"[a-z0-9]{1,21}")
_REALM = re.compile(r"[a-z][a-z0-9\-]{0,63}")
_SUBNAME = re.compile(r"[a-z0-9][a-z0-9\-]{0,63}")


def valid_ticker(s: Any) -> bool:
    return isinstance(s, str) and _TICKER.fullmatch(s) is not None


def _namebase(s: Any) -> bool:
    return isinstance(s, str) and 0 < len(s) <= 64 and s[0] != "-" and s[-1] != "-"


def valid_realm(s: Any) -> bool:
    return _namebase(s) and _REALM.fullmatch(s) is not None


def valid_subname(s: Any) -> bool:
    """subrealm, container and container item names"""
    return _namebase(s) and _SUBNAME.fullmatch(s) is not None


# Rule patterns: a restricted regular-expression subset (spec §10.6) with one reading in every
# implementation. A class is read left to right, the way Python's re reads it: "x-y" is a range when
# a character follows the "-" before "]", and any other "-" is a literal. A range must not run
# backwards. There are no class set operators ("--" is never a difference, as it is in Rust's regex
# crate). Matching is a full match that never backtracks (linear in the pattern, at most quadratic in
# the name): a pattern of 49 ".*" atoms is valid, and re.fullmatch already takes 35 s on 12 of them.
_RULE_ATOM = re.compile(
    r"(?:\[([a-z0-9\-]+)\]|([a-z0-9\-])|(\.))(?:(\*)|(\+)|(\?)|\{([0-9]{1,2})(?:(,)([0-9]{0,2}))?\})?"
)


def _class_ranges(body: str) -> Optional[List[Tuple[str, str]]]:
    """The ranges of a class body, or None when one runs backwards ("z-a"; "a--" is a..'-')."""
    out, i = [], 0
    while i < len(body):
        lo = body[i]
        if i + 2 < len(body) and body[i + 1] == "-":
            hi = body[i + 2]
            if hi < lo:
                return None
            out.append((lo, hi))
            i += 3
        else:
            out.append((lo, lo))
            i += 1
    return out


def _compile_rule_pattern(p: Any) -> Optional[List[Tuple[Optional[List[Tuple[str, str]]], int, Optional[int]]]]:
    """[(ranges or None for ".", min, max or None)] for a valid pattern, else None."""
    if not isinstance(p, str) or not 1 <= len(p) <= 100:
        return None
    body = p[1:] if p.startswith("^") else p
    body = body[:-1] if body.endswith("$") else body
    if not body:
        return None
    atoms = []
    i = 0
    while i < len(body):
        m = _RULE_ATOM.match(body, i)
        if not m:
            return None
        if m.group(1) is not None:
            atom = _class_ranges(m.group(1))
            if atom is None:
                return None
        elif m.group(2) is not None:
            atom = [(m.group(2), m.group(2))]
        else:
            atom = None
        if m.group(4):
            lo, hi = 0, None
        elif m.group(5):
            lo, hi = 1, None
        elif m.group(6):
            lo, hi = 0, 1
        elif m.group(7) is not None:
            lo = int(m.group(7))
            hi = lo if m.group(8) is None else (int(m.group(9)) if m.group(9) else None)
            if hi is not None and hi < lo:
                return None
        else:
            lo, hi = 1, 1
        atoms.append((atom, lo, hi))
        i = m.end()
    return atoms


def valid_rule_pattern(p: Any) -> bool:
    return _compile_rule_pattern(p) is not None


def rule_matches(p: str, name: str) -> bool:
    """Full match of the whole name. Gives what re.fullmatch gives for every valid pattern, in time
    linear in the pattern and at most quadratic in the name (names are at most 64 characters)."""
    atoms = _compile_rule_pattern(p)
    if atoms is None or not isinstance(name, str):
        return False
    reach = {0}
    for atom, lo, hi in atoms:
        nxt = set()
        for start in reach:
            k = 0
            while True:
                if k >= lo:
                    nxt.add(start + k)
                if (hi is not None and k == hi) or start + k >= len(name):
                    break
                ch = name[start + k]
                # "." is any character but a newline, as in re
                hit = ch != "\n" if atom is None else any(a <= ch <= b for a, b in atom)
                if not hit:
                    break
                k += 1
        reach = nxt
        if not reach:
            return False
    return len(name) in reach


# ---------------------------------------------------------------------------
# Transfers (spec §7)
# ---------------------------------------------------------------------------

def is_op_return(script: bytes) -> bool:
    return (len(script) > 0 and script[0] == OP_RETURN) or script[:2] == b"\x00\x6a"


@dataclass
class TxOut:
    value: int
    script: bytes = b"\x76\xa9\x14" + b"\x00" * 20 + b"\x88\xac"


@dataclass
class HeldAtomical:
    """One atomical sitting on a spent input. value = units it carries there."""
    id: str         # compact id
    kind: str       # "NFT" or "FT"
    value: int


def _ft_order(inputs: Dict[int, List[HeldAtomical]]) -> List[str]:
    seen, order = set(), []
    for idx in sorted(inputs):
        for a in sorted({h.id for h in inputs[idx] if h.kind == "FT"}, key=lambda c: parse_compact_id(c)):
            if a not in seen:
                seen.add(a)
                order.append(a)
    return order


def _assign_from(total: int, outs: Sequence[TxOut], start: int) -> Tuple[List[Tuple[int, int]], int]:
    """Color outputs from `start`, skipping OP_RETURN outputs. Returns
    ([(out_idx, units)], burned)."""
    got, remaining = [], total
    for i in range(start, len(outs)):
        if remaining <= 0:
            break
        if is_op_return(outs[i].script):
            continue
        take = min(outs[i].value, remaining)
        got.append((i, take))
        remaining -= take
    return got, remaining


@dataclass
class TransferResult:
    outputs: Dict[int, Dict[str, int]] = field(default_factory=dict)  # out_idx -> {id: units}
    burned: Dict[str, int] = field(default_factory=dict)
    sealed: List[str] = field(default_factory=list)

    def add(self, i: int, aid: str, units: int) -> None:
        if units <= 0:
            return
        self.outputs.setdefault(i, {})
        self.outputs[i][aid] = self.outputs[i].get(aid, 0) + units

    def as_json(self) -> Dict[str, Any]:
        return {
            "outputs": {str(k): dict(sorted(v.items())) for k, v in sorted(self.outputs.items())},
            "burned": dict(sorted(self.burned.items())),
            "sealed": sorted(self.sealed),
        }


def transfer(inputs: Dict[int, List[HeldAtomical]], outs: Sequence[TxOut], op: Optional[str] = None,
             op_payload: Optional[Dict[str, Any]] = None) -> TransferResult:
    """Where the atomicals on the spent inputs go (spec §7). `op`/`op_payload` are the
    input-0 operation, if any."""
    res = TransferResult()
    payload = op_payload or {}
    ft_totals: Dict[str, int] = {}
    for idx in inputs:
        for h in inputs[idx]:
            if h.kind == "FT":
                ft_totals[h.id] = ft_totals.get(h.id, 0) + h.value
    nft_inputs = [(idx, sorted([h for h in inputs[idx] if h.kind == "NFT"], key=lambda h: parse_compact_id(h.id)))
                  for idx in sorted(inputs)]
    nft_inputs = [(i, l) for i, l in nft_inputs if l]
    usable = lambda i: i < len(outs) and not is_op_return(outs[i].script)

    # --- NFTs (§7.2)
    if op == "sl":
        for _, lst in nft_inputs:
            for h in lst:
                res.sealed.append(h.id)
    elif op == "x":
        all_nfts = sorted({h.id for _, l in nft_inputs for h in l}, key=parse_compact_id)
        for n, aid in enumerate(all_nfts):
            res.add(n if usable(n) else 0, aid, 1)
    elif op == "z":
        for _, lst in nft_inputs:
            for h in lst:
                spec = payload.get(h.id)
                targets = []
                if isinstance(spec, dict):
                    for k, v in spec.items():
                        ki = _int_key(k)
                        if ki is not None and isinstance(v, int) and not isinstance(v, bool) and v > 0 and usable(ki):
                            targets.append(ki)
                if targets:
                    # more than one entry in the map (whatever the values) -> output 0
                    res.add(0 if len(spec) > 1 else targets[0], h.id, 1)
    else:
        for n, (_, lst) in enumerate(nft_inputs):
            target = 0 if op == "y" else n
            if not usable(target):
                target = 0
            for h in lst:
                res.add(target, h.id, 1)
    # an NFT routed to output 0 when output 0 is unusable is burned
    if 0 in res.outputs and not usable(0):
        res.outputs.pop(0)
    placed = {a for o in res.outputs.values() for a in o}
    for _, lst in nft_inputs:
        for h in lst:
            if h.id not in placed and h.id not in res.sealed:
                res.burned[h.id] = 1

    # --- FTs (§7.3)
    order = _ft_order(inputs)
    if not order:
        return res
    if op == "y":
        for aid in sorted(order, key=parse_compact_id):
            skip = payload.get(aid, 0)
            if not isinstance(skip, int) or isinstance(skip, bool) or skip < 0:
                skip = 0
            skipped, start = 0, len(outs)
            for i in range(len(outs)):
                if is_op_return(outs[i].script):
                    continue
                if skipped >= skip:
                    start = i
                    break
                skipped += outs[i].value
            got, _ = _assign_from(ft_totals[aid], outs, start)
            for i, u in got:
                res.add(i, aid, u)
        return _ft_burns(res, ft_totals)
    if op == "z":
        for aid in sorted(order, key=parse_compact_id):
            remaining = ft_totals[aid]
            spec = payload.get(aid)
            if isinstance(spec, dict):
                for i in range(len(outs)):
                    if remaining <= 0:
                        break
                    v = None
                    for k, x in spec.items():
                        if _int_key(k) == i:
                            v = x
                    if not isinstance(v, int) or isinstance(v, bool) or v <= 0 or not usable(i):
                        continue
                    take = min(v, outs[i].value, remaining)
                    res.add(i, aid, take)
                    remaining -= take
        return _ft_burns(res, ft_totals)
    # regular (also x, mod, evt, mints, no op)
    start = 0
    plan: Dict[str, List[Tuple[int, int]]] = {}
    burns: Dict[str, int] = {}
    fallback = False
    for aid in order:
        got, burned = _assign_from(ft_totals[aid], outs, start)
        if not got:
            fallback = True
            break
        plan[aid] = got
        if burned:
            burns[aid] = burned
        start = got[-1][0] + 1
    if fallback:
        plan, burns = {}, {}
        for aid in order:
            got, burned = _assign_from(ft_totals[aid], outs, 0)
            plan[aid] = got
            if burned:
                burns[aid] = burned
    for aid, got in plan.items():
        for i, u in got:
            res.add(i, aid, u)
    return _ft_burns(res, ft_totals)


def _ft_burns(res: TransferResult, totals: Dict[str, int]) -> TransferResult:
    for aid, total in totals.items():
        out = sum(o.get(aid, 0) for o in res.outputs.values())
        if out < total:
            res.burned[aid] = total - out
    return res


def _int_key(k: Any) -> Optional[int]:
    if isinstance(k, bool):
        return None
    if isinstance(k, int):
        return k if k >= 0 else None
    if isinstance(k, str) and re.fullmatch(r"0|[1-9][0-9]{0,4}", k):
        return int(k)
    return None


# ---------------------------------------------------------------------------
# Dynamic state (spec §11)
# ---------------------------------------------------------------------------

def _apply_set(cur: Dict[str, Any], upd: Any, top: bool) -> None:
    if not isinstance(upd, dict):
        return
    for k, v in upd.items():
        if k == "$a" or (top and k == "args"):
            continue
        if k not in cur or _falsy(cur[k]) or not isinstance(cur[k], dict):
            cur[k] = v
        else:
            _apply_set(cur[k], v, False)


def _apply_delete(cur: Dict[str, Any], upd: Any, top: bool) -> None:
    if not isinstance(upd, dict):
        return
    for k, v in upd.items():
        if k == "$a" or (top and k == "args"):
            continue
        if v is True:
            cur.pop(k, None)
        elif isinstance(v, dict) and isinstance(cur.get(k), dict):
            _apply_delete(cur[k], v, False)


def _falsy(v: Any) -> bool:
    return v is None or v is False or v == 0 or v == "" or v == b"" or v == [] or v == {}


def fold_state(updates: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """updates in chain order (oldest first); returns the latest state."""
    import copy
    state: Dict[str, Any] = {}
    for u in updates:
        u = copy.deepcopy(u)
        a = u.get("$a")
        if isinstance(a, int) and not isinstance(a, bool) and a == 1:
            _apply_delete(state, u, True)
        else:
            _apply_set(state, u, True)
    return state


# ---------------------------------------------------------------------------
# Payment marker (spec §10.5, 0xD3)
# ---------------------------------------------------------------------------

def payment_marker_script(kind: int, id36: bytes) -> bytes:
    body = bytes([PAYMENT_CODE, PAYMENT_VERSION, kind]) + id36
    return bytes([OP_RETURN]) + push(body)


def parse_payment_marker(script: bytes) -> Optional[Tuple[str, bytes]]:
    if len(script) != 41 or script[0] != OP_RETURN or script[1] != 39:
        return None
    body = script[2:]
    if body[0] != PAYMENT_CODE or body[1] != PAYMENT_VERSION:
        return None
    kind = {PAYMENT_KIND_SUBREALM: "subrealm", PAYMENT_KIND_DMITEM: "dmitem"}.get(body[2])
    if kind is None:
        return None
    return kind, body[3:]


# ---------------------------------------------------------------------------
# Block fingerprint (spec §13)
# ---------------------------------------------------------------------------

def block_fingerprint(block_hash_internal: bytes, prev_fp: Optional[bytes], txids_internal: Sequence[bytes]) -> bytes:
    """prev_fp None only at the activation block."""
    data = block_hash_internal + (prev_fp or b"") + b"".join(txids_internal)
    return sha256d(data)


# ---------------------------------------------------------------------------
# Name status (spec §10.2, §10.4)
# ---------------------------------------------------------------------------

def name_status(candidates: Sequence[Tuple[int, int, int, str]], current_height: int) -> Tuple[Optional[str], Optional[str]]:
    """candidates: (commit_height, commit_tx_index, commit_vout, compact_id) of valid
    claims. Returns (status, leading id)."""
    if not candidates:
        return None, None
    lead = sorted(candidates)[0]
    if lead[0] <= current_height - NAME_WINDOW:
        return "verified", lead[3]
    return "pending", lead[3]


def subname_status(candidates: Sequence[Tuple[int, int, int, str, bool]], current_height: int) -> Tuple[Optional[str], Optional[str]]:
    """candidates: (commit_height, commit_tx_index, commit_vout, id, paid). `paid`
    means a qualifying payment (or parent-initiated / bitwork-only claim) is recorded
    by current_height."""
    for n, c in enumerate(sorted(candidates)):
        h, _, _, aid, paid = c
        age = current_height - h
        if age >= SUBNAME_PAYMENT_WINDOW:
            if paid:
                return "verified", aid
            continue
        if paid:
            if age >= NAME_WINDOW:
                return ("verified", aid) if n == 0 else ("pending_previous_candidate_payment", aid)
            return "pending", aid
        if age >= NAME_WINDOW:
            return "pending_awaiting_payment", aid
        return "pending", aid
    return None, None


# ---------------------------------------------------------------------------
# Container items (dmitems, spec §10.7)
# ---------------------------------------------------------------------------

def dmitem_leaf(name: str, bitworkc: Optional[str], bitworkr: Optional[str], main: str, main_bytes: bytes) -> bytes:
    """Leaf = sha256 of "name:bitworkc|any:bitworkr|any:main:hex(sha256d(main_bytes))"."""
    s = f"{name}:{bitworkc or 'any'}:{bitworkr or 'any'}:{main}:{sha256d(main_bytes).hex()}"
    return sha256(s.encode())


def merkle_root_from_proof(leaf: bytes, proof: Sequence[Dict[str, Any]]) -> bytes:
    """proof items {p: bool, d: 64 hex}; p true = sibling on the right."""
    h = leaf
    for item in proof:
        sib = bytes.fromhex(item["d"])
        h = sha256(h + sib) if item["p"] else sha256(sib + h)
    return h


def _valid_proof_shape(proof: Any) -> bool:
    if not isinstance(proof, list) or not proof:
        return False
    for item in proof:
        if not isinstance(item, dict) or not isinstance(item.get("p"), bool):
            return False
        dd = item.get("d")
        if not isinstance(dd, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", dd):
            return False
    return True


def verify_dmitem(root_hex: str, name: str, bitworkc: Optional[str], bitworkr: Optional[str],
                  main: str, main_bytes: bytes, proof: Any) -> Optional[Tuple[str, str]]:
    """Try the four leaf forms (any/any, c/any, any/r, c/r). Returns the (bitworkc,
    bitworkr) pair the container committed to, or None. The mint must then also meet
    the bitwork in that pair (an 'any' side needs nothing)."""
    if not _valid_proof_shape(proof) or not valid_subname(name) or not isinstance(main_bytes, (bytes, bytearray)) or not main_bytes:
        return None
    combos = [(None, None)]
    if bitworkc:
        combos.append((bitworkc, None))
    if bitworkr:
        combos.append((None, bitworkr))
    if bitworkc and bitworkr:
        combos.append((bitworkc, bitworkr))
    for c, r in combos:
        if merkle_root_from_proof(dmitem_leaf(name, c, r, main, bytes(main_bytes)), proof).hex() == root_hex:
            return (c or "any", r or "any")
    return None


def merkle_tree(leaves: Sequence[bytes]) -> Tuple[bytes, List[List[Dict[str, Any]]]]:
    """Tree builder for vectors: pairs left to right; an odd last node is carried up
    unchanged (the merkletools rule). Returns (root, proofs per leaf)."""
    level = list(leaves)
    proofs: List[List[Dict[str, Any]]] = [[] for _ in leaves]
    pos = list(range(len(leaves)))
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), 2):
            if i + 1 < len(level):
                nxt.append(sha256(level[i] + level[i + 1]))
            else:
                nxt.append(level[i])
        for li, p in enumerate(pos):
            if p % 2 == 0 and p + 1 < len(level):
                proofs[li].append({"p": True, "d": level[p + 1].hex()})
            elif p % 2 == 1:
                proofs[li].append({"p": False, "d": level[p - 1].hex()})
            pos[li] = p // 2
        level = nxt
    return level[0], proofs
