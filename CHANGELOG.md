# Changelog

## 1.1.0 (2026-12-11)

From a review of the reference against this text. One rule change, **from activation (6,479,550)**; indexers replay Ðatomicals from that block. (The version follows 1.0; the Ðalkanes changes of the same day are its 0.5.0.)

- §4.3 rule 6 (new): an envelope on input 0 counts only if its signature's hash-type byte is `0x01` (`SIGHASH_ALL`); otherwise the transaction carries no operation and is read as a plain transfer. Continuation inputs keep `ALL|ANYONECANPAY`. Drafted the same day as a later-height "Profile 2" and then applied from activation instead; there is no second rule set.
- §15: wallets MUST sign the reveal's input 0 with `SIGHASH_ALL` (`0x01`). A `NONE` or `SINGLE` signature lets a relayer or miner take the mint.
- §21 is now "Changes from 1.0".
- `vectors/profile2.json` (new): the `nft-basic` reveal with five hash-type bytes, and three ways to replay `ledger.json` (current rules: unchanged, since every reveal there signs `0x01`; `0x81` reveals under 1.0: unchanged; `0x81` reveals under the current rules: no atomical created). Every other vector is unchanged: all their reveals sign `0x01`.
- IMPLEMENTATION.md: two costs written down. Folding `mod` state must be linear (the reference's list-backed fold was quadratic in the key count; fixed with an insertion-ordered hash map, same order and result). Storage amplification from `mod`/`evt` payloads on many NFTs is a known cost, not fixed.

## 1.0 (2026-12-01)

First stable version. The 0.2.x numbers were drafts; nothing on mainnet depended on them (by block 6,481,000 the only Datomicals operations were the `zoomies` and `suchwork` `dft` deploys and one `dmt`), so these corrections are made before 1.0 rather than as a compatibility break. Rules brought back in line with atomicals-electrumx `8df2374`, found by reading it against this spec; credit to @reallyshadydev (PR #2).

- §8.2, §9.3, §10.2: a direct `ft` needs `bitworkc` with 4+ hex digits, like every ticker claim. Upstream sets `is_name_type_require_bitwork` for any `request_ticker`. The text said `ft` needs none "as upstream", which let anyone take any ticker for free.
- §10.5: token payments count only units the transfer put on the output, not units a `dmt` in the same transaction minted there (upstream checks `ft_output_blueprint`). This reverses the 0.2.3 wording, which followed the reference instead of upstream; the reference is fixed.
- §12.2, §18: `evt` records nothing on an immutable NFT, as upstream. The FT that gets the event is the first in input order and then 36-byte id order (not compact-id text order), and only when the transfer places FT units.
- §9.1, §5.1: an `args.i` that is set but not `true` (`1`, `"yes"`) makes an `nft`, `ft` or `dft` invalid, as upstream. The `args-rules` scenario used to expect `i: 1` to mint a mutable NFT.
- §9.1, §5.1: an `nft` whose `request_realm`, `request_subrealm`, `request_container` or `request_dmitem` is `""` is invalid, as upstream.
- Appendix A23: now spells out the `z` key and amount differences (`"01"`, `" 1"`, `"+1"`, `"1_0"`, `true`, `"100"`, `5.9`). No behaviour change.
- `ledger.json`: new scenario `upstream-match` (18 scenarios); `rule-details` gains a payment by a `dmt`; the `ft` mints in `ft-transfers` and `rule-details` now carry bitwork. Pitfalls P28 and P29.
- The first-marker rule from this PR was already in 0.2.4.

## 0.2.4 (2026-12-01)

Hardening after a review of edge cases. One consensus correction (payments), which changes no recorded result, plus clarifications and many new negative vectors.

- §10.5 payments: only the **first** `0xD3` marker output in a transaction is read, as upstream does (`get_atomical_id_for_payment_marker_if_found`). Earlier versions read every marker, so one payment could satisfy two candidates' `o` maps. A scan of every mainnet block from 6,479,550 to 6,481,061 (1,512 blocks, 28,283 transactions, 166 non-empty `OP_RETURN` outputs) found no `0xD3` marker at all, so the fix applies from activation and no existing state changes. New pitfall P23; Appendix A8 and D14 updated.
- §4.1, §4.4, §10.2: the text said the whole payload is fixed at commit time. Each commit output's part is fixed; which further outputs of the same commit transaction are joined, and in which order, is chosen by the committer when signing the reveal. Only the envelope key holder can do this, and it gives nothing beyond making one commit per variant. The rule is unchanged. Pitfall P25.
- §4.2: minimal pushes and low-S signatures are relay rules, not consensus. A miner can re-encode a pending reveal so that indexers ignore it, or change a txid. Documented as a known property of legacy transactions (Appendix A24, pitfall P24). The rule is unchanged.
- §11.4 and Appendix A23: `y`/`z` output keys are plain decimal; upstream's `int()` also accepts `"01"` and `" 1"`. This was already the rule; the Appendix row was missing.
- §13: a reorg restores the runner-up name candidate and removes a rewound payment (stated, with vectors). Pitfall P27.
- Vectors: `payload.json` has a case for each strict-CBOR rule (C1–C11: tags, non-shortest forms, indefinite lengths, reserved values, simple values, NaN and infinities, `-0.0` allowed, invalid UTF-8, non-text keys, nested and `bitworkc` duplicates, depth 32 and 33, trailing items, ±2^64 bounds). `transfers.json` has routing edge cases for `x`, `y` and `z` (negative, 2^64 − 1, floats, `true`, keys past the last output, `"01"`, `"-1"`, `OP_RETURN` targets), with the payload as strict CBOR in `payload_cbor`. `ledger.json` has three new scenarios: `payment-markers` (two markers, an invalid first marker, a Dogetag before the marker, a payment undone by a reorg), `name-races` (same-block commits ordered by tx index, a three-block reorg that restores the runner-up) and `envelope-adversarial` (a continuation gap, a `+` input from another commit, continuations spent in a chosen order, `"atom"` re-pushed with `OP_PUSHDATA1`). Pitfall P26.
- Reference: `parse_pushes` returns `None` for a push over 520 bytes instead of raising, as dogex does.
- Cross-check: 88/88 non-deviating cases equal atomicals-electrumx `8df2374`.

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
- Implementations listed: wow (wallet), doginals.lol (dApp), Watchdoge and Dogexplorer (labels).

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
