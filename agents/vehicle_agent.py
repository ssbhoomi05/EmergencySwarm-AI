"""Vehicle Assignment Agent (Preview-Only Prototype).

Matches supply allocation results to available simulated vehicles based on
priority order, cargo weight, and vehicle capacity without modifying any JSON
data files on disk.

NOTE: Uses prototype cargo-weight and capacity conversion assumptions for
simulated hackathon demo data only. Does not perform live vehicle tracking or
real dispatch.
"""

import re
from typing import Any


# Prototype per-unit cargo weights (in kg) used when explicit cargo weight is not provided.
PROTOTYPE_CARGO_WEIGHT_KG_PER_UNIT = {
    "clean drinking water packs": 1.0,
    "emergency medical kits": 5.0,
    "all-weather family tents": 18.0,
    "ready-to-eat ration boxes": 8.0,
    "n95 smoke respirator masks": 0.5,
}

DEFAULT_CARGO_WEIGHT_KG_PER_UNIT = 2.0

# Prototype equivalents (in kg) for non-weight vehicle capacity labels in demo data.
PROTOTYPE_CAPACITY_ASSUMPTIONS = {
    "tons_to_kg": 1000.0,
    "passenger_cargo_equiv_kg": 40.0,
    "stretcher_cargo_equiv_kg": 80.0,
    "default_unit_weight_kg": DEFAULT_CARGO_WEIGHT_KG_PER_UNIT,
    "note": (
        "Prototype assumptions convert passenger/stretcher vehicle labels and "
        "unit quantities into estimated kg when explicit kg fields are omitted."
    ),
}


def _normalize_text(value: Any) -> str:
    """Return a clean lowercase string for consistent lookups."""
    return str(value or "").strip().lower()


def _to_non_negative_float(value: Any, default: float = 0.0) -> float:
    """Convert a value to a non-negative float, falling back to default."""
    try:
        parsed = float(value)
        return max(0.0, parsed)
    except (TypeError, ValueError):
        return default


def _format_num(value: float) -> int | float:
    """Return an int for whole numbers, otherwise round to 2 decimal places."""
    rounded = round(value, 2)
    return int(rounded) if rounded.is_integer() else rounded


def parse_vehicle_capacity_kg(vehicle: dict[str, Any]) -> tuple[float, str]:
    """Parse vehicle cargo capacity in kg and return (capacity_kg, source_note)."""
    for key in ("capacity_kg", "max_cargo_kg", "cargo_capacity_kg"):
        if key in vehicle and vehicle[key] is not None:
            cap = _to_non_negative_float(vehicle[key], default=0.0)
            return cap, f"explicit {key}={_format_num(cap)} kg"

    raw_capacity = vehicle.get("capacity")
    if isinstance(raw_capacity, (int, float)):
        cap = max(0.0, float(raw_capacity))
        return cap, f"numeric capacity={_format_num(cap)} kg"

    cap_text = _normalize_text(raw_capacity)
    match = re.search(r"(\d+(?:\.\d+)?)", cap_text)
    if not match:
        return 0.0, "capacity not specified (0 kg)"

    amount = float(match.group(1))
    if "ton" in cap_text or re.search(r"\bt\b", cap_text):
        cap = amount * PROTOTYPE_CAPACITY_ASSUMPTIONS["tons_to_kg"]
        return cap, f"converted '{raw_capacity}' to {_format_num(cap)} kg"
    if "kg" in cap_text or "kilogram" in cap_text:
        return amount, f"parsed '{raw_capacity}' as {_format_num(amount)} kg"
    if "passenger" in cap_text:
        cap = amount * PROTOTYPE_CAPACITY_ASSUMPTIONS["passenger_cargo_equiv_kg"]
        return cap, f"prototype cargo equivalent for '{raw_capacity}' ({_format_num(cap)} kg)"
    if "stretcher" in cap_text:
        cap = amount * PROTOTYPE_CAPACITY_ASSUMPTIONS["stretcher_cargo_equiv_kg"]
        return cap, f"prototype cargo equivalent for '{raw_capacity}' ({_format_num(cap)} kg)"

    return amount, f"parsed '{raw_capacity}' as {_format_num(amount)} kg"


def estimate_cargo_weight_kg(
    allocation: dict[str, Any],
    request_record: dict[str, Any] | None = None,
) -> tuple[float, str]:
    """Determine required cargo weight in kg for a supply allocation."""
    request_record = request_record or {}
    for source in (allocation, request_record):
        for key in ("required_cargo_kg", "cargo_weight_kg", "weight_kg"):
            if key in source and source[key] is not None:
                weight = _to_non_negative_float(source[key], default=0.0)
                return weight, f"explicit {key}={_format_num(weight)} kg"

    allocated_qty = _to_non_negative_float(allocation.get("allocated_quantity"), default=0.0)
    if allocated_qty <= 0.0:
        return 0.0, "no allocated cargo (0 kg)"

    item_name = str(allocation.get("requested_item") or "Unknown Item")
    per_unit_kg = PROTOTYPE_CARGO_WEIGHT_KG_PER_UNIT.get(
        _normalize_text(item_name),
        DEFAULT_CARGO_WEIGHT_KG_PER_UNIT,
    )
    total_kg = round(allocated_qty * per_unit_kg, 2)
    unit = str(allocation.get("unit") or "units")
    return (
        total_kg,
        f"estimated {_format_num(allocated_qty)} {unit} x {_format_num(per_unit_kg)} kg/unit = {_format_num(total_kg)} kg",
    )


def run_vehicle_assignment(
    supply_result: dict[str, Any],
    vehicles: list[dict[str, Any]],
    requests_data: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assign available vehicles to priority-ordered deliveries (preview-only).

    Never assigns unavailable/in-transit vehicles, never assigns the same
    vehicle to multiple deliveries, and never modifies inputs or disk files.
    """
    raw_allocations = list(supply_result.get("allocations") or [])
    requests_by_id = {
        str(req.get("id")): req for req in (requests_data or []) if req.get("id") is not None
    }

    # Ensure deliveries are processed highest priority_score first.
    sorted_allocations = sorted(
        raw_allocations,
        key=lambda item: (
            -_to_non_negative_float(item.get("priority_score"), default=0.0),
            str(item.get("request_id") or ""),
        ),
    )

    available_pool: list[dict[str, Any]] = []
    unavailable_vehicles: list[dict[str, Any]] = []

    for idx, vehicle in enumerate(vehicles):
        vehicle_id = str(vehicle.get("id") or f"VEH-{idx + 1}")
        status = _normalize_text(vehicle.get("status")) or "unknown"
        capacity_kg, capacity_note = parse_vehicle_capacity_kg(vehicle)

        entry = {
            "id": vehicle_id,
            "name": str(vehicle.get("name") or vehicle_id),
            "vehicle_type": str(vehicle.get("vehicle_type") or "unknown"),
            "status": status,
            "raw_capacity": vehicle.get("capacity", f"{_format_num(capacity_kg)} kg"),
            "capacity_kg": capacity_kg,
            "capacity_note": capacity_note,
            "base_location": str(vehicle.get("base_location") or "Unknown"),
        }

        if status == "available":
            available_pool.append(entry)
        else:
            unavailable_vehicles.append(
                {
                    "vehicle_id": entry["id"],
                    "name": entry["name"],
                    "status": entry["status"],
                    "reason": f"Excluded because simulated status is '{entry['status']}' (not 'available').",
                }
            )

    assigned_vehicle_ids: set[str] = set()
    assignments: list[dict[str, Any]] = []
    unassigned_requests: list[dict[str, Any]] = []
    skipped_requests: list[dict[str, Any]] = []

    for rank, alloc in enumerate(sorted_allocations, start=1):
        req_id = str(alloc.get("request_id") or f"REQ-{rank}")
        allocated_qty = _to_non_negative_float(alloc.get("allocated_quantity"), default=0.0)
        alloc_status = _normalize_text(alloc.get("allocation_status"))
        priority_score = _to_non_negative_float(alloc.get("priority_score"), default=0.0)

        if alloc_status == "already_fulfilled" or allocated_qty <= 0.0:
            reason = (
                "Skipped vehicle assignment because request is already fulfilled."
                if alloc_status == "already_fulfilled"
                else "Skipped vehicle assignment because 0 units were allocated in supply preview."
            )
            skipped_requests.append(
                {
                    "request_id": req_id,
                    "disaster_id": alloc.get("disaster_id"),
                    "priority_score": priority_score,
                    "requested_item": alloc.get("requested_item", "Unknown Item"),
                    "allocated_quantity": _format_num(allocated_qty),
                    "reason": reason,
                    "data_label": "SIMULATED DEMO DATA",
                    "is_simulated": True,
                }
            )
            continue

        cargo_kg, cargo_note = estimate_cargo_weight_kg(alloc, requests_by_id.get(req_id))

        # Find all remaining available vehicles with enough capacity for this delivery.
        remaining_available = [
            v for v in available_pool if v["id"] not in assigned_vehicle_ids
        ]
        eligible = [v for v in remaining_available if v["capacity_kg"] >= cargo_kg]

        if not eligible:
            if not remaining_available:
                if unavailable_vehicles and not available_pool:
                    reason = (
                        f"No available vehicles for delivery ({len(unavailable_vehicles)} vehicle(s) "
                        f"unavailable/in_transit)."
                    )
                else:
                    reason = (
                        "All available vehicles have already been assigned to higher-priority deliveries "
                        "(duplicate assignment prevented)."
                    )
            else:
                max_cap = max(v["capacity_kg"] for v in remaining_available)
                reason = (
                    f"Insufficient vehicle capacity: delivery requires {_format_num(cargo_kg)} kg "
                    f"({cargo_note}), while largest remaining available vehicle holds {_format_num(max_cap)} kg."
                )

            unassigned_requests.append(
                {
                    "request_id": req_id,
                    "disaster_id": alloc.get("disaster_id"),
                    "priority_score": priority_score,
                    "priority_band": alloc.get("priority_band", "unknown"),
                    "requested_item": alloc.get("requested_item", "Unknown Item"),
                    "allocated_quantity": _format_num(allocated_qty),
                    "unit": alloc.get("unit", "units"),
                    "required_cargo_kg": _format_num(cargo_kg),
                    "cargo_estimate_note": cargo_note,
                    "reason": reason,
                    "data_label": "SIMULATED DEMO DATA",
                    "is_simulated": True,
                }
            )
            continue

        # Best-fit selection: pick the smallest sufficient available vehicle to preserve larger capacity.
        eligible.sort(key=lambda v: (v["capacity_kg"], v["id"]))
        chosen = eligible[0]
        assigned_vehicle_ids.add(chosen["id"])

        utilization_pct = (
            round((cargo_kg / chosen["capacity_kg"]) * 100.0, 1)
            if chosen["capacity_kg"] > 0
            else 0.0
        )
        selection_explanation = (
            f"Priority #{rank} (score {priority_score}/100): selected '{chosen['name']}' "
            f"({chosen['id']}, status 'available', capacity {_format_num(chosen['capacity_kg'])} kg "
            f"[{chosen['capacity_note']}]) as best-fit vehicle for {_format_num(cargo_kg)} kg cargo "
            f"({cargo_note}; {utilization_pct}% capacity used)."
        )

        assignments.append(
            {
                "request_id": req_id,
                "disaster_id": alloc.get("disaster_id"),
                "priority_score": priority_score,
                "priority_band": alloc.get("priority_band", "unknown"),
                "requested_item": alloc.get("requested_item", "Unknown Item"),
                "allocated_quantity": _format_num(allocated_qty),
                "unit": alloc.get("unit", "units"),
                "required_cargo_kg": _format_num(cargo_kg),
                "cargo_estimate_note": cargo_note,
                "vehicle_id": chosen["id"],
                "vehicle_name": chosen["name"],
                "vehicle_type": chosen["vehicle_type"],
                "vehicle_status": chosen["status"],
                "vehicle_capacity": chosen["raw_capacity"],
                "vehicle_capacity_kg": _format_num(chosen["capacity_kg"]),
                "base_location": chosen["base_location"],
                "selection_explanation": selection_explanation,
                "data_label": "SIMULATED DEMO DATA",
                "is_simulated": True,
            }
        )

    return {
        "agent": "VehicleAssignmentAgent",
        "data_mode": "SIMULATED DEMO DATA",
        "preview_only": True,
        "files_modified": False,
        "notice": (
            "Preview-only vehicle assignment on simulated demo data. "
            "No live vehicle tracking, real dispatch, or JSON file modifications occur."
        ),
        "prototype_assumptions": PROTOTYPE_CAPACITY_ASSUMPTIONS,
        "summary": {
            "total_deliverable_requests": len(assignments) + len(unassigned_requests),
            "assigned_count": len(assignments),
            "unassigned_count": len(unassigned_requests),
            "skipped_requests_count": len(skipped_requests),
            "available_vehicles_total": len(available_pool),
            "vehicles_assigned_count": len(assigned_vehicle_ids),
            "unavailable_or_in_transit_vehicles_count": len(unavailable_vehicles),
        },
        "assignments": assignments,
        "unassigned_requests": unassigned_requests,
        "skipped_requests": skipped_requests,
        "excluded_vehicles": unavailable_vehicles,
    }
