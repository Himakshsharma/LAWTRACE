### Retrieval (held-out test split, answer-level)

| Configuration | Hit@1 | Hit@3 | Hit@5 | MRR | Latency |
|---|---|---|---|---|---|
| BM25 only | 86.0% | 100.0% | 100.0% | 0.922 | 0.5 ms |
| TF-IDF only | 83.7% | 95.3% | 97.7% | 0.901 | 2.1 ms |
| LSA only | 81.4% | 97.7% | 97.7% | 0.891 | 4.8 ms |
| BM25 + TF-IDF (v1) | 83.7% | 97.7% | 100.0% | 0.901 | 2.7 ms |
| Hybrid + LSA | 81.4% | 97.7% | 100.0% | 0.890 | 12.1 ms |
| + query expansion | 83.7% | 97.7% | 100.0% | 0.900 | 14.9 ms |
| LAWTRACE v2 (full) | 86.0% | 97.7% | 100.0% | 0.917 | 15.4 ms |

### Full system

| Split | Questions | Hit@1 | Hit@5 | MRR | Strict Hit@1 | Routing accuracy |
|---|---|---|---|---|---|---|
| dev | 70 legal + 13 other | 88.6% (95% CI 81%–96%) | 100.0% | 0.940 | 72.9% | 100.0% |
| test | 43 legal + 7 other | 86.0% (95% CI 74%–95%) | 100.0% | 0.917 | 79.1% | 98.0% |

_The test split was written before the v2 engine was built and was not used for tuning; fusion weights were chosen by grid search on the dev split. Answer-level metrics credit a retrieved guide, concept or case that cites the expected provision. With about 45 test questions, one question moves Hit@1 by about 2 points, so configurations within the confidence interval are statistically tied._
