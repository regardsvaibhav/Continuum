"""Deterministic planning calculations.

Every function here is pure: no AWS calls and no clock reads. The officer's
screen and the planning agent call the same functions, so the interface
still works if model inference fails.

Time is measured in days from the start of the planning day (t = 0).
"""
from __future__ import annotations

import math
from typing import Iterable

EPS = 1e-9


def _r(x, nd=2):
    return None if x is None else round(x, nd)


# --------------------------------------------------------------- forecast
def forecast_daily(series: list[int], stockout_dates: list[str] | None = None,
                   override: float | None = None, model_version: str = "avg7-v1") -> dict:
    """Seven-day average issues, compared with the four weeks before.

    Days on which the facility ran out are flagged: low recorded issues on
    those days may hide unmet demand, so the higher of the two averages is
    used when the recent week contains a stockout.
    """
    last7 = series[-7:] if series else []
    prior = series[-35:-7] if len(series) >= 35 else series[:-7]
    avg7 = sum(last7) / 7 if last7 else 0.0
    prior_avg = sum(prior) / len(prior) if prior else avg7
    trend = (avg7 / prior_avg - 1) * 100 if prior_avg else 0.0
    stockouts = list(stockout_dates or [])
    base = avg7
    method = "seven-day average of issues"
    if stockouts and prior_avg > avg7:
        base = prior_avg
        method = "four-week average (recent stockouts hide demand)"
    daily = float(override) if override is not None else base
    return {
        "dailyUse": daily, "baseDailyUse": base, "avg7": avg7, "avgPrior28": prior_avg,
        "trendPct": trend, "stockoutDays": stockouts, "overridden": override is not None,
        "method": "officer scenario override" if override is not None else method,
        "modelVersion": model_version,
    }


# --------------------------------------------------------------- projection
def project_stock(usable: float, daily: float, reserve: float, delivery_t: float | None,
                  delivery_units: float = 0, receipts: Iterable[tuple] = (),
                  horizon: float | None = None, with_series: bool = True) -> dict:
    """Project usable inventory with uniform consumption.

    receipts: iterable of (t_days, units, label) confirmed before or after delivery.
    The scheduled delivery arrives at t = delivery_t (after that many full days).
    Physical stock never goes below zero; demand that cannot be met is counted
    as unmet units. A later receipt cannot cover an earlier shortage.
    """
    events = [(float(t), float(q), str(lbl)) for (t, q, lbl) in receipts]
    if delivery_t is not None:
        events.append((float(delivery_t), float(delivery_units), "scheduled delivery"))
    events.sort(key=lambda e: e[0])
    target = float(delivery_t) if delivery_t is not None else None
    if horizon is None:
        horizon = float(max(10, math.ceil((target if target is not None else 10) + 3)))
    plan_t = target if target is not None else horizon  # gaps are measured to the next delivery

    # ---- continuous simulation with floored physical stock
    b = float(usable)
    s = 0.0
    unmet = 0.0
    unmet_to_target = None
    first_short = 0.0 if b <= 0 and daily > 0 else None
    first_res = 0.0 if b < reserve else None
    pts = []
    bounds = sorted({e[0] for e in events if e[0] < horizon} | {horizon})
    for e_t in bounds:
        dur = e_t - s
        if with_series:
            pts.append({"t": _r(s, 4), "units": _r(b, 1)})
            for d in range(int(math.floor(s)) + 1, int(math.ceil(e_t))):
                pts.append({"t": float(d), "units": _r(max(0.0, b - daily * (d - s)), 1)})
        end = b - daily * dur
        if daily > 0:
            if first_res is None and b >= reserve and end < reserve - EPS:
                first_res = s + (b - reserve) / daily
                if with_series:
                    pts.append({"t": _r(first_res, 4), "units": _r(float(reserve), 1), "mark": "reserve"})
            if end < -EPS:
                if first_short is None:
                    first_short = s + max(b, 0.0) / daily
                    if with_series:
                        pts.append({"t": _r(first_short, 4), "units": 0.0, "mark": "shortfall"})
                unmet += -end if b > 0 else daily * dur
                end = 0.0
        b = max(end, 0.0)
        if with_series:
            pts.append({"t": _r(e_t, 4), "units": _r(b, 1)})
        if target is not None and abs(e_t - target) < EPS:
            unmet_to_target = unmet
        for (t, q, _l) in events:
            if abs(t - e_t) < EPS:
                b += q
        s = e_t
    if unmet_to_target is None:
        unmet_to_target = unmet
    if with_series:
        pts.sort(key=lambda p: p["t"])

    # ---- gaps against the target (unfloored, check before every receipt)
    checkpoints = sorted({t for (t, _q, _l) in events if t < plan_t - EPS} | {plan_t})
    worst = -math.inf
    for c in checkpoints:
        arrived = sum(q for (t, q, _l) in events if t < c - EPS)
        worst = max(worst, daily * c - usable - arrived)
    demand_gap = max(0.0, worst)
    reserve_gap = max(0.0, worst + reserve)
    arrived_by_target = sum(q for (t, q, _l) in events if t < plan_t - EPS)
    end_units = usable + arrived_by_target - daily * plan_t

    out = {
        "usable": _r(usable, 1), "dailyUse": _r(daily, 2), "reserve": _r(reserve, 1),
        "deliveryDays": _r(target, 3), "deliveryUnits": _r(delivery_units, 1) if target is not None else 0,
        "noDeliveryInHorizon": target is None, "planningDays": _r(plan_t, 3),
        "coverDays": _r(usable / daily, 3) if daily > 0 else None,
        "demandBeforeDelivery": _r(daily * plan_t, 1),
        "demandPlusReserve": _r(daily * plan_t + reserve, 1),
        "firstBelowReserveDays": _r(first_res, 3),
        "firstShortfallDays": _r(first_short, 3),
        "hoursShortBeforeDelivery": _r((plan_t - first_short) * 24, 1)
        if first_short is not None and first_short < plan_t else 0,
        "unmetUnits": _r(unmet_to_target, 1),
        "demandGap": _r(demand_gap, 1), "reserveGap": _r(reserve_gap, 1),
        "projectedEndUnits": _r(end_units, 1),
        "receipts": [{"t": _r(t, 4), "units": q, "label": l} for (t, q, l) in events],
        "horizonDays": horizon,
    }
    if with_series:
        out["series"] = pts
    return out


def status_of(proj: dict) -> str:
    if proj["demandGap"] > 0 or (proj["noDeliveryInHorizon"] and proj["firstShortfallDays"] is not None):
        return "critical"
    if proj["reserveGap"] > 0:
        return "warning"
    return "ok"


# --------------------------------------------------------------- allocation
def allocate(candidates: list[dict], need: float) -> tuple[list[dict], float]:
    """Greedy allocation over ranked candidates.

    candidates: each {"from", "arrivalDays", "cost", "lots": [{"lotId","expiry","units"}], "surplus"}
    already sorted by arrival time, cost and expiry. Lots inside a source are
    drawn earliest expiry first. Surplus is decremented after each allocation.
    """
    remaining = int(math.ceil(need))
    lines = []
    # A second eligible path is not a second copy of its source's inventory.
    used, drawn = {}, {}
    for c in candidates:
        if remaining <= 0:
            break
        source = c["from"]
        take = min(int(c["surplus"]) - used.get(source, 0), remaining)
        if take <= 0:
            continue
        left = take
        for lot in sorted(c["lots"], key=lambda l: l["expiry"]):
            if left <= 0:
                break
            key = source, lot["lotId"]
            u = min(left, int(lot["units"]) - drawn.get(key, 0))
            if u <= 0:
                continue
            drawn[key] = drawn.get(key, 0) + u
            used[source] = used.get(source, 0) + u
            lines.append({"from": c["from"], "fromName": c.get("fromName"), "lot": lot["lotId"],
                          "expiry": lot["expiry"], "units": u, "arrivalDays": c["arrivalDays"],
                          "travelMinutes": c.get("travelMinutes"), "lotVersion": lot["version"]})
            left -= u
        c["surplus"] -= take - left
        remaining -= take - left
    return lines, max(0, remaining)


# --------------------------------------------------------------- thermal twin
def thermal_trajectory(t0: float, ambient_hourly: list[float], tau_hours: float, hours: float,
                       step_h: float = 0.25, ambient_offset: float = 0.0) -> list[dict]:
    """Passive package: T(next) = A + (T(now) - A) * exp(-dt / tau)."""
    pts = [{"h": 0.0, "tempC": round(t0, 2)}]
    temp = t0
    h = 0.0
    while h < hours - EPS:
        dt_h = min(step_h, hours - h)
        idx = min(int(h), len(ambient_hourly) - 1)
        amb = ambient_hourly[idx] + ambient_offset
        temp = amb + (temp - amb) * math.exp(-dt_h / tau_hours)
        h += dt_h
        pts.append({"h": round(h, 3), "tempC": round(temp, 2), "ambientC": amb})
    return pts


def first_excursion(pts: list[dict], lo: float, hi: float) -> float | None:
    if pts and not (lo <= pts[0]["tempC"] <= hi):
        return 0.0
    for a, b in zip(pts, pts[1:]):
        if lo <= b["tempC"] <= hi:
            continue
        limit = lo if b["tempC"] < lo else hi
        span = b["tempC"] - a["tempC"]
        frac = (limit - a["tempC"]) / span if span else 0.0
        return round(a["h"] + min(max(frac, 0.0), 1.0) * (b["h"] - a["h"]), 2)
    return None
