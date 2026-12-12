# Implementing Datomicals

This note is for indexer and wallet authors. It is informative: [spec.md](spec.md) is the rule, and [PORTING.md](PORTING.md) explains why the rules are what they are.

## Reference implementations

| Role | Where | Notes |
| --- | --- | --- |
| Python reference ledger | [reference/ledger.py](reference/ledger.py) | Follows spec §18 step by step. It writes and checks [vectors/ledger.json](vectors/ledger.json) |
| Python helpers | [reference/datomicals.py](reference/datomicals.py), [reference/cbor_strict.py](reference/cbor_strict.py) | Stateless rules and the strict CBOR profile, with no dependencies |
| Rust indexer | dogex `src/indexer/datomicals/` (`cbor.rs`, `core.rs`, `ledger.rs`), `src/indexer/updater/datomicals.rs`, `src/datomicals_api.rs` | Passes every vector, including `ledger.json`. State is in CF_META under `da|`, and every block is undone on a reorg |
| Wallet | wow `packages/wowweb/src/lib/datomicals/`, `src/lib/datomicalsOutpointGuard.ts` | Commit/reveal builder, re-signing bitwork miner, NFT and DARC-20 mints, realm claims, transfers through the §11 engine, and a fail-closed atomical UTXO guard. Tests run the envelope, payload, id, bitwork and marker vectors, and check a mint against the Python reference ledger |
| dApp | doginals.lol `src/pages/datomicals/` | Browse, lookup and item pages over the dogex API; hosts wow's panel for minting, claims, deploys and sends |
| Rust indexer | The Doginals Explorer, [thedoginalsexplorer/indexers](https://github.com/thedoginalsexplorer/indexers) `crates/indexer/src/datomicals/` (`cbor.rs`, `rules.rs`, `mod.rs`) | Passes every vector, including `ledger.json`; block fingerprints match dogex from activation. API at `thedoginalsexplorer.com/v1/datomicals/*` |
| Labels | Watchdoge `src/utils/datomicalsDetect.ts`, Dogexplorer `frontend/src/lib/datomicals.ts` | Read the envelope and the `0xD3` marker by shape for labels only. They do not check HASH160 or the commit index, so they never decide validity |

## Building an indexer

1. **Commit index** (§4.3). From the activation height, record every P2SH output: `(txid, vout) → (height, tx_index, hash160)`. Drop rows after 1000 blocks.
2. **Envelope reader** (§4.3, §4.4). Parse the input-0 scriptSig into minimal pushes, rebuild the committed lock from the key and the pushes, compare bytes, look the outpoint up in the commit index, check the hash and the window, then collect up to 63 `+` continuations.
3. **Strict CBOR** (§5.1). Use a decoder that enforces C1–C11, or port `cbor_strict.py` (about 200 lines).
4. **Ledger** (§9–§13, in the §18 order). Suggested keys (dogex uses these under `da|`):
   - `c|<outpoint>` commit index; `a|<id36>` atomical record; `n|<number>` → id;
   - `o|<outpoint>` coloured output; `s|<script><outpoint>` and `l|<id36><outpoint>` lookup indexes;
   - `nm|<kind><name>\0<commit key>` name candidates; `sn|<kind><parent><name>\0<commit key>` subname candidates;
   - `py|<id36>` payment; `m|`/`e|<id36><height><tx_index>` updates and events; `mc|<id36>` dmt count; `d|<id36>` data;
   - `fp|<height>` fingerprint.
5. **Transfer engine** (§11). Port `reference/datomicals.py::transfer`. It is pure: input atomicals and outputs in, placements and burns out.
6. **Status on read** (§10.2, §10.4). Name and subname status are pure functions of the candidate list and a height. Do not store them.
7. **Undo** (§13). Every write, including the commit index, must be undoable per block.

## Known costs

- **Folding `mod` state must be linear** (§12.1). An `init` can hold about 28,000 keys in one standard reveal, and rule-based claims (§10.3) and `dmitem` claims (§10.7) fold the parent's state for every claim. With list-backed maps (search the list per key) each fold is quadratic in the key count; about 100 such claims per block can stall an indexer. Use an insertion-ordered hash map: replacing a key keeps its slot, a new key goes last, a delete keeps the others in order, so the result and its key order are exactly those of the list version. dogex did this on 2026-12-11 and keeps the old fold as a test oracle; it also memoises folded state within one block (states below the block's height cannot change inside it, and the memo is dropped at the end of the block, so reorgs need nothing).
- **Storage amplification from `mod` and `evt` (not fixed).** A `mod` or `evt` is recorded per atomical it applies to (§12), and upstream does the same. dogex stores the whole payload once per NFT moving through the transaction, and its block undo log keeps a copy too. One standard 100 KB transaction with a ~50 KB payload and ~330 NFT inputs writes about 16 MB; a mined 1 MB transaction could write about 1.6 GB. The fee pays for the bytes once, the indexer stores them hundreds of times. An indexer SHOULD store the payload once (keyed by txid) and reference it per atomical; a future profile may cap the payload size of `mod`/`evt`. No rule change is proposed yet.
- **Replay for 1.1.0.** §4.3 rule 6 (input 0 signs `SIGHASH_ALL`) applies from activation, so an indexer built on 1.0 must re-index from 6,479,550. Only reveals whose input-0 hash type is not `0x01` change. dogex: `DATOMICALS_PROFILE2_HEIGHT = Some(0)` in `src/indexer/datomicals/core.rs` (the rule at every height); the check is in `ledger::read_envelope`.
- **Replay for 1.1.1, the last one.** The four 1.1.1 rule changes (`md: null`, the verified parent for payments, the 64-entry `o` cap, the empty-payload rule) also apply from activation, so re-index once from 6,479,550 under 1.1.1. Later rule changes take a future height (§2.1): keep every rule with its height and you never replay again. dogex: `ledger::read_envelope` (empty payload), `ledger::valid_rules` (`c::MAX_RULE_OUTPUTS`), the `dft` deploy (`md`), `ledger::parent_verified` called from `ledger::payments`. The Doginals Explorer: see [TDE_UPGRADE.md](TDE_UPGRADE.md).
- **The payment parent walk** (§10.5 step 2.5) costs one name-status read per level of the parent chain, for the first marker of a transaction only, and only after the cheaper checks (candidate exists, rule-based, inside the window, `o` met) pass. Subrealm chains are as deep as their names, so the walk is bounded by the transaction's own payment.
- **Payment checks are bounded** (§10.6): at most 64 `o` keys, each decoded once and compared as bytes with each output script, for one marker per transaction.

## Testing

- Load `vectors/*.json` directly. Every case has inputs and an expected result.
- Replay `vectors/ledger.json`: apply each step (a block, or a rewind of the tip) to a fresh indexer with the scenario's activation height, and compare your canonical snapshot with `expect` after each step. The snapshot shape is defined by `reference/ledger.py` `Ledger.snapshot`.
- `vectors/regtest.json` holds real reveals that Dogecoin Core 1.14.9 accepted. Your envelope parser must read them.
- `reference/crosscheck_upstream.py` compares the stateless rules with a local atomicals-electrumx clone.

## Building a wallet

- Follow spec §8.3 for grinding and §15 for fees and dust.
- Keep a guard in front of coin selection. Never spend a UTXO that carries an atomical unless the user is moving that atomical. Ask an indexer, and refuse to build the transaction if the indexer cannot answer.
- Reveal soon after the commit confirms. The commit must be within 1000 blocks of the reveal, and within 30 blocks for names.

## Not in scope

- The AVM (spec §17).
- Mempool views. They are informative, and an indexer MAY show pending mints.
