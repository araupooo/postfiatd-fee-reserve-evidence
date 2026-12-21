# Index — 2026-12-21 fee-reserve

Pinned postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`.
Every claim in REPORT.md maps to a pinned citation or a harness case
(`harness/model.py`, output in `logs/harness.json` / `logs/harness.log`).
Transactor.cpp = `src/xrpld/app/tx/detail/Transactor.cpp`;
View.cpp = `src/libxrpl/ledger/View.cpp`.

| Claim | Source / case | Label |
|---|---|---|
| Fees struct, per-ledger constancy | include/xrpl/protocol/Fees.h:27-36 | verified |
| accountReserve linear formula (F1) | Fees.h:43-52; reserve_owner0/1/5/100 | verified |
| default fee setup 10 / 10 XRP / 2 XRP | src/xrpld/core/Config.h:62-75; XRPAmount.h:259 | verified |
| base fee + per-signer fee | Transactor.cpp:331-346; base_fee_* | verified |
| owner-reserve fee = increment | Transactor.cpp:350-368 | documented-only |
| load scaling + unlimited privilege | LoadFeeTrack.cpp:84-110; LoadFeeTrack.h:103-110; load_* | verified |
| load raise/lower dynamics, cap | LoadFeeTrack.h:141-147; LoadFeeTrack.cpp:32-78; raise_*, lower_* | verified |
| queue escalation (F3) | TxQ.h:64,100,863-865; TxQ.cpp:175-195; escalation_* | verified |
| median multiplier update | TxQ.cpp:152-167 | documented-only |
| checkFee error split | Transactor.cpp:380-443; TER.h:57,92,216,302; fee_* | verified |
| fee deducted then destroyed (F4) | Transactor.cpp:445-478,1413-1423 | verified |
| adjustOwnerCount single mutation path | View.cpp:1111-1126 | verified |
| reserve not load-scaled | SetTrust.cpp:680,709-710; reserve_not_load_scaled | verified |
| trust-line first-two exemption (F2) | SetTrust.cpp:384-406; trustline_* | verified |
| trust-line reserve errors | SetTrust.cpp:680-687,709-717; TER.h:288,292 | verified |
| trust create/delete owner count | View.cpp:1772,1823,1838,1886-1925 | verified |
| offer reserve + crossed exception (F5) | CreateOffer.cpp:822-843,859; offer_* | verified |
| offer delete releases | View.cpp:1975; offer_delete_releases | verified |
| escrow reserve/unfunded, create/delete | Escrow.cpp:499-510,610,1218,1440; escrow_* | verified |
| escrow destination reserve | Escrow.cpp:851-857,977-991 | documented-only |
| check reserve, create/cancel | CreateCheck.cpp:168-172,233; CancelCheck.cpp:116; check_* | verified |
| paychan reserve/unfunded, create/close | PayChan.cpp:162,211-218,324; paychan_* | verified |
| paychan fund re-check | PayChan.cpp:402-405 | documented-only |
| signer-list delta 1 vs 2+n | SetSignerList.cpp:169-193,357-398; signerlist_* | verified |
| signer-list removal | SetSignerList.cpp:235 | documented-only |
| error-code spellings/values (F5) | TER.h:288-307 | verified |
| other object types (tickets, AMM, NFT...) | same accountReserve pattern, uncited | documented-only |
| constants canonical digest | constants_canonical_sha256_full (full SHA-256 in logs/harness.json) | verified |
| upstream pin fetch + rev-parse | scripts/verify-upstream-pin.sh; CI step 'Verify upstream postfiatd pin (fetch + rev-parse HEAD)'; clean-clone-transcript.txt | verified |
| live values, voting, amendments, execution | — | unproven |

Files: REPORT.md, INDEX.md, harness/model.py,
scripts/verify-upstream-pin.sh, logs/harness.json, logs/harness.log,
clean-clone-transcript.txt, MANIFEST.sha256.
CI: ../../.github/workflows/ci.yml and tamper-abort.yml.
