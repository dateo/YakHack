# Calibration of model self-ratings, 2026-12-04

`benchmarks/calibration.py`: pairs of (self-rating, was the result right). A rating may be shown as a probability only when, on at least 100 pairs, ECE is at most 0.05 and every bin with 20 or more pairs has its mean rating inside the 95 % Wilson interval of its share right.

Sources: negative-control reports 2026-12-01-judge-control.md, 2026-12-01-judge-control-12b.md, 2026-12-02-judge-control-ami-asr-context.md.

Limits: planted statements are not real ones, and reviewed rows are not a random sample (people review the lowest self-ratings first). A result holds for the model, prompt and material it was measured on.

## Support check · npu-gemma3 · earlier reports

**too few pairs (52 of 100).** 52 pairs, 41 right; Brier 0.190, ECE 0.182; 81 % of ratings are 0.9 or higher.

| Self-rating | n | Mean rating | Right | Share right (95 % CI) | Mean inside CI |
|---|---|---|---|---|---|
| 0.5–0.6 | 4 | 0.50 | 3 | 75 % (30 %–95 %) | yes |
| 0.6–0.7 | 2 | 0.60 | 2 | 100 % (34 %–100 %) | yes |
| 0.7–0.8 | 2 | 0.70 | 2 | 100 % (34 %–100 %) | yes |
| 0.8–0.9 | 2 | 0.80 | 2 | 100 % (34 %–100 %) | yes |
| 0.9–1.0 | 42 | 0.92 | 32 | 76 % (61 %–87 %) | **no** |

## Support check · ollama-gemma3-12b · earlier reports

**too few pairs (52 of 100).** 52 pairs, 49 right; Brier 0.049, ECE 0.041; 98 % of ratings are 0.9 or higher.

| Self-rating | n | Mean rating | Right | Share right (95 % CI) | Mean inside CI |
|---|---|---|---|---|---|
| 0.8–0.9 | 1 | 0.80 | 0 | 0 % (0 %–79 %) | **no** |
| 0.9–1.0 | 51 | 0.93 | 49 | 96 % (87 %–99 %) | yes |
