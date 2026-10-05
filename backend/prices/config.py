"""Module thresholds. They live here (not scattered in the code) to tune them with the evaluation harness."""

import os

DETECTOR_VERSION = "prices-1.0"

# OPE-POL-007 §4: "if the cost rises more than 5%, review the price within a maximum of 10 business days"
COST_RISE_THRESHOLD = 0.05
REVIEW_BUSINESS_DAYS = 10

# metricas.yaml → margin_pct: drop > 3 points vs. the previous 8 weeks, or below the line's minimum
RECENT_WEEKS = 4
BASE_WEEKS = 8
POINTS_MARGIN_DROP = 3.0

# COM-POL-002 §5: two consecutive weeks outside policy → loses the authority to quote without review
PENALTY_CONSECUTIVE_WEEKS = 2
# COM-POL-002 §2: the cap with special approval is the cap + 3 points
SPECIAL_APPROVAL_POINTS = 3

# Windows of the detectors for price different from the list and below-cost sale
PRICE_WINDOW_DAYS = 60

# Price model
POINTS_MARGIN_BUFFER = 1.0       # target margin = line minimum + buffer
PRICE_MAX_RISE = 0.20         # do not propose more than 20% at once (more → staggered)
DEMAND_DAYS = 60                 # base demand window
ELASTICITY_PRIOR = -1.0          # B2B mass consumption; combined with the estimated one (Bayesian shrinkage)
ELASTICITY_PRIOR_SD = 0.5
RANGE_ELASTICITY = (-3.0, -0.2)
MIN_ELASTICITY_OBS = 200          # fewer observations: the data does not inform
VARIATION_MIN_ELASTICITY = 0.01   # minimum deviation of the log price within each SKU and segment
TEST_MONTHS_ELASTICITY = 2       # temporal validation: last months out of sample
MIN_IMPROVES_ELASTICITY = 0.001     # the price must lower the out-of-sample error by at least this (log units)
MIN_DEMAND_LINES = 8             # minimum lines for base demand; otherwise the window is widened

# Models (plan, ADR-04). Without ANTHROPIC_API_KEY deterministic templates are used.
REASONING_MODEL = os.environ.get("CENTINELA_MODELO_RAZONAMIENTO", "claude-sonnet-5-5")
PRICE_USD_BY_MTOK = {"claude-sonnet-5-5": (2.0, 10.0)}  # input, output (platform.claude.com, 2026-10)
PROMPT_VERSION = "precios-2"
