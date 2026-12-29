# Validation diagnostics

**SYNTHETIC_VALIDATION** · Dataset `6d607724fdcbc55e311fd8c42abfac1764d9982b9b37280104efb723db4ebc7c`

Validation runs from 2024-12-07T12:00:00+00:00 inclusive to 2025-01-04T12:00:00+00:00 exclusive.
TRAIN has 12,397 posts. The first 28 days of TUNING supply 1,111 calibration posts and the last 28 supply 1,116 evaluation posts. FINAL_TEST stays sealed.
This CPU diagnostic fits TF-IDF/SVD topics on TRAIN in a temporary folder. It leaves the published MiniLM artifacts untouched.

## Influencer Intel

History-only CatBoost. Each row compares global CQR to calibration within that group. Fewer than 20 calibration rows use the global correction. Topics are the eight most common in early TUNING. Flags mark coverage outside 75–85%. Small groups can vary sharply.

| Tier or topic | Calibration | Validation | Global | Mondrian | Closer to 80% |
| --- | ---: | ---: | ---: | ---: | --- |
| NANO | 91 | 85 | 85.88% ⚠ | 84.71% | Yes |
| MICRO | 464 | 477 | 77.57% | 76.94% | No |
| MID | 278 | 279 | 69.89% ⚠ | 73.12% ⚠ | Yes |
| MACRO | 0 | 0 | No rows | No rows | Fallback |
| MEGA | 278 | 275 | 78.55% | 79.64% | Yes |
| games / rhythm / cozy | 83 | 69 | 76.81% | 76.81% | No |
| care / plant / pet | 34 | 26 | 69.23% ⚠ | 53.85% ⚠ | No |
| game / streaming / accessibility | 32 | 31 | 80.65% | 77.42% | No |
| bread / making / budget decor | 31 | 30 | 73.33% ⚠ | 63.33% ⚠ | No |
| smart / lighting / watches | 30 | 34 | 91.18% ⚠ | 91.18% ⚠ | No |
| home / workouts / networking | 29 | 30 | 80.00% | 86.67% ⚠ | No |
| coding / workflows | 26 | 16 | 81.25% | 100.00% ⚠ | No |
| routines / sleep / skincare | 26 | 28 | 89.29% ⚠ | 75.00% | Yes |

## Campaign Auditor

48 held-out creator histories per alteration, each paired with its original. Inputs end before FINAL_TEST. A disjoint creator cohort proposes the alternative threshold. These are simulated alterations.

| Threshold | Attack | Precision | Recall | F1 | False positive rate |
| --- | --- | ---: | ---: | ---: | ---: |
| baseline 0.5361 | 5x_spike | 92.68% | 79.17% | 85.39% | 6.25% |
| baseline 0.5361 | deleted_gap | 94.12% | 100.00% | 96.97% | 6.25% |
| baseline 0.5361 | topic_drift | 94.12% | 100.00% | 96.97% | 6.25% |
| baseline 0.5361 | overall | 93.71% | 93.06% | 93.38% | 6.25% |
| candidate 0.6003 | 5x_spike | 94.87% | 77.08% | 85.06% | 4.17% |
| candidate 0.6003 | deleted_gap | 96.00% | 100.00% | 97.96% | 4.17% |
| candidate 0.6003 | topic_drift | 96.00% | 100.00% | 97.96% | 4.17% |
| candidate 0.6003 | overall | 95.68% | 92.36% | 93.99% | 4.17% |

Missed baseline spikes by affected post count. 1 affected → 1 missed, 2 affected → 9 missed

Retain the baseline. Require higher overall F1, no higher false-positive rate and no lower spike recall. No published thresholds changed.

## Budget regret

Weights are selected by replaying the second fortnight using only the first for calibration. After recalibration on both fortnights the solver receives no validation outcomes. Each plan and hindsight optimum obey the same caps on post count, creator spend, mega creators and budget, plus the creator minimum.
Results use the first three performance observations per creator with the planner’s 1/0.85/0.70 decay. Missing slots count as zero. The oracle knows future posting availability. These are offline proxies, not campaign lift.

| Budget INR | Spend | Creators | Checks | Planned outcome | Oracle | Gap | Regret |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 200,000 | 200,000 | 5 | 5/5 | 156,150.00 | 1,066,995.00 | 910,845.00 | 85.37% |
| 600,000 | 600,000 | 15 | 5/5 | 436,039.00 | 1,553,554.55 | 1,117,515.55 | 71.93% |
| 1,000,000 | 1,000,000 | 24 | 5/5 | 749,464.25 | 1,926,828.35 | 1,177,364.10 | 61.10% |

[Machine-readable results](VALIDATION_DIAGNOSTICS.json)
