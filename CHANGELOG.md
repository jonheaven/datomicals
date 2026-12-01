# Changelog

## 0.2.4 (2026-12-01)

Rules brought back in line with atomicals-electrumx `8df2374`, found by reading it against this spec. These are consensus rules, hence the version. None of them has been used on mainnet so far: by block 6,481,000 the only Datomicals operations were two `dft` deploys (`zoomies`, `suchwork`) and one `dmt`.

- §8.2, §9.3, §10.2: a direct `ft` needs `bitworkc` with 4+ hex digits, like every ticker claim. Upstream sets `is_name_type_require_bitwork` for any `request_ticker`. The text said `ft` needs none "as upstream", which let anyone take any ticker for free.
- §10.5: token payments count only units the transfer put on the output, not units a `dmt` in the same transaction minted there (upstream checks `ft_output_blueprint`). This reverses the 0.2.3 wording, which followed the reference instead of upstream; the reference is fixed.
- §10.5: only the first payment marker in a transaction counts, as upstream's `get_atomical_id_for_payment_marker_if_found`.
- §12.2, §18: `evt` records nothing on an immutable NFT, as upstream. The FT that gets the event is the first in input order and then 36-byte id order (not compact-id text order), and only when the transfer places FT units.
- §9.1, §5.1: an `args.i` that is set but not `true` (`1`, `"yes"`) makes an `nft`, `ft` or `dft` invalid, as upstream. The `args-rules` scenario used to expect `i: 1` to mint a mutable NFT.
- §9.1, §5.1: an `nft` whose `request_realm`, `request_subrealm`, `request_container` or `request_dmitem` is `""` is invalid, as upstream.
- Appendix A23: upstream reads `z` keys and amounts with `int()`; this spec does not (already the rule, now listed).
- `ledger.json`: new scenario `upstream-match`; `rule-details` gains a payment by a `dmt` and a transaction with two markers; the `ft` mints in `ft-transfers` and `rule-details` now carry bitwork. Pitfalls P23 and P24.

## 0.2.3 (2026-12-01)

Rule patterns (§10.6) now have one reading in every implementation, which is a consensus rule, hence the version. Fixes from building a second indexer (The Doginals Explorer). No payload on mainnet so far reads differently: its block fingerprints match dogex from 6,479,550, for example `521da4e93ddf94ef3fb3c769074153b94c7f93b7a27752aa50dd1a1068faf12a` at block 6,480,889. dogex reads patterns this way since jonheaven/dogex@aa121a6909d29fddae0bc1682e099874882f12d8.

- §10.6 rule patterns have one reading: a class is read left to right as Python's `re` reads it, a backwards range (`[z-a]`, `[a--]`, `[a--z]`) is not a pattern, and there are no class set operators (`[0-9--4]` is not "digits minus 4", and `[---a]` is `-` plus `a`). The reference validator used to accept backwards ranges, and `rule_matches` then raised `re.error`, so one realm or container rule could stop the reference ledger.
- §10.6 matching must not backtrack. `reference/datomicals.py` matched with `re.fullmatch`: a valid pattern of `.*` atoms followed by `x`, against a 30-letter name, took 2.3 s with 10 atoms, 13 s with 11 and 35 s with 12, already past a block interval, and 49 atoms are allowed. `rule_matches` now walks the pattern once (linear in the pattern, at most quadratic in the name) and gives what `re.fullmatch` gives (checked on 20,000 random patterns).
- §6 compact ids: `parse_compact_id` used `re.match` with `$`, so an id followed by a newline parsed. It now needs a full match (vector in `ids.json`).
- §13: at the activation block the fingerprint still covers the block's txids, as the reference computes it. The text said `sha256d(block_hash)`.
- §10.5: token payments count units the transaction minted onto the output too, as §18 step 7 and the reference do.
- §2: v0.2.0 and v0.2.1 named 6,481,000, not 6,479,550.
- `vectors/fingerprint.json`: the note now says fingerprints are shown in internal byte order.
- New vectors in `names.json` (`[0-9--4]`, `[---a]`, `[z-a]`, `[a--]`, `[a--z]`, 49 `.*` atoms) and `ids.json`; pitfalls P21 and P22.

## 0.2.2 (2026-11-30)

- Activation moved to mainnet block **6,479,550**, 69 blocks (about an hour) above the tip of 6,479,481 at 19:26 UTC. v0.2.0 and v0.2.1 named 6,481,000. That height had not been reached and no Datomicals transaction existed, so nothing that was valid changes. Indexers and wallets must use the new constant.
- New [LAUNCH.md](LAUNCH.md): relaunch steps, live checks and first mints.

## 0.2.1 (2026-11-30)

Documentation only. No rule changes, and the vectors are unchanged.

- §4.5: a `+` continuation input holds 1,445 payload bytes, not 1,451.
- Implementations listed: dig (wallet), doginals.lol (dApp), Watchdoge and Dogexplorer (labels).

## 0.2.0 (2026-11-30)

Activation set, and rules filled in for implementers.

- Activation: mainnet block 6,481,000 (chosen at tip 6,479,399). Testnet disabled. Regtest 0.
- Commit index (§4.3 rules 4, 5): every reveal and continuation needs its commit output in an index of recent P2SH outputs, with a matching hash, commit at or after activation, and at most 1000 blocks before the reveal.
- Continuations capped at 63 (§4.4). Size math for standard relay (§4.5).
- Strict CBOR profile C1–C11 written out (§5.1), with value conventions: booleans and floats are never integers, falsy means "not set", a stray `request_*` makes a mint invalid.
- Names and `dmt` need `commit_vout = 0`, as upstream.
- Subrealm rules: rule bitwork is a string match with the mint's declared bitwork; a rule with neither outputs nor bitwork is invalid; token payments count only units this transaction moved to the output.
- Container items: `dmint` read at `reveal − 1`, rules at `commit − 1`; commit and reveal must be at or after the container's mint height.
- A `dmt` mint replaces same-token units transferred onto output 0 (the transferred units are burned), as upstream.
- New §18 processing order, §19 implementer pitfalls (P1–P20), §20 design decisions (D1–D16).
- New [PORTING.md](PORTING.md). [IMPLEMENTATION.md](IMPLEMENTATION.md) rewritten.
- New reference ledger (`reference/ledger.py`), strict CBOR module (`reference/cbor_strict.py`), and `vectors/ledger.json` with 14 multi-block scenarios, including reorgs. `check_ledger.py` replays them.
- `0xD3` allocated in the Doginals protocol-code registry.
- Implemented in dogex.

## 0.1.0 (2026-11-30)

First draft. Not activated.

- Envelope: P2SH scriptSig `"atom" <op> <chunks> <sig> <redeem>` with the Doginals committed lock. Op on input 0 only. Prevout must be P2SH of the redeem. Continuation inputs (`+`) from the same commit tx.
- Payload: one strict CBOR map.
- Ids, numbering, the op set (`nft`, `ft`, `dft`, `dmt`, `mod`, `evt`, `dat`, `sl`, `x`, `y`, `z`).
- Bitwork and perpetual bitwork, as in Atomicals.
- DARC-20 limits for Dogecoin: `mint_amount` 100,000 to 10^12 koinu.
- Names: realms, containers and tickers first-is-first by commit with a 30-block window. Subrealms and container items with rules, 150-block payments and the `0xD3` payment marker.
- Transfers, `mod` folding, events, seals, reorgs and the block fingerprint.
- Informative indexer API and wallet guidance. Coexistence with Doginals, Ðunes, Ðalkanes, DMP, Dogetags and ÐNS.
- Appendix A lists every difference from atomicals-electrumx `8df2374`.
- Vectors computed by `reference/`, checked against upstream (76/76) and against Dogecoin Core 1.14.9 regtest.
