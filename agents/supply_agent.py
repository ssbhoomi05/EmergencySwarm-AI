"""Supply Management Agent (Preview-Only Allocation).

Reads simulated inventory and relief requests, orders requests by Impact
Assessment priority score (highest first), allocates only available stock
while enforcing unit consistency, and reports any shortages.

IMPORTANT: All allocations are preview-only in memory. This module never
modifies inventory or request JSON files on disk.
"""

from typing import Any

from agents.impact_agent import run_impact_assessment


def _normalize_text(value: Any) -> str:
    """Return a clean lowercase string for consistent comparisons."""
    return str(value or "").strip().lower()


def _to_non_negative_float(value: Any, default: float = 0.0) -> float:
    """Convert a value to a non-negative float, falling back to default."""
    try:
        parsed = float(value)
        return max(0.0, parsed)
    except (TypeError, ValueError):
        return default


def _format_qty(value: float) -> int | float:
    """Return an int when the float is whole, otherwise round to 2 decimals."""
    rounded = round(value, 2)
    return int(rounded) if rounded.is_integer() else rounded


def run_supply_allocation(
    disasters: list[dict[str, Any]],
    requests_data: list[dict[str, Any]],
    inventory: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate a preview-only supply allocation plan ordered by priority score.

    Never mutates caller inputs or JSON files on disk.
    """
    impact_report = run_impact_assessment(disasters, requests_data, inventory)
    requests_by_id = {
        str(req.get("id", idx)): req for idx, req in enumerate(requests_data)
    }

    # Build an in-memory copy of inventory stock so inputs and files are untouched.
    stock_entries: list[dict[str, Any]] = []
    for idx, item in enumerate(inventory):
        initial_qty = _to_non_negative_float(item.get("quantity"), default=0.0)
        stock_entries.append(
            {
                "id": item.get("id", f"INV-{idx + 1}"),
                "item_name": str(item.get("item_name") or "Unknown Item"),
                "item_key": _normalize_text(item.get("item_name")),
                "unit": str(item.get("unit") or "units").strip(),
                "unit_key": _normalize_text(item.get("unit") or "units"),
                "warehouse": item.get("warehouse", "Unknown Warehouse"),
                "initial_quantity": initial_qty,
                "remaining_quantity": initial_qty,
                "allocated_quantity": 0.0,
            }
        )

    allocations: list[dict[str, Any]] = []
    shortages: list[dict[str, Any]] = []

    fully_allocated_count = 0
    partially_allocated_count = 0
    unfulfilled_shortage_count = 0
    already_fulfilled_count = 0

    # Assessments are already sorted highest priority_score first.
    for priority_rank, assessment in enumerate(impact_report["assessments"], start=1):
        req_id = assessment["request_id"]
        original_req = requests_by_id.get(str(req_id), {})
        status = _normalize_text(assessment.get("status"))
        requested_item = assessment["requested_item"]
        item_key = _normalize_text(requested_item)
        requested_qty = _to_non_negative_float(assessment.get("requested_quantity"), 0.0)
        explicit_req_unit = original_req.get("unit")
        explicit_unit_key = _normalize_text(explicit_req_unit) if explicit_req_unit else ""

        if status == "fulfilled":
            already_fulfilled_count += 1
            allocations.append(
                {
                    "request_id": req_id,
                    "disaster_id": assessment["disaster_id"],
                    "priority_score": assessment["priority_score"],
                    "priority_band": assessment["priority_band"],
                    "requested_item": requested_item,
                    "requested_quantity": _format_qty(requested_qty),
                    "allocated_quantity": 0,
                    "shortage_quantity": 0,
                    "unit": assessment["unit"],
                    "allocation_status": "already_fulfilled",
                    "warehouse_breakdown": [],
                    "note": "Skipped allocation because request is already marked 'fulfilled'.",
                    "data_label": "SIMULATED DEMO DATA",
                    "is_simulated": True,
                }
            )
            continue

        matching_entries = [
            entry for entry in stock_entries if entry["item_key"] == item_key
        ]

        if not matching_entries:
            unit_label = str(explicit_req_unit or "units")
            unfulfilled_shortage_count += 1
            note = f"No inventory record found for '{requested_item}'."
            allocations.append(
                {
                    "request_id": req_id,
                    "disaster_id": assessment["disaster_id"],
                    "priority_score": assessment["priority_score"],
                    "priority_band": assessment["priority_band"],
                    "requested_item": requested_item,
                    "requested_quantity": _format_qty(requested_qty),
                    "allocated_quantity": 0,
                    "shortage_quantity": _format_qty(requested_qty),
                    "unit": unit_label,
                    "allocation_status": "item_not_in_inventory",
                    "warehouse_breakdown": [],
                    "note": note,
                    "data_label": "SIMULATED DEMO DATA",
                    "is_simulated": True,
                }
            )
            if requested_qty > 0:
                shortages.append(
                    {
                        "request_id": req_id,
                        "requested_item": requested_item,
                        "requested_quantity": _format_qty(requested_qty),
                        "allocated_quantity": 0,
                        "shortage_quantity": _format_qty(requested_qty),
                        "unit": unit_label,
                        "reason": note,
                    }
                )
            continue

        # Enforce consistent units between request and inventory.
        if explicit_unit_key:
            compatible_entries = [
                entry for entry in matching_entries if entry["unit_key"] == explicit_unit_key
            ]
            if not compatible_entries:
                expected_units = sorted({entry["unit"] for entry in matching_entries})
                unfulfilled_shortage_count += 1
                note = (
                    f"Unit mismatch for '{requested_item}': request uses '{explicit_req_unit}', "
                    f"but inventory uses '{', '.join(expected_units)}'. Allocation blocked to keep units consistent."
                )
                allocations.append(
                    {
                        "request_id": req_id,
                        "disaster_id": assessment["disaster_id"],
                        "priority_score": assessment["priority_score"],
                        "priority_band": assessment["priority_band"],
                        "requested_item": requested_item,
                        "requested_quantity": _format_qty(requested_qty),
                        "allocated_quantity": 0,
                        "shortage_quantity": _format_qty(requested_qty),
                        "unit": str(explicit_req_unit),
                        "allocation_status": "unit_mismatch",
                        "warehouse_breakdown": [],
                        "note": note,
                        "data_label": "SIMULATED DEMO DATA",
                        "is_simulated": True,
                    }
                )
                if requested_qty > 0:
                    shortages.append(
                        {
                            "request_id": req_id,
                            "requested_item": requested_item,
                            "requested_quantity": _format_qty(requested_qty),
                            "allocated_quantity": 0,
                            "shortage_quantity": _format_qty(requested_qty),
                            "unit": str(explicit_req_unit),
                            "reason": note,
                        }
                    )
                continue
        else:
            # When request omits a unit, adopt the first inventory entry's unit and stay consistent.
            primary_unit_key = matching_entries[0]["unit_key"]
            compatible_entries = [
                entry for entry in matching_entries if entry["unit_key"] == primary_unit_key
            ]

        unit_label = compatible_entries[0]["unit"]
        remaining_need = requested_qty
        allocated_total = 0.0
        warehouse_breakdown: list[dict[str, Any]] = []

        for entry in compatible_entries:
            if remaining_need <= 0:
                break
            available_now = max(0.0, entry["remaining_quantity"])
            if available_now <= 0:
                continue

            take_qty = min(remaining_need, available_now)
            entry["remaining_quantity"] = round(available_now - take_qty, 6)
            entry["allocated_quantity"] = round(entry["allocated_quantity"] + take_qty, 6)
            allocated_total = round(allocated_total + take_qty, 6)
            remaining_need = round(remaining_need - take_qty, 6)

            warehouse_breakdown.append(
                {
                    "inventory_id": entry["id"],
                    "warehouse": entry["warehouse"],
                    "allocated_quantity": _format_qty(take_qty),
                    "unit": unit_label,
                }
            )

        shortage_qty = max(0.0, round(requested_qty - allocated_total, 6))
        remaining_after = round(
            sum(entry["remaining_quantity"] for entry in compatible_entries), 6
        )
        priority_score = assessment["priority_score"]

        if shortage_qty == 0 and requested_qty > 0:
            allocation_status = "allocated_full"
            fully_allocated_count += 1
            note = (
                f"Priority #{priority_rank} (score {priority_score}/100): "
                f"fully allocated {_format_qty(allocated_total)} {unit_label}; "
                f"{_format_qty(remaining_after)} {unit_label} remaining in stock."
            )
        elif allocated_total > 0 and shortage_qty > 0:
            allocation_status = "allocated_partial"
            partially_allocated_count += 1
            note = (
                f"Priority #{priority_rank} (score {priority_score}/100): "
                f"partially allocated remaining {_format_qty(allocated_total)} {unit_label}; "
                f"shortage of {_format_qty(shortage_qty)} {unit_label} due to insufficient stock."
            )
        elif requested_qty == 0:
            allocation_status = "zero_requested"
            note = "Requested quantity is 0; no stock allocated."
        else:
            allocation_status = "shortage"
            unfulfilled_shortage_count += 1
            note = (
                f"Priority #{priority_rank} (score {priority_score}/100): "
                f"insufficient stock (0 {unit_label} remaining); "
                f"shortage of {_format_qty(shortage_qty)} {unit_label}."
            )

        allocations.append(
            {
                "request_id": req_id,
                "disaster_id": assessment["disaster_id"],
                "priority_score": assessment["priority_score"],
                "priority_band": assessment["priority_band"],
                "requested_item": requested_item,
                "requested_quantity": _format_qty(requested_qty),
                "allocated_quantity": _format_qty(allocated_total),
                "shortage_quantity": _format_qty(shortage_qty),
                "unit": unit_label,
                "allocation_status": allocation_status,
                "warehouse_breakdown": warehouse_breakdown,
                "note": note,
                "data_label": "SIMULATED DEMO DATA",
                "is_simulated": True,
            }
        )

        if shortage_qty > 0:
            shortages.append(
                {
                    "request_id": req_id,
                    "requested_item": requested_item,
                    "requested_quantity": _format_qty(requested_qty),
                    "allocated_quantity": _format_qty(allocated_total),
                    "shortage_quantity": _format_qty(shortage_qty),
                    "unit": unit_label,
                    "reason": note,
                }
            )

    inventory_preview = [
        {
            "id": entry["id"],
            "item_name": entry["item_name"],
            "warehouse": entry["warehouse"],
            "unit": entry["unit"],
            "initial_quantity": _format_qty(entry["initial_quantity"]),
            "allocated_quantity": _format_qty(entry["allocated_quantity"]),
            "remaining_quantity": _format_qty(entry["remaining_quantity"]),
        }
        for entry in stock_entries
    ]

    return {
        "agent": "SupplyManagementAgent",
        "data_mode": "SIMULATED DEMO DATA",
        "preview_only": True,
        "files_modified": False,
        "notice": (
            "Preview-only allocation on simulated demo data. "
            "No JSON inventory or request files were modified."
        ),
        "summary": {
            "total_requests_evaluated": len(allocations),
            "pending_requests_processed": len(allocations) - already_fulfilled_count,
            "already_fulfilled_count": already_fulfilled_count,
            "fully_allocated_count": fully_allocated_count,
            "partially_allocated_count": partially_allocated_count,
            "unfulfilled_shortage_count": unfulfilled_shortage_count,
            "shortage_records_count": len(shortages),
        },
        "allocations": allocations,
        "shortages": shortages,
        "inventory_preview": inventory_preview,
    }
