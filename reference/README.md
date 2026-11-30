# reference/

Original Python 3.10+ code for this repo. It is not copied from atomicals-electrumx.

| File | What it does |
| --- | --- |
| `datomicals.py` | Spec helpers: committed lock, envelope parse, strict CBOR payload, ids, bitwork and perpetual bitwork, name syntax, rule patterns, transfer engine, `mod` folding, `0xD3` marker, block fingerprint, name and subname status, container proofs |
| `cases.py` | Inputs for the vectors. Test ids are `sha256(label)`, not mainnet atomicals |
| `gen_vectors.py` | Writes `../vectors/*.json` (all but `regtest.json`) |
| `check_vectors.py` | Recomputes every vector and compares with the files. Exits 1 on any difference |
| `crosscheck_upstream.py` | Runs the same inputs through a local atomicals-electrumx clone and compares every case marked as equal to upstream |
| `regtest_check.py` | Starts a throwaway Dogecoin Core regtest node (`-acceptnonstdtxn=0`, temp datadir, ports 28444/28445), broadcasts real commits and reveals, writes `../vectors/regtest.json`, stops the node |

```sh
pip install -r requirements.txt
python gen_vectors.py && python check_vectors.py
ATOMICALS_ELECTRUMX=../../atomicals-electrumx python crosscheck_upstream.py
DOGECOIND=/opt/dogecoin-1.14.9/bin/dogecoind python regtest_check.py
```

Scope: this is a reference for vectors, not an indexer. It has no database or networking, and it does not verify signatures (script execution in a mined block already did). It does not implement the mint-validity checks that need chain state (mint counts, name candidates) beyond the pure functions listed.
