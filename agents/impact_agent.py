"""Impact Assessment Agent (Prototype Heuristic Model).

Analyzes simulated disasters, relief requests, and inventory stock to compute
a transparent 0-100 priority score with factor-by-factor explanations.

NOTE: Scoring weights below are prototype assumptions for hackathon demo use
only and should not be treated as a validated emergency triage standard.
"""

from typing import Any


# Prototype scoring weights (total = 100 points).
PROTOTYPE_WEIGHTS = {
    "disaster_severity_max": 35.0,
    "request_urgency_max": 30.0,
    "unmet_supply_need_max": 20.0,
    "waiting_time_max": 15.0,
    "total_max": 100.0,
    "waiting_time_cap_hours": 48.0,
    "assumption_note": (
        "Prototype weights are heuristic hackathon assumptions: severity (35%), "
        "request urgency (30%), unmet supply need (20%), waiting time up to 48h (15%)."
    ),
}

DISASTER_SEVERITY_POINTS = {
    "critical": 35.0,
    "high": 26.0,
    "moderate": 16.0,
    "medium": 16.0,
    "low": 8.0,
}

REQUEST_URGENCY_POINTS = {
    "critical": 30.0,
    "high": 22.0,
    "medium": 14.0,
    "moderate": 14.0,
    "low": 6.0,
}


def _normalize_text(value: Any) -> str:
    """Return a clean lowercase string for safe dictionary lookups."""
    return str(value or "").strip().lower()


def _to_non_negative_float(value: Any, default: float = 0.0) -> float:
    """Convert a value to a non-negative float, falling back to default."""
    try:
        parsed = float(value)
        return max(0.0, parsed)
    except (TypeError, ValueError):
        return default


def _get_priority_band(score: float) -> str:
    """Map a 0-100 score to a human-readable priority band."""
    if score >= 75.0:
        return "critical"
    if score >= 50.0:
        return "high"
    if score >= 25.0:
        return "medium"
    return "low"


def _build_inventory_lookup(inventory: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Aggregate inventory stock by lowercase item_name for fast lookup."""
    lookup: dict[str, dict[str, Any]] = {}
    for item in inventory:
        name_key = _normalize_text(item.get("item_name"))
        if not name_key:
            continue
        qty = _to_non_negative_float(item.get("quantity"), default=0.0)
        if name_key not in lookup:
            lookup[name_key] = {
                "item_name": item.get("item_name"),
                "quantity": qty,
                "unit": item.get("unit"),
            }
        else:
            lookup[name_key]["quantity"] += qty
    return lookup


def score_relief_request(
    relief_request: dict[str, Any],
    disasters_by_id: dict[str, dict[str, Any]],
    inventory_by_name: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Calculate a transparent 0-100 priority score and explanation for one request."""
    status = _normalize_text(relief_request.get("status")) or "pending"
    disaster_id = str(relief_request.get("disaster_id") or "")
    disaster = disasters_by_id.get(disaster_id, {})

    requested_item = str(relief_request.get("requested_item") or "Unknown Item")
    requested_qty = _to_non_negative_float(relief_request.get("quantity"), default=0.0)
    inv_item = inventory_by_name.get(_normalize_text(requested_item))
    available_qty = (
        _to_non_negative_float(inv_item.get("quantity"), default=0.0) if inv_item else 0.0
    )
    unit = str(
        relief_request.get("unit")
        or (inv_item.get("unit") if inv_item else None)
        or "units"
    )

    # Fulfilled requests do not need active triage priority.
    if status == "fulfilled":
        factors = {
            "disaster_severity": {
                "points": 0.0,
                "max_points": PROTOTYPE_WEIGHTS["disaster_severity_max"],
                "input": disaster.get("severity", "unknown"),
                "explanation": "Request is already fulfilled; active severity weight is 0.",
            },
            "request_urgency": {
                "points": 0.0,
                "max_points": PROTOTYPE_WEIGHTS["request_urgency_max"],
                "input": relief_request.get("priority", "unknown"),
                "explanation": "Request is already fulfilled; urgency weight is 0.",
            },
            "unmet_supply_need": {
                "points": 0.0,
                "max_points": PROTOTYPE_WEIGHTS["unmet_supply_need_max"],
                "input": {"requested": requested_qty, "available": available_qty, "unit": unit},
                "explanation": "No unmet supply need because request status is 'fulfilled'.",
            },
            "waiting_time": {
                "points": 0.0,
                "max_points": PROTOTYPE_WEIGHTS["waiting_time_max"],
                "input_hours": _to_non_negative_float(relief_request.get("waiting_hours"), 0.0),
                "explanation": "Waiting time weight is 0 for fulfilled requests.",
            },
        }
        return {
            "request_id": relief_request.get("id", "UNKNOWN"),
            "disaster_id": disaster_id,
            "disaster_type": relief_request.get("disaster_type") or disaster.get("type", "unknown"),
            "location": relief_request.get("location") or disaster.get("location", "Unknown"),
            "requested_item": requested_item,
            "requested_quantity": requested_qty,
            "unit": unit,
            "status": status,
            "priority_score": 0.0,
            "priority_band": "low",
            "factors": factors,
            "summary_explanation": "Priority score is 0.0/100 because this simulated request is already fulfilled.",
            "data_label": relief_request.get("data_label", "SIMULATED DEMO DATA"),
            "is_simulated": True,
        }

    # 1. Disaster severity (0 - 35 pts)
    severity_label = _normalize_text(
        disaster.get("severity") or relief_request.get("disaster_severity")
    )
    severity_points = DISASTER_SEVERITY_POINTS.get(severity_label, 0.0)
    severity_explanation = (
        f"Linked disaster severity '{severity_label}' contributes {severity_points}/"
        f"{PROTOTYPE_WEIGHTS['disaster_severity_max']} pts."
        if severity_label in DISASTER_SEVERITY_POINTS
        else "Disaster severity not specified; contributed 0 pts."
    )

    # 2. Relief request urgency (0 - 30 pts)
    urgency_label = _normalize_text(relief_request.get("priority"))
    urgency_points = REQUEST_URGENCY_POINTS.get(urgency_label, 0.0)
    urgency_explanation = (
        f"Request urgency '{urgency_label}' contributes {urgency_points}/"
        f"{PROTOTYPE_WEIGHTS['request_urgency_max']} pts."
        if urgency_label in REQUEST_URGENCY_POINTS
        else "Request urgency not specified; contributed 0 pts."
    )

    # 3. Unmet supply needs (0 - 20 pts)
    # Only award unmet-need points when available stock is less than requested quantity.
    shortage_qty = max(0.0, requested_qty - available_qty)
    max_unmet_points = PROTOTYPE_WEIGHTS["unmet_supply_need_max"]
    if requested_qty <= 0.0:
        unmet_points = 0.0
        unmet_explanation = "Requested quantity is 0; unmet supply need score is 0.0 pts."
    elif shortage_qty <= 0.0:
        unmet_points = 0.0
        unmet_explanation = (
            f"Available stock ({available_qty:g} {unit}) meets requested quantity "
            f"({requested_qty:g} {unit}); unmet supply need score is 0.0/{max_unmet_points} pts."
        )
    elif not inv_item:
        unmet_points = max_unmet_points
        unmet_explanation = (
            f"Item '{requested_item}' has 0 stock in inventory (100% shortage of "
            f"{requested_qty:g} {unit}); contributes full {unmet_points}/{max_unmet_points} pts."
        )
    else:
        shortage_ratio = min(1.0, shortage_qty / requested_qty)
        unmet_points = round(max_unmet_points * shortage_ratio, 2)
        unmet_explanation = (
            f"Available stock ({available_qty:g} {unit}) is below requested ({requested_qty:g} {unit}), "
            f"leaving a shortage of {shortage_qty:g} {unit} ({shortage_ratio:.0%} unmet); "
            f"contributes {unmet_points}/{max_unmet_points} pts ({max_unmet_points:g} x {shortage_ratio:.2f})."
        )

    # 4. Waiting time (0 - 15 pts, capped at 48 hours)
    raw_waiting = relief_request.get("waiting_hours")
    waiting_hours = _to_non_negative_float(raw_waiting, default=0.0)
    cap_hours = PROTOTYPE_WEIGHTS["waiting_time_cap_hours"]
    waiting_points = round(
        min(
            PROTOTYPE_WEIGHTS["waiting_time_max"],
            (waiting_hours / cap_hours) * PROTOTYPE_WEIGHTS["waiting_time_max"],
        ),
        2,
    )
    if raw_waiting is None:
        waiting_explanation = "No waiting_hours field provided; defaulted to 0h (0.0 pts)."
    else:
        waiting_explanation = (
            f"Waiting {waiting_hours:g}h (capped at {cap_hours:g}h) contributes "
            f"{waiting_points}/{PROTOTYPE_WEIGHTS['waiting_time_max']} pts."
        )

    total_score = round(
        min(
            PROTOTYPE_WEIGHTS["total_max"],
            max(0.0, severity_points + urgency_points + unmet_points + waiting_points),
        ),
        2,
    )
    priority_band = _get_priority_band(total_score)

    factors = {
        "disaster_severity": {
            "points": severity_points,
            "max_points": PROTOTYPE_WEIGHTS["disaster_severity_max"],
            "input": severity_label or "unknown",
            "explanation": severity_explanation,
        },
        "request_urgency": {
            "points": urgency_points,
            "max_points": PROTOTYPE_WEIGHTS["request_urgency_max"],
            "input": urgency_label or "unknown",
            "explanation": urgency_explanation,
        },
        "unmet_supply_need": {
            "points": unmet_points,
            "max_points": PROTOTYPE_WEIGHTS["unmet_supply_need_max"],
            "input": {
                "requested": requested_qty,
                "available": available_qty,
                "shortage": shortage_qty,
                "unit": unit,
            },
            "explanation": unmet_explanation,
        },
        "waiting_time": {
            "points": waiting_points,
            "max_points": PROTOTYPE_WEIGHTS["waiting_time_max"],
            "input_hours": waiting_hours,
            "explanation": waiting_explanation,
        },
    }

    summary_explanation = (
        f"Score {total_score}/100 ({priority_band}): "
        f"severity {severity_points} + urgency {urgency_points} + "
        f"unmet supply {unmet_points} + waiting time {waiting_points}."
    )

    return {
        "request_id": relief_request.get("id", "UNKNOWN"),
        "disaster_id": disaster_id,
        "disaster_type": relief_request.get("disaster_type") or disaster.get("type", "unknown"),
        "location": relief_request.get("location") or disaster.get("location", "Unknown"),
        "requested_item": requested_item,
        "requested_quantity": requested_qty,
        "unit": unit,
        "status": status,
        "priority_score": total_score,
        "priority_band": priority_band,
        "factors": factors,
        "summary_explanation": summary_explanation,
        "data_label": relief_request.get("data_label", "SIMULATED DEMO DATA"),
        "is_simulated": True,
    }


def run_impact_assessment(
    disasters: list[dict[str, Any]],
    requests_data: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
) -> dict[str, Any]:
    """Assess all relief requests and return them sorted highest priority first."""
    disasters_by_id = {
        str(item.get("id")): item for item in disasters if item.get("id") is not None
    }
    inventory_by_name = _build_inventory_lookup(inventory)

    assessments = [
        score_relief_request(req, disasters_by_id, inventory_by_name)
        for req in requests_data
    ]

    # Sort descending by priority_score, then deterministically by request_id.
    assessments.sort(key=lambda item: (-item["priority_score"], str(item["request_id"])))

    return {
        "agent": "ImpactAssessmentAgent",
        "data_mode": "SIMULATED DEMO DATA",
        "notice": (
            "Prototype heuristic assessment generated from simulated demo data. "
            "Not live emergency alerts or clinical/operational triage."
        ),
        "prototype_assumptions": PROTOTYPE_WEIGHTS,
        "assessed_count": len(assessments),
        "assessments": assessments,
    }
