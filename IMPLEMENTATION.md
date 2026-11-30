# Implementing Datomicals

This note is for indexer authors, dogex first. It is informative: [spec.md](spec.md) is the rule.

## What dogex already has

dogex already has the hard parts, from the ÐNS commit-first work, described in `docs/COMMIT_FIRST.md` as "ported from Atomicals and adapted to Dogecoin's P2SH-only script":

| Need (spec) | dogex today | Change for Datomicals |
| --- | --- | --- |
| Committed lock (§4.1, §4.3) | `src/indexer/committed_lock.rs`: `build_redeem`, `verify_redeem`, `verify_script_sig`, `tx_input0_bound` | Three changes. Accept the `"atom"` marker. Require a 33-byte compressed key (today 33 or 65 bytes are accepted). **Add the prevout check (§4.3 rule 4)**: the spent output must be `OP_HASH160 <hash160(redeem)> OP_EQUAL`. `Binding.script_hash` already holds the hash, so the caller only needs the prevout script. ÐNS should get the same check. |
| Minimal pushes | `parse_script` | Confirm non-minimal pushes are refused (the vector `non-minimal push` in `vectors/envelope.json`) |
| Bitwork (§8) | `src/indexer/bitwork.rs` | The grammar already matches (1–2 digit extension, `.0` = none, 64-digit prefix with an extension refused). Add the perpetual helpers (§8.4) |
| First-is-first window (§10.2) | `src/indexer/commit_window.rs` (`WINDOW = 30`, `priority_for`, `is_final`) | Reuse for realms, containers and tickers. Subnames need the status walk in §10.4 (150-block payment window) |
| Undo (§13) | `src/indexer/block_kv.rs` (`BlockKvGuard`, `put`/`delete` with `UndoRecord`) | Every Datomicals key goes through it |

## New pieces

1. **Envelope reader.** Use `tx_input0_bound` plus the prevout check, then collect `+` continuations (§4.4). It returns `(op, payload bytes, commit outpoint)`.
2. **CBOR decode** with the strict rules (§5). Any small CBOR crate works if it can report trailing bytes. Duplicate keys need a walk over the raw item (see `reference/datomicals.py::_has_duplicate_keys`).
3. **Atomical ledger.** Suggested column family `datomicals`, with all writes through `block_kv`:
   - `a/<id36>` → mint info (type, subtype, number, commit and reveal heights, args, meta, init);
   - `u/<outpoint>` → list of `(id36, units)` on that output;
   - `n/<kind>/<name>` → candidate list `(commit_height, tx_index, vout, id36)`;
   - `s/<parent id36>/<name>` → subname candidates plus a payment flag;
   - `m/<id36>/<height>/<tx_index>` → `mod` updates; `e/...` → events;
   - `c/<ticker id36>` → dmt mint count;
   - `p/<id36>` → first payment;
   - `f/<height>` → block fingerprint.
4. **Transfer engine** (§11). Port `reference/datomicals.py::transfer`. It is about 120 lines and has no state beyond the input atomicals and the outputs.
5. **Name status.** `name_status` and `subname_status` are pure functions of the candidate list and the tip height. Compute them on read, or cache them per block.
6. **`0xD3` payment scan.** One `OP_RETURN` per transaction, 41 bytes. Leave Dogetag classification alone: the output stays a Dogetag.

## Order of work inside a block

For each transaction, in block order:

1. Collect the atomicals on its inputs (`u/` keys).
2. Read the input-0 envelope, if any.
3. Mint (§9), checking `$parents` against the collected inputs.
4. Apply `mod`/`evt`/`sl` to the atomicals that move.
5. Run the transfer engine over the inputs' atomicals and write the new `u/` keys.
6. Record any `0xD3` payment.
7. Add the txid to the fingerprint list if anything happened.

## Testing

- `reference/check_vectors.py` must pass against the vectors. A Rust port should load `vectors/*.json` directly. Every case has inputs and an expected result.
- `vectors/regtest.json` holds a real signed reveal (hex) that Dogecoin Core accepted and mined. The envelope reader must accept it (with the commit output as the prevout) and refuse the negative parse cases in `vectors/envelope.json`.
- Run against atomicals-electrumx on the same synthetic inputs with `reference/crosscheck_upstream.py` when changing transfer or naming rules.

## Not in scope

- The AVM (spec §17).
- Mempool views. They are informative, and an indexer MAY show pending mints.
- An activation height. One is chosen only after an indexer passes every vector and a second implementation agrees on the fingerprints for a testnet run.
