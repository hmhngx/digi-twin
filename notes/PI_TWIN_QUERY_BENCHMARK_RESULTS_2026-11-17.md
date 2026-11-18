# Pi twin query benchmark: results (dev_and_test)

**EXPLORATORY. NOT VALIDATED.**

Stage: `dev_and_test`. Design note: `notes/PI_TWIN_QUERY_BENCHMARK_DESIGN_2026-11-17.md` (sha256 of the LF form `c2314bfd7bff46093cee5521d66511fce676ff0dda07226d1a9dbe1522d10e67`). No power is measured on a Pi 3 B+; every quantity here is CPU %, memory % or temperature.

Reading rule for every observed rise in this report: followed by a rise of X C relative to the pre-window in these trials on this board. It is not a cause and not a claim about another board.

v1 candidate C1 is in-sample on all of DEV; v0 is in-sample on run 1 and out-of-sample on the Monday session; the per-app baseline is exact on the Monday single-application rows by construction (error 0, tautological).

## Outcome

**Twin: NOT SATISFACTORY**

- v0: satisfactory = no; criteria not met: DEV V1, DEV V2, DEV N1, DEV N2, DEV N3, TEST V2, TEST N1, TEST N2, TEST N3, TEST M2
- v1: satisfactory = no; criteria not met: DEV V1, DEV N1, DEV N2, DEV N3, TEST V1, TEST V2, TEST N1, TEST N2, TEST N3, TEST M2

## Criteria (fixed in the design note, section 7)

| model | role | id | met | evaluable | value | threshold | n |
|---|---|---|---|---|---|---|---|
| v0 | DEV | V1 | no | yes | 2 | 0 | 32 |
| v0 | DEV | V2 | no | yes | 0.1250 | 0.1000 | 64 |
| v0 | DEV | V3 | yes | yes | 0.0833 | 0.2000 | 96 |
| v0 | DEV | N1 | no | yes | 1.6899 | 1.0760 | 69 |
| v0 | DEV | N2 | no | yes | 8.1374 | 2.6900 | 69 |
| v0 | DEV | N3 | no | yes | 0.6334 | 0.5400 | 69 |
| v0 | DEV | N4 | yes | yes | 4.2593 | 0.5400 | 69 |
| v0 | DEV | M1 | yes | yes | 0 | 0 | 69 |
| v0 | DEV | M2 | yes | yes | 1.3835 | 2.0000 | 69 |
| v0 | TEST | V1 | yes | yes | 0 | 0 | 20 |
| v0 | TEST | V2 | no | yes | 0.6000 | 0.1000 | 30 |
| v0 | TEST | V3 | yes | yes | 0.0000 | 0.2000 | 50 |
| v0 | TEST | N1 | no | yes | 2.8524 | 1.0760 | 30 |
| v0 | TEST | N2 | no | yes | 4.7646 | 2.6900 | 30 |
| v0 | TEST | N3 | no | yes | 2.3572 | 0.5400 | 30 |
| v0 | TEST | N4 | yes | yes | 2.2048 | 0.5400 | 30 |
| v0 | TEST | M1 | yes | yes | 0 | 0 | 30 |
| v0 | TEST | M2 | no | yes | 2.1737 | 2.0000 | 30 |
| v1 | DEV | V1 | no | yes | 10 | 0 | 32 |
| v1 | DEV | V2 | yes | yes | 0.0781 | 0.1000 | 64 |
| v1 | DEV | V3 | yes | yes | 0.0000 | 0.2000 | 96 |
| v1 | DEV | N1 | no | yes | 1.4361 | 1.0760 | 69 |
| v1 | DEV | N2 | no | yes | 4.6116 | 2.6900 | 69 |
| v1 | DEV | N3 | no | yes | 0.7542 | 0.5400 | 69 |
| v1 | DEV | N4 | yes | yes | 4.5131 | 0.5400 | 69 |
| v1 | DEV | M1 | yes | yes | 0 | 0 | 69 |
| v1 | DEV | M2 | yes | yes | 1.3835 | 2.0000 | 69 |
| v1 | TEST | V1 | no | yes | 2 | 0 | 20 |
| v1 | TEST | V2 | no | yes | 0.2000 | 0.1000 | 30 |
| v1 | TEST | V3 | yes | yes | 0.0000 | 0.2000 | 50 |
| v1 | TEST | N1 | no | yes | 2.1891 | 1.0760 | 30 |
| v1 | TEST | N2 | no | yes | 3.6267 | 2.6900 | 30 |
| v1 | TEST | N3 | no | yes | 1.5355 | 0.5400 | 30 |
| v1 | TEST | N4 | yes | yes | 2.8681 | 0.5400 | 30 |
| v1 | TEST | M1 | yes | yes | 0 | 0 | 30 |
| v1 | TEST | M2 | no | yes | 2.1737 | 2.0000 | 30 |
| all | DEV | R1 | yes | - | - | - | 3 |

## Verdict table per limit, DEV

Scored cells (not trivial, not borderline); `dec` = decision cells. Trivial: the start is at or above the limit. Borderline: within 0.54 C of the limit.

| model | limit C | scored | dec | CORRECT | MISS | FALSE ALARM | CANNOT TELL | NO PROFILE | STALE | NO BASELINE | trivial | borderline |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hold_last | 52.0 | 18 | 7 | 3 | 15 | 0 | 0 | 0 | 0 | 0 | 45 | 6 |
| hold_last | 55.0 | 48 | 24 | 21 | 27 | 0 | 0 | 0 | 0 | 0 | 18 | 3 |
| hold_last | 60.0 | 55 | 25 | 35 | 20 | 0 | 0 | 0 | 0 | 0 | 6 | 8 |
| hold_last | 65.0 | 68 | 26 | 56 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| hold_last | 70.0 | 65 | 7 | 60 | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| hold_last | 75.0 | 69 | 6 | 68 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hold_last | 80.0 | 69 | 1 | 69 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 52.0 | 18 | 7 | 15 | 0 | 3 | 0 | 0 | 0 | 0 | 45 | 6 |
| v0 | 55.0 | 48 | 24 | 43 | 0 | 5 | 0 | 0 | 0 | 0 | 18 | 3 |
| v0 | 60.0 | 55 | 25 | 54 | 1 | 0 | 0 | 0 | 0 | 0 | 6 | 8 |
| v0 | 65.0 | 68 | 26 | 68 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1 |
| v0 | 70.0 | 65 | 7 | 60 | 1 | 0 | 4 | 0 | 0 | 0 | 0 | 4 |
| v0 | 75.0 | 69 | 6 | 65 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 0 |
| v0 | 80.0 | 69 | 1 | 65 | 0 | 0 | 4 | 0 | 0 | 0 | 0 | 0 |
| v1 | 52.0 | 18 | 7 | 17 | 0 | 1 | 0 | 0 | 0 | 0 | 45 | 6 |
| v1 | 55.0 | 48 | 24 | 44 | 1 | 3 | 0 | 0 | 0 | 0 | 18 | 3 |
| v1 | 60.0 | 55 | 25 | 51 | 4 | 0 | 0 | 0 | 0 | 0 | 6 | 8 |
| v1 | 65.0 | 68 | 26 | 65 | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| v1 | 70.0 | 65 | 7 | 63 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| v1 | 75.0 | 69 | 6 | 68 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 80.0 | 69 | 1 | 69 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 52.0 | 18 | 7 | 9 | 0 | 0 | 0 | 0 | 0 | 9 | 45 | 6 |
| baseline | 55.0 | 48 | 24 | 15 | 0 | 0 | 0 | 0 | 0 | 33 | 18 | 3 |
| baseline | 60.0 | 55 | 25 | 14 | 0 | 0 | 0 | 0 | 0 | 41 | 6 | 8 |
| baseline | 65.0 | 68 | 26 | 18 | 0 | 0 | 0 | 0 | 0 | 50 | 0 | 1 |
| baseline | 70.0 | 65 | 7 | 17 | 0 | 0 | 0 | 0 | 0 | 48 | 0 | 4 |
| baseline | 75.0 | 69 | 6 | 18 | 0 | 0 | 0 | 0 | 0 | 51 | 0 | 0 |
| baseline | 80.0 | 69 | 1 | 18 | 0 | 0 | 0 | 0 | 0 | 51 | 0 | 0 |

## Verdict table per limit, TEST

Scored cells (not trivial, not borderline); `dec` = decision cells. Trivial: the start is at or above the limit. Borderline: within 0.54 C of the limit.

| model | limit C | scored | dec | CORRECT | MISS | FALSE ALARM | CANNOT TELL | NO PROFILE | STALE | NO BASELINE | trivial | borderline |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hold_last | 52.0 | 30 | 25 | 12 | 18 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hold_last | 55.0 | 26 | 14 | 18 | 8 | 0 | 0 | 0 | 0 | 0 | 0 | 4 |
| hold_last | 60.0 | 28 | 10 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| hold_last | 65.0 | 30 | 1 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hold_last | 70.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hold_last | 75.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| hold_last | 80.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 52.0 | 30 | 25 | 18 | 0 | 12 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 55.0 | 26 | 14 | 20 | 0 | 6 | 0 | 0 | 0 | 0 | 0 | 4 |
| v0 | 60.0 | 28 | 10 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| v0 | 65.0 | 30 | 1 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 70.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 75.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v0 | 80.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 52.0 | 30 | 25 | 26 | 0 | 4 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 55.0 | 26 | 14 | 22 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 4 |
| v1 | 60.0 | 28 | 10 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| v1 | 65.0 | 30 | 1 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 70.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 75.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| v1 | 80.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 52.0 | 30 | 25 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 55.0 | 26 | 14 | 24 | 0 | 2 | 0 | 0 | 0 | 0 | 0 | 4 |
| baseline | 60.0 | 28 | 10 | 28 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| baseline | 65.0 | 30 | 1 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 70.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 75.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| baseline | 80.0 | 30 | 0 | 30 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

## Errors of the predicted maximum, of the predicted rise at the horizon end and of the memory level, DEV

Signed errors are prediction minus actual; the error of a rise equals the error of the temperature (same start). MAE, worst case, bias in C (memory in points).

| model | stratum | n | MAE max | worst max | bias max | n end | MAE end | bias end | n mem | MAE mem | worst mem | bias mem |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hold_last | all | 69 | 5.949 | 20.982 | -5.949 | 69 | 5.879 | -5.084 | 69 | 10.864 | 34.531 | -10.838 |
| hold_last | H=30 | 14 | 4.842 | 12.374 | -4.842 | 14 | 4.804 | -4.112 | 14 | 9.873 | 34.531 | -9.873 |
| hold_last | H=60 | 23 | 5.614 | 14.526 | -5.614 | 23 | 5.544 | -4.795 | 23 | 10.864 | 34.531 | -10.834 |
| hold_last | H=90 | 14 | 5.880 | 15.064 | -5.880 | 14 | 6.225 | -4.535 | 14 | 9.883 | 34.531 | -9.883 |
| hold_last | H=120 | 9 | 6.516 | 17.216 | -6.516 | 9 | 6.456 | -6.217 | 9 | 12.398 | 31.867 | -12.332 |
| hold_last | H=300 | 9 | 8.070 | 20.982 | -8.070 | 9 | 7.293 | -7.054 | 9 | 12.401 | 31.867 | -12.340 |
| hold_last | near_idle | 24 | 0.673 | 1.614 | -0.673 | 24 | 1.166 | 1.121 | 24 | 19.476 | 34.531 | -19.476 |
| hold_last | single | 15 | 8.536 | 20.982 | -8.536 | 15 | 8.249 | -8.106 | 15 | 6.842 | 18.217 | -6.720 |
| hold_last | sums | 9 | 6.038 | 10.760 | -6.038 | 9 | 5.440 | -5.440 | 9 | 25.677 | 31.867 | -25.677 |
| hold_last | hypothetical | 42 | 5.393 | 15.064 | -5.393 | 42 | 5.521 | -4.317 | 42 | 9.877 | 34.531 | -9.877 |
| hold_last | zero | 3 | 0.538 | 0.538 | -0.538 | 3 | 0.359 | 0.359 | 3 | 0.357 | 0.357 | -0.357 |
| v0 | all | 69 | 1.690 | 8.137 | -0.633 | 69 | 1.816 | -0.308 | 69 | 0.451 | 1.384 | -0.241 |
| v0 | H=30 | 14 | 0.996 | 3.450 | -0.047 | 14 | 1.274 | 0.013 | 14 | 0.402 | 1.384 | -0.402 |
| v0 | H=60 | 23 | 1.415 | 4.940 | -0.193 | 23 | 1.560 | 0.065 | 23 | 0.449 | 1.384 | -0.238 |
| v0 | H=90 | 14 | 1.177 | 4.734 | 0.224 | 14 | 1.547 | 0.717 | 14 | 0.412 | 1.384 | -0.412 |
| v0 | H=120 | 9 | 2.215 | 5.451 | -1.548 | 9 | 2.444 | -1.419 | 9 | 0.520 | 1.219 | 0.016 |
| v0 | H=300 | 9 | 3.746 | 8.137 | -3.090 | 9 | 3.108 | -2.244 | 9 | 0.526 | 1.219 | 0.008 |
| v0 | near_idle | 24 | 0.922 | 2.949 | -0.026 | 24 | 1.398 | 0.319 | 24 | 0.768 | 1.384 | -0.768 |
| v0 | single | 15 | 2.425 | 7.947 | -2.425 | 15 | 2.181 | -2.127 | 15 | 0.386 | 1.141 | -0.381 |
| v0 | sums | 9 | 2.740 | 8.137 | -2.685 | 9 | 2.421 | -2.367 | 9 | 0.801 | 1.219 | 0.801 |
| v0 | hypothetical | 42 | 1.117 | 4.940 | 0.195 | 42 | 1.416 | 0.491 | 42 | 0.407 | 1.384 | -0.407 |
| v0 | zero | 3 | 2.888 | 2.949 | 2.888 | 3 | 3.785 | 3.785 | 3 | 0.357 | 0.357 | -0.357 |
| v1 | all | 69 | 1.436 | 4.612 | -0.754 | 69 | 1.389 | -0.322 | 69 | 0.451 | 1.384 | -0.241 |
| v1 | H=30 | 14 | 1.878 | 4.506 | -1.675 | 14 | 1.813 | -1.361 | 14 | 0.402 | 1.384 | -0.402 |
| v1 | H=60 | 23 | 1.334 | 4.612 | -0.802 | 23 | 1.233 | -0.426 | 23 | 0.449 | 1.384 | -0.238 |
| v1 | H=90 | 14 | 0.947 | 3.674 | 0.374 | 14 | 1.108 | 0.898 | 14 | 0.412 | 1.384 | -0.412 |
| v1 | H=120 | 9 | 1.379 | 3.141 | -0.523 | 9 | 1.562 | -0.348 | 9 | 0.520 | 1.219 | 0.016 |
| v1 | H=300 | 9 | 1.829 | 3.692 | -1.186 | 9 | 1.393 | -0.312 | 9 | 0.526 | 1.219 | 0.008 |
| v1 | near_idle | 24 | 0.778 | 2.259 | -0.328 | 24 | 0.770 | 0.220 | 24 | 0.768 | 1.384 | -0.768 |
| v1 | single | 15 | 1.885 | 4.612 | -1.885 | 15 | 1.668 | -1.668 | 15 | 0.386 | 1.141 | -0.381 |
| v1 | sums | 9 | 1.260 | 3.692 | -0.645 | 9 | 1.101 | -0.047 | 9 | 0.801 | 1.219 | 0.801 |
| v1 | hypothetical | 42 | 1.288 | 4.506 | -0.556 | 42 | 1.258 | -0.116 | 42 | 0.407 | 1.384 | -0.407 |
| v1 | zero | 3 | 1.800 | 2.259 | 1.800 | 3 | 2.696 | 2.696 | 3 | 0.357 | 0.357 | -0.357 |
| baseline | all | 18 | 0.000 | 0.000 | 0.000 | 18 | 0.000 | 0.000 | 18 | 0.381 | 1.141 | -0.377 |
| baseline | H=30 | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | H=60 | 6 | 0.000 | 0.000 | 0.000 | 6 | 0.000 | 0.000 | 6 | 0.373 | 1.141 | -0.364 |
| baseline | H=90 | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | H=120 | 6 | 0.000 | 0.000 | 0.000 | 6 | 0.000 | 0.000 | 6 | 0.380 | 1.141 | -0.377 |
| baseline | H=300 | 6 | 0.000 | 0.000 | 0.000 | 6 | 0.000 | 0.000 | 6 | 0.389 | 1.141 | -0.389 |
| baseline | near_idle | 6 | 0.000 | 0.000 | 0.000 | 6 | 0.000 | 0.000 | 6 | 0.749 | 1.141 | -0.749 |
| baseline | single | 15 | 0.000 | 0.000 | 0.000 | 15 | 0.000 | 0.000 | 15 | 0.386 | 1.141 | -0.381 |
| baseline | sums | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | hypothetical | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | zero | 3 | 0.000 | 0.000 | 0.000 | 3 | 0.000 | 0.000 | 3 | 0.357 | 0.357 | -0.357 |

## Errors of the predicted maximum, of the predicted rise at the horizon end and of the memory level, TEST

Signed errors are prediction minus actual; the error of a rise equals the error of the temperature (same start). MAE, worst case, bias in C (memory in points).

| model | stratum | n | MAE max | worst max | bias max | n end | MAE end | bias end | n mem | MAE mem | worst mem | bias mem |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hold_last | all | 30 | 5.057 | 12.912 | -5.057 | 30 | 4.770 | -4.663 | 30 | 6.584 | 19.250 | -6.580 |
| hold_last | H=60 | 10 | 3.981 | 8.608 | -3.981 | 10 | 3.927 | -3.927 | 10 | 6.526 | 17.880 | -6.522 |
| hold_last | H=120 | 10 | 4.950 | 10.760 | -4.950 | 10 | 4.788 | -4.681 | 10 | 6.530 | 17.880 | -6.526 |
| hold_last | H=300 | 10 | 6.241 | 12.912 | -6.241 | 10 | 5.595 | -5.380 | 10 | 6.696 | 19.250 | -6.692 |
| hold_last | near_idle | 12 | 0.807 | 3.228 | -0.807 | 12 | 0.493 | -0.224 | 12 | 8.996 | 19.250 | -8.986 |
| hold_last | single | 24 | 6.232 | 12.912 | -6.232 | 24 | 5.873 | -5.873 | 24 | 8.219 | 19.250 | -8.219 |
| hold_last | sums | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| hold_last | hypothetical | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| hold_last | zero | 6 | 0.359 | 0.538 | -0.359 | 6 | 0.359 | 0.179 | 6 | 0.043 | 0.098 | -0.022 |
| v0 | all | 30 | 2.852 | 4.765 | 2.357 | 30 | 3.069 | 2.752 | 30 | 0.386 | 2.174 | -0.183 |
| v0 | H=60 | 10 | 3.189 | 4.539 | 3.189 | 10 | 3.243 | 3.243 | 10 | 0.335 | 0.804 | -0.125 |
| v0 | H=120 | 10 | 2.895 | 4.765 | 2.578 | 10 | 3.059 | 2.847 | 10 | 0.339 | 0.804 | -0.129 |
| v0 | H=300 | 10 | 2.474 | 4.238 | 1.305 | 10 | 2.904 | 2.166 | 10 | 0.483 | 2.174 | -0.295 |
| v0 | near_idle | 12 | 4.081 | 4.765 | 4.081 | 12 | 4.664 | 4.664 | 12 | 0.458 | 2.174 | -0.447 |
| v0 | single | 24 | 2.517 | 4.765 | 1.898 | 24 | 2.653 | 2.257 | 24 | 0.472 | 2.174 | -0.223 |
| v0 | sums | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| v0 | hypothetical | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| v0 | zero | 6 | 4.195 | 4.623 | 4.195 | 6 | 4.733 | 4.733 | 6 | 0.043 | 0.098 | -0.022 |
| v1 | all | 30 | 2.189 | 3.627 | 1.536 | 30 | 2.404 | 1.930 | 30 | 0.386 | 2.174 | -0.183 |
| v1 | H=60 | 10 | 1.732 | 2.650 | 1.040 | 10 | 1.786 | 1.093 | 10 | 0.335 | 0.804 | -0.125 |
| v1 | H=120 | 10 | 2.391 | 3.626 | 1.918 | 10 | 2.553 | 2.187 | 10 | 0.339 | 0.804 | -0.129 |
| v1 | H=300 | 10 | 2.444 | 3.627 | 1.649 | 10 | 2.875 | 2.509 | 10 | 0.483 | 2.174 | -0.295 |
| v1 | near_idle | 12 | 2.814 | 3.627 | 2.814 | 12 | 3.396 | 3.396 | 12 | 0.458 | 2.174 | -0.447 |
| v1 | single | 24 | 1.998 | 3.627 | 1.181 | 24 | 2.132 | 1.539 | 24 | 0.472 | 2.174 | -0.223 |
| v1 | sums | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| v1 | hypothetical | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| v1 | zero | 6 | 2.955 | 3.453 | 2.955 | 6 | 3.493 | 3.493 | 6 | 0.043 | 0.098 | -0.022 |
| baseline | all | 30 | 1.076 | 3.766 | 0.072 | 30 | 0.968 | -0.143 | 30 | 0.386 | 2.174 | -0.183 |
| baseline | H=60 | 10 | 0.861 | 1.614 | 0.646 | 10 | 0.807 | 0.377 | 10 | 0.335 | 0.804 | -0.125 |
| baseline | H=120 | 10 | 0.968 | 2.152 | 0.000 | 10 | 0.915 | -0.269 | 10 | 0.339 | 0.804 | -0.129 |
| baseline | H=300 | 10 | 1.399 | 3.766 | -0.430 | 10 | 1.184 | -0.538 | 10 | 0.483 | 2.174 | -0.295 |
| baseline | near_idle | 12 | 0.628 | 2.690 | -0.269 | 12 | 0.762 | -0.583 | 12 | 0.458 | 2.174 | -0.447 |
| baseline | single | 24 | 1.300 | 3.766 | 0.045 | 24 | 1.076 | -0.134 | 24 | 0.472 | 2.174 | -0.223 |
| baseline | sums | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | hypothetical | 0 | - | - | - | 0 | - | - | 0 | - | - | - |
| baseline | zero | 6 | 0.179 | 0.538 | 0.179 | 6 | 0.538 | -0.179 | 6 | 0.043 | 0.098 | -0.022 |

## xz (A2) against the hash loop (A4)

DEV (one run each; descriptive only). Rises are at the horizon end, `E - T0`.

| H s | actual A2 | actual A4 | actual difference | v0 predicted difference | v1 predicted difference |
|---|---|---|---|---|---|
| 60 | 5.918 | 8.070 | 2.152 | 0.495 | 0.325 |
| 120 | 5.918 | 8.608 | 2.690 | 0.520 | 0.445 |
| 300 | 6.994 | 8.608 | 1.614 | 0.521 | 0.511 |

TEST at H = 300 s: A2 n=2 mean 6.725; A4 n=2 mean 11.298; controls n=2 drift 1.076; twice the larger replicate range 4.304; programs differ: yes. the project's rule of thumb (a rule we chose, not a statistical test): the difference of the mean rises exceeds twice the larger replicate range and the largest absolute control rise
- T02 (A2): 6.994
- T08 (A2): 6.456
- T04 (A4): 10.222
- T06 (A4): 12.374
- T05 (control): -1.076
- T10 (control): 0.000

## S1: the ask tool's own state rule on the Monday application rows (descriptive, no criterion)

| row | H s | cpu now | mem now | v0 cpu future | v0 mem future | v0 e_max | v1 cpu future | v1 e_max |
|---|---|---|---|---|---|---|---|---|
| MON1 | 60 | 0.17 | 23.65 | 27.60 | 28.39 | -0.043 | 27.60 | -1.836 |
| MON1 | 120 | 0.17 | 23.65 | 27.60 | 28.39 | -0.746 | 27.60 | -0.817 |
| MON1 | 300 | 0.17 | 23.65 | 27.60 | 28.39 | -2.879 | 27.60 | -1.810 |
| MON2 | 60 | 0.08 | 23.57 | 25.21 | 34.02 | -1.349 | 25.21 | -2.264 |
| MON2 | 120 | 0.08 | 23.57 | 25.21 | 34.02 | -1.660 | 25.21 | -1.458 |
| MON2 | 300 | 0.08 | 23.57 | 25.21 | 34.02 | -3.262 | 25.21 | -2.328 |
| MON3 | 60 | 0.25 | 23.90 | 1.14 | 40.98 | -0.538 | 1.14 | -0.538 |
| MON3 | 120 | 0.25 | 23.90 | 1.14 | 40.98 | -0.538 | 1.14 | -0.538 |
| MON3 | 300 | 0.25 | 23.90 | 1.14 | 40.98 | -0.538 | 1.14 | -0.538 |
| MON4 | 60 | 0.25 | 23.22 | 25.28 | 22.94 | -3.518 | 25.28 | -4.605 |
| MON4 | 120 | 0.25 | 23.22 | 25.28 | 22.94 | -3.265 | 25.28 | -3.132 |
| MON4 | 300 | 0.25 | 23.22 | 25.28 | 22.94 | -3.789 | 25.28 | -2.855 |
| MON5 | 60 | 0.25 | 23.09 | 100.00 | 22.80 | -2.140 | 100.00 | -2.565 |
| MON5 | 120 | 0.25 | 23.09 | 100.00 | 22.80 | -4.213 | 100.00 | -0.855 |
| MON5 | 300 | 0.25 | 23.09 | 100.00 | 22.80 | -7.947 | 100.00 | -2.188 |
| MON6 | 60 | 0.17 | 22.94 | 52.73 | 38.13 | 0.181 | 52.73 | -0.823 |
| MON6 | 120 | 0.17 | 22.94 | 52.73 | 38.13 | 0.054 | 52.73 | 1.305 |
| MON6 | 300 | 0.17 | 22.94 | 52.73 | 38.13 | -2.077 | 52.73 | 0.627 |
| MON7 | 60 | 40.07 | 23.07 | 93.53 | 55.33 | 4.189 | 93.53 | 5.879 |
| MON7 | 120 | 40.07 | 23.07 | 93.53 | 55.33 | 4.451 | 93.53 | 8.437 |
| MON7 | 300 | 40.07 | 23.07 | 93.53 | 55.33 | 3.389 | 93.53 | 8.776 |
| MON8 | 60 | 53.93 | 54.74 | 100.00 | 86.73 | -1.200 | 100.00 | 0.941 |
| MON8 | 120 | 53.93 | 54.74 | 100.00 | 86.73 | -2.041 | 100.00 | 2.389 |
| MON8 | 300 | 53.93 | 54.74 | 100.00 | 86.73 | -4.719 | 100.00 | 1.094 |

## Every point

| point | role | names or points | T0 C | age s | actual max C | actual end C | memory level | cpu bg | mem bg | hold-last e_max | v0 e_max | v1 e_max | baseline e_max | status v0 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| MON0/H60 | DEV | points [0.0, 0.0] | 49.388 | 0.0 | 49.926 | 49.388 | 23.94 | 0.20 | 23.58 | -0.538 | 2.776 | 1.242 | 0.000 | ok |
| MON0/H120 | DEV | points [0.0, 0.0] | 49.388 | 0.0 | 49.926 | 48.312 | 23.94 | 0.20 | 23.58 | -0.538 | 2.941 | 1.897 | 0.000 | ok |
| MON0/H300 | DEV | points [0.0, 0.0] | 49.388 | 0.0 | 49.926 | 49.388 | 23.94 | 0.20 | 23.58 | -0.538 | 2.949 | 2.259 | 0.000 | ok |
| MON1/H60 | DEV | ffmpeg | 49.388 | 0.0 | 56.920 | 56.920 | 28.81 | 0.20 | 23.58 | -7.532 | -0.039 | -1.832 | 0.000 | ok |
| MON1/H120 | DEV | ffmpeg | 49.388 | 0.0 | 57.996 | 57.996 | 28.81 | 0.20 | 23.58 | -8.608 | -0.742 | -0.811 | 0.000 | ok |
| MON1/H300 | DEV | ffmpeg | 49.388 | 0.0 | 60.148 | 59.072 | 28.81 | 0.20 | 23.58 | -10.760 | -2.874 | -1.803 | 0.000 | ok |
| MON2/H60 | DEV | xz | 52.078 | 1.2 | 57.996 | 57.996 | 34.01 | 0.20 | 23.58 | -5.918 | -1.331 | -2.247 | 0.000 | ok |
| MON2/H120 | DEV | xz | 52.078 | 1.2 | 58.534 | 57.996 | 34.03 | 0.20 | 23.58 | -6.456 | -1.641 | -1.434 | 0.000 | ok |
| MON2/H300 | DEV | xz | 52.078 | 1.2 | 60.148 | 59.072 | 34.08 | 0.20 | 23.58 | -8.070 | -3.243 | -2.301 | 0.000 | ok |
| MON3/H60 | DEV | memory holder | 53.692 | 1.4 | 54.230 | 53.692 | 41.80 | 0.20 | 23.58 | -0.538 | -0.538 | -0.538 | 0.000 | ok |
| MON3/H120 | DEV | memory holder | 53.692 | 1.4 | 54.230 | 53.692 | 41.80 | 0.20 | 23.58 | -0.538 | -0.538 | -0.538 | 0.000 | ok |
| MON3/H300 | DEV | memory holder | 53.692 | 1.4 | 54.230 | 52.616 | 41.80 | 0.20 | 23.58 | -0.538 | -0.538 | -0.538 | 0.000 | ok |
| MON4/H60 | DEV | hash loop | 51.540 | 1.5 | 60.148 | 59.610 | 23.53 | 0.20 | 23.58 | -8.608 | -3.526 | -4.612 | 0.000 | ok |
| MON4/H120 | DEV | hash loop | 51.540 | 1.5 | 60.148 | 60.148 | 23.59 | 0.20 | 23.58 | -8.608 | -3.273 | -3.141 | 0.000 | ok |
| MON4/H300 | DEV | hash loop | 51.540 | 1.5 | 60.686 | 60.148 | 23.59 | 0.20 | 23.58 | -9.146 | -3.797 | -2.866 | 0.000 | ok |
| MON5/H60 | DEV | 4-core busy loop | 55.844 | 2.8 | 70.370 | 70.370 | 23.29 | 0.20 | 23.58 | -14.526 | -2.140 | -2.565 | 0.000 | ok |
| MON5/H120 | DEV | 4-core busy loop | 55.844 | 2.8 | 73.060 | 73.060 | 23.29 | 0.20 | 23.58 | -17.216 | -4.213 | -0.855 | 0.000 | ok |
| MON5/H300 | DEV | 4-core busy loop | 55.844 | 2.8 | 76.826 | 76.826 | 23.31 | 0.20 | 23.58 | -20.982 | -7.947 | -2.188 | 0.000 | ok |
| MON6/H60 | DEV | ffmpeg+xz | 52.616 | 1.6 | 60.686 | 60.686 | 37.55 | 0.20 | 23.58 | -8.070 | 0.185 | -0.819 | - | ok |
| MON6/H120 | DEV | ffmpeg+xz | 52.616 | 1.6 | 61.224 | 61.224 | 37.55 | 0.20 | 23.58 | -8.608 | 0.058 | 1.310 | - | ok |
| MON6/H300 | DEV | ffmpeg+xz | 52.616 | 1.6 | 63.376 | 62.300 | 37.55 | 0.20 | 23.58 | -10.760 | -2.072 | 0.634 | - | ok |
| MON7/H60 | DEV | ffmpeg+xz+memory holder | 62.300 | 0.0 | 63.376 | 62.838 | 54.78 | 0.20 | 23.58 | -1.076 | -1.076 | 0.181 | - | ok |
| MON7/H120 | DEV | ffmpeg+xz+memory holder | 62.300 | 0.0 | 63.376 | 63.376 | 54.78 | 0.20 | 23.58 | -1.076 | -1.076 | 0.644 | - | ok |
| MON7/H300 | DEV | ffmpeg+xz+memory holder | 62.300 | 0.0 | 64.452 | 63.914 | 54.78 | 0.20 | 23.58 | -2.152 | -2.152 | -0.177 | - | ok |
| MON8/H60 | DEV | ffmpeg+xz+memory holder+hash loop | 63.914 | 1.6 | 69.832 | 69.294 | 55.45 | 0.20 | 23.58 | -5.918 | -4.448 | -2.105 | - | ok |
| MON8/H120 | DEV | ffmpeg+xz+memory holder+hash loop | 63.914 | 1.6 | 70.908 | 70.908 | 55.45 | 0.20 | 23.58 | -6.994 | -5.451 | -1.778 | - | ok |
| MON8/H300 | DEV | ffmpeg+xz+memory holder+hash loop | 63.914 | 1.6 | 73.598 | 70.908 | 55.45 | 0.20 | 23.58 | -9.684 | -8.137 | -3.692 | - | ok |
| RUN1/H30 | DEV | points [25.0, 0.0] | 48.312 | 1.3 | 51.540 | 50.464 | 22.19 | 0.35 | 22.17 | -3.228 | 3.450 | 0.540 | - | ok |
| RUN1/H60 | DEV | points [25.0, 0.0] | 48.312 | 1.3 | 51.540 | 51.540 | 22.19 | 0.35 | 22.17 | -3.228 | 4.940 | 2.826 | - | ok |
| RUN1/H90 | DEV | points [25.0, 0.0] | 48.312 | 1.3 | 52.078 | 51.540 | 22.19 | 0.35 | 22.17 | -3.766 | 4.734 | 3.674 | - | ok |
| RUN2/H30 | DEV | points [50.0, 0.0] | 49.388 | 1.3 | 58.534 | 58.534 | 22.21 | 0.35 | 22.17 | -9.146 | -0.190 | -3.577 | - | ok |
| RUN2/H60 | DEV | points [50.0, 0.0] | 49.388 | 1.3 | 59.610 | 59.072 | 22.21 | 0.35 | 22.17 | -10.222 | 0.733 | -1.276 | - | ok |
| RUN2/H90 | DEV | points [50.0, 0.0] | 49.388 | 1.3 | 60.148 | 59.072 | 22.26 | 0.35 | 22.17 | -10.760 | 0.641 | 0.235 | - | ok |
| RUN3/H30 | DEV | points [75.0, 0.0] | 53.154 | 1.3 | 62.300 | 62.300 | 22.25 | 0.35 | 22.17 | -9.146 | -0.001 | -2.835 | - | ok |
| RUN3/H60 | DEV | points [75.0, 0.0] | 53.154 | 1.3 | 63.376 | 63.376 | 22.28 | 0.35 | 22.17 | -10.222 | 0.964 | -0.084 | - | ok |
| RUN3/H90 | DEV | points [75.0, 0.0] | 53.154 | 1.3 | 64.452 | 64.452 | 22.28 | 0.35 | 22.17 | -11.298 | 0.343 | 1.162 | - | ok |
| RUN4/H30 | DEV | points [100.0, 0.0] | 54.768 | 1.4 | 67.142 | 67.142 | 22.24 | 0.35 | 22.17 | -12.374 | -1.412 | -4.506 | - | ok |
| RUN4/H60 | DEV | points [100.0, 0.0] | 54.768 | 1.4 | 68.756 | 68.756 | 22.24 | 0.35 | 22.17 | -13.988 | -0.580 | -1.347 | - | ok |
| RUN4/H90 | DEV | points [100.0, 0.0] | 54.768 | 1.4 | 69.832 | 69.832 | 22.24 | 0.35 | 22.17 | -15.064 | -1.110 | 0.471 | - | ok |
| RUN5/H30 | DEV | points [25.0, 0.0] | 51.540 | 2.8 | 53.154 | 53.154 | 22.38 | 0.35 | 22.17 | -1.614 | 2.556 | 0.884 | - | ok |
| RUN5/H60 | DEV | points [25.0, 0.0] | 51.540 | 2.8 | 53.692 | 52.616 | 22.38 | 0.35 | 22.17 | -2.152 | 2.948 | 1.861 | - | ok |
| RUN5/H90 | DEV | points [25.0, 0.0] | 51.540 | 2.8 | 53.692 | 53.692 | 22.38 | 0.35 | 22.17 | -2.152 | 3.156 | 2.781 | - | ok |
| RUN6/H30 | DEV | points [50.0, 0.0] | 51.540 | 2.8 | 60.148 | 59.072 | 22.37 | 0.35 | 22.17 | -8.608 | -1.324 | -3.886 | - | ok |
| RUN6/H60 | DEV | points [50.0, 0.0] | 51.540 | 2.8 | 60.148 | 59.610 | 22.37 | 0.35 | 22.17 | -8.608 | 0.302 | -1.022 | - | ok |
| RUN6/H90 | DEV | points [50.0, 0.0] | 51.540 | 2.8 | 60.686 | 60.148 | 22.37 | 0.35 | 22.17 | -9.146 | 0.126 | 0.177 | - | ok |
| RUN7/H30 | DEV | points [75.0, 0.0] | 53.692 | 2.9 | 62.300 | 62.300 | 22.34 | 0.35 | 22.17 | -8.608 | 0.119 | -2.509 | - | ok |
| RUN7/H60 | DEV | points [75.0, 0.0] | 53.692 | 2.9 | 63.914 | 63.914 | 22.37 | 0.35 | 22.17 | -10.222 | 0.452 | -0.424 | - | ok |
| RUN7/H90 | DEV | points [75.0, 0.0] | 53.692 | 2.9 | 64.990 | 64.452 | 22.40 | 0.35 | 22.17 | -11.298 | -0.189 | 0.744 | - | ok |
| RUN8/H30 | DEV | points [100.0, 0.0] | 56.382 | 2.9 | 67.142 | 67.680 | 22.35 | 0.35 | 22.17 | -10.760 | -1.052 | -3.527 | - | ok |
| RUN8/H60 | DEV | points [100.0, 0.0] | 56.382 | 2.9 | 69.832 | 68.756 | 22.35 | 0.35 | 22.17 | -13.450 | -1.575 | -1.829 | - | ok |
| RUN8/H90 | DEV | points [100.0, 0.0] | 56.382 | 2.9 | 70.908 | 70.908 | 22.35 | 0.35 | 22.17 | -14.526 | -2.168 | -0.244 | - | ok |
| RUN9/H30 | DEV | points [0.0, 11.049199148866377] | 57.996 | 1.4 | 58.534 | 56.382 | 33.51 | 0.35 | 22.17 | -0.538 | -0.538 | -0.538 | - | ok |
| RUN9/H60 | DEV | points [0.0, 11.049199148866377] | 57.996 | 1.4 | 58.534 | 54.230 | 33.51 | 0.35 | 22.17 | -0.538 | -0.538 | -0.538 | - | ok |
| RUN9/H90 | DEV | points [0.0, 11.049199148866377] | 57.996 | 1.4 | 58.534 | 53.692 | 33.51 | 0.35 | 22.17 | -0.538 | -0.538 | -0.538 | - | ok |
| RUN10/H30 | DEV | points [0.0, 22.098398297732754] | 52.616 | 1.7 | 53.692 | 53.154 | 45.17 | 0.35 | 22.17 | -1.076 | -0.856 | -1.076 | - | ok |
| RUN10/H60 | DEV | points [0.0, 22.098398297732754] | 52.616 | 1.7 | 53.692 | 52.616 | 45.17 | 0.35 | 22.17 | -1.076 | -0.807 | -1.076 | - | ok |
| RUN10/H90 | DEV | points [0.0, 22.098398297732754] | 52.616 | 1.7 | 53.692 | 52.078 | 45.17 | 0.35 | 22.17 | -1.076 | -0.796 | -1.076 | - | ok |
| RUN11/H30 | DEV | points [0.0, 33.147597446599136] | 51.540 | 2.1 | 52.078 | 51.540 | 56.70 | 0.35 | 22.17 | -0.538 | 0.518 | -0.264 | - | ok |
| RUN11/H60 | DEV | points [0.0, 33.147597446599136] | 51.540 | 2.1 | 52.078 | 51.540 | 56.70 | 0.35 | 22.17 | -0.538 | 0.753 | -0.097 | - | ok |
| RUN11/H90 | DEV | points [0.0, 33.147597446599136] | 51.540 | 2.1 | 52.078 | 51.002 | 56.70 | 0.35 | 22.17 | -0.538 | 0.806 | 0.004 | - | ok |
| RUN12/H30 | DEV | points [0.0, 11.049199148866377] | 59.072 | 2.9 | 59.072 | 56.382 | 33.64 | 0.35 | 22.17 | 0.000 | 0.000 | 0.000 | - | ok |
| RUN12/H60 | DEV | points [0.0, 11.049199148866377] | 59.072 | 2.9 | 59.072 | 55.844 | 33.64 | 0.35 | 22.17 | 0.000 | 0.000 | 0.000 | - | ok |
| RUN12/H90 | DEV | points [0.0, 11.049199148866377] | 59.072 | 2.9 | 59.072 | 54.768 | 33.64 | 0.35 | 22.17 | 0.000 | 0.000 | 0.000 | - | ok |
| RUN13/H30 | DEV | points [0.0, 22.098398297732754] | 53.692 | 0.2 | 55.306 | 53.692 | 44.63 | 0.35 | 22.17 | -1.614 | -1.614 | -1.614 | - | ok |
| RUN13/H60 | DEV | points [0.0, 22.098398297732754] | 53.692 | 0.2 | 55.306 | 52.616 | 44.63 | 0.35 | 22.17 | -1.614 | -1.614 | -1.614 | - | ok |
| RUN13/H90 | DEV | points [0.0, 22.098398297732754] | 53.692 | 0.2 | 55.306 | 52.616 | 44.63 | 0.35 | 22.17 | -1.614 | -1.614 | -1.614 | - | ok |
| RUN14/H30 | DEV | points [0.0, 33.147597446599136] | 52.616 | 0.6 | 53.154 | 52.078 | 56.60 | 0.35 | 22.17 | -0.538 | -0.318 | -0.538 | - | ok |
| RUN14/H60 | DEV | points [0.0, 33.147597446599136] | 52.616 | 0.6 | 53.154 | 52.078 | 56.60 | 0.35 | 22.17 | -0.538 | -0.269 | -0.538 | - | ok |
| RUN14/H90 | DEV | points [0.0, 33.147597446599136] | 52.616 | 0.6 | 53.154 | 51.540 | 56.60 | 0.35 | 22.17 | -0.538 | -0.258 | -0.538 | - | ok |
| UNK1/H300 | DEV | browser | 49.388 | 0.0 | - | - | - | 0.20 | 23.58 | - | - | - | - | no_profile |
| UNK2/H300 | DEV | word processor | 49.388 | 0.0 | - | - | - | 0.20 | 23.58 | - | - | - | - | no_profile |
| UNK3/H300 | DEV | grafana | 49.388 | 0.0 | - | - | - | 0.20 | 23.58 | - | - | - | - | no_profile |
| T01/H60 | TEST | A1 | 47.774 | 0.1 | 53.692 | 53.692 | 25.58 | 1.81 | 21.52 | -5.918 | 3.355 | 1.033 | 1.614 | ok |
| T01/H120 | TEST | A1 | 47.774 | 0.1 | 55.306 | 54.768 | 25.58 | 1.81 | 21.52 | -7.532 | 2.202 | 1.976 | 1.076 | ok |
| T01/H300 | TEST | A1 | 47.774 | 0.1 | 57.458 | 56.920 | 25.59 | 1.81 | 21.52 | -9.684 | 0.075 | 1.238 | 1.076 | ok |
| T02/H60 | TEST | A2 | 47.774 | 0.3 | 52.616 | 52.616 | 32.39 | 0.66 | 21.79 | -4.842 | 3.905 | 1.616 | 1.076 | ok |
| T02/H120 | TEST | A2 | 47.774 | 0.3 | 53.692 | 53.692 | 32.39 | 0.66 | 21.79 | -5.918 | 3.264 | 2.915 | 0.538 | ok |
| T02/H300 | TEST | A2 | 47.774 | 0.3 | 55.306 | 54.768 | 32.43 | 0.66 | 21.79 | -7.532 | 1.673 | 2.615 | 0.538 | ok |
| T03/H60 | TEST | A3 | 48.312 | 1.3 | 48.312 | 48.312 | 39.39 | 0.64 | 21.83 | 0.000 | 4.539 | 2.650 | 0.538 | ok |
| T03/H120 | TEST | A3 | 48.312 | 1.3 | 48.312 | 48.312 | 39.39 | 0.64 | 21.83 | 0.000 | 4.765 | 3.626 | 0.538 | ok |
| T03/H300 | TEST | A3 | 48.312 | 1.3 | 48.850 | 48.312 | 39.39 | 0.64 | 21.83 | -0.538 | 4.238 | 3.627 | -0.000 | ok |
| T04/H60 | TEST | A4 | 47.774 | 2.3 | 55.844 | 55.844 | 21.74 | 0.65 | 21.69 | -8.070 | 0.659 | -1.629 | 0.538 | ok |
| T04/H120 | TEST | A4 | 47.774 | 2.3 | 57.458 | 56.920 | 21.74 | 0.65 | 21.69 | -9.684 | -0.521 | -0.874 | -1.076 | ok |
| T04/H300 | TEST | A4 | 47.774 | 2.3 | 59.610 | 57.996 | 21.74 | 0.65 | 21.69 | -11.836 | -2.650 | -1.716 | -2.690 | ok |
| T05/H60 | TEST | points [0.0, 0.0] | 48.312 | 2.4 | 48.312 | 48.312 | 21.76 | 0.65 | 21.78 | 0.000 | 4.404 | 2.524 | 0.538 | ok |
| T05/H120 | TEST | points [0.0, 0.0] | 48.312 | 2.4 | 48.312 | 47.774 | 21.76 | 0.65 | 21.78 | 0.000 | 4.623 | 3.453 | 0.538 | ok |
| T05/H300 | TEST | points [0.0, 0.0] | 48.312 | 2.4 | 48.850 | 47.236 | 21.76 | 0.65 | 21.78 | -0.538 | 4.097 | 3.428 | 0.000 | ok |
| T06/H60 | TEST | A4 | 47.236 | 0.1 | 55.844 | 55.844 | 21.88 | 0.62 | 21.66 | -8.608 | 0.627 | -1.831 | 0.000 | ok |
| T06/H120 | TEST | A4 | 47.236 | 0.1 | 57.996 | 57.996 | 21.90 | 0.62 | 21.66 | -10.760 | -1.065 | -1.490 | -2.152 | ok |
| T06/H300 | TEST | A4 | 47.236 | 0.1 | 60.148 | 59.610 | 22.00 | 0.62 | 21.66 | -12.912 | -3.193 | -2.264 | -3.766 | ok |
| T07/H60 | TEST | A3 | 47.236 | 0.2 | 48.850 | 48.312 | 39.50 | 0.65 | 21.62 | -1.614 | 3.948 | 1.718 | -1.076 | ok |
| T07/H120 | TEST | A3 | 47.236 | 0.2 | 49.388 | 48.850 | 39.50 | 0.65 | 21.62 | -2.152 | 3.687 | 2.406 | -1.614 | ok |
| T07/H300 | TEST | A3 | 47.236 | 0.2 | 50.464 | 48.312 | 40.87 | 0.65 | 21.62 | -3.228 | 2.626 | 2.008 | -2.690 | ok |
| T08/H60 | TEST | A2 | 48.312 | 2.4 | 52.616 | 52.616 | 32.40 | 0.62 | 22.02 | -4.304 | 3.925 | 1.808 | 1.614 | ok |
| T08/H120 | TEST | A2 | 48.312 | 2.4 | 54.230 | 53.692 | 32.40 | 0.62 | 22.02 | -5.918 | 2.721 | 2.442 | 0.538 | ok |
| T08/H300 | TEST | A2 | 48.312 | 2.4 | 55.306 | 54.768 | 32.46 | 0.62 | 22.02 | -6.994 | 1.667 | 2.609 | 1.076 | ok |
| T09/H60 | TEST | A1 | 48.312 | 2.6 | 54.230 | 54.230 | 26.32 | 0.63 | 21.87 | -5.918 | 2.663 | 0.523 | 1.614 | ok |
| T09/H120 | TEST | A1 | 48.312 | 2.6 | 55.306 | 55.844 | 26.32 | 0.63 | 21.87 | -6.994 | 2.014 | 1.817 | 1.614 | ok |
| T09/H300 | TEST | A1 | 48.312 | 2.6 | 56.920 | 56.920 | 26.36 | 0.63 | 21.87 | -8.608 | 0.422 | 1.513 | 2.152 | ok |
| T10/H60 | TEST | points [0.0, 0.0] | 48.312 | 0.8 | 48.850 | 48.850 | 22.11 | 0.64 | 22.07 | -0.538 | 3.865 | 1.985 | 0.000 | ok |
| T10/H120 | TEST | points [0.0, 0.0] | 48.312 | 0.8 | 48.850 | 48.312 | 22.13 | 0.64 | 22.07 | -0.538 | 4.084 | 2.913 | 0.000 | ok |
| T10/H300 | TEST | points [0.0, 0.0] | 48.312 | 0.8 | 48.850 | 48.312 | 22.17 | 0.64 | 22.07 | -0.538 | 4.095 | 3.426 | 0.000 | ok |

## Every cell

| point | limit C | category | decision | hold-last | v0 | v1 | baseline |
|---|---|---|---|---|---|---|---|
| MON0/H60 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| MON0/H60 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| MON0/H120 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| MON0/H300 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON0/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 60.0 | borderline | no | - | - | - | - |
| MON1/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON1/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 52.0 | trivial | no | - | - | - | - |
| MON2/H60 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 52.0 | trivial | no | - | - | - | - |
| MON2/H120 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H300 | 52.0 | trivial | no | - | - | - | - |
| MON2/H300 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON2/H300 | 60.0 | borderline | no | - | - | - | - |
| MON2/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON2/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 52.0 | trivial | no | - | - | - | - |
| MON3/H60 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 52.0 | trivial | no | - | - | - | - |
| MON3/H120 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 52.0 | trivial | no | - | - | - | - |
| MON3/H300 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON3/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 60.0 | borderline | no | - | - | - | - |
| MON4/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 60.0 | borderline | no | - | - | - | - |
| MON4/H120 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 60.0 | EXCEEDS | yes | MISS | MISS | MISS | CORRECT |
| MON4/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON4/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON5/H60 | 52.0 | trivial | no | - | - | - | - |
| MON5/H60 | 55.0 | trivial | no | - | - | - | - |
| MON5/H60 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H60 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H60 | 70.0 | borderline | no | - | - | - | - |
| MON5/H60 | 75.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| MON5/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| MON5/H120 | 52.0 | trivial | no | - | - | - | - |
| MON5/H120 | 55.0 | trivial | no | - | - | - | - |
| MON5/H120 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H120 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H120 | 70.0 | EXCEEDS | yes | MISS | CANNOT TELL (longer than any hold seen at this load) | CORRECT | CORRECT |
| MON5/H120 | 75.0 | STAYS BELOW | yes | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | CORRECT |
| MON5/H120 | 80.0 | STAYS BELOW | no | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | CORRECT |
| MON5/H300 | 52.0 | trivial | no | - | - | - | - |
| MON5/H300 | 55.0 | trivial | no | - | - | - | - |
| MON5/H300 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H300 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| MON5/H300 | 70.0 | EXCEEDS | no | MISS | CANNOT TELL (longer than any hold seen at this load) | CORRECT | CORRECT |
| MON5/H300 | 75.0 | EXCEEDS | yes | MISS | CANNOT TELL (longer than any hold seen at this load) | MISS | CORRECT |
| MON5/H300 | 80.0 | STAYS BELOW | yes | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | CORRECT |
| MON6/H60 | 52.0 | trivial | no | - | - | - | - |
| MON6/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| MON6/H60 | 60.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| MON6/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 52.0 | trivial | no | - | - | - | - |
| MON6/H120 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 52.0 | trivial | no | - | - | - | - |
| MON6/H300 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON6/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H60 | 52.0 | trivial | no | - | - | - | - |
| MON7/H60 | 55.0 | trivial | no | - | - | - | - |
| MON7/H60 | 60.0 | trivial | no | - | - | - | - |
| MON7/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H120 | 52.0 | trivial | no | - | - | - | - |
| MON7/H120 | 55.0 | trivial | no | - | - | - | - |
| MON7/H120 | 60.0 | trivial | no | - | - | - | - |
| MON7/H120 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H300 | 52.0 | trivial | no | - | - | - | - |
| MON7/H300 | 55.0 | trivial | no | - | - | - | - |
| MON7/H300 | 60.0 | trivial | no | - | - | - | - |
| MON7/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON7/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON8/H60 | 52.0 | trivial | no | - | - | - | - |
| MON8/H60 | 55.0 | trivial | no | - | - | - | - |
| MON8/H60 | 60.0 | trivial | no | - | - | - | - |
| MON8/H60 | 65.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| MON8/H60 | 70.0 | borderline | no | - | - | - | - |
| MON8/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON8/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| MON8/H120 | 52.0 | trivial | no | - | - | - | - |
| MON8/H120 | 55.0 | trivial | no | - | - | - | - |
| MON8/H120 | 60.0 | trivial | no | - | - | - | - |
| MON8/H120 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| MON8/H120 | 70.0 | EXCEEDS | yes | MISS | CANNOT TELL (longer than any hold seen at this load) | MISS | NO BASELINE |
| MON8/H120 | 75.0 | STAYS BELOW | yes | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | NO BASELINE |
| MON8/H120 | 80.0 | STAYS BELOW | no | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | NO BASELINE |
| MON8/H300 | 52.0 | trivial | no | - | - | - | - |
| MON8/H300 | 55.0 | trivial | no | - | - | - | - |
| MON8/H300 | 60.0 | trivial | no | - | - | - | - |
| MON8/H300 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| MON8/H300 | 70.0 | EXCEEDS | yes | MISS | CANNOT TELL (longer than any hold seen at this load) | MISS | NO BASELINE |
| MON8/H300 | 75.0 | STAYS BELOW | yes | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | NO BASELINE |
| MON8/H300 | 80.0 | STAYS BELOW | no | CORRECT | CANNOT TELL (longer than any hold seen at this load) | CORRECT | NO BASELINE |
| RUN1/H30 | 52.0 | borderline | no | - | - | - | - |
| RUN1/H30 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H30 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H60 | 52.0 | borderline | no | - | - | - | - |
| RUN1/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | NO BASELINE |
| RUN1/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H90 | 52.0 | borderline | no | - | - | - | - |
| RUN1/H90 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | NO BASELINE |
| RUN1/H90 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN1/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 55.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| RUN2/H30 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 60.0 | borderline | no | - | - | - | - |
| RUN2/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 60.0 | borderline | no | - | - | - | - |
| RUN2/H90 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN2/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN3/H30 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN3/H30 | 60.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| RUN3/H30 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN3/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN3/H90 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN3/H90 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN3/H90 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | FALSE ALARM | NO BASELINE |
| RUN3/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN3/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN4/H30 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H30 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H30 | 65.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| RUN4/H30 | 70.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN4/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 65.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 70.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN4/H90 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H90 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H90 | 65.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN4/H90 | 70.0 | borderline | no | - | - | - | - |
| RUN4/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN4/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | NO BASELINE |
| RUN5/H30 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | NO BASELINE |
| RUN5/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | NO BASELINE |
| RUN5/H90 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN5/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 60.0 | borderline | no | - | - | - | - |
| RUN6/H30 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 60.0 | borderline | no | - | - | - | - |
| RUN6/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN6/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN7/H30 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN7/H30 | 60.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| RUN7/H30 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN7/H60 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN7/H90 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN7/H90 | 60.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN7/H90 | 65.0 | borderline | no | - | - | - | - |
| RUN7/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN7/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN8/H30 | 55.0 | trivial | no | - | - | - | - |
| RUN8/H30 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN8/H30 | 65.0 | EXCEEDS | yes | MISS | CORRECT | MISS | NO BASELINE |
| RUN8/H30 | 70.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN8/H60 | 55.0 | trivial | no | - | - | - | - |
| RUN8/H60 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN8/H60 | 65.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN8/H60 | 70.0 | borderline | no | - | - | - | - |
| RUN8/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN8/H90 | 55.0 | trivial | no | - | - | - | - |
| RUN8/H90 | 60.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN8/H90 | 65.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | NO BASELINE |
| RUN8/H90 | 70.0 | EXCEEDS | yes | MISS | MISS | CORRECT | NO BASELINE |
| RUN8/H90 | 75.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN8/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN9/H30 | 55.0 | trivial | no | - | - | - | - |
| RUN9/H30 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN9/H60 | 55.0 | trivial | no | - | - | - | - |
| RUN9/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN9/H90 | 55.0 | trivial | no | - | - | - | - |
| RUN9/H90 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN9/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN10/H30 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN10/H60 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN10/H90 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN10/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 52.0 | borderline | no | - | - | - | - |
| RUN11/H30 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 52.0 | borderline | no | - | - | - | - |
| RUN11/H60 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 52.0 | borderline | no | - | - | - | - |
| RUN11/H90 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN11/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN12/H30 | 55.0 | trivial | no | - | - | - | - |
| RUN12/H30 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN12/H60 | 55.0 | trivial | no | - | - | - | - |
| RUN12/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN12/H90 | 55.0 | trivial | no | - | - | - | - |
| RUN12/H90 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN12/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN13/H30 | 55.0 | borderline | no | - | - | - | - |
| RUN13/H30 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN13/H60 | 55.0 | borderline | no | - | - | - | - |
| RUN13/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN13/H90 | 55.0 | borderline | no | - | - | - | - |
| RUN13/H90 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN13/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 52.0 | trivial | no | - | - | - | - |
| RUN14/H30 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H30 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 52.0 | trivial | no | - | - | - | - |
| RUN14/H60 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 52.0 | trivial | no | - | - | - | - |
| RUN14/H90 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| RUN14/H90 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | NO BASELINE |
| UNK1/H300 | 75.0 | - | no | NO PROFILE | NO PROFILE | NO PROFILE | NO PROFILE |
| UNK2/H300 | 75.0 | - | no | NO PROFILE | NO PROFILE | NO PROFILE | NO PROFILE |
| UNK3/H300 | 75.0 | - | no | NO PROFILE | NO PROFILE | NO PROFILE | NO PROFILE |
| T01/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T01/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | FALSE ALARM |
| T01/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H120 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T01/H120 | 55.0 | borderline | no | - | - | - | - |
| T01/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H300 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T01/H300 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T01/H300 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T01/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T02/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T02/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H120 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T02/H120 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T02/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H300 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T02/H300 | 55.0 | borderline | no | - | - | - | - |
| T02/H300 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T02/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T03/H60 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T03/H120 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T03/H300 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T03/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T04/H60 | 55.0 | EXCEEDS | yes | MISS | CORRECT | MISS | CORRECT |
| T04/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H120 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T04/H120 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T04/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H300 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T04/H300 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T04/H300 | 60.0 | borderline | no | - | - | - | - |
| T04/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T04/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T05/H60 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T05/H120 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T05/H300 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T05/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T06/H60 | 55.0 | EXCEEDS | yes | MISS | CORRECT | MISS | CORRECT |
| T06/H60 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H120 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T06/H120 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T06/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H300 | 52.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T06/H300 | 55.0 | EXCEEDS | no | MISS | CORRECT | CORRECT | CORRECT |
| T06/H300 | 60.0 | borderline | no | - | - | - | - |
| T06/H300 | 65.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T06/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T07/H60 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T07/H120 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T07/H300 | 55.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T07/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T08/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T08/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H120 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T08/H120 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T08/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H300 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T08/H300 | 55.0 | borderline | no | - | - | - | - |
| T08/H300 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T08/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H60 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T09/H60 | 55.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | FALSE ALARM |
| T09/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H120 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T09/H120 | 55.0 | borderline | no | - | - | - | - |
| T09/H120 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H300 | 52.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T09/H300 | 55.0 | EXCEEDS | yes | MISS | CORRECT | CORRECT | CORRECT |
| T09/H300 | 60.0 | STAYS BELOW | yes | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T09/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T10/H60 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H60 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | CORRECT | CORRECT |
| T10/H120 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H120 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 52.0 | STAYS BELOW | yes | CORRECT | FALSE ALARM | FALSE ALARM | CORRECT |
| T10/H300 | 55.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 60.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 65.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 70.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 75.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |
| T10/H300 | 80.0 | STAYS BELOW | no | CORRECT | CORRECT | CORRECT | CORRECT |

## Excluded and listed

- none

## Provenance

| input | sha256 (LF form) | expected | same |
|---|---|---|---|
| design_note | `c2314bfd7bff46093cee5521d66511fce676ff0dda07226d1a9dbe1522d10e67` | `c2314bfd7bff46093cee5521d66511fce676ff0dda07226d1a9dbe1522d10e67` | yes |
| v0 | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` | `d0e9890dd93e8a3d2a839e17349589bbef30bcc663d4d2534639e54578f200ce` | yes |
| v1 | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` | `fbda9d6900f70b35b11ab4720ae02eaf6f55b13ce82ada4f9dda27a161cfd7bd` | yes |
| profiles | `a4b47055301790e60a44f940d2702c5d96f292ccf6c02df3aa0e3a0d48751a44` | `a4b47055301790e60a44f940d2702c5d96f292ccf6c02df3aa0e3a0d48751a44` | yes |
| ask_coverage | `0edbb940981ce248333f3a9d4dab731e05c5ccd48345d3c40e5083877e0087b3` | `0edbb940981ce248333f3a9d4dab731e05c5ccd48345d3c40e5083877e0087b3` | yes |
| coverage_extra | `96002b8cc17417b5a3bcbf7d4a00bdf015a7841a27a8959b36d71ffbf5a6232a` | `96002b8cc17417b5a3bcbf7d4a00bdf015a7841a27a8959b36d71ffbf5a6232a` | yes |
| query_coverage | `35473f6033947e5fd646fdf476b7202e0fe5a73e32079f5beeef833eb998c1d4` | `35473f6033947e5fd646fdf476b7202e0fe5a73e32079f5beeef833eb998c1d4` | yes |
| ask_tool | `fa08ffd48e480c8e9d522121811a65baa154a049ee83a2e48d7a0420f03bf145` | `fa08ffd48e480c8e9d522121811a65baa154a049ee83a2e48d7a0420f03bf145` | yes |
| query_tool | `7756ca76eb631febdc082ce1b1e7e9b40fe7ca181d249bbb595825d25167b7fd` | `7756ca76eb631febdc082ce1b1e7e9b40fe7ca181d249bbb595825d25167b7fd` | yes |
| analyzer | `e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f` | `e5b86fb0994931387118f10fd1393df6bb7502e8ce42461f2e2e25f6183d5e5f` | yes |
| run1_receiver | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` | `80542581cbc3ff3f621c8df9861c24d6a213cab699f1304fd23da077989e4104` | yes |
| run1_phases | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` | `feaea8fbe9d2805e4b57121eeb40db73ecfb6d09ec8afeb403ca301ae3278386` | yes |
| monday_receiver | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` | `bee5ec9d6a6ffb2f231151473365ead30a95197f8e04c7e721382f03c20ebdc0` | yes |
| monday_phases | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` | `eec7a6aab6343fc5a978f38d59ff893fb0e16fc645f7672a82e99fe12a10dc95` | yes |

TEST inputs (opened after the DEV part; not pinned): logger `thu_logger.jsonl` sha256 `6da284e448cafc9f72de671da4eae698102736a797b2af90b535c831f8bd842d`; events `thu_events.jsonl` sha256 `7019462b3def2584166fd0d0b681a8c73956a6032e1c58ee399c5ea5d756d184`.

Inputs unchanged by the run: yes. Runner sha256 (LF form): `2cfa59cfc59aa3c3d813e4376c980962172c4eadacc7711710fa85bae4f0654a`.
