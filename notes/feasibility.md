# Feasibility: Atomicals on Dogecoin

Written 2026-11-30 from primary sources:

- atomicals-electrumx master `8df2374` (2025-03-27);
- atomicals-js `1333565`;
- the electrumx `avmbeta` branch;
- Dogecoin Core 1.14-maint `e0a1c157` (1.14.9);
- the Doginals committed-envelope and bitwork specs, and dogex's commit-first code.

## What makes Atomicals what it is

1. **Commit/reveal with a script envelope.** The payload is a CBOR map inside a tapscript `OP_IF "atom" <op> … OP_ENDIF`. Because the tapscript is committed in the Taproot output, the content is fixed at commit time.
2. **The commit outpoint is the id.** Ordering by commit is what makes first-is-first names fair: a watcher who sees a reveal cannot get an earlier commit.
3. **Bitwork.** Proof of work on the commit and reveal txids, as a mint gate and a name requirement.
4. **Colouring, not balances.** An FT unit is a satoshi. Tokens move with the coins, and no transfer message is needed.
5. **Names with delayed finality.** Realms, containers and tickers are verified after a short window. Subrealms and container items use rules and payments set by the parent.
6. **Dynamic state.** `mod`/`evt`/`sl` on NFTs.
7. **An indexer, not consensus.** Everything is a deterministic function of confirmed blocks.

## Checked against Dogecoin

| Property | Bitcoin | Dogecoin 1.14.9 | Result |
| --- | --- | --- | --- |
| Script envelope | Taproot tapscript, witness discount | No SegWit (mainnet `nTimeout 0`), no Taproot | **Use P2SH scriptSig** (the Doginals mechanism) |
| Content bound at commit | Taproot commits the tapscript | A classic Doginals lock (`OP_DROP`) does **not** bind | **Use the committed lock.** Every push is checked with `OP_EQUALVERIFY` or `OP_HASH160 … OP_EQUALVERIFY`. It already exists for ÐNS |
| Envelope size | About 400 KB per tapscript | scriptSig ≤ 1,650 bytes standard, push ≤ 520 | 1,441 payload bytes per input. Continuations over more inputs give about 85 KB per reveal (tested on regtest) |
| Bitwork | Change a nonce in the signed tx; the txid excludes the witness | Legacy txid includes the scriptSig | Works, but every try is a re-signature (about 256 µs in a browser) instead of a hash, so it is much slower per try. A 4-digit prefix takes about 17 s |
| Txid malleability | None for SegWit | Relayers cannot (`LOW_S`, `MINIMALDATA` standard). A miner can flip S | Accept the mined txid. Name ordering uses the commit, so it is safe |
| OP_CAT, big scripts (AVM) | Not on Bitcoin either: the AVM re-enables ops inside its own interpreter | Not needed | AVM not ported; upstream it is beta and testnet4 only |
| Units | 1 sat = 1 unit, dust 546 sats | 1 koinu = 1 unit. Hard dust 0.001 DOGE (100,000 koinu); soft dust 0.01 DOGE adds 0.01 DOGE fee each | **Keep 1:1.** The minimum mint is 100,000 units. In fiat, 0.001–0.01 DOGE is far cheaper than 546 sats. Only the granularity is coarser |
| OP_RETURN | 80 bytes, one per tx | 83 bytes, one per tx | The payment marker fits (41 bytes). Binary `0xD3`, not ASCII `atom` |
| Block time | 10 min | 1 min | Windows ×10: 1000 / 30 / 150 blocks |
| Coexistence | Ordinals, Runes, … | Doginals, Ðunes `0xD0`, Ðalkanes `0xD1`, DMP `0xD2`, Dogetags | Different marker (`atom` vs `ord`). Only the marker byte `0xD3` is new. Dogetag classification unchanged |

## Verdict

**Possible, with a committed P2SH envelope.** Everything in Atomicals except the AVM ports:

- NFTs and DARC-20 (`ft`, `dft`/`dmt`, perpetual);
- bitwork;
- realms, subrealms, containers and dmitems with payments;
- `mod`/`evt`/`sl`/`dat`;
- the transfer rules (FIFO, splat, split, custom colouring).

The costs are a smaller envelope per input, slower bitwork grinding, and a coarser minimum unit.

The earlier verdict that it "wasn't possible" holds only for a naïve port. One version would copy the Taproot envelope, which Dogecoin cannot carry. Another would use the classic Doginals lock, which does not bind content, so first-is-first by commit could be front-run. The committed lock removes that problem: dogex already ships it for ÐNS.

## Open decisions

1. **Activation height.** TBD, after an indexer passes the vectors and a second implementation agrees on fingerprints.
2. **`0xD3` registry row** in `specs/protocol-codes/protocol-codes.md`. The spec proposes it, but the row is not yet added.
3. **Windows.** 1000 / 30 / 150 is a plain ×10. A shorter general window (for example 300) would cut indexer memory. 30 matches ÐNS.
4. **`mint_amount` floor.** 100,000 (hard dust) is the minimum the network allows. 1,000,000 (soft dust) would avoid the per-output fee penalty, at the cost of coarser tokens.
5. **Prevout check in dogex.** ÐNS's committed-lock check is shape-only today. The same prevout P2SH check (spec §4.3 rule 4) should be added there.
6. **Name spaces.** Realms are separate from ÐNS. A future bridge (for example, a realm that resolves to a ÐNS record) is out of scope.
7. **Continuation limit.** No count limit beyond transaction size. A cap (for example 64 inputs) would make indexer cost predictable.
