# مصفوفة التتبع: المتطلب ← الشاشة ← الانتقال (مولّدة)

| المتطلب | الأولوية | الشاشات | الانتقالات / الإجراءات في النموذج |
|---|---|---|---|
| FR-ADM-01 | M | A-01 | — |
| FR-ADM-02 | M | A-01 | — |
| FR-ADM-03 | M | A-02 | — |
| FR-ADM-04 | S | A-03 | — |
| FR-ADM-05 | M | A-04 | — |
| FR-AUTH-01 | M | B-01, B-03 | — |
| FR-AUTH-02 | M | B-01, B-04 | — |
| FR-AUTH-03 | M | B-01, B-02 | — |
| FR-AUTH-04 | M | B-01, B-03 | — |
| FR-AUTH-05 | M | B-02 | — |
| FR-AUTH-06 | S | B-04 | — |
| FR-AUTH-07 | S | — | — |
| FR-CMP-01 | M | B-07, B-08, B-10, B-12 | — |
| FR-CMP-02 | M | B-09, B-09a, B-09b, B-09c, B-12 | T01 |
| FR-CMP-03 | M | B-11, B-12 | — |
| FR-CMP-04 | S | B-06, B-10, B-12 | — |
| FR-CMP-05 | M | B-12, B-13 | T01 |
| FR-CMP-06 | M | B-05, B-06, B-15 | — |
| FR-CMP-07 | M | B-14 | T04 |
| FR-CMP-08 | S | B-14, B-15 | T09, T09b, T09c |
| FR-CMP-09 | S | B-12, T-01, T-03 | — |
| FR-COM-01 | M | R-05 | T18 |
| FR-COM-02 | M | L-02 | T19, T19d, T20 |
| FR-COM-03 | S | C-01 | — |
| FR-COM-04 | M | C-02 | T22 |
| FR-COM-05 | S | C-02 | T21 |
| FR-COM-06 | M | C-03 | T19, T19d |
| FR-COM-07 | M | C-03 | T27, T28 |
| FR-COM-08 | S | C-01 | `review_delegated_sample` |
| FR-DEP-01 | M | D-01 | — |
| FR-DEP-02 | M | D-01 | T17b, T17bs |
| FR-DOC-01 | M | R-02 | كل الانتقالات (audit) |
| FR-DOC-02 | M | R-04 | — |
| FR-DOC-03 | M | C-02 | — |
| FR-DOC-04 | M | R-04 | — |
| FR-FUP-01 | M | P-04, R-06 | — |
| FR-FUP-02 | M | R-01, R-06 | `accept_evidence`, `reject_evidence` |
| FR-FUP-03 | M | B-17, R-06 | T25 |
| FR-FUP-04 | S | B-17 | — |
| FR-FUP-05 | M | — | T26 |
| FR-INT-01 | M | B-09, B-09a, B-09b, T-01 | — |
| FR-INT-02 | M | B-09, B-09a, B-09c | — |
| FR-INT-03 | M | P-01 | — |
| FR-INT-04 | M | A-04, P-01 | — |
| FR-INT-05 | M | P-02 | — |
| FR-INT-06 | S | B-09, B-09d | — |
| FR-INT-07 | M | A-04, B-09 | — |
| FR-INT-08 | M | A-04 | — |
| FR-INT-09 | M | — | — |
| FR-INV-01 | M | R-02, R-03 | T16, T16s |
| FR-INV-02 | M | R-02, R-03 | T16 |
| FR-INV-03 | S | B-14, R-02, R-04 | T16, T17c |
| FR-INV-04 | M | R-02, R-04 | — |
| FR-INV-05 | C | P-03, R-03 | `extend_request` |
| FR-INV-06 | S | R-03 | T17t, T17ts |
| FR-NTF-01 | M | B-13, N-01, T-02 | كل الانتقالات (notify) |
| FR-NTF-02 | M | C-02, N-01 | — |
| FR-NTF-03 | M | A-03, E-01 | — |
| FR-NTF-04 | M | N-01 | — |
| FR-PRV-01 | M | P-01, P-03 | — |
| FR-PRV-02 | M | P-03 | T17, T17s |
| FR-PRV-03 | M | P-02 | — |
| FR-PRV-04 | M | P-04 | `upload_evidence` |
| FR-REF-01 | M | T-03 | T07, T08 |
| FR-REF-02 | M | T-03 | T07 |
| FR-REF-03 | M | P-02 | T10 |
| FR-REF-04 | M | B-16 | T12, T13 |
| FR-REF-05 | M | B-16 | T12, T14 |
| FR-REF-06 | M | B-16 | T11, T13 |
| FR-RPT-01 | M | M-01 | — |
| FR-RPT-02 | S | M-01 | — |
| FR-RPT-03 | S | M-01, P-01 | — |
| FR-RPT-04 | C | M-01 | — |
| FR-TRG-01 | M | T-01 | — |
| FR-TRG-02 | M | T-02, T-03 | T03 |
| FR-TRG-03 | M | T-03 | T06 |
| FR-TRG-04 | S | A-02, T-03 | `suggest_classification` |
| FR-TRG-05 | M | T-03 | T07, T08, `accept_ai_suggestion` |
| FR-TRG-06 | M | L-01 | T15 |
| FR-TRG-07 | S | L-01 | `reassign` |
| FR-TRG-08 | S | — | `reassign` |
| FR-TRG-09 | M | E-01 | `reassign_escalated`, `follow_up_committee`, `follow_up_escalated` |
| FR-TRG-10 | S | E-01 | `suggest_reassignment` |
