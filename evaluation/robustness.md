# Robustness across synthetic seeds

Seeds: [1, 2, 3, 4, 5]. Each seed is an independent synthetic state (different people, works, rings). Metrics are against PLANTED leakage only - not real-world accuracy.

| Metric | Mean | Std |
|---|---:|---:|
| workers.hybrid.precision | 0.661 | 0.015 |
| workers.hybrid.recall | 0.999 | 0.002 |
| workers.hybrid.f1 | 0.796 | 0.011 |
| workers.hybrid.roc_auc | 0.980 | 0.002 |
| workers.if.precision | 0.583 | 0.020 |
| workers.if.recall | 0.717 | 0.022 |
| workers.if.f1 | 0.643 | 0.019 |
| workers.if.roc_auc | 0.979 | 0.002 |
| workers.rules.precision | 1.000 | 0.000 |
| workers.rules.recall | 0.987 | 0.011 |
| workers.rules.f1 | 0.994 | 0.005 |
| workers.rules.roc_auc | 0.994 | 0.005 |
| works.hybrid.precision | 0.761 | 0.047 |
| works.hybrid.recall | 0.989 | 0.006 |
| works.hybrid.f1 | 0.859 | 0.029 |
| works.hybrid.roc_auc | 0.997 | 0.002 |
| works.if.precision | 0.990 | 0.012 |
| works.if.recall | 0.570 | 0.020 |
| works.if.f1 | 0.723 | 0.016 |
| works.if.roc_auc | 0.997 | 0.002 |
| works.rules.precision | 0.751 | 0.049 |
| works.rules.recall | 0.938 | 0.022 |
| works.rules.f1 | 0.834 | 0.033 |
| works.rules.roc_auc | 0.964 | 0.011 |
| rings.precision | 1.000 | 0.000 |
| rings.recall | 1.000 | 0.000 |
| amount.coverage | 0.999 | 0.001 |
