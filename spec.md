# Datomicals specification

Version 1.0. Status: **Mainnet activation is fixed at block 6,479,550 (§2).**

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY are used as in RFC 2119 and RFC 8174. Sections marked *(informative)* are not rules.

Datomicals (written Ðatomicals in some UIs) is a port of the **Atomicals protocol** to Dogecoin. Atomicals was created by Arthur and the Atomicals contributors. Its reference indexer [atomicals-electrumx](https://github.com/atomicals/atomicals-electrumx) and CLI [atomicals-js](https://github.com/atomicals/atomicals-js) are MIT licensed. This document re-states the Atomicals rules for a chain with no SegWit or Taproot. Wherever the text says "as in Atomicals", the behaviour of atomicals-electrumx at commit `8df2374` (2025-03-27) is the reference, with every Bitcoin upgrade height treated as active. [Appendix A](#appendix-a-differences-from-bitcoin-atomicals) lists every place this spec differs from upstream.

## 1. Overview

An *atomical* is a digital object that lives on a Dogecoin output. It is minted in a two-transaction **commit/reveal**:

1. The **commit** transaction pays to a P2SH address. That address's redeem script commits to the whole operation payload.
2. The **reveal** transaction spends that output as its **input 0**. The payload is in the scriptSig. The new atomical sits on the reveal's **output 0**.

After the mint, the atomical moves with the coins: spending the output moves the atomical by the transfer rules in §11. No `OP_RETURN` message is needed to move anything.

There are two kinds of atomical:

- **NFT**: one unique object. Optional names are realms, subrealms, containers and container items. There is also dynamic state (`mod`), events (`evt`) and sealing (`sl`).
- **FT** (a DARC-20 token): fungible units, where **1 koinu = 1 unit**. A UTXO worth *v* koinu can carry up to *v* units of a token. A token is minted either all at once (`ft`) or by the public in fixed-size mints (`dft` deploy, then `dmt` mints).

*Bitwork* is optional proof of work on a txid prefix. It can be required for a mint and is required for names (§8).

## 2. Activation

| Network | `ACTIVATION_HEIGHT` |
| --- | --- |
| Dogecoin mainnet | **6,479,550** |
| Testnet | not activated |
| Regtest | 0 (an indexer MAY let the operator choose another height) |

The mainnet height was picked on 2026-11-30, 69 blocks (about an hour) above the tip at that time: block 6,479,481 as reported by public explorers at 19:26 UTC. v0.2.0 and v0.2.1 named 6,481,000; no Datomicals operation existed under either height, so the earlier height was never live. It is a round number so that it is easy to check. It is a spec constant. An indexer MUST NOT let an operator change it on mainnet, because indexers with different heights would disagree about everything that follows.

No Datomicals rule applies below `ACTIVATION_HEIGHT`. An indexer MUST NOT recognise an operation in a block below it, and MUST NOT give a commit below it any meaning. It MUST ignore it even when the reveal confirms later. The Bitcoin upgrade heights (`DMINT`, `COMMITZ`, `DENSITY`, `DFT_BITWORK_ROLLOVER`, `CUSTOM_COLORING`) are all active from `ACTIVATION_HEIGHT`. There is no legacy mode.

Nothing below the activation height is ever looked at: not commits, not reveals, and not P2SH outputs for the commit index (§4.3 rule 5). The first block whose transactions can mint is therefore `ACTIVATION_HEIGHT` itself, and only for a commit confirmed in that same block.

## 3. Constants

| Name | Value | Atomicals (BTC) | Notes |
| --- | --- | --- | --- |
| `MARKER` | `"atom"` (`61746f6d`) | same | First envelope push |
| `GENERAL_REVEAL_WINDOW` | 1000 blocks | 100 | About 16.7 h at 1-minute blocks |
| `NAME_WINDOW` | 30 blocks | 3 | Realm, container and ticker first-is-first window; same as ÐNS |
| `SUBNAME_PAYMENT_WINDOW` | 150 blocks | 15 | Subrealm and container-item payment window |
| `RULES_DELAY` | 1 block | 1 | Rules are read as of `commit_height − 1` |
| `NAME_MIN_BITWORKC_PREFIX` | 4 hex digits | 4 | |
| `DFT_MINT_AMOUNT_MIN` | 100,000 | 546 | 0.001 DOGE, the Dogecoin Core hard dust limit |
| `DFT_MINT_AMOUNT_MAX` | 1,000,000,000,000 | 100,000,000 | 10,000 DOGE |
| `DFT_MAX_MINTS_MAX` | 21,000,000 | 21,000,000 | |
| `DFT_PERPETUAL_MAX_MINTS_MAX` | 100,000 | 100,000 | Per perpetual phase |
| `DFT_MINT_HEIGHT_MAX` | 100,000,000 | 10,000,000 | |
| `MAX_CHUNK` | 520 bytes | 520 | Script element limit |
| `MAX_COMPACT_VOUT` | 100,000 | 100,000 | |
| `PAYMENT_CODE` | `0xD3` | ASCII `atom` | §10.5 |
| `MAX_CONTINUATIONS` | 63 | none | Continuation inputs read after input 0 (§4.4) |
| `COMMIT_INDEX_DEPTH` | ≥ 1000 blocks | none | How long an indexer must remember P2SH outputs (§4.3 rule 5). dogex keeps 1,200 |
| `CBOR_MAX_DEPTH` | 32 | none | §5.1 |

Dogecoin Core 1.14.9 policy that shapes the design is listed in §15. It is not a consensus rule here. An indexer reads confirmed blocks, and a non-standard but mined transaction is still read with the same rules.

## 4. Envelope

### 4.1 Commit lock

The commit output is P2SH. Its redeem script is the **committed lock** from the Doginals committed-envelope spec (`committed-envelope.md` in the Doginals spec set), applied to the Datomicals pushes:

```text
<pubkey33> OP_CHECKSIGVERIFY
for each envelope push P, last push first:
    if len(P) <= 20:  <P> OP_EQUALVERIFY                    (minimal push of P)
    else:             OP_HASH160 <HASH160(P)> OP_EQUALVERIFY
OP_TRUE
```

`pubkey33` MUST be a compressed public key (`02` or `03`). The redeem script MUST NOT exceed 520 bytes. Because every push is checked against the redeem, and the redeem's hash is in the commit output, each commit output's pushes are fixed at commit time. Nobody can reveal different content against the same commit output. Name and ticker first-is-first ordering depends on this (§10).

When a payload spans several inputs (§4.4), each commit output fixes only its own part. Which further outputs of the same commit transaction are spent as continuations, and in which order, is chosen when the reveal is signed. Only the holder of the envelope key can make that choice, because every part's lock needs that key's signature. It gives the committer nothing they could not already get by making one commit output per variant and revealing only the one they want, which upstream also allows. A watcher still cannot change or copy anything. Vectors: [vectors/ledger.json](vectors/ledger.json) `envelope-adversarial`.

### 4.2 Reveal scriptSig

```text
scriptSig = "atom" <op> <chunk_1> ... <chunk_n> <sig> <redeem>
```

- `op` is one of the ASCII strings in §7, or `+` for a continuation input (§4.4).
- `chunk_1 … chunk_n` (n ≥ 0) are the payload bytes cut into pushes of at most 520 bytes. They are joined in order.
- `sig` is a DER ECDSA signature with a hash-type byte, for `pubkey33`.
- Every push MUST be minimal (BIP 62 minimal push encoding), and the scriptSig MUST be push-only.

Minimal pushes are a **relay rule** in Dogecoin Core (`SCRIPT_VERIFY_MINIMALDATA` is a standardness flag, not consensus), and a signature never covers its own scriptSig. So a miner, or anyone who gets a non-standard transaction to one, can re-encode a push in a pending reveal non-minimally, for example `"atom"` as `4c 04 61746f6d`. The script still runs and the commit output is spent, but the input no longer passes rule 1 of §4.3, so every indexer ignores the envelope and nothing is minted. Indexers MUST NOT relax rule 1 to accept such inputs, because then indexers would disagree about which reveals count. Other relay-only rules work the same way: a high-S signature is also valid by consensus, and swapping one in changes the txid. That can break a `bitworkc` or `bitworkr` match, and on a commit it leaves the reveal signed for the old txid unspendable (the wallet still holds the envelope key and can sign a new one). This is the general malleability of legacy (non-SegWit) transactions; upstream avoids it because Taproot witness data is outside the txid (Appendix A, A24). Wallets SHOULD broadcast through standard nodes and check that the confirmed txid is the one they signed. Vectors: [vectors/envelope.json](vectors/envelope.json) "non-minimal push"; [vectors/ledger.json](vectors/ledger.json) `envelope-adversarial`.

This is the scriptSig layout Doginals uses, with `"atom"` where Doginals has `"ord"`. A Doginals parser sees no `ord` marker and ignores it. A Datomicals parser ignores `ord` envelopes. One input is never both.

### 4.3 Recognising an envelope

An indexer MUST treat input *i* of a transaction as carrying an envelope only when all of these hold:

1. The scriptSig parses as minimal pushes `[P_1 … P_k, sig, redeem]` with k ≥ 2.
2. `P_1 == "atom"`, and `P_2` is a known op (§7) or `+`.
3. `redeem` is exactly the committed lock (§4.1) for `P_1 … P_k` with some compressed key. The test is to rebuild the lock from `redeem[1..34]` and the pushes and compare bytes.
4. The scriptPubKey of the output being spent is `OP_HASH160 <HASH160(redeem)> OP_EQUAL`.
5. **The commit is known.** The output being spent was created by a transaction confirmed at a height `commit_height` with `ACTIVATION_HEIGHT ≤ commit_height ≤ reveal_height` and `reveal_height − commit_height ≤ GENERAL_REVEAL_WINDOW`. A commit in the same block as its reveal (earlier in that block) is allowed.

Rule 4 matters. Without it, anyone could copy a bound-looking scriptSig onto a bare-script output, and a miner could include it. The script would run, but no commit would ever have fixed the content.

Rules 4 and 5 are checked together with a **commit index**. For every block from `ACTIVATION_HEIGHT` on, before reading its transactions, the indexer records each output whose scriptPubKey is exactly 23 bytes `a9 14 <20 bytes> 87`, as `(txid, vout) → (height, tx_index, hash20)`. This includes outputs of the coinbase and of transactions later in the same block. An envelope then counts only if its spent outpoint is in the index, the stored `hash20` equals `HASH160(redeem)`, and the window in rule 5 holds. Rows older than `GENERAL_REVEAL_WINDOW` blocks can be dropped, because rule 5 would reject them anyway. An indexer does not need a UTXO set or a node RPC for this. Rule 5 applies to **every** op, not only mints, and to continuation inputs (§4.4).

The window check is what keeps the index small. A P2SH output older than 1000 blocks can never be a valid commit, so no indexer needs to remember more than about 1000 blocks of P2SH outputs.

An envelope that fails any rule is ignored. That includes the classic Doginals `OP_DROP` lock, which does not bind its pushes. The transaction is then read as a plain transfer.

### 4.4 Which input counts; continuation inputs

- Only **input 0** can carry an operation. An envelope with an op other than `+` on any other input MUST be ignored. Its payload is not read, and the transaction is otherwise processed normally.
- A payload too large for one scriptSig MAY continue on inputs 1, 2, … *k*, with *k* ≤ `MAX_CONTINUATIONS` (63). Each carries an envelope with op `+`, and each MUST spend an output of the **same commit transaction** as input 0. The full payload is input 0's chunks, then input 1's chunks, and so on.
- For input *j* = 1, 2, … up to 63, in order, the input is appended only if all of these hold:
  1. its scriptSig passes §4.3 rules 1–3 with op `+`;
  2. its spent txid equals input 0's spent txid;
  3. its spent outpoint is in the commit index (§4.3) with `hash20 = HASH160(its redeem)`.

  Collection stops at the first input that fails, and that input and every later one are ignored for the payload. They still count as ordinary inputs for transfers.
- Input 64 and later are never read as continuations, even if they look like one.
- A `+` envelope on input 0 is not an operation. The transaction is read as having no envelope.
- Continuation inputs MAY sign `SIGHASH_ALL|SIGHASH_ANYONECANPAY`. Input 0 can then be re-signed during a bitworkr grind (§8.3) without re-signing them.
- The parts are joined in **input** order. Nothing requires continuation *j* to spend commit vout *j*, or every output of the commit transaction to be used. The committer chooses the order and the subset when signing (§4.1). Wallets SHOULD spend commit vout *j* on input *j*, as wow does, so the result is easy to check.

The **commit** of an operation is the outpoint spent by input 0: `(commit_txid, commit_vout)`. `commit_height` is the height of the block that confirmed `commit_txid`.

### 4.5 Size *(informative)*

Dogecoin Core 1.14.9 relays a transaction only if every scriptSig is at most 1,650 bytes and every push at most 520 bytes. Consensus allows more, and an indexer reads whatever is mined. The budget for one input:

| Part | Bytes | Notes |
| --- | --- | --- |
| `"atom"` push | 5 | `04 61746f6d` |
| op push | 2 to 4 | `01 2b` for `+`, `03 6e6674` for `nft` |
| signature push | 73 | Low-S DER is at most 71 bytes, plus the hash type and the push opcode |
| redeem push | 2 + redeem | Redeem = 35 (key push + `CHECKSIGVERIFY`) + per push (2 + len for a literal ≤ 20 bytes, 23 for a hashed push) + 1 (`OP_TRUE`). Three hashed chunks with `atom` and `nft`: 116 bytes, pushed with `OP_PUSHDATA1` |
| each 520-byte chunk | 523 | `OP_PUSHDATA2` + 2 length bytes |

For op `nft` with three chunks: 1,650 − 5 − 4 − 73 − 118 = 1,450 bytes for chunks. Two full chunks use 1,046, which leaves 404. The third chunk needs `OP_PUSHDATA2` (3 bytes), so it holds 401 bytes. That gives **1,441 payload bytes** on input 0. A `+` input saves 2 bytes on the op push and 2 on the redeem (114 bytes), so it holds **1,445**. The regtest run in [vectors/regtest.json](vectors/regtest.json) confirmed a 3,631-byte payload over four inputs. It also confirmed that a single input with a 1.6 KB payload is refused with `scriptsig-size`.

The 100,000-byte standard transaction size allows about 58 full inputs (about 1,693 bytes each with outpoint, length and sequence), or around 84 KB of payload. `MAX_CONTINUATIONS` (63) is above what relays. The cap exists so that a mined non-standard transaction cannot make an indexer join an unbounded payload; it does not limit honest use. Larger content SHOULD be stored as a Doginals inscription and referenced from the payload.

## 5. Payload

The joined payload MUST be **one CBOR data item** (RFC 8949) in the strict profile of §5.1, and nothing else. An empty payload (zero bytes) is allowed and means the empty map.

- The item MUST be a map.
- `args`, `meta`, `ctx` and `init`, when present, MUST be maps.
- `meta` and `ctx` MUST NOT contain a byte string at any depth.
- Byte strings are allowed elsewhere, for example a top-level `image.png` file field.

### 5.1 Strict CBOR profile

Upstream decodes payloads with Python `cbor2`, which accepts many encodings of the same value. Different CBOR libraries disagree at the edges. So that every implementation accepts exactly the same payloads and reads the same values, a payload MUST meet all of these rules:

| # | Rule | Rejected example (hex) |
| --- | --- | --- |
| C1 | Major types 0 (unsigned), 1 (negative), 2 (bytes), 3 (text), 4 (array), 5 (map) and 7 (simple/float) only. Tags (major type 6) are refused. | `c11a00000000` |
| C2 | Every integer and length uses its **shortest** encoding: a value below 24 in the initial byte, below 2^8 with one extra byte, and so on. | `1817` (23 with an extra byte) |
| C3 | No indefinite lengths (additional information 31) and no reserved values (28–30). | `9fff` |
| C4 | Simple values: only `false` (`f4`), `true` (`f5`) and `null` (`f6`). `undefined` and other simple values are refused. | `f7` |
| C5 | Floats MAY be half, single or double width (no shortest-form rule), but MUST NOT be NaN or ±infinity. No protocol field is a float: a float where an integer is needed fails that field's check. | `f97e00` |
| C6 | Text strings MUST be valid UTF-8. | `62c328` |
| C7 | **Every map key, at any depth, is a text string.** | `a1010203` |
| C8 | No map repeats a key (compared as decoded text). | `a2617801617802` |
| C9 | Every item, scalars included, is at depth ≤ 32. The top-level item is depth 1, and an item inside *n* arrays or maps is at depth *n* + 1. So `81` × 31 then `00` is valid, and `81` × 32 then `00` is not. | `81` × 32, then `00` |
| C10 | Exactly one item, with no bytes after it. | `a0a0` |
| C11 | Integers lie in −2^64 … 2^64 − 1 (what CBOR can carry). Implementations MUST hold them without loss, for example in a 128-bit integer. | none |

Rule C7 also means the output keys in `y`/`z` maps (§11) and the script keys in rule `o` maps (§10.6) are always text. A decoder MUST check these rules itself; a general-purpose decoder in permissive mode will accept payloads that other indexers reject. `reference/cbor_strict.py` is a dependency-free decoder for exactly this profile, and dogex has a Rust port (`src/indexer/datomicals/cbor.rs`).

**Value conventions.** Once decoded, the rules in this document read values like this:

- An *integer* is a major type 0 or 1 value. `true`, `false` and floats are never integers, even though upstream Python treats `True` as 1.
- A *boolean* is `true` or `false` only. `args.i` makes an NFT immutable only when it is exactly `true`; set to anything else, it makes the mint invalid (§9.1).
- An optional field is **not set** when it is absent or *falsy*: `null`, `false`, `0`, `0.0`, `""`, empty bytes, an empty array or an empty map. This copies upstream's Python `if not value` tests. It applies to `bitworkc`, `bitworkr`, `mint_bitworkc`, `mint_bitworkr`, `parents`, `i` and every `request_*` field. For example `"bitworkc": ""` means no bitwork, but `"bitworkc": 5` is set and malformed, so the mint is invalid. One exception, as upstream: on an `nft`, `request_realm`, `request_subrealm`, `request_container` or `request_dmitem` equal to the empty string `""` makes the mint invalid (§9.1).
- Fields not listed for an op are ignored.

A payload that breaks any of these rules makes the operation invalid. The transaction is then processed as if input 0 had no envelope. Atomicals already on its inputs still move under the §11 default rules.

Field meanings follow Atomicals:

- `args` holds the operation's parameters. `args.nonce` and `args.time` are customary grinding and timestamp fields with no meaning here (on Dogecoin, grinding re-signs instead, §8.3, but wallets may still set them).
- `meta` holds descriptive fields (name, description, legal, and so on).
- `ctx` holds context.
- Any other top-level field is file data. A field's name is its file name, and its value is the bytes or a `{"$ct": content_type, "$d": bytes}` map.

## 6. Identifiers and numbering

- **Atomical id**: `commit_txid ‖ LE32(commit_vout)`. That is 36 bytes, with the txid in internal byte order.
- **Compact id**: `<txid in display hex>i<commit_vout>`, all lower case, with the vout in decimal and no leading zeros, `0 ≤ vout ≤ 100000`. Any other form is not a compact id.
- **Atomical number**: a counter starting at 0. It goes to each valid mint in chain order (block height, then tx index; one mint per transaction). FT deploys count, `dmt` mints do not, and neither do failed mints.
- **Ref** *(informative)*: Atomicals shows a `ref` (crockford base32 of the txid). Implementations MAY show it. It has no protocol meaning.

Vectors: [vectors/ids.json](vectors/ids.json).

## 7. Operations

| Op | Push | Meaning | Needs input 0 envelope |
| --- | --- | --- | --- |
| `nft` | `6e6674` | Mint an NFT (optionally a realm, subrealm, container or container item) | yes |
| `ft` | `6674` | Mint a fungible token in one go; supply = value of output 0 | yes |
| `dft` | `646674` | Deploy a decentralised (public-mint) fungible token | yes |
| `dmt` | `646d74` | Mint one share of a `dft` token | yes |
| `mod` | `6d6f64` | Update the state of every NFT this transaction moves | yes |
| `evt` | `657674` | Attach an event to the NFTs (or first FT) moved | yes |
| `dat` | `646174` | Store data on chain under the reveal's id, with no atomical | yes |
| `sl` | `736c` | Seal the NFTs this transaction moves (§12.3) | yes |
| `x` | `78` | Splat: separate NFTs onto their own outputs (§11.2) | yes |
| `y` | `79` | Split: route NFTs and FTs explicitly (§11) | yes |
| `z` | `7a` | Custom colouring: name an output and amount for each atomical (§11) | yes |

A transaction with no valid envelope on input 0 still transfers whatever atomicals its inputs hold (§11.1, §11.3).

At most one `request_*` field (`request_realm`, `request_subrealm`, `request_container`, `request_ticker`, `request_dmitem`) MAY be set (§5.1) in a mint's `args`. A mint with two or more is invalid. A `request_*` field that does not belong to the op makes the mint invalid too: `request_ticker` on `nft`, or `request_realm`, `request_subrealm`, `request_container` or `request_dmitem` on `ft` or `dft`. A `dmt` with a `request_*` field is treated as a name mint for the window and vout rules in §9.1 (step 6), as upstream does.

## 8. Bitwork

### 8.1 Grammar and match

```text
bitwork = prefix [ "." ext ]
prefix  = 1*64 ( %x30-39 / %x61-66 )        ; lower-case hex
ext     = 1*2 DIGIT                          ; decimal, value 0..15
```

The rule is the one in the Doginals bitwork spec (`bitwork.md` in the Doginals spec set) and dogex `bitwork.rs`:

- The extension MAY have a leading zero (`0000.01`), as Atomicals accepts.
- A 64-digit prefix with a non-zero extension is invalid, because no digit is left to compare.

A txid in **display order** (the way explorers print it) meets `prefix.ext` when:

- it starts with `prefix`, and
- for `ext > 0`, the next hex digit has value ≥ `ext`.

`ext = 0` is the same as no extension. The expected number of tries is `16^len(prefix) × 16 / (16 − ext)`.

- `args.bitworkc` applies to the **commit** txid.
- `args.bitworkr` applies to the **reveal** txid.

If a mint names a bitwork that is malformed or not met, the mint is invalid. The constant `any` means "no requirement". It is only allowed inside rules (§10.6) and container leaves (§10.7).

Vectors: [vectors/bitwork.json](vectors/bitwork.json).

### 8.2 Name mints

`request_realm`, `request_container` and `request_ticker` (in `ft` and in `dft`) MUST carry `bitworkc` with a prefix of at least 4 hex digits. Every ticker claim needs it, as upstream requires for any mint with `request_ticker`; without it anyone could take any ticker for free with a direct `ft`.

### 8.3 Grinding on Dogecoin *(informative)*

Dogecoin txids are legacy txids, so they include the scriptSig. A Bitcoin wallet grinds by changing a field in a transaction that is already signed (the signature lives in the witness, outside the txid). A Dogecoin wallet has to **re-sign** for every try: change a signed field, sign again, hash again.

Recipe for the **commit** (`bitworkc`):

1. Build the commit with **transaction version 1**. With version 2, `nSequence` gets BIP 68 relative-lock-time meaning, which Dogecoin enforces.
2. Use as few inputs as possible (one is best), because every input must be re-signed on every try.
3. For each try: set a nonce field, sign every input, serialize, compute `txid = sha256d(tx)`, reverse it to display order, and test the bitwork. Good nonce fields are `nLockTime` (any value up to the current height is final; with every `nSequence` at `0xffffffff` it is ignored entirely), an input's `nSequence`, or the change amount.
4. RFC 6979 signatures are deterministic, but the message changes with the nonce, so every try gives a new signature and a new txid.

Recipe for the **reveal** (`bitworkr`):

1. Sign continuation inputs (1…k) once, with `SIGHASH_ALL|SIGHASH_ANYONECANPAY`. That hash type does not cover other inputs' `nSequence`.
2. For each try: change **input 0's `nSequence`**, re-sign input 0 only (`SIGHASH_ALL`), hash, test. Do not change `nLockTime` or the outputs; that would break the continuation signatures.
3. The reveal's signature covers its outputs, so build the final outputs (atomical output, payment outputs, change) before grinding.

A wallet SHOULD run the loop in a Web Worker (or a native thread), with the unsigned template, the key and a nonce range as input, and SHOULD report progress. Split the nonce space across workers by stride. A browser measures about 256 µs per try with secp256k1 in WASM, so a 4-digit prefix (65,536 tries on average) takes about 17 seconds on one core.

Mining pools and relayers cannot change the txid: `LOW_S` is a standard flag, so a relayed high-S variant is refused. A miner can still flip S in a block it mines, which changes the txid. The txid that counts is always the one in the block, so a bitwork claim is decided by the mined txid.

### 8.4 Perpetual mints (`md = 1`)

A `dft` MAY set `args.md = 1` and `args.bv`, giving a bitwork *vector*. The bitwork needed for a mint then rises with the mint count:

- `bv`: 4 to 64 lower-case hex digits.
- `bci`, `bri`: increments, integers 0..64 (absent means 0; present but `null` or not an integer is invalid). At least one MUST be non-zero.
- `bcs`, `brs`: starting difficulty, integers 64..256 (absent means 64). Each is checked only when its increment is non-zero. Difficulty is counted in sixteenths of a hex digit.
- `bci` applies to the commit txid with `bcs`; `bri` applies to the reveal txid with `brs`. An increment of 0 means no requirement on that txid.
- `max_mints`: mints per phase, 1..`DFT_PERPETUAL_MAX_MINTS_MAX`. `maxg`: an optional cap on the total number of mints, an integer 1..`DFT_MAX_MINTS_MAX` when present and not `null`.
- For mint number *m* (counting from 0), `target = start + floor(m / max_mints) × inc`.
- The required bitwork is `bv.ljust(32, "0")[: target // 16]`, plus `"." + (target % 16)` when the remainder is not zero.
  When `target // 16 ≥ 32`, the prefix is the whole padded vector (which can be longer than 32 digits when `bv` is).
- A txid also passes when it meets the **next** length prefix: `padded[:len(prefix)+1]`, or the whole padded vector when `len(prefix) ≥ 31`. This is the upstream roll-over rule.

Worked example: `bv = "7777"`, `bcs = 64`, `bci = 1`, `max_mints = 10000`. Mints 0–9,999 need target 64, which is prefix `7777` (64 // 16 = 4 digits, remainder 0), or `77770` by roll-over. Mints 10,000–19,999 need target 65: `7777.1`, or `77770`. The full table is in [vectors/bitwork.json](vectors/bitwork.json).

A perpetual `dft` MUST NOT also set `mint_bitworkc` or `mint_bitworkr`. Its `max_supply` is `mint_amount × maxg`, or unbounded when `maxg` is absent. Vectors: [vectors/bitwork.json](vectors/bitwork.json) (`perpetual`).

## 9. Mints

### 9.1 Common rules

A mint (`nft`, `ft`, `dft`, `dmt`) is checked in this order. The first failed check makes the mint invalid, and no atomical, name claim or mint count is recorded. The transaction's existing atomicals still move (§11).

1. The input-0 envelope is recognised (§4.3, all five rules, including the commit index and the 1000-block window), and the payload is valid (§5). Otherwise there is no operation at all.
2. Output 0 exists and is usable (not `OP_RETURN`, §11). Output 0 is where the new atomical sits.
3. If `bitworkc` is set (§5.1), it MUST be a valid bitwork string (§8.1) that the **commit** txid meets. If `bitworkr` is set, it MUST be a valid bitwork string that the **reveal** txid meets.
4. At most one `request_*` field is set (§7).
5. If `parents` is set, it MUST be a map. Each key MUST be a compact id, and each value an integer ≥ 0. Each listed atomical MUST be on at least one input of this transaction, and the inputs holding it MUST together be worth at least that many koinu. Indexers record it as `$parents`. This is how a collection proves an item came from its owner.
6. If a `request_*` field is set, then `reveal_height − commit_height ≤ NAME_WINDOW` and `commit_vout = 0`. The vout rule is upstream's `COMMITZ` upgrade.
7. The op's own rules: §9.2 to §9.5 and §10.

`args.i = true` (exactly `true`) makes an NFT **immutable**: `mod` cannot change it, and `evt` records no event on it. For `nft`, `ft` and `dft`, an `args.i` that is set (§5.1) but not `true`, such as `1` or `"yes"`, makes the mint invalid, as upstream. An `nft` with `request_realm`, `request_subrealm`, `request_container` or `request_dmitem` equal to `""` is invalid too. Realms, subrealms, containers and FTs MUST NOT be immutable, and a mint that asks for this is invalid. Container items may be immutable, and must be when their container says so (§10.7).

The commit outpoint cannot produce two atomicals, because an outpoint is spent once.

A valid `nft`, `ft` or `dft` takes the next atomical number (§6). A valid `dmt` does not.

### 9.2 NFT

The new NFT sits on output 0. Its `init` state is the payload minus `args`.

### 9.3 Direct FT (`ft`)

`args.request_ticker` MUST be set and MUST be a ticker (§10.1), and no other `request_*` field may be set. The supply is the value of output 0 in koinu, all of it on output 0. The ticker follows the name rules (§10.2): an `ft` whose claim is behind an earlier commit is not created at all. Like every ticker claim, an `ft` needs `bitworkc` with at least 4 hex digits (§8.2), as upstream.

### 9.4 Deploy (`dft`)

`args` MUST contain:

- `request_ticker` (§10.1);
- `mint_amount`, an integer from `DFT_MINT_AMOUNT_MIN` to `DFT_MINT_AMOUNT_MAX`;
- `mint_height`, an integer from 0 to `DFT_MINT_HEIGHT_MAX`;
- `max_mints`, an integer from 1 to `DFT_MAX_MINTS_MAX`, or the perpetual limit in §8.4.

It MAY contain `mint_bitworkc` and `mint_bitworkr` (bitwork strings), or the perpetual fields in §8.4.

Checks, in order, after §9.1:

1. `request_ticker` is set, is a ticker, and no other `request_*` is set.
2. `bitworkc` is set with a prefix of at least 4 hex digits (§8.2). It was already checked against the commit txid in §9.1 step 3.
3. `mint_amount`, `mint_height` and `max_mints` are integers in the ranges above.
4. `mint_bitworkc` and `mint_bitworkr`, when set, are valid bitwork strings.
5. `md`, when present, is the integer 0 or 1. Absent means 0 (fixed mode).
6. When `md = 1`: the perpetual checks in §8.4.
7. No earlier commit claims the ticker (§10.2).

`max_supply = mint_amount × max_mints` (fixed), `mint_amount × maxg` (perpetual with `maxg`), or unbounded (perpetual without `maxg`). It can exceed 2^64, so store it as a 128-bit integer or a string. The deploy creates no units: its output 0 carries nothing for the token. The ticker follows §10.2.

### 9.5 Mint (`dmt`)

`args.mint_ticker` names a deployed ticker. The mint is valid only if:

1. That ticker is *verified* (§10.2) and points to a `dft`.
2. `reveal_height ≥ mint_height` and `commit_height ≥ mint_height`.
3. The commit is at vout 0 of its commit transaction.
4. The number of earlier valid mints is less than `max_mints` (or than `maxg` for perpetual).
5. **Output 0's value equals `mint_amount` exactly.**
6. `mint_bitworkc` and `mint_bitworkr` are met (bitworkc on the commit txid, bitworkr on the reveal txid), or the perpetual rule (§8.4).

The checks run in that order. "Earlier valid mints" is the count of valid `dmt` mints for this ticker processed before this transaction, including earlier transactions in the same block. In perpetual mode, items 4 and 6 use that same count *m* (§8.4).

A valid mint puts `mint_amount` units on output 0. If the transfer rules (§11) also put units of the **same token** on output 0 in this transaction, the mint's entry **replaces** them, and those transferred units are burned. This is what upstream does (its mint write overwrites the transfer's), and it keeps every output at one unit per koinu at most. Wallets MUST NOT spend units of a token in a `dmt` reveal for that token. Mints are counted in chain order. When two mints in one block would cross `max_mints`, the earlier tx index wins.

A `dmt` needs no `bitworkc` of its own. If it sets `bitworkc` or `bitworkr`, §9.1 step 3 still checks them.

## 10. Names

### 10.1 Name syntax

| Kind | Pattern (full match) |
| --- | --- |
| ticker | `[a-z0-9]{1,21}` |
| realm (top-level) | `[a-z][a-z0-9-]{0,63}`, not ending in `-` |
| subrealm, container, container item | `[a-z0-9][a-z0-9-]{0,63}`, not ending in `-` |

Vectors: [vectors/names.json](vectors/names.json).

### 10.2 First-is-first by commit (realms, containers, tickers)

A name claim (`request_realm` or `request_container` on `nft`, `request_ticker` on `ft` or `dft`) is valid only if `reveal_height − commit_height ≤ NAME_WINDOW`, its commit is at vout 0 (§9.1), the name has the right syntax (§10.1), the mint is not immutable, and it has `bitworkc` with at least 4 hex digits (§8.2): realms, containers and tickers, for `ft` and `dft` alike. Claims on the same name are ordered by their **commit**: `commit_height`, then the commit's tx index, then `commit_vout`.

- When a claim is processed and an already recorded claim for the same name has an earlier commit, the new mint is **invalid**. No atomical is created.
- Otherwise the mint is created and recorded as a claim. A claim revealed later can still displace one revealed earlier when its commit is earlier. That is why the window exists.
- The first recorded claim in commit order is the **candidate**. At height *H* it is **verified** if `commit_height ≤ H − NAME_WINDOW`, and **pending** otherwise.

Once verified, the name belongs to that atomical for good. A displaced claim stays an atomical (an NFT, or an FT for `ft`), but it does not own the name. A displaced `dft` deploy cannot be minted, because `dmt` needs a verified ticker.

Ordering by commit is safe only because the committed lock (§4.1) fixes each part at commit time. With an unbound lock, a watcher could copy a revealed name into its own earlier commit. A committer who splits a claim over continuation inputs can still choose among their own parts at reveal time (§4.1), which is no more than one commit per variant would give them.

Claims whose commits share a block are ordered by the commit's tx index in that block, not by reveal order. Vectors: [vectors/ledger.json](vectors/ledger.json) `name-races`.

Tickers are one namespace (for `ft` and `dft`), realms are another, and containers a third. These are separate from ÐNS and from Doginals `.doge` names. A realm called `doge` and the ÐNS name `doge` are unrelated.

### 10.3 Subrealms

`request_subrealm` is a name, and `args.parent_realm` is the compact id of the parent. `args.claim_type` is `"direct"` or `"rule"`. A subrealm mint is checked in this order, after §9.1:

1. `request_subrealm` is a valid subname (§10.1).
2. The mint is not immutable.
3. `parent_realm` is a compact id of an existing atomical. As upstream, nothing more is checked about the parent here; a parent that is not a realm simply has no `subrealms` rules, so only a direct claim can succeed.
4. If `claim_type` is `"direct"`: the parent atomical MUST be on one of this transaction's inputs. The claim counts as paid ("parent").
5. Else `claim_type` MUST be `"rule"`, and:
   1. the parent's state after block `commit_height − RULES_DELAY`, at path `subrealms`, MUST be a valid rules object (§10.6);
   2. the **first** rule whose pattern matches the whole name is used; if none matches, the mint is invalid;
   3. if the rule sets `bitworkc` (not `null`, not `"any"`), the mint's own `bitworkc` MUST be the **same string**. The same holds for `bitworkr`. The mint's bitwork was already checked against its txids in §9.1 step 3, so this is a string comparison, not a new txid check. `"0000"` in a rule is not met by a mint that sets `"00000"`;
   4. if the rule has an `o` map, the claim needs a payment (§10.5);
   5. else, if the rule names `bitworkc` or `bitworkr` (including `"any"`), the claim counts as paid ("bitwork");
   6. else (no `o` and no bitwork) the mint is invalid. A rule like that would let anyone take any matching name for free, and upstream refuses it too.
6. At the reveal height, the name's status (§10.4) is not `verified` and not `pending_previous_candidate_payment`.

The name is first-is-first under the parent (§10.4). A subname mint is **invalid** (no atomical is created) when, at its reveal height, the name's status is already `verified` or `pending_previous_candidate_payment`. A subrealm's full name is `parent.sub`.

### 10.4 Subname status (subrealms and container items)

Candidates are ordered by commit as in §10.2. At height *H*, walk them in order, with `age = H − commit_height`:

1. If `age ≥ SUBNAME_PAYMENT_WINDOW`: when paid, the result is **verified** (stop). Otherwise skip this candidate.
2. Otherwise, when paid: if `age ≥ NAME_WINDOW`, the result is **verified** if this is the first candidate in the full list, else **pending_previous_candidate_payment**. If `age < NAME_WINDOW`, the result is **pending**. Stop.
3. Otherwise (unpaid, inside the window): **pending_awaiting_payment** if `age ≥ NAME_WINDOW`, else **pending**. Stop.

If every candidate is skipped, no one holds the name. This is the upstream walk, unchanged, including the case where a later paid candidate waits behind an earlier unpaid one. Vectors: [vectors/names.json](vectors/names.json) (`subname_status`).

### 10.5 Payments (`0xD3` marker)

A payment for a candidate subrealm or container item is a transaction that:

- confirms at a height ≤ `commit_height + SUBNAME_PAYMENT_WINDOW`;
- has an output `OP_RETURN <0xD3 0x01 kind id36>` (41 bytes in total), where `kind` is `0x70` (`p`, subrealm) or `0x64` (`d`, container item), and `id36` is the **candidate's** atomical id;
- has outputs that meet the matched rule's `o` map. For each `scripthex → {v, id?}`, an output with exactly that scriptPubKey MUST carry at least `v` koinu, or at least `v` units of FT `id` when `id` is set.

How an indexer reads payments, for each transaction, **after** its mint and transfer are processed (§18):

1. If input 0 carries a recognised `y` operation, skip the transaction. Upstream refuses split transactions as payments.
2. Find the **first** output, in output order, that is exactly a payment marker: `6a 27 d3 01 <kind> <id36>` (41 bytes, `kind` is `0x70` or `0x64`). Only that output is read. Later markers in the same transaction are ignored, even when the first one fails the checks below. Other `OP_RETURN` outputs (for example a Dogetag text) are not markers and do not count as the first one. If there is no marker, the transaction pays nothing. For the first marker:
   1. stop if the candidate already has a payment;
   2. the id MUST be an existing atomical whose subtype is `subrealm` (kind `0x70`) or `dmitem` (kind `0x64`), recorded as a candidate under its parent and name;
   3. the candidate MUST be rule-based with an `o` map (not "parent" or "bitwork");
   4. the block height MUST be ≤ the candidate's `commit_height + SUBNAME_PAYMENT_WINDOW`;
   5. **every** entry of `o` MUST be met by some output of this same transaction: the output's scriptPubKey (lower-case hex) equals the key exactly, and its value is ≥ `v` koinu, or, when `id` is set, the units of that token that this transaction's transfer (§11, §18 step 5) put on that output are ≥ `v`. Units already on an input do not count; they must be moved onto the output by this transaction. Units a `dmt` in this same transaction mints onto the output do not count either: upstream checks the transfer's colouring only;
   6. if all hold, the payment is recorded at this height.

A transaction therefore pays for at most one candidate, and one payment output can never satisfy two candidates' `o` maps. This is upstream's rule (`get_atomical_id_for_payment_marker_if_found` returns the first marker). Earlier versions of this spec read every marker in a transaction; v0.2.4 corrects this from `ACTIVATION_HEIGHT`. A scan of every block from 6,479,550 to 6,481,061 found no `0xD3` marker at all, so no recorded result changes. Dogecoin Core relays only one `OP_RETURN` per transaction (§16), so a second marker needs a miner's help anyway. Vectors: [vectors/ledger.json](vectors/ledger.json) `payment-markers`.

Only the first valid payment for a candidate counts. A payment can be in the reveal transaction itself (when the reveal also pays the outputs) or in any later transaction within the window. A payment made before the candidate exists does not count, because step 2 needs the candidate. The marker is a binary carrier. Byte `0xD3` is the next free code after `0xD0` Ðunes, `0xD1` Ðalkanes and `0xD2` DMP. A marker output is also a **Dogetag**, because a Dogetag is any non-empty `OP_RETURN`. Nothing about Dogetag classification changes. Vectors: [vectors/payment-marker.json](vectors/payment-marker.json).

### 10.6 Rules

A parent's rules live in its `mod` state at path `subrealms` for a realm, or `dmint` for a container:

```text
{ "rules": [ { "p": <pattern>, "o"?: { <scripthex>: { "v": <int>, "id"?: <compact id> } },
               "bitworkc"?: <bitwork | "any">, "bitworkr"?: <bitwork | "any"> }, ... ] }
```

A rules object is valid only if all of these hold. If any fails, the parent has no rules, and every rule-based claim under it is invalid.

- It is a map with `rules`, an array of 1 to 100 entries, each a map.
- Each `p` is a valid pattern (below).
- Each `bitworkc`/`bitworkr`, when present, is `null`, `"any"` or a valid bitwork string.
- Each `o`, when present and not `null`, is a non-empty map. Each key is a scriptPubKey in lower-case hex with an even number of digits (at least 2), and each value is a map with `v`, an integer ≥ 0, and optionally `id`, a compact id (or `null`).

Other rule fields are ignored.

- `rules` has 1 to 100 entries. A claim uses the **first** rule whose pattern matches. The rules read are the parent's state after block `commit_height − RULES_DELAY` of the claim.
- `p` is a restricted pattern, matched against the **whole** name. The pattern is 1 to 100 characters, optionally wrapped in `^` and `$`. The body is a sequence of atoms, each optionally followed by `*`, `+`, `?`, `{m}`, `{m,}` or `{m,n}` (m, n ≤ 99, n ≥ m). An atom is:
  - a literal from `[a-z0-9-]`,
  - `.`, or
  - a class `[...]` of those literals and ranges `a-z`.

  No parentheses, alternation, escapes or anchors elsewhere. Any other pattern makes the rule unusable. Upstream accepts any Python regex without parentheses and matches only a prefix ([Appendix A](#appendix-a-differences-from-bitcoin-atomicals)).
- A class is read left to right, as Python's `re` reads it: `x-y` is a range when a character follows the `-` before the `]`, and any other `-` is a literal (`[a-]`, `[-a]`, `[a-c-e]`). A range that runs backwards makes the pattern invalid: `[z-a]`, `[a--]`, which reads as the range `a`…`-`, and `[a--z]` for the same reason. There are no class set operators: `[---a]` is `-` plus `a`, and `[0-9--4]` is the digits plus the range `-`…`4`, not "the digits minus 4" as some engines read it (Rust's `regex` crate treats `--`, `&&` and `~~` inside a class as operators). An implementation MUST NOT hand a pattern to an engine that reads it differently.
- Matching MUST NOT backtrack: it MUST run in time linear in the pattern and at most quadratic in the name (a set of reachable positions per atom, for example; names are at most 64 characters). A pattern of 49 `.*` atoms followed by `x` is valid. Python's `re`, which backtracks, takes 2.3 s on 10 such atoms against a 30-letter name, 13 s on 11 and 35 s on 12, growing several times with each atom, so one realm owner could stall every backtracking indexer that reads a claim under that realm for far longer than a block interval. `reference/datomicals.py` `rule_matches` gives what `re.fullmatch` gives for every valid pattern, without backtracking.
- A rule's `bitworkc`/`bitworkr` are requirements on the claim's commit and reveal txids.

### 10.7 Containers and items (`dmint`)

A container NFT may publish `dmint`:

```text
{ "v": "1", "mint_height": <int ≥ 0>, "merkle": <64 hex>, "immutable"?: <bool>, "rules": [ ...§10.6... ] }
```

An item mint is an `nft` with:

- `args.request_dmitem` (a name) and `args.parent_container` (a compact id);
- `args.main`, the name of a top-level byte-string field holding the item's bytes;
- `args.proof`, a list of `{ "p": <bool>, "d": <64 hex> }`.

An item mint is checked in this order, after §9.1:

1. `request_dmitem` is a valid subname (§10.1).
2. `parent_container` is a compact id of an existing atomical.
3. The container's state after block `reveal_height − 1`, at path `dmint`, is a valid `dmint` object: `v` is the text `"1"`, `mint_height` an integer ≥ 0, `merkle` 64 lower-case hex digits, `immutable` a boolean when present, and its `rules` a valid rules object (§10.6).
4. `commit_height ≥ mint_height` and `reveal_height ≥ mint_height`.
5. If the `dmint` has `immutable: true`, the item MUST set `args.i = true`.
6. `args.main` is a text string other than `"args"`, naming a top-level payload field. That field is either a byte string or a map whose `$d` is a byte string. The bytes MUST NOT be empty.
7. The proof leads to `merkle` from one of the leaves below. Each step is `sha256(h ‖ d)` when `p` is true, and `sha256(d ‖ h)` when it is false. `proof` MUST be a non-empty array of maps with a boolean `p` and a 64-digit hex `d` (upper or lower case).
8. The **rules** are read from the container's state after block `commit_height − RULES_DELAY`, at path `dmint`, and then steps 5.1–5.6 of §10.3 apply, as for a rule-based subrealm.
9. The name's status is not `verified` and not `pending_previous_candidate_payment` (§10.4).

The `dmint` object (step 3) and the rules (step 8) are read at different heights on purpose. Upstream reads the `dmint` for the merkle root and mint height at the current height, and the rules at the commit height. The rules must not change after a claimant commits, while a container owner can still publish the root up to the block before the reveal.

```text
leaf = sha256( name ":" C ":" R ":" main ":" hex(sha256d(main_bytes)) )
```

`(C, R)` is tried as `any/any`, then `bitworkc/any`, then `any/bitworkr`, then `bitworkc/bitworkr`, using the mint's own `bitworkc`/`bitworkr` strings (a combination is skipped when the mint does not set that bitwork). `hex()` is lower case. The mint already met its own bitwork in §9.1 step 3. A paid status (§10.4, §10.5) is needed as for subrealms.

Vectors: [vectors/dmitems.json](vectors/dmitems.json).

## 11. Transfers

Transfers apply to every transaction after its mint (if any) is processed. The terms used:

- an **input's atomicals** are those on the output it spends;
- an output is **usable** if it exists and its script does not start with `OP_RETURN` (or `OP_0 OP_RETURN`).

### 11.1 NFTs: default

Take the inputs that hold at least one NFT, in input order. The *k*-th such input (counting from 0) sends all its NFTs to output *k*. If output *k* is not usable, they go to output 0. If output 0 is not usable either, they are **burned**.

### 11.2 NFTs with an op on input 0

- `x` (splat): every NFT on the inputs, sorted by atomical id (36-byte order), goes to its own output: the *n*-th to output *n*, or to output 0 if that output is not usable.
- `y` (split): all NFTs go to output 0.
- `z` (custom): the payload maps `compact_id → { "<out>": <int> }`.
  - An NFT whose map has a single key naming a usable output and a positive value goes there.
  - When the map has more than one key, and at least one valid entry, the NFT goes to output 0.
  - An NFT with no valid entry is **burned**.
- `sl`: the NFTs are sealed (§12.3) and are not placed on any output.
- Any other op (and no op): the default rule applies.

### 11.3 FTs: default

Order the tokens by the first input that holds them, then by atomical id. Each token's total is the sum of its units over all inputs.

1. Token 1 fills usable outputs from output 0. Each output takes `min(output value, units left)`, and units carry over to the next output. The last output can be partly coloured.
2. Each later token starts at the output after the last one the previous token used.
3. If a token gets no output at all, **start again**: every token, in the same order, fills from output 0 independently. Tokens may then share outputs.
4. Units no output takes are **burned**.

### 11.4 FTs with an op on input 0

- `y` (split): the payload maps `compact_id → skip`, an integer ≥ 0 (missing means 0). For each token (by atomical id), walk the usable outputs and add up their values until the sum reaches `skip`. Colouring starts at the next usable output and goes as in §11.3, step 1. The rest is burned.
- `z` (custom): the payload maps `compact_id → { "<out>": <units> }`. For each output index from low to high with a positive entry and a usable output, put `min(entry, output value, units left)` there. The rest is burned. A token missing from the payload is burned in full.

`<out>` keys are decimal text strings of at most 5 digits with no leading zeros (`"0"`, `"12"`). Integer keys cannot occur, because map keys are always text (§5.1 C7). Any other key is ignored. Values must be integers > 0 to count; anything else is ignored. In a `y` payload a token's `skip` that is missing, not an integer, or negative counts as 0.

### 11.5 Notes *(informative)*

- FT and NFT routing are independent. An NFT and a token can land on the same output. Wallets SHOULD keep NFTs and FTs on separate UTXOs and use `x`, `y` or `z` when a UTXO carries more than one atomical.
- A burn is not an operation. Units simply stop existing. Indexers SHOULD record burns for display.
- A plain Dogecoin wallet that spends an atomical UTXO moves the atomical by these rules. Most often it lands on output 0, which is usually the recipient, but it can be burned into change or fees. Wallets that hold atomicals SHOULD use coin control.

Vectors: [vectors/transfers.json](vectors/transfers.json). Every case marked `upstream_equal: true` gives the same result as the atomicals-electrumx blueprint builder (see `reference/crosscheck_upstream.py`).

## 12. State, events, seals and data

### 12.1 `mod`

The payload is a state update. It applies to every NFT this transaction moves that is not immutable or sealed. Updates are stored per atomical in chain order. The current state is the fold of `init` (§9.2) and every update:

- If an update has `$a == 1`, it deletes: each key whose value is `true` is removed, and maps recurse.
- Otherwise it sets: for each key, if the current value is missing, falsy (`null`, `false`, `0`, `""`, empty) or not a map, the new value replaces it. If the current value is a non-empty map, the update recurses into it. A scalar update over an existing map is therefore **ignored**. Delete the key first.
- The top-level keys `args` and `$a` are never stored.

This matches upstream `calculate_latest_state_from_mod_history`. Vectors: [vectors/mod.json](vectors/mod.json).

### 12.2 `evt`

The payload is stored as an event on every NFT this transaction moves that is not immutable, and on the first FT it moves (as in Atomicals). The first FT is the first in input order and, within one input, in 36-byte id order; it gets the event only when the transfer puts units of some FT on an output. Events never change state.

### 12.3 `sl`

Sealed NFTs are not created on any output. They exist forever with their last state, and nobody can move or change them. An indexer MUST record `sealed: { height, txid }`. A container is usually sealed after its `dmint` is final.

### 12.4 `dat`

`dat` stores the payload under the reveal's `commit_txid i commit_vout` id. It mints nothing and moves nothing beyond the §11 default rules.

## 13. Reorgs and the block fingerprint

An indexer MUST be able to undo a block. That covers mints, numbers, name candidates, mint counts, payments, state, events and seals, as well as balances and the commit index (§4.3).

Name and subname status depend only on heights. A reorg therefore needs only the undo of the affected blocks and a re-read of status at the new tip. When the undone block held the reveal of a name's candidate, the next claim in commit order becomes the candidate again; when it held a payment, the candidate is unpaid again until another payment confirms. Vectors: [vectors/ledger.json](vectors/ledger.json) `name-races` (a three-block reorg) and `payment-markers`. A commit that drops out of the chain voids its reveal. That is the case even if the reveal is mined again in a block whose commit is now missing, because the commit no longer exists.

To let independent indexers compare results, each block from `ACTIVATION_HEIGHT` has a **fingerprint**:

```text
fp(ACTIVATION_HEIGHT) = sha256d( block_hash ‖ txid_1 ‖ … ‖ txid_n )
fp(h)                 = sha256d( block_hash ‖ fp(h−1) ‖ txid_1 ‖ … ‖ txid_n )
```

`txid_1 … txid_n` are, in block order, the transactions where at least one of these holds:

- the indexer recognised an envelope on input 0 with a valid payload (§4.3, §5), **whether or not the operation then succeeded** (a failed mint counts);
- an input spent an output that carried atomicals;
- a payment was recorded (§10.5).

If `fp(h−1)` does not exist (the indexer did not process `h−1`), it is treated as empty. At the activation block there is no previous fingerprint, but the block's txids still count: a commit and its reveal may share that block (§2). All hashes are in internal byte order, so the block hash and txids are the byte-reversed display hex. A fingerprint itself is written as the plain hex of its 32 bytes (not reversed), as [vectors/ledger.json](vectors/ledger.json) and the dogex `/block` route show it. For example, The Doginals Explorer and dogex both give `521da4e93ddf94ef3fb3c769074153b94c7f93b7a27752aa50dd1a1068faf12a` at block 6,480,889. The fingerprint is informative: it is for comparison, not a consensus input. Vectors: [vectors/fingerprint.json](vectors/fingerprint.json).

## 14. Indexer API *(informative)*

This is a suggested HTTP shape, and the one dogex serves. The response schemas are in [schemas/](schemas/). Ids are compact ids; numbers are accepted where an id is.

| Route | Returns |
| --- | --- |
| `GET /api/datomicals/status` | Activation height, tip, number of atomicals, constants |
| `GET /api/datomicals/atomicals?after=&limit=` | Atomicals by number (cursor pagination) |
| `GET /api/datomicals/:id` | Atomical: id, number, type (`NFT`/`FT`), subtype (`realm`, `subrealm`, `container`, `dmitem`, `decentralized`, `direct`), mint info, payload, location(s), current state, name status, `sealed` |
| `GET /api/datomicals/:id/state?height=` · `/history` · `/events` · `/locations` | Folded state; `mod` history; events; outputs holding it |
| `GET /api/datomicals/utxo/:txid/:vout` | Atomicals and units on one output |
| `GET /api/datomicals/address/:address` · `/script/:hex` | Coloured outputs held by an address or script, with balances |
| `GET /api/datomicals/ticker/:ticker` | Status (`verified`, `pending`, none), candidates, deploy, `mint_amount`, `max_mints`, mints so far, bitwork needed now |
| `GET /api/datomicals/realm/:name` · `/container/:name` | Status and candidate list |
| `GET /api/datomicals/realm/:name/sub/:sub` | Subname status, candidates, payments and the rule that applies |
| `GET /api/datomicals/container/:name/item/:item` | Item status, as above |
| `GET /api/datomicals/block/:height` | Fingerprint and the txids that went into it |
| `GET /api/datomicals/tx/:txid` | What the indexer did with one transaction (op, mint result, burns, payments) |

## 15. Wallet guidance *(informative)*

- **Fees and dust.** With Dogecoin Core 1.14.9 default policy:
  - outputs below 0.001 DOGE (100,000 koinu, the *hard dust* limit) are non-standard and do not relay;
  - each output below 0.01 DOGE (1,000,000 koinu, the *soft dust* limit) adds 0.01 DOGE to the minimum fee;
  - the minimum relay fee is 0.001 DOGE per kB and the recommended wallet fee is 0.01 DOGE per kB.

  Worked example at 0.01 DOGE/kB. A commit with one P2PKH input, one P2SH output and change is about 225 bytes: fee 0.00225 DOGE. A one-input reveal near the 1,650-byte scriptSig limit with one P2PKH output is about 1,750 bytes: fee 0.0175 DOGE. If the reveal's output 0 holds 0.001 DOGE (below soft dust), add 0.01 DOGE. A four-input reveal of about 6.8 KB costs about 0.068 DOGE.

  Wallets SHOULD put atomicals on outputs of at least 0.01 DOGE. A `dmt` output must equal `mint_amount`, so deployers SHOULD pick `mint_amount ≥ 1,000,000` (0.01 DOGE) unless minters will pay the dust fee.
- **Commit value.** The commit output must pay for the reveal: commit value = reveal outputs + reveal fee. Continuation inputs spend further outputs of the same commit transaction; give each at least the hard dust limit, and let input 0's output carry the rest of the reveal fee.
- **Units cost DOGE.** One unit is one koinu, so 1,000,000 units of any DARC-20 token always sit on at least 0.01 DOGE. Deployers choose `mint_amount × max_mints` with that backing in mind.
- **Commit/reveal.** Build the redeem from the exact pushes, fund P2SH, wait for confirmation (a reveal MAY also be broadcast in the same block), then reveal. The key in the lock SHOULD be a fresh key. Anyone holding it can reveal, but only the committed content.
- **Grinding.** Re-sign for every bitwork try (§8.3). Keep continuation signatures `ALL|ANYONECANPAY`.
- **Sign input 0 with `SIGHASH_ALL`.** Wallets MUST sign the reveal's input 0 with hash type `0x01`. A legacy P2SH signature can use `SIGHASH_NONE` or `SIGHASH_SINGLE`; a reveal signed that way lets whoever relays or mines it rewrite output 0 and take the minted atomical or name. Upstream's Taproot reveals use the default sighash, which covers every output. Profile 2 (§21) makes this a consensus rule.
- **Fee bumping.** Re-signing the reveal changes its txid. Names are ordered by the commit, so this is safe for names. It is not safe for a `bitworkr`.
- **Don't mix.** Use coin control. Keep each atomical on its own UTXO, and never spend one as a fee input.

## 16. Coexistence with other Dogecoin protocols

| Protocol | Interaction |
| --- | --- |
| **Doginals** | Same P2SH scriptSig mechanism, different first push (`ord` vs `atom`). An input is one or the other, never both. A Datomicals reveal is not an inscription. An inscription can be referenced from a payload. Note that Doginals inscription transfers follow Doginals rules: a UTXO holding both an inscription and an atomical is moved by both rule sets, so wallets SHOULD avoid that. |
| **Ðunes (`0xD0`)** | Independent ledger. A Runestone-style `OP_RETURN` in the same tx does not change atomical routing. Atomicals never read `0xD0`, and Ðunes never read envelopes. |
| **Ðalkanes (`0xD1`)** | Independent. Ðalkanes is the contract layer. Datomicals does not port the Atomicals Virtual Machine (§17). |
| **DMP (`0xD2`)** | Independent. |
| **Dogetags** | A Dogetag is any non-empty `OP_RETURN`. The `0xD3` payment marker is therefore also a Dogetag, and Dogetag indexers keep classifying it as one. |
| **ÐNS / `.doge` names** | Separate namespaces (§10.2). ÐNS already uses the same commit-first idea with a 30-block window. |

Only one `OP_RETURN` output per transaction is standard in Dogecoin Core 1.14.9. A payment transaction therefore cannot also carry another protocol's `OP_RETURN` message.

## 17. Not ported: the Atomicals Virtual Machine *(informative)*

Upstream has an Atomicals Virtual Machine: a modified Bitcoin Script interpreter with `OP_CAT`, arithmetic, bignums, token deposit and withdraw, and state ops. It lives on the unmerged `avmbeta` branch of atomicals-electrumx and is only active on testnet4. Its mainnet height is a placeholder. Datomicals does not define AVM ops (`def`, `new` and others). An envelope with an op not in §7 is ignored. Contract work on Dogecoin belongs to Ðalkanes.

## 18. Processing order

This section is normative. It is the order the reference ledger (`reference/ledger.py`) and dogex (`src/indexer/datomicals/ledger.rs`) follow. [vectors/ledger.json](vectors/ledger.json) checks it end to end.

For each block at height `H ≥ ACTIVATION_HEIGHT`:

1. **Commit index.** Record every P2SH output of every transaction in the block (§4.3), then drop rows older than `GENERAL_REVEAL_WINDOW` blocks (an implementation MAY keep more).
2. For each transaction, in block order (tx index 0 is the coinbase, which can hold nothing and carry no envelope):
   1. **Inputs.** For each input in order, if it spends an output that carries atomicals, take those atomicals (and the output's value) and remove that output from the set of coloured outputs.
   2. **Envelope.** Read input 0's envelope with continuations (§4.3, §4.4). Decode the joined payload (§5). If either fails, the transaction has no operation.
   3. **Mint.** If the op is `nft`, `ft`, `dft` or `dmt`, run §9 and §10. A successful `nft`/`ft`/`dft` gets the next number. Remember the minted id and units for step 7 (an NFT counts as 1 unit; a `dft` deploy mints nothing).
   4. **State.** Work out the *moving NFTs*: the NFTs taken in step 1, without duplicates, sorted by 36-byte id.
      - `mod`: store the payload as an update on each moving NFT that is not immutable and not sealed.
      - `evt`: store the payload as an event on each moving NFT that is not immutable. After step 5, if the transfer put units of any FT on an output, also store it on the first FT found when walking the inputs in order (and, within one input, the FTs in 36-byte id order, as upstream's FIFO list).
      - `dat`: store the payload under the commit's id.
   5. **Transfer.** Run §11 over the atomicals from step 1. The op passed to the transfer rules is the recognised op only when it is `x`, `y`, `z` or `sl`; the payload is passed for `y` and `z`. Every other case, including a failed mint, uses the default rules.
   6. **Seal.** For `sl`, mark each moving NFT sealed at `(H, txid)`.
   7. **Outputs.** For each output, the new atomicals are the transfer result. On output 0, add the atomical minted in step 3; if the transfer already put units of that same id there (only possible for a `dmt`), the minted amount **replaces** them. Record each output that ends up with at least one atomical.
   8. **Payments.** Run §10.5, using the transfer's placements from step 5 (not units minted in step 3).
   9. **Fingerprint list.** Add the txid if step 2 recognised a payload, step 1 found atomicals, or step 8 recorded a payment.
3. **Fingerprint.** Compute `fp(H)` (§13).

Name and subname status are not stored. They are computed from the candidate lists and the height whenever needed, including inside step 3 for later transactions in the same block.

## 19. Implementer pitfalls *(informative)*

These are the mistakes that are easy to make. Each one is covered by a vector.

| # | Pitfall | Right behaviour | Vector |
| --- | --- | --- | --- |
| P1 | Reading an envelope without checking the prevout | The spent output must be in the commit index with `HASH160(redeem)` (§4.3 rules 4, 5) | `envelope.json` "prevout is not P2SH of the redeem"; `ledger.json` envelope-gates |
| P2 | Accepting a commit older than 1000 blocks, or from before activation | Envelope ignored, even for `mod`/`x`/`z` | `ledger.json` envelope-gates |
| P3 | Using a permissive CBOR decoder | Strict profile §5.1: shortest form, text keys only, no tags, no duplicates, depth 32 | `payload.json` (one or more cases per rule C1–C11), `ledger.json` bitwork-cbor |
| P4 | Treating `true` as 1 or 1.0 as 1 | Only CBOR integers are integers (§5.1) | `ledger.json` args-rules |
| P5 | Treating `"bitworkc": ""` as malformed, or `"bitworkc": 0` as set | Falsy means not set; `5` is set and malformed (§5.1) | `ledger.json` args-rules |
| P6 | Allowing a name mint from commit vout 1 | Every `request_*` mint and every `dmt` needs `commit_vout = 0` (§9.1, §9.5) | `ledger.json` realms, args-rules |
| P7 | Matching a rule's bitwork against the txid | It is a string comparison with the mint's declared bitwork (§10.3 step 5.3) | `ledger.json` rule-details |
| P8 | Treating a rule with no `o` and no bitwork as free | The claim is invalid (§10.3 step 5.6) | `ledger.json` rule-details |
| P9 | Reading container rules at the reveal height | `dmint` at `reveal_height − 1`, rules at `commit_height − 1` (§10.7) | `ledger.json` rule-details |
| P10 | Adding a `dmt`'s minted units to units of the same token transferred onto output 0 | The mint replaces them; the transferred units are burned, as upstream (§9.5, §18 step 7) | `ledger.json` args-rules |
| P11 | Counting token payments by the output's value, or by units not moved in this transaction | Only units this transaction's transfer put on that output count (§10.5) | `ledger.json` rule-details |
| P12 | Colouring an `OP_RETURN` output | Never; `y`/`z` skip it, and NFTs fall back to output 0 or burn (§11) | `transfers.json` |
| P13 | Letting a scalar `mod` overwrite a map | It is ignored; delete first (§12.1) | `mod.json` |
| P14 | Joining continuations from another commit tx, past a gap, or past 63 | Stop at the first non-matching input; read at most 63 (§4.4) | `ledger.json` continuations, continuation-cap, envelope-adversarial |
| P15 | Comparing txids in the wrong byte order | Bitwork uses display hex; ids, fingerprints and markers use internal order (§6, §8, §13) | `ids.json`, `bitwork.json`, `fingerprint.json` |
| P16 | Using `int64` for `max_supply` or units sums | `mint_amount × maxg` can pass 2^64; use 128-bit arithmetic | none |
| P17 | Assigning a number to a failed mint or a `dmt` | Only successful `nft`/`ft`/`dft` get numbers (§6) | `ledger.json` dft-dmt, args-rules |
| P18 | Re-signing the reveal by changing `nLockTime` | Change input 0's `nSequence` only, so continuation signatures stay valid (§8.3) | none (wallet) |
| P19 | Building a version-2 commit and varying `nSequence` | BIP 68 then applies; use version 1 (§8.3) | none (wallet) |
| P20 | Spending an atomical UTXO as a fee input | It moves by §11 and may burn; wallets must refuse such inputs unless the user is moving that atomical | none (wallet) |
| P21 | Matching rule patterns with a backtracking engine, or with one that reads `--`, `&&` or `~~` in a class as an operator | Read classes left to right with no operators, refuse backwards ranges, match in linear time (§10.6) | `names.json` |
| P22 | Accepting a compact id with a trailing newline (`$` in a Python regex) | Only the exact form is a compact id (§6) | `ids.json` |
| P23 | Reading every `0xD3` marker in a transaction | Read only the first marker output; one transaction pays for at most one candidate (§10.5) | `ledger.json` payment-markers |
| P24 | Accepting a non-minimal push because the script is valid | Minimal pushes are required (§4.2); the script being valid is not enough | `envelope.json` "non-minimal push", `ledger.json` envelope-adversarial |
| P25 | Requiring continuation *j* to spend commit vout *j* | Join parts in input order; any outputs of the same commit tx, in any order (§4.4) | `ledger.json` envelope-adversarial |
| P26 | Reading routing values loosely: negative, above `int64`, floats, `true`, keys like `"01"` | Integers only, held without loss; keys are plain decimal (§11.4); out-of-range outputs are not usable | `transfers.json` routing and deviation cases |
| P27 | Undoing a block without restoring name candidates and payments | The runner-up becomes the candidate again; a rewound payment is gone (§13) | `ledger.json` name-races, payment-markers |
| P28 | Letting a direct `ft` claim a ticker without bitwork | Every ticker claim needs `bitworkc` of 4+ hex digits (§8.2) | `ledger.json` upstream-match |
| P29 | Counting units a `dmt` mints onto the payee output as a payment | Only the units the transfer put there count (§10.5) | `ledger.json` rule-details |

## 20. Design decisions *(informative)*

Datomicals tries to be Atomicals with the fewest possible changes. A change is made only where Dogecoin forces it (no Taproot, dust limits, scriptSig size, 1-minute blocks), or where upstream behaviour depends on Python quirks that another language cannot reproduce. Each decision below says which of the two it is.

| # | Decision | Why |
| --- | --- | --- |
| D1 | **Fair launch at one fixed height (6,479,550).** No premine, no privileged keys, no admin, no fee to any party. Every name, ticker and item is first-is-first by commit. | Atomicals has no privileged party either. A single height with every upgrade on avoids legacy modes. The height was set about an hour ahead, before any Datomicals transaction existed, so that every indexer starts from the same empty state. |
| D2 | **P2SH committed lock instead of Taproot.** | Forced: Dogecoin has no Taproot. The committed lock fixes every payload byte at commit time, which is what Taproot's script commitment gives upstream and what commit ordering depends on. |
| D3 | **The prevout must be P2SH of the redeem, checked with a bounded commit index.** | Forced by D2: without it, a bound-looking scriptSig on a bare output would count without a commit. The index only needs the last 1000 blocks of P2SH outputs, so indexers stay small. |
| D4 | **Every op needs a known commit within 1000 blocks**, not only mints. | Follows from D3: the prevout check needs the commit. One rule for every op is simpler, and stops long-forgotten P2SH outputs from being replayed as operations. Upstream applies the window to mints only (Appendix A, A18). |
| D5 | **Only input 0 carries an op; continuations up to 63 inputs.** | Forced: a scriptSig holds 1,441 payload bytes. Upstream already restricts mints to input 0. The cap bounds indexer work for mined non-standard transactions. |
| D6 | **Windows ×10 (1000 / 30 / 150 blocks).** | Forced: 1-minute blocks. The windows keep upstream's wall-clock length. 30 blocks matches ÐNS. |
| D7 | **`mint_amount ≥ 100,000`.** | Forced: the Dogecoin hard dust limit. A smaller `dmt` output cannot relay. |
| D8 | **Strict CBOR profile.** | Python quirk: upstream accepts whatever `cbor2` decodes, and other libraries disagree. One exact profile means every indexer accepts the same payloads. Real payloads from atomicals-js already fit it. |
| D9 | **Booleans are never integers; falsy means not set.** | Python quirk: upstream inherits `True == 1` by accident, which other languages would not copy. The falsy rule is kept because upstream wallets rely on it (for example, empty strings for unused bitwork). |
| D10 | **Restricted rule patterns with full match.** | Python quirk: Python regex features and prefix matching cannot be reproduced exactly elsewhere, which would split indexers on rule-based names. The subset covers the rule shapes used upstream. |
| D11 | **Binary `0xD3` payment marker.** | Dogecoin specific: ASCII `OP_RETURN` text is common on Dogecoin (Dogetags), so a binary code from the registry avoids collisions. The marker stays a Dogetag. |
| D12 | **`OP_RETURN` outputs are never coloured; an NFT with no usable output is burned.** | Safety: upstream can colour an `OP_RETURN` in some routes, which destroys the atomical silently. Burning explicitly gives the same end state with a clear record. |
| D13 | **A `request_*` field that does not belong to the op makes the mint invalid.** | Fairness: a deploy that silently ignores a stray `request_realm` would confuse users about what they claimed. Upstream mostly ignores such fields (Appendix A, A21). |
| D14 | **Upstream behaviour kept on purpose:** names need commit vout 0; rule bitwork is a string match; a rule with neither outputs nor bitwork is refused; a subrealm's parent only needs to exist; a `dmt` mint replaces same-token units transferred onto output 0; only the first payment marker in a transaction is read (fixed in v0.2.4). | Faithful port. These are upstream rules that v0.1 did not spell out. |
| D15 | **No AVM.** | Upstream's AVM is beta and testnet-only. Contracts on Dogecoin are Ðalkanes. |
| D16 | **Realms are separate from ÐNS.** | Different protocols with different rules. Merging them would change ÐNS, which is live. |

## 21. Profile 2 (activates at height `H`, `H` to be announced)

**Status: draft, not scheduled.** This section applies to blocks at height ≥ `H` only. `H` will be announced here, in the CHANGELOG and as the reference constant `DATOMICALS_PROFILE2_HEIGHT` (currently `None`), well before it is reached. Below `H` nothing changes, and no stored state changes. Vectors: [vectors/profile2.json](vectors/profile2.json).

### 21.1 Input 0 signs `SIGHASH_ALL`

Add to §4.3: the envelope on input 0 counts only if its signature (the push just before the redeem script) ends in the hash-type byte **`0x01`**. With any other byte (`SIGHASH_NONE` `0x02`, `SIGHASH_SINGLE` `0x03`, any `ANYONECANPAY` form such as `0x81`, or undefined bits such as `0x41`), the transaction is read as if input 0 had no envelope (§18): no operation, and its atomicals move by the ordinary transfer rules (§11). Continuation inputs (§4.4) are not affected and may keep `ALL|ANYONECANPAY`.

The script already proves the signature valid (the reveal is a valid transaction), so only the byte is read; no signature check is added.

*(Informative: why.)* A reveal whose input 0 is signed `NONE` or `SINGLE` does not commit to output 0, so a relayer or a miner can move the mint (an NFT, a name, the first `dmt` units) to its own output. §15 already tells wallets to sign `ALL`; Profile 2 makes indexers ignore reveals that did not, so the loss cannot happen through a wallet mistake. `ALL|ANYONECANPAY` is excluded too, to keep the rule one byte and to stop others adding inputs to a reveal.

## Appendix A. Differences from Bitcoin Atomicals

| # | Topic | Atomicals (BTC) | Datomicals |
| --- | --- | --- | --- |
| A1 | Envelope | Taproot tapscript `<x-only key> OP_CHECKSIG OP_0 OP_IF "atom" <op> <chunks> OP_ENDIF` | P2SH scriptSig with the committed lock (§4.1) |
| A2 | Continuations | One tapscript holds up to about 400 KB | Payload spans inputs 0..k with op `+`, all from one commit tx (§4.4) |
| A3 | Which input | First input with an envelope; mints need input 0, `dat` does not | Only input 0, for every op |
| A4 | Prevout check | Taproot spend proves the script | Prevout MUST be P2SH of the redeem (§4.3, rule 4) |
| A5 | Timing | 100 / 3 / 15 blocks | 1000 / 30 / 150 blocks (1-minute blocks) |
| A6 | Amounts | 546 ≤ `mint_amount` ≤ 1e8; `mint_height` ≤ 1e7 | 100,000 ≤ `mint_amount` ≤ 1e12; `mint_height` ≤ 1e8 |
| A7 | Activation | Several upgrade heights | One height, 6,479,550 on mainnet; every upgrade on from the start |
| A8 | Payment marker | `OP_RETURN "atom" 'p'/'d' <id36>` (ASCII); only the first marker in a transaction is read | `OP_RETURN <0xD3 0x01 0x70/0x64 id36>` (binary); only the first marker in a transaction is read, as upstream (§10.5) |
| A9 | Rule patterns | Any Python regex without parentheses, prefix match (`re.match`) | Restricted subset read one way, full match in linear time (§10.6) |
| A10 | Payload | `cbor2` defaults: tags, non-shortest forms, non-text keys, trailing bytes and duplicate keys accepted | Strict profile (§5.1); one map; no byte strings in `meta`/`ctx` (§5) |
| A11 | Split `y` and `z` over `OP_RETURN` | Can colour an `OP_RETURN` output | `OP_RETURN` outputs are never coloured (§11.4) |
| A12 | NFT to unusable output 0 | Placed on output 0 anyway | Burned (§11.1) |
| A13 | Name regexes | `$` also matches before a trailing newline | Full match; `"doge\n"` is invalid |
| A14 | Bitwork extension | Python `int()` (accepts `+1`, ` 1`, `1_0`); a 64-digit prefix with an extension raises an error | 1–2 ASCII digits, value 0..15; a 64-digit prefix with an extension is invalid |
| A15 | Proof hashes | Upstream also takes bytes | 64-character hex text only |
| A16 | AVM | Beta, testnet4 only | Not ported (§17) |
| A17 | Same-tx name claims | Candidates keyed by commit tx number | Ties broken by `commit_vout`. Since names need `commit_vout = 0` (as upstream), two name claims cannot share a commit tx, so this cannot change a result |
| A18 | Commit window for non-mint ops | Only mints check the reveal window | Every op needs its commit in the index within 1000 blocks (§4.3 rule 5) |
| A19 | Continuation cap | none | At most 63 continuation inputs (§4.4) |
| A20 | Booleans as integers | `True` counts as 1 where an integer is needed | Booleans are never integers (§5.1) |
| A21 | Stray `request_*` | Mostly ignored when it does not belong to the op | The mint is invalid (§7) |
| A22 | Perpetual parameters | `bv` has no upper length; parameters checked as upstream code does | `bv` 4–64 digits; `bci`/`bri` present but not integers is invalid; `maxg` 1..21,000,000 (§8.4) |
| A23 | `z` (custom colouring) keys and amounts | Keys and values go through Python `int()`: `"01"`, `" 1"`, `"+1"` and `"1_0"` are output keys; `true`, `"100"` and `5.9` (as 5) are amounts | Keys are decimal text without leading zeros, amounts are integers > 0; anything else is ignored (§11.4, §5.1) |
| A24 | Txid malleability | Witness data is outside the txid | The scriptSig is inside the txid; relay-only rules (minimal pushes, low-S) can be broken by a miner, which can make an envelope unreadable or change a txid (§4.2) |

Everything else (ids, op names, bitwork matching, perpetual mode, dft/dmt rules, name ordering and status walks, NFT and FT routing, `mod` folding, seals, containers and items) is intended to be the same as Atomicals. Section 20 gives the reason for each row. Where this text and atomicals-electrumx disagree outside this table, it is a bug in this text. Please report it.

## Appendix B. Worked example *(informative)*

[vectors/regtest.json](vectors/regtest.json) was produced by `reference/regtest_check.py` against Dogecoin Core 1.14.9 regtest with `-acceptnonstdtxn=0`:

1. The commit was ground to bitworkc `ab` (556 wallet re-signs). The reveal was ground to bitworkr `cd` (100 re-signs). Both were accepted and mined. The NFT id is `<commit txid>i0`.
2. A 3,631-byte payload was revealed over four inputs (`nft` plus three `+`), with scriptSigs of 1,223, 1,218, 1,218 and 663 bytes. It was accepted and mined, and reassembled byte for byte.
3. A single input carrying 1.6 KB was refused: `scriptsig-size`.
4. A reveal output of 99,999 koinu was refused: `dust`.

Txids change on every run because the regtest wallet funds the commits.
