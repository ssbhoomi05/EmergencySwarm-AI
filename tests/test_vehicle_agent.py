"""Unit and API tests for Phase 3 Vehicle Assignment Agent."""

import unittest
from pathlib import Path

from agents.vehicle_agent import run_vehicle_assignment
from app import DATA_DIR, app


class TestVehicleAssignmentAgent(unittest.TestCase):
    """Tests for capacity matching, priority order, availability, and uniqueness."""

    def test_successful_vehicle_assignment(self):
        supply_result = {
            "allocations": [
                {
                    "request_id": "REQ-1",
                    "disaster_id": "DIS-1",
                    "priority_score": 82.0,
                    "priority_band": "critical",
                    "requested_item": "Clean Drinking Water Packs",
                    "allocated_quantity": 300,
                    "unit": "liters",
                    "allocation_status": "allocated_full",
                }
            ]
        }
        vehicles = [
            {
                "id": "VEH-1",
                "name": "All-Terrain Utility 02",
                "vehicle_type": "utility_4x4",
                "status": "available",
                "capacity": "1.5 tons",
                "base_location": "Central Depot",
            }
        ]

        result = run_vehicle_assignment(supply_result, vehicles)
        self.assertTrue(result["preview_only"])
        self.assertFalse(result["files_modified"])
        self.assertEqual(result["data_mode"], "SIMULATED DEMO DATA")
        self.assertEqual(result["summary"]["assigned_count"], 1)
        self.assertEqual(result["summary"]["unassigned_count"], 0)

        assignment = result["assignments"][0]
        self.assertEqual(assignment["request_id"], "REQ-1")
        self.assertEqual(assignment["vehicle_id"], "VEH-1")
        self.assertEqual(assignment["required_cargo_kg"], 300)
        self.assertEqual(assignment["vehicle_capacity_kg"], 1500)
        self.assertIn("All-Terrain Utility 02", assignment["selection_explanation"])
        self.assertTrue(assignment["is_simulated"])

    def test_insufficient_vehicle_capacity(self):
        supply_result = {
            "allocations": [
                {
                    "request_id": "REQ-HEAVY",
                    "disaster_id": "DIS-1",
                    "priority_score": 88.0,
                    "priority_band": "critical",
                    "requested_item": "All-Weather Family Tents",
                    "allocated_quantity": 100,
                    "unit": "tents",
                    "required_cargo_kg": 1800,
                    "allocation_status": "allocated_full",
                }
            ]
        }
        vehicles = [
            {
                "id": "VEH-SMALL",
                "name": "Light Van",
                "vehicle_type": "van",
                "status": "available",
                "capacity": "500 kg",
            }
        ]

        result = run_vehicle_assignment(supply_result, vehicles)
        self.assertEqual(result["summary"]["assigned_count"], 0)
        self.assertEqual(result["summary"]["unassigned_count"], 1)

        unassigned = result["unassigned_requests"][0]
        self.assertEqual(unassigned["request_id"], "REQ-HEAVY")
        self.assertEqual(unassigned["required_cargo_kg"], 1800)
        self.assertIn("Insufficient vehicle capacity", unassigned["reason"])

    def test_vehicle_already_in_transit_never_assigned(self):
        supply_result = {
            "allocations": [
                {
                    "request_id": "REQ-1",
                    "disaster_id": "DIS-1",
                    "priority_score": 75.0,
                    "priority_band": "critical",
                    "requested_item": "Clean Drinking Water Packs",
                    "allocated_quantity": 400,
                    "unit": "liters",
                    "allocation_status": "allocated_full",
                }
            ]
        }
        vehicles = [
            {
                "id": "VEH-TRANSIT",
                "name": "Supply Cargo Truck 04",
                "vehicle_type": "truck",
                "status": "in_transit",
                "capacity": "5 tons",
            },
            {
                "id": "VEH-MAINT",
                "name": "Reserve Truck 05",
                "vehicle_type": "truck",
                "status": "maintenance",
                "capacity": "3 tons",
            },
        ]

        result = run_vehicle_assignment(supply_result, vehicles)
        self.assertEqual(result["summary"]["assigned_count"], 0)
        self.assertEqual(result["summary"]["unassigned_count"], 1)
        self.assertEqual(result["summary"]["unavailable_or_in_transit_vehicles_count"], 2)
        self.assertEqual(len(result["excluded_vehicles"]), 2)
        self.assertIn("No available vehicles", result["unassigned_requests"][0]["reason"])

    def test_prevent_duplicate_vehicle_assignments(self):
        supply_result = {
            "allocations": [
                {
                    "request_id": "REQ-HIGH",
                    "disaster_id": "DIS-1",
                    "priority_score": 90.0,
                    "priority_band": "critical",
                    "requested_item": "Emergency Medical Kits",
                    "allocated_quantity": 40,
                    "unit": "kits",
                    "allocation_status": "allocated_full",
                },
                {
                    "request_id": "REQ-MED",
                    "disaster_id": "DIS-2",
                    "priority_score": 60.0,
                    "priority_band": "high",
                    "requested_item": "Clean Drinking Water Packs",
                    "allocated_quantity": 200,
                    "unit": "liters",
                    "allocation_status": "allocated_full",
                },
            ]
        }
        vehicles = [
            {
                "id": "VEH-ONLY-ONE",
                "name": "All-Terrain Utility 01",
                "vehicle_type": "utility_4x4",
                "status": "available",
                "capacity": "1.5 tons",
            }
        ]

        result = run_vehicle_assignment(supply_result, vehicles)
        self.assertEqual(result["summary"]["assigned_count"], 1)
        self.assertEqual(result["summary"]["unassigned_count"], 1)
        self.assertEqual(result["summary"]["vehicles_assigned_count"], 1)
        self.assertEqual(result["assignments"][0]["request_id"], "REQ-HIGH")
        self.assertEqual(result["assignments"][0]["vehicle_id"], "VEH-ONLY-ONE")
        self.assertEqual(result["unassigned_requests"][0]["request_id"], "REQ-MED")
        self.assertIn("already been assigned", result["unassigned_requests"][0]["reason"])

    def test_multiple_requests_ordered_by_priority(self):
        # Place lower-priority request first in input allocations to confirm priority sorting.
        supply_result = {
            "allocations": [
                {
                    "request_id": "REQ-LOW",
                    "disaster_id": "DIS-2",
                    "priority_score": 30.0,
                    "priority_band": "medium",
                    "requested_item": "Clean Drinking Water Packs",
                    "allocated_quantity": 250,
                    "unit": "liters",
                    "allocation_status": "allocated_full",
                },
                {
                    "request_id": "REQ-CRITICAL",
                    "disaster_id": "DIS-1",
                    "priority_score": 92.0,
                    "priority_band": "critical",
                    "requested_item": "Emergency Medical Kits",
                    "allocated_quantity": 50,
                    "unit": "kits",
                    "allocation_status": "allocated_full",
                },
            ]
        }
        vehicles = [
            {
                "id": "VEH-SINGLE",
                "name": "Utility Vehicle",
                "vehicle_type": "utility_4x4",
                "status": "available",
                "capacity": "1000 kg",
            }
        ]

        result = run_vehicle_assignment(supply_result, vehicles)
        self.assertEqual(result["assignments"][0]["request_id"], "REQ-CRITICAL")
        self.assertIn("Priority #1", result["assignments"][0]["selection_explanation"])
        self.assertEqual(result["unassigned_requests"][0]["request_id"], "REQ-LOW")


class TestVehicleAssignmentApi(unittest.TestCase):
    """Tests for POST /api/agents/vehicle-assignment validation and file safety."""

    def setUp(self):
        self.client = app.test_client()

    def test_vehicle_assignment_endpoint_validation_and_preview_only(self):
        veh_path = Path(DATA_DIR) / "vehicles.json"
        req_path = Path(DATA_DIR) / "requests.json"
        inv_path = Path(DATA_DIR) / "inventory.json"

        veh_before = veh_path.read_text(encoding="utf-8")
        req_before = req_path.read_text(encoding="utf-8")
        inv_before = inv_path.read_text(encoding="utf-8")

        # Invalid JSON body returns 400
        bad_json = self.client.post(
            "/api/agents/vehicle-assignment",
            data="{invalid json",
            content_type="application/json",
        )
        self.assertEqual(bad_json.status_code, 400)

        # Invalid field type returns 400
        bad_type = self.client.post(
            "/api/agents/vehicle-assignment",
            json={"vehicles": "not-a-list"},
        )
        self.assertEqual(bad_type.status_code, 400)

        # Default simulated demo run succeeds and never assigns VEH-SIM-003 (in_transit)
        resp = self.client.post("/api/agents/vehicle-assignment")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["preview_only"])
        self.assertFalse(body["files_modified"])
        self.assertEqual(body["data_mode"], "SIMULATED DEMO DATA")

        assigned_ids = {item["vehicle_id"] for item in body["assignments"]}
        self.assertEqual(len(assigned_ids), len(body["assignments"]))
        self.assertNotIn("VEH-SIM-003", assigned_ids)

        # Verify JSON files on disk remain completely unmodified.
        self.assertEqual(veh_path.read_text(encoding="utf-8"), veh_before)
        self.assertEqual(req_path.read_text(encoding="utf-8"), req_before)
        self.assertEqual(inv_path.read_text(encoding="utf-8"), inv_before)


if __name__ == "__main__":
    unittest.main()
