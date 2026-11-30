# Changelog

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
