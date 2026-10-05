"""Price impact engine (Python, never the language model).

1. Price-demand elasticity per line: log-log regression of units against net price with fixed
   effects of SKU, segment and month, combined with a prior (Bayesian shrinkage). The net
   price varies with the January list rise and with discounts.
2. Price options for a SKU with a new cost:
     A · minimum adjustment : lowest price that returns the expected margin to the line minimum + buffer
     B · pass on the rise   : same margin as when the current price was set
     C · keep               : no change (reference to measure the impact)
     D · staggered          : the maximum recommended at once, if A exceeds it
   For each one it projects units, sales and monthly gross profit.
3. Discount control: with the chosen price, maximum discount per segment that respects the minimum
   margin (never above the COM-POL-002 cap) and net price floor.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from prices import config
from prices.queries import Record

FORMULA_ID = "monthly_utility_vs_keep_elasticity"


def _matrix(rows: list[dict], levels: dict[str, list], with_price: bool) -> np.ndarray:
    cols = [np.ones(len(rows))]
    if with_price:
        cols.insert(0, np.log([f["net_price"] for f in rows]))
    for key, nv in levels.items():
        cols += [np.array([f[key] == n for f in rows], dtype=float) for n in nv[1:]]  # the first one is the reference
    return np.column_stack(cols)


def _adjust(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    return beta, y - X @ beta


def _identifying_variation(rows: list[dict]) -> float:
    """Deviation of the log net price within each SKU and segment: without its own variation there is no elasticity."""
    groups: dict[tuple, list[float]] = {}
    for f in rows:
        groups.setdefault((f["sku"], f["segment"]), []).append(math.log(f["net_price"]))
    within = [v - np.mean(g) for g in groups.values() for v in g]
    return float(np.std(within)) if within else 0.0


def line_elasticity(reg: Record, line: str, cutoff: date) -> dict:
    """Elasticity with three defenses against overfitting:
    1. robust standard error (HC1) so as not to overtrust the data;
    2. temporal validation: the price term only counts if it improves the out-of-sample error
       (last months) versus the same model without price; otherwise the data do not inform and the prior rules;
    3. Bayesian shrinkage toward the prior, with sign and range limits."""
    res = reg.execute("line_sales_for_elasticity", cutoff, max_rows=20, line=line)
    rows = [f for f in res.rows if f["quantity"] > 0 and f["net_price"] > 0]
    est, se, r2, mae_with, mae_without = float("nan"), float("inf"), None, None, None
    variation = _identifying_variation(rows)
    reason = None
    if len(rows) < config.MIN_ELASTICITY_OBS:
        reason = f"pocas observaciones ({len(rows)})"
    elif variation < config.VARIATION_MIN_ELASTICITY:
        reason = "el precio casi no varía dentro de cada producto"
    else:
        levels = {k: sorted({f[k] for f in rows}) for k in ("sku", "segment", "month")}
        y = np.log([f["quantity"] for f in rows])
        X = _matrix(rows, levels, True)
        beta, resid = _adjust(X, y)
        n, k = X.shape
        xtx_inv = np.linalg.pinv(X.T @ X)
        cov = xtx_inv @ (X.T * resid**2) @ X @ xtx_inv * n / max(n - k, 1)  # HC1
        est, se = float(beta[0]), float(math.sqrt(max(cov[0, 0], 0)))
        r2 = round(float(1 - resid.var() / y.var()), 3) if y.var() > 0 else None
        # Temporal validation (no month effect: the test months do not exist in training)
        months = sorted({f["month"] for f in rows})
        test_from = months[-config.TEST_MONTHS_ELASTICITY] if len(months) > config.TEST_MONTHS_ELASTICITY + 2 else None
        if test_from:
            ent = [f for f in rows if f["month"] < test_from]
            pru = [f for f in rows if f["month"] >= test_from]
            nv = {k: sorted({f[k] for f in ent}) for k in ("sku", "segment")}
            pru = [f for f in pru if f["sku"] in nv["sku"]]
            and_and, y_p = np.log([f["quantity"] for f in ent]), np.log([f["quantity"] for f in pru])
            errors = {}
            for con in (True, False):
                b, _ = _adjust(_matrix(ent, nv, con), and_and)
                errors[con] = float(np.mean(np.abs(y_p - _matrix(pru, nv, con) @ b)))
            mae_with, mae_without = round(errors[True], 4), round(errors[False], 4)
            if mae_with >= mae_without - config.MIN_IMPROVES_ELASTICITY:
                reason = "el precio no mejora la predicción fuera de muestra"
    w_prior = 1 / config.ELASTICITY_PRIOR_SD**2
    w_data = 1 / se**2 if math.isfinite(se) and se > 0 and not reason else 0.0
    if math.isfinite(est) and est > 0:
        reason, w_data = reason or "signo imposible (subir precio aumentaría ventas)", 0.0
    post = (config.ELASTICITY_PRIOR * w_prior + (est * w_data if w_data else 0)) / (w_prior + w_data)
    return {"line": line, "query_id": res.query.query_id,
            "data_estimated": round(est, 3) if math.isfinite(est) else None,
            "robust_standard_error": round(se, 3) if math.isfinite(se) else None,
            "a_priori": config.ELASTICITY_PRIOR, "used": round(float(np.clip(post, *config.RANGE_ELASTICITY)), 3),
            "uncertainty": round(math.sqrt(1 / (w_prior + w_data)), 3),
            "data_weight_pct": round(100 * w_data / (w_prior + w_data), 1), "observations": len(rows),
            "price_variation": round(variation, 4), "r2_in_sample": r2,
            "error_outside_sample_with_price": mae_with, "error_outside_sample_without_price": mae_without,
            "discarded_data": reason}


def _above(p: float, step: int = 10) -> int:
    return int(math.ceil(p / step) * step)


def max_discounts(price: float, cost: float, m_min: float, caps: dict[str, float],
                       mix: dict[str, dict] | None = None) -> dict:
    floor = cost / (1 - m_min / 100)
    d_margin = max(0.0, 100 * (1 - floor / price))
    seg = {}
    for s, cap in caps.items():
        dmax = math.floor(min(cap, d_margin) * 10) / 10
        seg[s] = {"policy_cap_pct": cap, "max_discount_pct": dmax}
        if mix and s in mix:
            seg[s]["current_avg_discount_pct"] = mix[s]["avg_discount_pct"]
    return {"floor_net_price": int(round(floor)), "by_segment": seg}


def propose_price(reg: Record, sku: str, cutoff: date, max_rise: float | None = None,
                    target_margin: float | None = None) -> dict:
    """Simulation of price options for a SKU. Returns figures and the query_ids of its inputs."""
    prod = reg.execute("product", cutoff, sku=sku)
    pc = reg.execute("sku_price_and_cost", cutoff, sku=sku)
    caps_q = reg.execute("caps_and_margins", cutoff)
    p_info, c_info = prod.rows[0], pc.rows[0]
    m_min = float(p_info["min_margin_pct"])
    target = target_margin if target_margin is not None else m_min + config.POINTS_MARGIN_BUFFER
    max_rise = config.PRICE_MAX_RISE if max_rise is None else max_rise
    p0, c, c_base = float(c_info["list_price"]), float(c_info["current_cost"]), float(c_info["base_cost"])
    caps = {f["segment"]: float(f["discount_cap_pct"]) for f in caps_q.rows}

    mix_q = None
    for days in (config.DEMAND_DAYS, 120, 180, 365):  # widened until there is a stable base demand
        mix_q = reg.execute("sku_segments_mix", cutoff, sku=sku, days=days)
        if sum(f["lines"] for f in mix_q.rows) >= config.MIN_DEMAND_LINES:
            break
    demand_lines = sum(f["lines"] for f in mix_q.rows)
    units = sum(f["units"] for f in mix_q.rows) or 1
    mix = {f["segment"]: f for f in mix_q.rows}
    f_net = sum(f["units"] / units * (1 - f["avg_discount_pct"] / 100) for f in mix_q.rows) or 1.0
    q0 = units / int(mix_q.query.parameters["days"]) * 30
    el = line_elasticity(reg, p_info["line"], cutoff)
    e = el["used"]
    band = max(2 * el["uncertainty"], 0.3)
    e_low, e_high = (float(np.clip(x, *config.RANGE_ELASTICITY)) for x in (e - band, e + band))
    worst_desc = max(caps.values()) + config.SPECIAL_APPROVAL_POINTS
    ceiling = _above(p0 * (1 + max_rise))

    def utility(price: float, el_: float) -> float:
        return q0 * (price / p0) ** el_ * (price * f_net - c)

    def evaluate(price: float, option: str) -> dict:
        q = q0 * (price / p0) ** e
        net = price * f_net
        difs = [utility(price, x) - utility(p0, x) for x in (e_low, e, e_high)]
        return {"option": option, "list_price": int(price), "price_change_pct": round(100 * (price / p0 - 1), 2),
                "expected_margin_pct": round(100 * (1 - c / net), 2), "month_units": int(round(q)),
                "change_units_pct": round(100 * ((price / p0) ** e - 1), 2),
                "utility_bruta_month_cop": int(round(q * (net - c))),
                "meets_min_margin": 100 * (1 - c / net) >= m_min - 1e-9,
                "over_cost_with_max_discount": price * (1 - worst_desc / 100) >= c,
                "exceeds_max_rise": price > ceiling,
                "range_utility_difference_cop": [int(round(min(difs))), int(round(max(difs)))],
                "discounts_control": max_discounts(price, c, m_min, caps, mix)}

    p_a = max(int(p0), _above(max(c / (f_net * (1 - target / 100)), c / (1 - worst_desc / 100))))
    p_b = max(int(p0), _above(p0 * c / c_base))
    options = {"A": evaluate(p_a, "A"), "B": evaluate(p_b, "B"), "C": evaluate(p0, "C")}
    if p_a > ceiling:
        options["D"] = evaluate(ceiling, "D")
    for o in options.values():
        o["utility_difference_vs_keep_cop"] = o["utility_bruta_month_cop"] - options["C"]["utility_bruta_month_cop"]
    suggested = "C" if p_a == int(p0) else ("A" if p_a <= ceiling else "D")
    return {"sku": sku, "product": p_info["name"], "line": p_info["line"], "supplier_id": p_info["supplier_id"],
            "current_list_price": int(p0), "current_price_date": c_info["price_date"], "current_cost": int(c),
            "cost_when_price_was_set": int(c_base), "line_min_margin_pct": m_min,
            "target_margin_pct": target, "max_rise_pct": round(100 * max_rise, 1),
            "net_price_factor": round(f_net, 4), "base_month_units": int(round(q0)), "elasticity": el,
            "sensitivity_elasticity": [round(e_low, 3), round(e_high, 3)],
            "demand_days": int(mix_q.query.parameters["days"]), "demand_lines": demand_lines,
            "demand_with_few_data": demand_lines < config.MIN_DEMAND_LINES,
            "options": options, "suggested_option": suggested,
            "query_ids": [prod.query.query_id, pc.query.query_id, caps_q.query.query_id,
                          mix_q.query.query_id, el["query_id"]]}
