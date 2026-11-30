# Changelog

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
