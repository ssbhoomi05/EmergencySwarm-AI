"""EmergencySwarm AI - Flask Backend (Initial Demo Setup).

Serves the emergency operations dashboard frontend and provides JSON API
endpoints backed by simulated demo JSON files in the data/ folder.
"""

import os
import json
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory

from agents.impact_agent import run_impact_assessment
from agents.supply_agent import run_supply_allocation
from agents.vehicle_agent import run_vehicle_assignment

# Base paths resolved relative to this file so the app runs from any directory.
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PUBLIC_DIR = BASE_DIR / "public"

# Serve static assets (CSS, JS) directly from the public/ directory.
app = Flask(__name__, static_folder=str(PUBLIC_DIR), static_url_path="")


def load_json_file(filename):
    """Load and return parsed JSON list data from the data/ directory."""
    file_path = DATA_DIR / filename
    if not file_path.exists():
        raise FileNotFoundError(f"Demo data file not found: {filename}")

    with file_path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError(f"Expected a JSON list in {filename}")

    return data


@app.get("/")
def serve_dashboard():
    """Serve the main dashboard HTML page at http://127.0.0.1:5000/."""
    return send_from_directory(PUBLIC_DIR, "index.html")


@app.get("/api/health")
def health_check():
    """Return a JSON response confirming the Flask backend is running."""
    return jsonify(
        {
            "status": "ok",
            "service": "EmergencySwarm AI",
            "message": "Flask backend is running.",
            "data_mode": "SIMULATED DEMO DATA",
        }
    )


@app.get("/api/dashboard")
def get_dashboard_summary():
    """Return summary counts from the simulated demo JSON files."""
    try:
        disasters = load_json_file("disasters.json")
        requests_data = load_json_file("requests.json")
        vehicles = load_json_file("vehicles.json")
        inventory = load_json_file("inventory.json")
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to load dashboard data: {exc}"}), 500

    pending_requests_count = sum(
        1 for item in requests_data if item.get("status") == "pending"
    )
    available_vehicles_count = sum(
        1 for item in vehicles if item.get("status") == "available"
    )

    return jsonify(
        {
            "data_mode": "SIMULATED DEMO DATA",
            "notice": "All counts represent simulated demo records, not live emergency alerts.",
            "disasters_count": len(disasters),
            "pending_requests_count": pending_requests_count,
            "available_vehicles_count": available_vehicles_count,
            "inventory_records_count": len(inventory),
        }
    )


@app.get("/api/disasters")
def get_disasters():
    """Return all simulated disaster records from data/disasters.json."""
    try:
        disasters = load_json_file("disasters.json")
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to load disaster records: {exc}"}), 500

    return jsonify(
        {
            "data_mode": "SIMULATED DEMO DATA",
            "notice": "Records below are simulated demo scenarios for hackathon testing.",
            "count": len(disasters),
            "disasters": disasters,
        }
    )


def _extract_agent_inputs():
    """Parse optional JSON overrides or load simulated demo JSON files."""
    if request.data:
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return None, (
                jsonify({"error": "Request body must be a JSON object."}),
                400,
            )
    else:
        payload = {}

    file_map = {
        "disasters": "disasters.json",
        "requests": "requests.json",
        "inventory": "inventory.json",
    }
    loaded = {}

    for key, filename in file_map.items():
        if key in payload:
            if not isinstance(payload[key], list):
                return None, (
                    jsonify({"error": f"Field '{key}' must be a JSON list."}),
                    400,
                )
            loaded[key] = payload[key]
        else:
            loaded[key] = load_json_file(filename)

    return loaded, None


@app.post("/api/agents/impact-assessment")
def impact_assessment_endpoint():
    """Run the Impact Assessment Agent on simulated demo or provided records."""
    try:
        inputs, error_response = _extract_agent_inputs()
        if error_response:
            return error_response
        result = run_impact_assessment(
            inputs["disasters"],
            inputs["requests"],
            inputs["inventory"],
        )
        return jsonify(result)
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to run impact assessment: {exc}"}), 500


@app.post("/api/agents/supply-allocation")
def supply_allocation_endpoint():
    """Run a preview-only Supply Management Agent allocation without modifying files."""
    try:
        inputs, error_response = _extract_agent_inputs()
        if error_response:
            return error_response
        result = run_supply_allocation(
            inputs["disasters"],
            inputs["requests"],
            inputs["inventory"],
        )
        return jsonify(result)
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to run supply allocation preview: {exc}"}), 500


@app.post("/api/agents/vehicle-assignment")
def vehicle_assignment_endpoint():
    """Run a preview-only Vehicle Assignment Agent without modifying files."""
    try:
        if request.data:
            payload = request.get_json(silent=True)
            if not isinstance(payload, dict):
                return jsonify({"error": "Request body must be a JSON object."}), 400
        else:
            payload = {}

        # Validate optional list-of-object overrides cleanly.
        for key in ("disasters", "requests", "inventory", "vehicles", "allocations"):
            if key in payload:
                if not isinstance(payload[key], list) or any(
                    not isinstance(item, dict) for item in payload[key]
                ):
                    return (
                        jsonify({"error": f"Field '{key}' must be a JSON list of objects."}),
                        400,
                    )

        vehicles = (
            payload["vehicles"]
            if "vehicles" in payload
            else load_json_file("vehicles.json")
        )
        requests_data = (
            payload["requests"]
            if "requests" in payload
            else load_json_file("requests.json")
        )

        if "allocations" in payload:
            supply_result = {"allocations": payload["allocations"]}
        else:
            disasters = (
                payload["disasters"]
                if "disasters" in payload
                else load_json_file("disasters.json")
            )
            inventory = (
                payload["inventory"]
                if "inventory" in payload
                else load_json_file("inventory.json")
            )
            supply_result = run_supply_allocation(disasters, requests_data, inventory)

        result = run_vehicle_assignment(supply_result, vehicles, requests_data)
        return jsonify(result)
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to run vehicle assignment preview: {exc}"}), 500


@app.post("/api/workflow/full")
def full_workflow_endpoint():
    """Run Impact -> Supply -> Vehicle agents in one preview-only workflow."""
    try:
        inputs, error_response = _extract_agent_inputs()
        if error_response:
            return error_response

        vehicles = load_json_file("vehicles.json")

        impact_result = run_impact_assessment(
            inputs["disasters"],
            inputs["requests"],
            inputs["inventory"],
        )
        supply_result = run_supply_allocation(
            inputs["disasters"],
            inputs["requests"],
            inputs["inventory"],
        )
        vehicle_result = run_vehicle_assignment(
            supply_result,
            vehicles,
            inputs["requests"],
        )

        supply_summary = supply_result.get("summary", {})
        vehicle_summary = vehicle_result.get("summary", {})

        return jsonify(
            {
                "workflow": "FullEmergencyResponse",
                "data_mode": "SIMULATED DEMO DATA",
                "preview_only": True,
                "files_modified": False,
                "notice": (
                    "Preview-only workflow on simulated demo data. "
                    "No JSON files were modified."
                ),
                "steps_completed": [
                    "impact_assessment",
                    "supply_allocation",
                    "vehicle_assignment",
                ],
                "summary": {
                    "requests_assessed": impact_result.get("assessed_count", 0),
                    "fully_allocated": supply_summary.get("fully_allocated_count", 0),
                    "partially_allocated": supply_summary.get("partially_allocated_count", 0),
                    "vehicles_assigned": vehicle_summary.get("assigned_count", 0),
                    "unassigned": vehicle_summary.get("unassigned_count", 0),
                },
                "impact_assessment": impact_result,
                "supply_allocation": supply_result,
                "vehicle_assignment": vehicle_result,
            }
        )
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as exc:
        return jsonify({"error": f"Failed to run full workflow: {exc}"}), 500
        
if __name__ == "__main__":
    # Debug mode is OFF by default; enable locally with: $env:FLASK_DEBUG="1"
    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )