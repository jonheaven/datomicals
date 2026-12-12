"""Inputs for the generated vectors. The ids below are synthetic test ids
(sha256 of a label), not mainnet atomicals."""
import hashlib

import datomicals as d


def test_id(label: str, vout: int = 0) -> str:
    return d.compact_id(d.atomical_id_bytes(hashlib.sha256(label.encode()).digest(), vout))


A = test_id("ft-A")
B = test_id("ft-B")
N1 = test_id("nft-1")
N2 = test_id("nft-2")
N3 = test_id("nft-3")
P2PKH = "76a914" + "00" * 20 + "88ac"
OPRET = "6a04deadbeef"


def o(value, script=P2PKH):
    return {"value": value, "script": script}


# Each case: inputs {index: [[id, kind, units]]}, outputs, op, payload, upstream (whether
# the result is expected to equal atomicals-electrumx with every upgrade active).
TRANSFERS = [
    dict(name="ft exact split over two outputs", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], upstream=True),
    dict(name="ft partial colouring of a larger output", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(1_500_000)], upstream=True),
    dict(name="ft skips an OP_RETURN output", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(400_000), o(0, OPRET), o(700_000)], upstream=True),
    dict(name="two fts in input order (fifo)", inputs={0: [[A, "FT", 500_000]], 1: [[B, "FT", 500_000]]},
         outputs=[o(500_000), o(500_000)], upstream=True),
    dict(name="fifo follows input index, not id", inputs={0: [[B, "FT", 500_000]], 1: [[A, "FT", 500_000]]},
         outputs=[o(500_000), o(500_000)], upstream=True),
    dict(name="ft burned when outputs are too small", inputs={0: [[A, "FT", 2_000_000]]},
         outputs=[o(1_000_000)], upstream=True),
    dict(name="fallback when the second ft finds no output", inputs={0: [[A, "FT", 1_000_000]], 1: [[B, "FT", 1_000_000]]},
         outputs=[o(2_000_000)], upstream=True),
    dict(name="ft from two inputs merges", inputs={0: [[A, "FT", 300_000]], 1: [[A, "FT", 700_000]]},
         outputs=[o(1_000_000)], upstream=True),
    dict(name="nfts go to output n for the n-th nft input", inputs={0: [[N1, "NFT", 1_000_000]], 2: [[N2, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000), o(1_000_000)], upstream=True),
    dict(name="nft and ft from different inputs both land on output 0", inputs={0: [[N1, "NFT", 1_000_000]], 1: [[A, "FT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], upstream=True),
    dict(name="nft whose output is OP_RETURN falls back to output 0", inputs={0: [[N1, "NFT", 1_000_000]], 1: [[N2, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(0, OPRET)], upstream=True),
    dict(name="splat x separates nfts on one input", inputs={0: [[N1, "NFT", 1_000_000], [N2, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="x", upstream=True),
    dict(name="split y moves nfts to output 0", inputs={0: [[N1, "NFT", 1_000_000]], 1: [[N2, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="y", payload={}, upstream=True),
    dict(name="split y separates two fts that share a utxo", inputs={0: [[A, "FT", 1_000_000], [B, "FT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="y", payload={A: 0, B: 1_000_000}, upstream=True),
    dict(name="split y skip larger than the units burns the rest", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(300_000), o(700_000)], op="y", payload={A: 300_000}, upstream=True),
    dict(name="custom colour z splits an ft by amount", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="z", payload={A: {"0": 250_000, "1": 750_000}}, upstream=True),
    dict(name="custom colour z is capped by output value and units", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(1_500_000)], op="z", payload={A: {"0": 2_000_000}}, upstream=True),
    dict(name="custom colour z ft missing from the payload is burned", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(1_000_000)], op="z", payload={}, upstream=True),
    dict(name="custom colour z moves an nft to a chosen output", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000), o(1_000_000)], op="z", payload={N1: {"2": 1}}, upstream=True),
    dict(name="custom colour z nft missing from the payload is burned", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000)], op="z", payload={}, upstream=True),
    dict(name="seal sl freezes the nft", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000)], op="sl", payload={}, upstream=True),
    dict(name="deviation: split y never colours an OP_RETURN output", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(0, OPRET), o(1_000_000)], op="y", payload={A: 0}, upstream=False),
    dict(name="deviation: an nft sent to an OP_RETURN output 0 is burned", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(0, OPRET), o(1_000_000)], upstream=False),
    # Routing edge cases (§11.2, §11.4). The payload is given as strict CBOR (`payload_cbor`), so
    # integers up to 2^64 - 1, floats and booleans reach the transfer rules exactly as decoded.
    # CBOR cannot carry an integer above 2^64 - 1 (C11), so that is the largest value to test.
    dict(name="routing: y skip -1 counts as 0", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="y", cbor_payload={A: -1}, upstream=True),
    dict(name="routing: y skip 2^64 - 1 passes every output, all units burned", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="y", cbor_payload={A: 2**64 - 1}, upstream=True),
    dict(name="routing: y skip -2^64 counts as 0", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="y", cbor_payload={A: -(2**64)}, upstream=True),
    dict(name="routing: y skip as a float is not an integer, counts as 0", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="y", cbor_payload={A: 600000.0}, upstream=True),
    dict(name="deviation: y skip true is not an integer, counts as 0", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="y", cbor_payload={A: True}, upstream=False),
    dict(name="routing: z amount 2^64 - 1 is capped by the output and the units", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="z", cbor_payload={A: {"0": 2**64 - 1}}, upstream=True),
    dict(name="routing: z negative amount is ignored", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="z", cbor_payload={A: {"0": -5, "1": 400_000}}, upstream=True),
    dict(name="routing: z output index past the last output, units burned", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="z", cbor_payload={A: {"2": 500_000, "1": 400_000}}, upstream=True),
    dict(name="deviation: z keys '01', '-1' and ' 1' are not output indexes", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="z", cbor_payload={A: {"01": 500_000, "-1": 500_000, " 1": 500_000}},
         upstream=False),
    dict(name="deviation: z float amount is not an integer, ignored", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(600_000), o(400_000)], op="z", cbor_payload={A: {"0": 600000.0, "1": 400_000}}, upstream=False),
    dict(name="routing: z amount on an OP_RETURN output is ignored", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(0, OPRET), o(1_000_000)], op="z", cbor_payload={A: {"0": 500_000, "1": 500_000}}, upstream=True),
    dict(name="routing: z nft to an output past the last, burned", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="z", cbor_payload={N1: {"5": 1}}, upstream=True),
    dict(name="routing: z nft value 2^64 - 1 is a positive integer", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="z", cbor_payload={N1: {"1": 2**64 - 1}}, upstream=True),
    dict(name="routing: z nft negative value, burned", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(1_000_000), o(1_000_000)], op="z", cbor_payload={N1: {"1": -1}}, upstream=True),
    dict(name="deviation: z ft spec that is not a map, burned (upstream raises)", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(1_000_000)], op="z", cbor_payload={A: [0, 1_000_000]}, upstream=False),
    dict(name="routing: x with more nfts than outputs, the rest go to output 0",
         inputs={0: [[N1, "NFT", 1_000_000], [N2, "NFT", 1_000_000]]},
         outputs=[o(1_000_000)], op="x", cbor_payload={}, upstream=True),
    # Zero-value spendable outputs (spec 1.1.1 §11.3): an output reached with units left is used even
    # at value 0. It takes 0 units, counts for steps 2 and 3, and a 0-unit placement is not recorded.
    # Upstream records a 0-unit entry there (Appendix A, A30), so none of these is marked equal.
    dict(name="zero value: the second ft uses a zero-value output, gets 0 units and burns (no fallback)",
         inputs={0: [[A, "FT", 1_000_000]], 1: [[B, "FT", 500_000]]},
         outputs=[o(1_000_000), o(0)], upstream=False),
    dict(name="zero value: output 0 is passed with 0 units", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(0), o(1_000_000)], upstream=False),
    dict(name="zero value: the next ft starts after a zero-value output the previous one used",
         inputs={0: [[A, "FT", 1_000_000]], 1: [[B, "FT", 500_000]]},
         outputs=[o(1_000_000), o(0), o(500_000)], upstream=False),
    dict(name="zero value: an output after the units run out is not used",
         inputs={0: [[A, "FT", 1_000_000]], 1: [[B, "FT", 1_000_000]]},
         outputs=[o(1_000_000), o(0), o(1_000_000)], upstream=False),
    dict(name="zero value: split y walks a zero-value output with 0 units", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(0), o(1_000_000)], op="y", payload={A: 0}, upstream=False),
    dict(name="zero value: custom colour z puts nothing on a zero-value output", inputs={0: [[A, "FT", 1_000_000]]},
         outputs=[o(0), o(1_000_000)], op="z", payload={A: {"0": 500_000, "1": 500_000}}, upstream=False),
    dict(name="zero value: an nft goes to a zero-value output like any usable output", inputs={0: [[N1, "NFT", 1_000_000]]},
         outputs=[o(0), o(1_000_000)], upstream=False),
    dict(name="deviation: z moves an nft held on a zero-value input (upstream burns it)", inputs={0: [[N1, "NFT", 0]]},
         outputs=[o(1_000_000), o(1_000_000)], op="z", payload={N1: {"1": 1}}, upstream=False),
]

MOD_HISTORIES = [
    dict(name="set then nested set", updates=[{"name": "dog", "links": {"x": "a"}}, {"links": {"web": "b"}}]),
    dict(name="delete a nested key", updates=[{"a": 1, "b": {"c": 2, "d": 3}}, {"$a": 1, "b": {"c": True}}]),
    dict(name="args at the top level is ignored", updates=[{"args": {"i": True}, "x": 1}]),
    dict(name="scalar does not replace a map (delete first)", updates=[{"k": {"v": 1}}, {"k": 5}]),
    dict(name="falsy value is replaced by a map", updates=[{"k": 0}, {"k": {"v": 1}}]),
    dict(name="subrealm rules", updates=[{"subrealms": {"rules": [{"p": "[a-z]{3,}", "o": {P2PKH: {"v": 10_000_000}}}]}}]),
    # spec 1.1.1 §12.1: what the text now spells out (dogex, the reference, TDE and upstream agree)
    dict(name="$a inside a map the update merges into is skipped", updates=[{"x": {"y": 1}}, {"x": {"$a": 1, "z": 2}}]),
    dict(name="$a inside a map that replaces a value is stored as it is", updates=[{"x": {"$a": 1}}]),
    dict(name="a delete cannot remove a nested $a", updates=[{"x": {"$a": 1, "y": 1}}, {"$a": 1, "x": {"$a": True, "y": True}}]),
    dict(name="args below the top level is stored", updates=[{"args": {"i": True}, "x": {"args": 1}}]),
    dict(name="$a true is a set, not a delete (booleans are not integers)", updates=[{"a": 1}, {"$a": True, "a": True}], cbor=True),
    dict(name="$a 1.0 is a set, not a delete (floats are not integers)", updates=[{"a": 1}, {"$a": 1.0, "a": True}], cbor=True),
    dict(name="$a 2 is a set", updates=[{"a": 1}, {"$a": 2, "b": 1}]),
    dict(name="an init with $a 1 is a delete and folds to the empty state",
         updates=[{"$a": 1, "subrealms": {"rules": [{"p": "[a-z]+", "bitworkc": "any"}]}}]),
]

BITWORK_TXID = "0000a7f3c1e5d2b4a69788716253443526170899aabbccddeeff001122334455"
BITWORK_RULES = ["0000", "0000.10", "0000.11", "0000a7", "00000", "0000.0", "0000.8", "0000.15",
                 "0000.16", "ABCD", "00g0", "00.1.2", "", "0000.", ".5", "0000\n", "0000.01",
                 "0" * 64, "0" * 64 + ".0", "0" * 64 + ".1", "0" * 65]

PERPETUAL = [
    dict(vec="7777", mints=0, max_mints=10_000, inc=1, start=64),
    dict(vec="7777", mints=9_999, max_mints=10_000, inc=1, start=64),
    dict(vec="7777", mints=10_000, max_mints=10_000, inc=1, start=64),
    dict(vec="7777", mints=160_000, max_mints=10_000, inc=1, start=64),
    dict(vec="abcd", mints=25_000, max_mints=10_000, inc=8, start=72),
]

NAMES = [
    ("ticker", "doge"), ("ticker", "a"), ("ticker", "abcdefghijklmnopqrstu"), ("ticker", "abcdefghijklmnopqrstuv"),
    ("ticker", "Doge"), ("ticker", "do-ge"), ("ticker", "doge\n"),
    ("realm", "doge"), ("realm", "1doge"), ("realm", "such-wow"), ("realm", "-doge"), ("realm", "doge-"),
    ("realm", "a" * 64), ("realm", "a" * 65), ("realm", "doge.wow"),
    ("subname", "1doge"), ("subname", "wow"), ("subname", "-wow"),
]

RULE_PATTERNS = [
    ("[a-z]{3,}", ["dog", "do", "doggo", "dog1"]),
    ("^[0-9]{4}$", ["1234", "12345", "abcd"]),
    ("dog.*", ["dog", "doge", "hotdog"]),
    ("[a-z0-9-]+", ["such-wow", "UP"]),
    ("(a|b)", ["a"]),
    ("a|b", ["a"]),
    ("\\d+", ["1"]),
    # one reading everywhere (§10.6): "--4" is the range '-'..'4', not "digits minus 4"
    ("^[0-9--4]$", ["4", "5", "-", "a"]),
    # a range that runs backwards is not a pattern ("a--" reads as the range a..'-')
    ("[z-a]", ["a"]),
    ("[a--]", ["a"]),
    ("[a--z]", ["a"]),
    # read left to right: "---" is the range '-'..'-', then "a"; no digits
    ("[---a]", ["-", "a", "0", "5"]),
    # valid, and matched without backtracking: re.fullmatch is far slower than a block on the 64-letter name
    (".*" * 49 + "x", ["a" * 64, "aax"]),
]

PAYLOADS = [
    ("empty payload", ""),
    ("map with args", None),  # filled by the generator from a CBOR encoding
    ("not a map", "83010203"),
    ("trailing byte", "a0ff"),
    ("bytes in meta", "a1646d657461a1616b4101"),
    ("meta not a map", "a1646d65746101"),
    ("duplicate key", "a2617801617802"),
    ("malformed", "a1"),
    # The strict profile, one case per rule (spec §5.1). Most wrap the bad item as {"a": <item>}.
    ("C1 tag", "a16161c11a00000000"),
    ("C2 non-shortest integer", "a161611817"),
    ("C2 non-shortest text length", "a161617801" + "78"),
    ("C2 non-shortest map length", "b80161610 1".replace(" ", "")),
    ("C3 indefinite map", "bf616101ff"),
    ("C3 indefinite array", "a161619f01ff"),
    ("C3 indefinite text", "a161617f6178ff"),
    ("C3 reserved additional information", "a161611c"),
    ("C4 undefined", "a16161f7"),
    ("C4 other simple value", "a16161f0"),
    ("C5 half-float NaN", "a16161f97e00"),
    ("C5 single-float infinity", "a16161fa7f800000"),
    ("C5 double-float minus infinity", "a16161fbfff0000000000000"),
    ("C5 half-float -0.0 is allowed", "a16161f98000"),
    ("C5 half-float 1.5 is allowed", "a16161f93e00"),
    ("C6 invalid UTF-8 value", "a1616162c328"),
    ("C6 invalid UTF-8 key", "a162c32801"),
    ("C7 integer key, nested", "a16161a10102"),
    ("C7 byte-string key", "a1416101"),
    ("C8 duplicate key, nested", "a16161a2617801617802"),
    ("C8 duplicate bitworkc", ("a2" + "68" + b"bitworkc".hex() + "64" + b"0000".hex()
                               + "68" + b"bitworkc".hex() + "64" + b"ffff".hex())),
    ("C9 depth 32 is allowed", "a16161" + "81" * 30 + "00"),
    ("C9 depth 33", "a16161" + "81" * 31 + "00"),
    ("C10 two items", "a0a0"),
    ("C11 2^64 - 1 is allowed", "a161611bffffffffffffffff"),
    ("C11 -2^64 is allowed", "a161613bffffffffffffffff"),
    ("truncated integer", "a161611a0000"),
    ("args not a map", "a1646172677301"),
]


# Container items: four items, two of them committed with bitwork in the leaf.
DMITEMS = [
    ("dog-0001", None, None, b"\x89PNG test image 1"),
    ("dog-0002", "7777", None, b"\x89PNG test image 2"),
    ("dog-0003", None, "88", b"\x89PNG test image 3"),
    ("dog-0004", "aa", "bb", b"\x89PNG test image 4"),
]


def dmitem_tree():
    leaves = [d.dmitem_leaf(n, c, r, "image.png", b) for n, c, r, b in DMITEMS]
    root, proofs = d.merkle_tree(leaves)
    return root.hex(), proofs


def dmitem_cases():
    root, proofs = dmitem_tree()
    out = []
    for (n, c, r, b), proof in zip(DMITEMS, proofs):
        out.append(dict(label=f"{n} as committed", root=root, name=n, bitworkc=c, bitworkr=r, main="image.png", main_bytes=b, proof=proof))
    # item 1 claimed with an extra bitworkc: still valid through the any/any leaf
    n, c, r, b = DMITEMS[0]
    out.append(dict(label="extra bitwork still finds the any/any leaf", root=root, name=n, bitworkc="1234", bitworkr=None,
                    main="image.png", main_bytes=b, proof=proofs[0]))
    # item 2 claimed without its committed bitworkc: no leaf matches
    n, c, r, b = DMITEMS[1]
    out.append(dict(label="missing committed bitworkc", root=root, name=n, bitworkc=None, bitworkr=None,
                    main="image.png", main_bytes=b, proof=proofs[1]))
    n, c, r, b = DMITEMS[2]
    out.append(dict(label="wrong image bytes", root=root, name=n, bitworkc=c, bitworkr=r, main="image.png",
                    main_bytes=b + b"!", proof=proofs[2]))
    out.append(dict(label="proof for another item", root=root, name="dog-0004", bitworkc="aa", bitworkr="bb",
                    main="image.png", main_bytes=DMITEMS[3][3], proof=proofs[0]))
    return out
