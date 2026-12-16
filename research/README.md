# Research (not used by the live site)

Honest tests, Phase 2 (16 Dec 2026): point-in-time universe, next-day buy-stop fills, gap guard, ~0.5% round-trip costs + slippage.

    python3 research/harness.py        (library)
    research/rules_trial.py            the 11 rules as switches in a portfolio simulation
    research/results/*.json            numbers behind the "Phase 2 results" note in the project

Limits: Feb 2024 - Dec 2026 only (data starts Feb 2023, one year is warm-up); A+ setups approximated
(breakout / ready at pivot / pullback to a rising EMA; stop = 5-day low; pattern setups not included);
news and results-date rules not testable from price data.
