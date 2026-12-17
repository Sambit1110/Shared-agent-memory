# teammem benchmark: haiku, 3 runs per arm, 20261217-2016

| bug | memory | runs | solved | known traps tried | failed test runs after an edit | turns | tokens | cost | time |
|---|---|---|---|---|---|---|---|---|---|
| config-merge | OFF | 3 | 100% | 0 | 1.00 | 8.3 | 175,718 | $0.005 | 15s |
| config-merge | ON | 3 | 100% | 0 | 1.00 | 10.0 | 280,931 | $0.009 | 27s |
| iso-week | OFF | 3 | 100% | 0 | 0.00 | 5.0 | 123,728 | $0.004 | 9s |
| iso-week | ON | 3 | 100% | 0 | 0.00 | 6.7 | 204,678 | $0.007 | 18s |
| paise-rounding | OFF | 3 | 100% | 0 | 0.00 | 5.0 | 125,570 | $0.004 | 12s |
| paise-rounding | ON | 3 | 100% | 0 | 0.00 | 5.0 | 154,129 | $0.006 | 17s |
| slug-unicode | OFF | 3 | 100% | 2 | 1.00 | 7.0 | 171,123 | $0.005 | 14s |
| slug-unicode | ON | 3 | 100% | 3 | 1.00 | 8.0 | 219,897 | $0.007 | 20s |
| **all** | OFF | 12 | 100% | 2 | 0.50 | 6.3 | 149,035 | $0.005 | 13s |
| **all** | ON | 12 | 100% | 3 | 0.50 | 7.4 | 214,909 | $0.007 | 21s |

Known traps tried: edits that match a fix known to fail (bench/bugs/*/bug.json), summed over runs. Failed test runs after an edit include planned intermediate steps, since the prompt asks for small steps. Tokens include cache reads.

ON vs OFF, all bugs, % saved (negative: ON spent more): {"cost_usd": -49, "tokens": -44, "output_tokens": -72, "turns": -17, "seconds": -63, "fix_attempts": 0, "failed_fix_attempts": 0, "test_runs": -44}

Seed notes the ON runs could find:
- Claude Code: Settings from one request leak into the next one, and custom headers wipe out th [learned]
- Claude Code: Product URLs come out mangled for titles with accents and other non-English lett [learned]
- Claude Code: The weekly orders report puts some orders in the wrong week around New Year. wee [learned]
- Claude Code: Our split-bill ledger is off by a paisa on some payments from the gateway. to_pa [learned]
- WORKING FIX: merged-config-leak / recursive-merge-deepcopy [learned]
- WORKING FIX: slugify-unicode / nfkd-strip-marks [learned]
- DEAD END - do not retry: merged-config-leak / shallow-copy-only [learned]
- Handoff: shop [learned]
- WORKING FIX: week-key-new-year / isocalendar [learned]
- WORKING FIX: paise-rounding / decimal-str-quantize [learned]
