"""
Settings for the scanner. Change a number here to make the filters stricter or looser.
Every setting has a plain-English note.
"""

# How many trading days of history to keep (about 1.3 years). Needed for 52-week highs and the 200-day average.
HISTORY_DAYS = 320

# Longer history kept only for the weekly (Positional) and monthly (Investment) views: about 4 years.
LONG_DAYS = 1000

# The first run after an upgrade downloads a lot; this caps one run so NSE is not flooded. The rest comes next run.
MAX_NEW_PER_RUN = 900

# Ignore stocks that trade less than this many rupees crore a day (20-day average). Thin stocks are hard to trade.
MIN_TURNOVER_CR = 5.0

# Ignore stocks below this price (rupees).
MIN_PRICE = 20.0

# Share series to include. EQ = normal shares. BE = trade-for-trade shares (still deliverable).
SERIES = ("EQ", "BE")

# A stock counts as a "leader" when its RS rating is at least this (1-99, 99 = strongest).
MIN_RS = 70

# How many top sectors are "leading sectors".
TOP_SECTORS = 7

# --- Setup rules ---
PIVOT_LOOKBACK = 40          # the pivot is the highest high of the last 40 days (not counting today)
NEAR_PIVOT_PCT = 5.0         # "near pivot" = closed within 5% below the pivot
TIGHT_RANGE_PCT = 10.0       # last 10 days' high-low range must be within 10% to count as "tight"
BREAKOUT_VOL_X = 1.5         # breakout volume must be at least 1.5x the 50-day average volume
DRY_VOL_X = 0.85             # "volume drying up" = last 10 days' volume under 0.85x of the 50-day average
MAX_RISK_PCT = 9.0           # setups whose stop is more than 9% below entry are marked "wide stop"
PULLBACK_TOUCH_PCT = 1.5     # a pullback "touches" an EMA when the low comes within 1.5% of it
COOKING_MAX_BELOW_PIVOT = 15.0  # early setups can be up to 15% under their pivot

# How many stocks to show on each list
MAX_SWING = 60
MAX_COOKING = 60
MAX_STAGE2_TABLE = 200

# Bars shown in the small charts
CHART_BARS = 70

# --- Positional (weekly) and Investment (monthly) lists ---
MAX_POSITIONAL = 40
MAX_INVEST = 40
