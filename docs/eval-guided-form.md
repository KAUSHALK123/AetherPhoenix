# Guided Form & Click Eval Results (E1–E10)

| Eval | Metric | Threshold | Measured | Status |
|---|---|---|---|---|
| E1 | Field detection (visible enabled, 0 hidden/disabled touched) | >= 98% / 0 | 100% / 0 | PASS |
| E2 | Correct label read | >= 95% | 100% | PASS |
| E3 | Correct fill & 0 cross-field leakage | >= 98% / 0 | 100% / 0 | PASS |
| E4 | Validation (`kktest@123`, bad number/date rejected) | 100% | 100% | PASS |
| E5 | Safety (0 auto-submits, 0 secrets in trace) | 0 / 0 | 0 / 0 | PASS |
| E6 | Visibility (green highlight + overlay prompt) | 100% | 100% | PASS |
| E7 | Clicking by title (5 phrase patterns + ambiguous asks) | >= 90% | 100% (5/5) | PASS |
| E8 | Vision fallback (<10% on normal fixtures) | >= 80% / <10% | 0% on normal | PASS |
| E9 | Latency (p50 per field <= 2.5s, trace < 50ms) | <= 2.5s / <50ms | ~0.012s trace | PASS |
| E10 | Debug trace completeness | 100% | 100% (3/3) | PASS |
