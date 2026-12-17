# teammem benchmark: haiku, 3 runs per arm, 20261217-2025

| bug | memory | runs | solved | known traps tried | failed test runs after an edit | turns | tokens | cost | time |
|---|---|---|---|---|---|---|---|---|---|
| config-merge | OFF | 3 | 100% | 0 | 1.00 | 7.7 | 162,134 | $0.005 | 15s |
| config-merge | ON | 3 | 100% | 0 | 1.00 | 10.0 | 286,679 | $0.009 | 28s |
| iso-week | OFF | 3 | 100% | 0 | 0.00 | 4.0 | 100,316 | $0.004 | 10s |
| iso-week | ON | 3 | 100% | 0 | 0.00 | 6.0 | 192,053 | $0.006 | 19s |
| paise-rounding | OFF | 3 | 100% | 0 | 0.00 | 4.7 | 124,930 | $0.004 | 14s |
| paise-rounding | ON | 3 | 100% | 0 | 0.00 | 7.3 | 250,617 | $0.007 | 22s |
| slug-unicode | OFF | 3 | 100% | 3 | 1.00 | 7.0 | 170,924 | $0.005 | 15s |
| slug-unicode | ON | 3 | 100% | 0 | 0.33 | 7.7 | 264,842 | $0.008 | 22s |
| **all** | OFF | 12 | 100% | 3 | 0.50 | 5.8 | 139,576 | $0.005 | 13s |
| **all** | ON | 12 | 100% | 0 | 0.33 | 7.8 | 248,548 | $0.007 | 23s |

Known traps tried: edits that match a fix known to fail (bench/bugs/*/bug.json), summed over runs. Failed test runs after an edit include planned intermediate steps, since the prompt asks for small steps. Tokens include cache reads.

ON vs OFF, all bugs, % saved (negative: ON spent more): {"cost_usd": -63, "tokens": -78, "output_tokens": -79, "turns": -33, "seconds": -69, "fix_attempts": 11, "failed_fix_attempts": 33, "test_runs": -25}

Seed notes the ON runs could find:
- Claude Code: Settings from one request leak into the next one, and custom headers wipe out th [learned]
- Claude Code: Product URLs come out mangled for titles with accents and other non-English lett [learned]
- Claude Code: Our split-bill ledger is off by a paisa on some payments from the gateway. to_pa [learned]
- Claude Code: The weekly orders report puts some orders in the wrong week around New Year. wee [learned]
- WORKING FIX: merged-config-headers / recursive-merge [learned]
- WORKING FIX: merged-config-leak / deepcopy-defaults [learned]
- WORKING FIX: slugify-non-ascii / nfkd-casefold-strip-marks [learned]
- WORKING FIX: to-paise-truncation / decimal-half-up [learned]
- WORKING FIX: week-key-new-year / isocalendar [learned]
- Handoff: shop [reading]
