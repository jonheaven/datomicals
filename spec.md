# Datomicals specification

Version 0.1.0 (draft). Status: **experimental, not yet activated.**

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

`ACTIVATION_HEIGHT`: **TBD, not yet activated.**

No Datomicals rule applies below `ACTIVATION_HEIGHT`. An indexer MUST NOT recognise an operation in a block below it, and MUST NOT give a commit below it any meaning. It MUST ignore it even when the reveal confirms later. The Bitcoin upgrade heights (`DMINT`, `COMMITZ`, `DENSITY`, `DFT_BITWORK_ROLLOVER`, `CUSTOM_COLORING`) are all active from `ACTIVATION_HEIGHT`. There is no legacy mode.

Testnet and regtest activation heights are also TBD. A regtest indexer MAY use height 0.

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

`pubkey33` MUST be a compressed public key (`02` or `03`). The redeem script MUST NOT exceed 520 bytes. Because every push is checked against the redeem, and the redeem's hash is in the commit output, the payload is fixed at commit time. Nobody can reveal different content against the same commit. Name and ticker first-is-first ordering depends on this (§10).

### 4.2 Reveal scriptSig

```text
scriptSig = "atom" <op> <chunk_1> ... <chunk_n> <sig> <redeem>
```

- `op` is one of the ASCII strings in §7, or `+` for a continuation input (§4.4).
- `chunk_1 … chunk_n` (n ≥ 0) are the payload bytes cut into pushes of at most 520 bytes. They are joined in order.
- `sig` is a DER ECDSA signature with a hash-type byte, for `pubkey33`.
- Every push MUST be minimal (BIP 62 minimal push encoding), and the scriptSig MUST be push-only.

This is the scriptSig layout Doginals uses, with `"atom"` where Doginals has `"ord"`. A Doginals parser sees no `ord` marker and ignores it. A Datomicals parser ignores `ord` envelopes. One input is never both.

### 4.3 Recognising an envelope

An indexer MUST treat input *i* of a transaction as carrying an envelope only when all of these hold:

1. The scriptSig parses as minimal pushes `[P_1 … P_k, sig, redeem]` with k ≥ 2.
2. `P_1 == "atom"`, and `P_2` is a known op (§7) or `+`.
3. `redeem` is exactly the committed lock (§4.1) for `P_1 … P_k` with some compressed key. The test is to rebuild the lock from `redeem[1..34]` and the pushes and compare bytes.
4. The scriptPubKey of the output being spent is `OP_HASH160 <HASH160(redeem)> OP_EQUAL`.

Rule 4 matters. Without it, anyone could copy a bound-looking scriptSig onto a bare-script output, and a miner could include it. The script would run, but no commit would ever have fixed the content.

An envelope that fails any rule is ignored. That includes the classic Doginals `OP_DROP` lock, which does not bind its pushes. The transaction is then read as a plain transfer.

### 4.4 Which input counts; continuation inputs

- Only **input 0** can carry an operation. An envelope with an op other than `+` on any other input MUST be ignored. Its payload is not read, and the transaction is otherwise processed normally.
- A payload too large for one scriptSig MAY continue on inputs 1, 2, … *k*. Each carries an envelope with op `+`, and each MUST spend an output of the **same commit transaction** as input 0. The full payload is input 0's chunks, then input 1's chunks, and so on. Collection stops at the first input that is not such a continuation.
- A continuation input whose commit txid differs from input 0's MUST NOT be appended. It ends the collection.
- Continuation inputs MAY sign `SIGHASH_ALL|SIGHASH_ANYONECANPAY`. Input 0 can then be re-signed during a bitworkr grind (§8.3) without re-signing them.

The **commit** of an operation is the outpoint spent by input 0: `(commit_txid, commit_vout)`. `commit_height` is the height of the block that confirmed `commit_txid`.

### 4.5 Size *(informative)*

With Dogecoin Core 1.14.9 standardness (1,650-byte scriptSig, 520-byte push), one input holds at most **1,441 payload bytes** (two full chunks and a third partial one, after the signature and redeem). The regtest run in [vectors/regtest.json](vectors/regtest.json) confirmed a 3,631-byte payload over four inputs. It also confirmed that a single input with a 1.6 KB payload is refused with `scriptsig-size`. The 100,000-byte standard transaction limit puts the ceiling near 85 KB per reveal. Larger content SHOULD be stored as a Doginals inscription and referenced from the payload.

## 5. Payload

The joined payload MUST be **one CBOR data item** (RFC 8949) and nothing else. An empty payload is allowed and means the empty map.

- The item MUST be a map, and every top-level key MUST be a text string.
- There MUST NOT be bytes after the item.
- No map anywhere in the item may contain the same key twice. Keys are compared by their encoded bytes.
- `args`, `meta`, `ctx` and `init`, when present, MUST be maps.
- `meta` and `ctx` MUST NOT contain a byte string at any depth.
- Byte strings are allowed elsewhere, for example a top-level `image.png` file field.

A payload that breaks any of these rules makes the operation invalid. The transaction is then processed as if input 0 had no envelope. Atomicals already on its inputs still move under the §11 default rules.

Field meanings follow Atomicals:

- `args` holds the operation's parameters. `args.nonce` and `args.time` are customary grinding and timestamp fields with no meaning here.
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

Exactly one `request_*` field (`request_realm`, `request_subrealm`, `request_container`, `request_ticker`, `request_dmitem`) MAY appear in a mint's `args`. A mint with two or more is invalid.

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

`request_realm`, `request_container` and `request_ticker` (in `dft`) MUST carry `bitworkc` with a prefix of at least 4 hex digits.

### 8.3 Grinding on Dogecoin *(informative)*

Dogecoin txids are legacy txids, so they include the scriptSig. A Bitcoin wallet grinds by changing a field in a transaction that is already signed. A Dogecoin wallet has to **re-sign** for every try.

- For the commit, change an input's `nSequence` (or an output amount), re-sign, and hash.
- For the reveal, change input 0's `nSequence` and re-sign input 0 only. Continuations signed `ALL|ANYONECANPAY` stay valid.

A browser measures about 256 µs per try with secp256k1 in WASM, so a 4-digit prefix (65,536 tries) takes about 17 seconds. Mining pools and relayers cannot change the txid: `LOW_S` is a standard flag, so a relayed high-S variant is refused. A miner can still flip S in a block it mines. The txid that counts is always the one in the block.

### 8.4 Perpetual mints (`md = 1`)

A `dft` MAY set `args.md = 1` and `args.bv`, giving a bitwork *vector*. The bitwork needed for a mint then rises with the mint count:

- `bv`: 4 or more lower-case hex digits.
- `bci`, `bri`: increments, integers 0..64. `bcs`, `brs`: starting difficulty, integers 64..256 (default 64). Difficulty is counted in sixteenths of a hex digit.
- `max_mints`: mints per phase, 1..`DFT_PERPETUAL_MAX_MINTS_MAX`. `maxg`: an optional cap on the total number of mints.
- For mint number *m* (counting from 0), `target = start + floor(m / max_mints) × inc`.
- The required bitwork is `bv.ljust(32, "0")[: target // 16]`, plus `"." + (target % 16)` when the remainder is not zero.
- A txid also passes when it meets the **next** length prefix (`bv.ljust(32,"0")[:len(prefix)+1]`). This is the upstream roll-over rule.

A perpetual `dft` MUST NOT also set `mint_bitworkc` or `mint_bitworkr`. Its `max_supply` is `mint_amount × maxg`, or unbounded when `maxg` is absent. Vectors: [vectors/bitwork.json](vectors/bitwork.json) (`perpetual`).

## 9. Mints

### 9.1 Common rules

A mint (`nft`, `ft`, `dft`, `dmt`) is valid only if:

1. It is on input 0 and its payload is valid (§4, §5).
2. `commit_height ≥ ACTIVATION_HEIGHT` and `reveal_height − commit_height ≤ GENERAL_REVEAL_WINDOW`. Name mints use the stricter window in §10.
3. Output 0 exists and is not `OP_RETURN`. Output 0 is where the new atomical sits.
4. Any `bitworkc` or `bitworkr` it names is met (§8).

The commit outpoint MUST NOT already have produced an atomical. This is automatic, because an outpoint is spent once.

`args.i = true` makes an NFT **immutable**: `mod` cannot change it. Realms, subrealms, containers and FTs MUST NOT be immutable, and a mint that asks for this is invalid.

`args.parents` MAY be a non-empty map `{compact_id: min_value}` with integer `min_value ≥ 0`. Each listed atomical MUST be spent in the same reveal transaction. The inputs holding it, taken together, MUST be worth at least `min_value` koinu. Otherwise the mint is invalid. Indexers record it as `$parents`. This is how a collection proves an item came from its owner.

### 9.2 NFT

The new NFT sits on output 0. Its `init` state is the payload minus `args`.

### 9.3 Direct FT (`ft`)

`args.request_ticker` is a ticker (§10.1). The supply is the value of output 0 in koinu, all of it on output 0. The ticker follows the name rules (§10.2): an `ft` whose claim loses (§10.2) is not created at all.

### 9.4 Deploy (`dft`)

`args` MUST contain:

- `request_ticker` (§10.1);
- `mint_amount`, an integer from `DFT_MINT_AMOUNT_MIN` to `DFT_MINT_AMOUNT_MAX`;
- `mint_height`, an integer from 0 to `DFT_MINT_HEIGHT_MAX`;
- `max_mints`, an integer from 1 to `DFT_MAX_MINTS_MAX`, or the perpetual limit in §8.4.

It MAY contain `mint_bitworkc` and `mint_bitworkr` (bitwork strings), or the perpetual fields in §8.4.

`max_supply = mint_amount × max_mints`. The deploy creates no units: its output 0 carries nothing for the token. The ticker follows §10.2.

### 9.5 Mint (`dmt`)

`args.mint_ticker` names a deployed ticker. The mint is valid only if:

1. That ticker is *verified* (§10.2) and points to a `dft`.
2. `reveal_height ≥ mint_height` and `commit_height ≥ mint_height`.
3. The commit is at vout 0 of its commit transaction.
4. The number of earlier valid mints is less than `max_mints` (or than `maxg` for perpetual).
5. **Output 0's value equals `mint_amount` exactly.**
6. `mint_bitworkc` and `mint_bitworkr` are met (bitworkc on the commit txid, bitworkr on the reveal txid), or the perpetual rule (§8.4).

A valid mint puts `mint_amount` units on output 0. Mints are counted in chain order. When two mints in one block would cross `max_mints`, the earlier tx index wins.

## 10. Names

### 10.1 Name syntax

| Kind | Pattern (full match) |
| --- | --- |
| ticker | `[a-z0-9]{1,21}` |
| realm (top-level) | `[a-z][a-z0-9-]{0,63}`, not ending in `-` |
| subrealm, container, container item | `[a-z0-9][a-z0-9-]{0,63}`, not ending in `-` |

Vectors: [vectors/names.json](vectors/names.json).

### 10.2 First-is-first by commit (realms, containers, tickers)

A name claim is valid only if `reveal_height − commit_height ≤ NAME_WINDOW` and it has `bitworkc` (§8.2). Claims on the same name are ordered by their **commit**: `commit_height`, then the commit's tx index, then `commit_vout`.

- When a claim is processed and an already recorded claim for the same name has an earlier commit, the new mint is **invalid**. No atomical is created.
- Otherwise the mint is created and recorded as a claim. A claim revealed later can still displace one revealed earlier when its commit is earlier. That is why the window exists.
- The first recorded claim in commit order is the **candidate**. At height *H* it is **verified** if `commit_height ≤ H − NAME_WINDOW`, and **pending** otherwise.

Once verified, the name belongs to that atomical for good. A displaced claim stays an atomical (an NFT, or an FT for `ft`), but it does not own the name. A displaced `dft` deploy cannot be minted, because `dmt` needs a verified ticker.

Ordering by commit is safe only because the committed lock (§4.1) fixes the name at commit time. With an unbound lock, a watcher could copy a revealed name into its own earlier commit.

Tickers are one namespace (for `ft` and `dft`), realms are another, and containers a third. These are separate from ÐNS and from Doginals `.doge` names. A realm called `doge` and the ÐNS name `doge` are unrelated.

### 10.3 Subrealms

`request_subrealm` is a name, and `args.parent_realm` is the compact id of a realm. `args.claim_type` is `"direct"` or `"rule"`.

- **direct**: the parent realm atomical is on one of the reveal's inputs. The claim counts as paid (parent-initiated).
- **rule**: the claim must meet one of the parent's rules (§10.6). It needs a payment (§10.5) unless the matched rule has no outputs, in which case it is paid by its bitwork alone.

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

Only the first valid payment for a candidate counts. The payment transaction MUST NOT use op `y` (split). The marker is a binary carrier. Byte `0xD3` is the next free code after `0xD0` Ðunes, `0xD1` Ðalkanes and `0xD2` DMP. A marker output is also a **Dogetag**, because a Dogetag is any non-empty `OP_RETURN`. Nothing about Dogetag classification changes. Vectors: [vectors/payment-marker.json](vectors/payment-marker.json).

### 10.6 Rules

A parent's rules live in its `mod` state at path `subrealms` for a realm, or `dmint` for a container:

```text
{ "rules": [ { "p": <pattern>, "o"?: { <scripthex>: { "v": <int>, "id"?: <compact id> } },
               "bitworkc"?: <bitwork | "any">, "bitworkr"?: <bitwork | "any"> }, ... ] }
```

- `rules` has 1 to 100 entries. A claim uses the **first** rule whose pattern matches. The rules read are the parent's state after block `commit_height − RULES_DELAY` of the claim.
- `p` is a restricted pattern, matched against the **whole** name. The pattern is 1 to 100 characters, optionally wrapped in `^` and `$`. The body is a sequence of atoms, each optionally followed by `*`, `+`, `?`, `{m}`, `{m,}` or `{m,n}` (m, n ≤ 99, n ≥ m). An atom is:
  - a literal from `[a-z0-9-]`,
  - `.`, or
  - a class `[...]` of those literals and ranges `a-z`.

  No parentheses, alternation, escapes or anchors elsewhere. Any other pattern makes the rule unusable. This subset gives the same answer in every regex engine. Upstream accepts any Python regex without parentheses and matches only a prefix ([Appendix A](#appendix-a-differences-from-bitcoin-atomicals)).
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

The item is valid only if:

1. `reveal_height ≥ mint_height`.
2. `args.i = true` when `immutable` is true.
3. The proof leads to `merkle` from one of the leaves below. Each step is `sha256(h ‖ d)` when `p` is true, and `sha256(d ‖ h)` when it is false.

```text
leaf = sha256( name ":" C ":" R ":" main ":" hex(sha256d(main_bytes)) )
```

`(C, R)` is tried as `any/any`, then `bitworkc/any`, then `any/bitworkr`, then `bitworkc/bitworkr`, using the mint's own `bitworkc`/`bitworkr`. The mint MUST meet whichever bitwork the matching leaf names. A paid status (§10.4, §10.5) is needed as for subrealms.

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

`<out>` keys are decimal strings with no leading zeros (`"0"`, `"12"`) or non-negative integers.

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

The payload is stored as an event on every NFT this transaction moves, and on the first FT it moves (as in Atomicals). Events never change state.

### 12.3 `sl`

Sealed NFTs are not created on any output. They exist forever with their last state, and nobody can move or change them. An indexer MUST record `sealed: { height, txid }`. A container is usually sealed after its `dmint` is final.

### 12.4 `dat`

`dat` stores the payload under the reveal's `commit_txid i commit_vout` id. It mints nothing and moves nothing beyond the §11 default rules.

## 13. Reorgs and the block fingerprint

An indexer MUST be able to undo a block. That covers mints, numbers, name candidates, mint counts, payments, state, events and seals, as well as balances.

Name and subname status depend only on heights. A reorg therefore needs only the undo of the affected blocks and a re-read of status at the new tip. A commit that drops out of the chain voids its reveal. That is the case even if the reveal is mined again in a block whose commit is now missing, because the commit no longer exists.

To let independent indexers compare results, each block from `ACTIVATION_HEIGHT` has a **fingerprint**:

```text
fp(ACTIVATION_HEIGHT) = sha256d( block_hash )
fp(h)                 = sha256d( block_hash ‖ fp(h−1) ‖ txid_1 ‖ … ‖ txid_n )
```

`txid_1 … txid_n` are, in block order, the transactions where the indexer recognised a valid operation or moved at least one atomical. All hashes are in internal byte order. The fingerprint is informative: it is for comparison, not a consensus input. Vectors: [vectors/fingerprint.json](vectors/fingerprint.json).

## 14. Indexer API *(informative)*

This is a suggested HTTP shape. The response schemas are in [schemas/](schemas/).

| Route | Returns |
| --- | --- |
| `GET /api/datomicals/:id` | Atomical: id, number, type (`NFT`/`FT`), subtype (`realm`, `subrealm`, `container`, `dmitem`, `decentralized`, `direct`), mint info, location(s), current state, `sealed` |
| `GET /api/datomicals/:id/state` · `/history` · `/events` | Folded state; update history; events |
| `GET /api/datomicals/utxo/:txid/:vout` | Atomicals and units on one output |
| `GET /api/datomicals/address/:address` | NFTs and FT balances held by an address |
| `GET /api/datomicals/ticker/:ticker` | Status (`verified`, `pending`, none), deploy id, `mint_amount`, `max_mints`, mints so far, bitwork now required |
| `GET /api/datomicals/realm/:name` · `/container/:name` | Status and candidate list |
| `GET /api/datomicals/realm/:name/sub/:sub` | Subname status and the rule that applies |
| `GET /api/datomicals/container/:name/item/:item` | Item status |
| `GET /api/datomicals/block/:height` | Fingerprint and the txids that went into it |

## 15. Wallet guidance *(informative)*

- **Fees and dust.** With Dogecoin Core 1.14.9:
  - outputs below 0.001 DOGE (100,000 koinu) are non-standard;
  - each output below 0.01 DOGE adds 0.01 DOGE to the required fee;
  - the recommended minimum fee is 0.01 DOGE per kB.

  Wallets SHOULD put atomicals on outputs of at least 0.01 DOGE. A `dmt` output must equal `mint_amount`, so deployers SHOULD pick `mint_amount ≥ 1,000,000` (0.01 DOGE) unless minters will pay the dust fee.
- **Units cost DOGE.** One unit is one koinu, so 1,000,000 units of any DARC-20 token always sit on at least 0.01 DOGE. Deployers choose `mint_amount × max_mints` with that backing in mind.
- **Commit/reveal.** Build the redeem from the exact pushes, fund P2SH, wait for confirmation (a reveal MAY also be broadcast in the same block), then reveal. The key in the lock SHOULD be a fresh key. Anyone holding it can reveal, but only the committed content.
- **Grinding.** Re-sign for every bitwork try (§8.3). Keep continuation signatures `ALL|ANYONECANPAY`.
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

## Appendix A. Differences from Bitcoin Atomicals

| # | Topic | Atomicals (BTC) | Datomicals |
| --- | --- | --- | --- |
| A1 | Envelope | Taproot tapscript `<x-only key> OP_CHECKSIG OP_0 OP_IF "atom" <op> <chunks> OP_ENDIF` | P2SH scriptSig with the committed lock (§4.1) |
| A2 | Continuations | One tapscript holds up to about 400 KB | Payload spans inputs 0..k with op `+`, all from one commit tx (§4.4) |
| A3 | Which input | First input with an envelope; mints need input 0, `dat` does not | Only input 0, for every op |
| A4 | Prevout check | Taproot spend proves the script | Prevout MUST be P2SH of the redeem (§4.3, rule 4) |
| A5 | Timing | 100 / 3 / 15 blocks | 1000 / 30 / 150 blocks (1-minute blocks) |
| A6 | Amounts | 546 ≤ `mint_amount` ≤ 1e8; `mint_height` ≤ 1e7 | 100,000 ≤ `mint_amount` ≤ 1e12; `mint_height` ≤ 1e8 |
| A7 | Activation | Several upgrade heights | One height, TBD; every upgrade on from the start |
| A8 | Payment marker | `OP_RETURN "atom" 'p'/'d' <id36>` (ASCII) | `OP_RETURN <0xD3 0x01 0x70/0x64 id36>` (binary) |
| A9 | Rule patterns | Any Python regex without parentheses, prefix match (`re.match`) | Restricted subset, full match (§10.6) |
| A10 | Payload | Shallow checks; trailing bytes and duplicate keys not rejected | One CBOR map, no trailing bytes, no duplicate keys, no byte strings in `meta`/`ctx` (§5) |
| A11 | Split `y` and `z` over `OP_RETURN` | Can colour an `OP_RETURN` output | `OP_RETURN` outputs are never coloured (§11.4) |
| A12 | NFT to unusable output 0 | Placed on output 0 anyway | Burned (§11.1) |
| A13 | Name regexes | `$` also matches before a trailing newline | Full match; `"doge\n"` is invalid |
| A14 | Bitwork extension | Python `int()` (accepts `+1`, ` 1`, `1_0`); a 64-digit prefix with an extension raises an error | 1–2 ASCII digits, value 0..15; a 64-digit prefix with an extension is invalid |
| A15 | Proof hashes | Upstream also takes bytes | 64-character hex text only |
| A16 | AVM | Beta, testnet4 only | Not ported (§17) |
| A17 | Same-tx name claims | Candidates keyed by commit tx number, so two claims from one commit tx collide | Ties broken by `commit_vout` |

Everything else (ids, op names, bitwork matching, perpetual mode, dft/dmt rules, name ordering and status walks, NFT and FT routing, `mod` folding, seals, containers and items) is intended to be the same as Atomicals. Where this text and atomicals-electrumx disagree outside this table, it is a bug in this text. Please report it.

## Appendix B. Worked example *(informative)*

[vectors/regtest.json](vectors/regtest.json) was produced by `reference/regtest_check.py` against Dogecoin Core 1.14.9 regtest with `-acceptnonstdtxn=0`:

1. The commit was ground to bitworkc `ab` (556 wallet re-signs). The reveal was ground to bitworkr `cd` (100 re-signs). Both were accepted and mined. The NFT id is `<commit txid>i0`.
2. A 3,631-byte payload was revealed over four inputs (`nft` plus three `+`), with scriptSigs of 1,223, 1,218, 1,218 and 663 bytes. It was accepted and mined, and reassembled byte for byte.
3. A single input carrying 1.6 KB was refused: `scriptsig-size`.
4. A reveal output of 99,999 koinu was refused: `dust`.

Txids change on every run because the regtest wallet funds the commits.
