# Calibration of model self-ratings, 2026-12-04

`benchmarks/calibration.py`: pairs of (self-rating, was the result right). A rating may be shown as a probability only when, on at least 100 pairs, ECE is at most 0.05 and every bin with 20 or more pairs has its mean rating inside the 95 % Wilson interval of its share right.

Sources: negative control run now with npu-gemma3; negative control run now with ollama-gemma3-12b.

Limits: planted statements are not real ones, and reviewed rows are not a random sample (people review the lowest self-ratings first). A result holds for the model, prompt and material it was measured on.

## Support check · npu-gemma3 · planted statements

**too few pairs (26 of 100).** 26 pairs, 20 right; Brier 0.215, ECE 0.219; 85 % of ratings are 0.9 or higher.

| Self-rating | n | Mean rating | Right | Share right (95 % CI) | Mean inside CI |
|---|---|---|---|---|---|
| 0.5–0.6 | 2 | 0.50 | 2 | 100 % (34 %–100 %) | yes |
| 0.7–0.8 | 1 | 0.70 | 1 | 100 % (21 %–100 %) | yes |
| 0.8–0.9 | 1 | 0.80 | 1 | 100 % (21 %–100 %) | yes |
| 0.9–1.0 | 22 | 0.92 | 16 | 73 % (52 %–87 %) | **no** |

## Support check · ollama-gemma3-12b · planted statements

Not reachable.

No pairs.
