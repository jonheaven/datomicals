# Upgrading The Doginals Explorer indexer to Ðatomicals 1.1.1

What `thedoginalsexplorer-indexers` must change to follow spec 1.1.1. File and line references are to `crates/indexer/src/datomicals/` as read on 2026-12-11 (the indexer is at spec 1.0, `RULES = 2`). dogex implements every item; its code is named for comparison.

Every item applies **from activation (6,479,550)**. After these changes, re-index Ðatomicals once from 6,479,550. Spec §2.1: this is the last replay; later rule changes take a future height.

## 1. Force the replay

- `mod.rs:42` `const RULES: u64 = 2;`: set it to `3` (spec 1.1.1), so that existing databases re-index from activation.

## 2. Input 0 signs `SIGHASH_ALL` (spec 1.1.0, §4.3 rule 6; missing in TDE)

- `rules.rs:191` `Envelope` has no signature. Keep the `sig` push (`P_{k+1}`) that `parse_envelope` (`rules.rs:198`) already reads past.
- `mod.rs:730` `read_envelope`: after `parse_envelope` on input 0 (`mod.rs:732`), return `None` unless the last byte of input 0's `sig` is exactly `0x01`. `0x02`, `0x03`, `0x81`, `0x41` and every other byte void the envelope, and the transaction is then a plain transfer. Continuations (`mod.rs:743-758`) are not checked.
- An empty `sig` push cannot pass the script, but treat it as "not `0x01`".
- dogex: `ledger::read_envelope`, `core::DATOMICALS_PROFILE2_HEIGHT = Some(0)`. Vectors: `profile2.json`; the `anyonecanpay` replay of `ledger.json` must create no atomical in any scenario.

## 3. Empty payload with a same-commit input 1 (§4.4, new rule)

- `mod.rs:759`, just before `Ok(Some(Env { ... }))`: if `payload.is_empty()` and `tx.inputs[1]` exists and its `prev` txid equals `ptxid` (any vout, any scriptSig, whether or not it parsed as a continuation), return `Ok(None)`.
- `rules.rs:228` (`payload.is_empty()` meaning `{}`) stays as it is for every other case.
- dogex: end of `ledger::read_envelope`. Vectors: `ledger.json` `empty-payload`.

## 4. `md: null` (§9.4 step 5)

- `mod.rs:1063` already reads `md` as absent when it is `null`. No change. Vectors: `ledger.json` `md-null` (`md: false` and `md: 2` stay invalid).

## 5. Rule `o` cap (§10.6, new rule)

- `mod.rs:590` `valid_rules`, `mod.rs:619` `Some(Value::Map(m)) if !m.is_empty()`: also require `m.len() <= 64`. A larger map makes the whole rules object invalid (`None`), like any other bad field.
- dogex: `ledger::valid_rules`, `core::MAX_RULE_OUTPUTS`. Vectors: `ledger.json` `rule-sets` (realms `capa` with 64 entries, valid; `capb` with 65, invalid).

## 6. Payments need a verified parent (§10.5 step 2.5, new rule)

- `mod.rs:1218` `payments`, at `mod.rs:1255` `if ok {`: also require that the candidate's parent resolves to a verified name at the current height, read from the live (mid-block) state:
  - a `dmitem`'s parent is a container, and `name_status("container", <its name>)` is `("verified", parent)`;
  - a `subrealm`'s parent is a realm with `name_status("realm", <its name>)` equal to `("verified", parent)`, or a subrealm whose `subname_status("subrealm", <its parent>, <its name>)` (`mod.rs:568`) is `("verified", it)`, and then the same test one level up.
  - Anything else (pending, displaced, not a realm or container, missing name) records no payment. A payment already recorded is never undone by a later displacement.
- dogex: `ledger::parent_verified`, called in `ledger::payments`. Vectors: `ledger.json` `parent-verified`.

## 7. Payment check cost (§10.6, SHOULD)

- `mod.rs:1244` `hex::encode(&o2.script) != *script_hex` encodes each output script once per `o` key. Decode each key once (`hex::decode`) before the output loop and compare bytes; with the 64-key cap that bounds the work to 64 × outputs comparisons. No result changes.

## 8. Linear `mod` fold (IMPLEMENTATION.md, "Known costs"; no result change)

- `rules.rs:790` `apply_set`, `rules.rs:809` `apply_delete`, `rules.rs:826` `fold_state` keep maps as `Vec<(String, Value)>` and search them per key (`cur.iter_mut().find`, `cur.retain`), so a fold is quadratic in the key count. An `init` of ~28,000 keys folded by ~100 rule-based claims in one block can stall the indexer.
- Use an insertion-ordered hash map (for example `indexmap::IndexMap` with `shift_remove` for deletes): replacing a key keeps its slot, a new key goes last, a delete keeps the others in order. The result and its key order are then exactly those of the list version. dogex keeps the old fold as a test oracle; it also memoises folded state within one block.

## 9. Behaviour already matching 1.1.1 (check, no change expected)

- `mod.rs:991-996`: a rule with neither `o` nor bitwork fails only the claim that matches it first (§10.3 step 5.6, Appendix A26).
- `mod.rs:590-645` `valid_rules`: only absent or `null` counts as "not set"; `bitworkc: ""`, `o: {}` and upper-case `o` keys void the whole object (§10.6).
- `rules.rs:597` `assign_from`: a zero-value output reached with units left is used with 0 units; `res.add` drops 0-unit placements (§11.3, A30).
- `rules.rs:652` `z`: an NFT is routed by the payload whatever its input's value (§11.3, A31).
- `rules.rs:790-836`: `$a` is skipped wherever the fold walks, `args` only at the top; a value that replaces another is stored whole; only `int() == Some(1)` deletes (§12.1).
- `rules.rs:883`, `rules.rs:889`: the name status walks. A verified candidate can be displaced in the block where it turns 30 (§10.2); TDE reads status from live state, so this already holds. Vectors: `ledger.json` `name-boundary`.

## 10. Vectors and tests

- Copy all 13 files of `vectors/` into `src/datomicals/vectors/` (read by `tests.rs:14`). Changed in 1.1.1: `ledger.json` (24 scenarios, `version` `1.1.1`), `mod.json`, `transfers.json`, `ids.json`.
- `tests.rs:286` `mod_folding`: when a case has `updates_cbor`, decode those hex strings with the strict decoder and fold them instead of `updates`. JSON cannot tell `$a: 1.0` from `$a: 1`, and a reader that turns `1.0` into an integer fails the case "$a 1.0 is a set".
- `tests.rs:473` `ledger_scenarios` must pass all 24 scenarios.
- Wallet side (§15, if TDE builds transactions): wait for one confirmation of the commit before broadcasting a name reveal; sign continuations `0x01` or `0x81`; sign input 0 `0x01`.
