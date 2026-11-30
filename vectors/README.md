# vectors/

Every file except `regtest.json` and `ledger.json` is written by `reference/gen_vectors.py` and checked by `reference/check_vectors.py`. `ledger.json` is written by `reference/gen_ledger.py` and checked by `reference/check_ledger.py`. `regtest.json` is written by `reference/regtest_check.py` from a real Dogecoin Core 1.14.9 regtest node.

| File | Spec | Contents |
| --- | --- | --- |
| `envelope.json` | §4 | Built envelopes (pushes, redeem, P2SH script and addresses, scriptSig size). The two Doginals committed-envelope vectors reproduced by the same builder. Parse cases, positive and negative |
| `ids.json` | §6 | Atomical ids, compact ids, invalid compact ids |
| `bitwork.json` | §8 | Rule validity, match against one txid, expected tries, perpetual targets |
| `payload.json` | §5 | Valid and invalid CBOR payloads |
| `transfers.json` | §11 | Inputs, outputs, op, payload, result. `upstream_equal` marks cases that match atomicals-electrumx |
| `mod.json` | §12.1 | Update lists and folded state |
| `names.json` | §10 | Name syntax, rule patterns, name status, subname status |
| `payment-marker.json` | §10.5 | `0xD3` markers and non-markers |
| `dmitems.json` | §10.7 | Container merkle root, leaves and item claims |
| `fingerprint.json` | §13 | Three chained block fingerprints |
| `ledger.json` | §18 | 14 multi-block scenarios: nft-basic, envelope-gates, continuations, bitwork-cbor, realms, dft-dmt, ft-transfers, subrealms, state-ops, dmitems, perpetual, args-rules, continuation-cap, rule-details. Each step is a block (real transactions with real scriptSigs) or a rewind of the tip, followed by the expected canonical state |
| `regtest.json` | Appendix B | Real commit and reveal txids and hex, accepted and refused cases |

Values in `transfers.json`, `names.json` and `dmitems.json` use synthetic ids (`sha256` of a label). Block hashes in `fingerprint.json` are `sha256d` of labels. These are test inputs. Every output value was computed by the reference code.

## Replaying `ledger.json`

Start a fresh indexer per scenario with the scenario's `activation` height. For each step, apply `block`, or undo the tip block when the step has `"rewind": true`. Then, if the step has `expect`, compare your state with it. The state shape is `reference/ledger.py` `Ledger.snapshot`, with the keys `height`, `atomicals`, `utxos`, `names`, `payments`, `dat` and `fingerprint`. Transaction ids in these blocks are real `sha256d` hashes of the serialised transactions, so bitwork in the scenarios was ground for real.
