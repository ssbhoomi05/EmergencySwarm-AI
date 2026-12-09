"""Unit and API tests for EmergencySwarm AI Phase 2 agents and existing routes."""

import json
import unittest
from pathlib import Path

from agents.impact_agent import PROTOTYPE_WEIGHTS, run_impact_assessment
from agents.supply_agent import run_supply_allocation
from app import DATA_DIR, app


class TestImpactAssessmentAgent(unittest.TestCase):
    """Tests for priority score calculation and factor explanations."""

    def test_priority_calculation_factors_and_bounds(self):
        disasters = [
            {"id": "D1", "type": "flood", "severity": "critical", "location": "Sector A"},
            {"id": "D2", "type": "wildfire", "severity": "low", "location": "Sector B"},
        ]
        inventory = [
            {"id": "I1", "item_name": "Clean Water", "quantity": 100, "unit": "liters"}
        ]
        requests_data = [
            {
                "id": "R-HIGH",
                "disaster_id": "D1",
                "requested_item": "Clean Water",
                "quantity": 200,
                "priority": "critical",
                "status": "pending",
                "waiting_hours": 48,
            },
            {
                "id": "R-LOW",
                "disaster_id": "D2",
                "requested_item": "Clean Water",
                "quantity": 20,
                "priority": "low",
                "status": "pending",
                "waiting_hours": 0,
            },
            {
                "id": "R-DONE",
                "disaster_id": "D1",
                "requested_item": "Clean Water",
                "quantity": 50,
                "priority": "critical",
                "status": "fulfilled",
                "waiting_hours": 24,
            },
        ]

        report = run_impact_assessment(disasters, requests_data, inventory)
        self.assertEqual(report["data_mode"], "SIMULATED DEMO DATA")
        self.assertEqual(report["prototype_assumptions"], PROTOTYPE_WEIGHTS)
        self.assertEqual(report["assessed_count"], 3)

        by_id = {item["request_id"]: item for item in report["assessments"]}

        # R-HIGH: 35 (critical) + 30 (critical) + 10 (50% shortage -> 20 * 0.5) + 15 (48h) = 90.0
        high = by_id["R-HIGH"]
        self.assertEqual(high["priority_score"], 90.0)
        self.assertEqual(high["factors"]["unmet_supply_need"]["points"], 10.0)
        self.assertEqual(high["priority_band"], "critical")
        self.assertIn("disaster_severity", high["factors"])
        self.assertIn("request_urgency", high["factors"])
        self.assertIn("unmet_supply_need", high["factors"])
        self.assertIn("waiting_time", high["factors"])
        self.assertIn("Score 90.0/100", high["summary_explanation"])

        # R-LOW: 8 (low) + 6 (low) + 0.0 (20 <= 100 available, no shortage) + 0 = 14.0
        low = by_id["R-LOW"]
        self.assertEqual(low["priority_score"], 14.0)
        self.assertEqual(low["factors"]["unmet_supply_need"]["points"], 0.0)
        self.assertEqual(low["priority_band"], "low")

        # Fulfilled requests receive 0 active priority score.
        done = by_id["R-DONE"]
        self.assertEqual(done["priority_score"], 0.0)

        # Assessments are sorted highest priority first.
        ordered_ids = [item["request_id"] for item in report["assessments"]]
        self.assertEqual(ordered_ids, ["R-HIGH", "R-LOW", "R-DONE"])

    def test_zero_shortage_unmet_supply_need_score_is_zero(self):
        disasters = [{"id": "D1", "severity": "high"}]
        inventory = [
            {"id": "I1", "item_name": "Clean Drinking Water Packs", "quantity": 500, "unit": "liters"}
        ]
        requests_data = [
            {
                "id": "R-EXACT",
                "disaster_id": "D1",
                "requested_item": "Clean Drinking Water Packs",
                "quantity": 500,
                "priority": "high",
                "status": "pending",
                "waiting_hours": 0,
            },
            {
                "id": "R-SURPLUS",
                "disaster_id": "D1",
                "requested_item": "Clean Drinking Water Packs",
                "quantity": 150,
                "priority": "high",
                "status": "pending",
                "waiting_hours": 0,
            },
        ]

        report = run_impact_assessment(disasters, requests_data, inventory)
        for item in report["assessments"]:
            unmet_factor = item["factors"]["unmet_supply_need"]
            self.assertEqual(unmet_factor["points"], 0.0)
            self.assertEqual(unmet_factor["input"]["shortage"], 0.0)
            self.assertIn("meets requested quantity", unmet_factor["explanation"])
            self.assertGreaterEqual(item["priority_score"], 0.0)
            self.assertLessEqual(item["priority_score"], 100.0)

    def test_waiting_time_scoring_and_demo_requests(self):
        disasters = [{"id": "D1", "severity": "low"}]
        inventory = [{"id": "I1", "item_name": "Water", "quantity": 100, "unit": "liters"}]
        requests_data = [
            {"id": "W0", "disaster_id": "D1", "requested_item": "Water", "quantity": 10, "priority": "low", "status": "pending", "waiting_hours": 0},
            {"id": "W24", "disaster_id": "D1", "requested_item": "Water", "quantity": 10, "priority": "low", "status": "pending", "waiting_hours": 24},
            {"id": "W48", "disaster_id": "D1", "requested_item": "Water", "quantity": 10, "priority": "low", "status": "pending", "waiting_hours": 48},
            {"id": "W72", "disaster_id": "D1", "requested_item": "Water", "quantity": 10, "priority": "low", "status": "pending", "waiting_hours": 72},
        ]

        report = run_impact_assessment(disasters, requests_data, inventory)
        by_id = {item["request_id"]: item for item in report["assessments"]}
        self.assertEqual(by_id["W0"]["factors"]["waiting_time"]["points"], 0.0)
        self.assertEqual(by_id["W24"]["factors"]["waiting_time"]["points"], 7.5)
        self.assertEqual(by_id["W48"]["factors"]["waiting_time"]["points"], 15.0)
        self.assertEqual(by_id["W72"]["factors"]["waiting_time"]["points"], 15.0)
        self.assertLessEqual(by_id["W72"]["priority_score"], 100.0)

        # Verify demo requests.json includes waiting_hours on pending requests.
        demo_requests = json.loads((Path(DATA_DIR) / "requests.json").read_text(encoding="utf-8"))
        pending = [req for req in demo_requests if req.get("status") == "pending"]
        self.assertTrue(all("waiting_hours" in req and req["waiting_hours"] > 0 for req in pending))


class TestSupplyManagementAgent(unittest.TestCase):
    """Tests for priority-first allocation, shortages, and over-allocation prevention."""

    def test_insufficient_inventory_reports_shortage(self):
        disasters = [{"id": "D1", "severity": "high", "location": "Sector A"}]
        inventory = [
            {"id": "I1", "item_name": "Medical Kits", "quantity": 40, "unit": "kits"}
        ]
        requests_data = [
            {
                "id": "R1",
                "disaster_id": "D1",
                "requested_item": "Medical Kits",
                "quantity": 100,
                "priority": "high",
                "status": "pending",
            }
        ]

        result = run_supply_allocation(disasters, requests_data, inventory)
        self.assertTrue(result["preview_only"])
        self.assertFalse(result["files_modified"])

        alloc = result["allocations"][0]
        self.assertEqual(alloc["allocated_quantity"], 40)
        self.assertEqual(alloc["shortage_quantity"], 60)
        self.assertEqual(alloc["unit"], "kits")
        self.assertEqual(alloc["allocation_status"], "allocated_partial")

        self.assertEqual(len(result["shortages"]), 1)
        self.assertEqual(result["shortages"][0]["shortage_quantity"], 60)
        self.assertEqual(result["inventory_preview"][0]["remaining_quantity"], 0)

    def test_multiple_requests_prioritize_higher_score_and_prevent_overallocation(self):
        disasters = [
            {"id": "D-CRIT", "severity": "critical", "location": "Zone 1"},
            {"id": "D-MOD", "severity": "moderate", "location": "Zone 2"},
        ]
        inventory = [
            {
                "id": "I1",
                "item_name": "Family Tents",
                "quantity": 50,
                "unit": "tents",
                "warehouse": "Central Depot",
            }
        ]
        # Lower priority request is placed first in input list to confirm sorting works.
        requests_data = [
            {
                "id": "REQ-LOW",
                "disaster_id": "D-MOD",
                "requested_item": "Family Tents",
                "quantity": 40,
                "priority": "low",
                "status": "pending",
                "waiting_hours": 2,
            },
            {
                "id": "REQ-HIGH",
                "disaster_id": "D-CRIT",
                "requested_item": "Family Tents",
                "quantity": 35,
                "priority": "critical",
                "status": "pending",
                "waiting_hours": 12,
            },
            {
                "id": "REQ-EXTRA",
                "disaster_id": "D-MOD",
                "requested_item": "Family Tents",
                "quantity": 25,
                "priority": "low",
                "status": "pending",
                "waiting_hours": 0,
            },
        ]

        result = run_supply_allocation(disasters, requests_data, inventory)
        allocs = result["allocations"]

        # Highest priority request must be processed first and receive full 35 tents.
        self.assertEqual(allocs[0]["request_id"], "REQ-HIGH")
        self.assertEqual(allocs[0]["allocated_quantity"], 35)
        self.assertEqual(allocs[0]["shortage_quantity"], 0)
        self.assertEqual(allocs[0]["allocation_status"], "allocated_full")

        # Next request gets only the remaining 15 tents (40 requested -> 25 shortage).
        self.assertEqual(allocs[1]["request_id"], "REQ-LOW")
        self.assertEqual(allocs[1]["allocated_quantity"], 15)
        self.assertEqual(allocs[1]["shortage_quantity"], 25)
        self.assertEqual(allocs[1]["allocation_status"], "allocated_partial")

        # Third request gets 0 tents because stock is exhausted.
        self.assertEqual(allocs[2]["request_id"], "REQ-EXTRA")
        self.assertEqual(allocs[2]["allocated_quantity"], 0)
        self.assertEqual(allocs[2]["shortage_quantity"], 25)
        self.assertEqual(allocs[2]["allocation_status"], "shortage")

        # Total allocated never exceeds initial 50 tents, and caller inventory is unchanged.
        total_allocated = sum(item["allocated_quantity"] for item in allocs)
        self.assertEqual(total_allocated, 50)
        self.assertEqual(inventory[0]["quantity"], 50)
        self.assertEqual(result["inventory_preview"][0]["remaining_quantity"], 0)

    def test_unit_mismatch_blocks_inconsistent_allocation(self):
        disasters = [{"id": "D1", "severity": "high"}]
        inventory = [
            {"id": "I1", "item_name": "Clean Drinking Water Packs", "quantity": 500, "unit": "liters"}
        ]
        requests_data = [
            {
                "id": "R1",
                "disaster_id": "D1",
                "requested_item": "Clean Drinking Water Packs",
                "quantity": 100,
                "unit": "boxes",
                "priority": "high",
                "status": "pending",
            }
        ]

        result = run_supply_allocation(disasters, requests_data, inventory)
        alloc = result["allocations"][0]
        self.assertEqual(alloc["allocation_status"], "unit_mismatch")
        self.assertEqual(alloc["allocated_quantity"], 0)
        self.assertEqual(alloc["shortage_quantity"], 100)
        self.assertEqual(result["inventory_preview"][0]["remaining_quantity"], 500)

    def test_multi_disaster_water_competition_500_litres(self):
        # Simulated scenario: 500 litres drinking water shared by Flood (400L) and Cyclone (300L).
        disasters = [
            {"id": "DIS-FLOOD", "type": "flood", "severity": "critical", "location": "Flood Area"},
            {"id": "DIS-CYCLONE", "type": "cyclone", "severity": "high", "location": "Cyclone Area"},
        ]
        inventory = [
            {
                "id": "INV-WATER",
                "item_name": "Clean Drinking Water Packs",
                "quantity": 500,
                "unit": "liters",
                "warehouse": "North Hub",
                "data_label": "SIMULATED DEMO DATA",
                "is_simulated": True,
            }
        ]
        # Place Cyclone request first to prove higher-priority Flood request still runs first.
        requests_data = [
            {
                "id": "REQ-CYCLONE",
                "disaster_id": "DIS-CYCLONE",
                "disaster_type": "cyclone",
                "requested_item": "Clean Drinking Water Packs",
                "quantity": 300,
                "unit": "liters",
                "priority": "high",
                "status": "pending",
                "waiting_hours": 6,
                "location": "Cyclone Area",
                "data_label": "SIMULATED DEMO DATA",
                "is_simulated": True,
            },
            {
                "id": "REQ-FLOOD",
                "disaster_id": "DIS-FLOOD",
                "disaster_type": "flood",
                "requested_item": "Clean Drinking Water Packs",
                "quantity": 400,
                "unit": "liters",
                "priority": "critical",
                "status": "pending",
                "waiting_hours": 18,
                "location": "Flood Area",
                "data_label": "SIMULATED DEMO DATA",
                "is_simulated": True,
            },
        ]

        result = run_supply_allocation(disasters, requests_data, inventory)
        self.assertTrue(result["preview_only"])
        self.assertFalse(result["files_modified"])

        allocs = result["allocations"]
        self.assertEqual(len(allocs), 2)

        # Higher-priority Flood Area request is processed first and receives 400 litres.
        self.assertEqual(allocs[0]["request_id"], "REQ-FLOOD")
        self.assertEqual(allocs[0]["allocated_quantity"], 400)
        self.assertEqual(allocs[0]["shortage_quantity"], 0)
        self.assertEqual(allocs[0]["allocation_status"], "allocated_full")
        self.assertIn("Priority #1", allocs[0]["note"])

        # Cyclone Area request receives only the remaining 100 litres and reports 200L shortage.
        self.assertEqual(allocs[1]["request_id"], "REQ-CYCLONE")
        self.assertEqual(allocs[1]["allocated_quantity"], 100)
        self.assertEqual(allocs[1]["shortage_quantity"], 200)
        self.assertEqual(allocs[1]["allocation_status"], "allocated_partial")
        self.assertIn("Priority #2", allocs[1]["note"])
        self.assertIn("shortage of 200 liters", allocs[1]["note"])

        # Total allocated never exceeds 500 litres and input inventory remains untouched.
        total_allocated = sum(item["allocated_quantity"] for item in allocs)
        self.assertEqual(total_allocated, 500)
        self.assertEqual(len(result["shortages"]), 1)
        self.assertEqual(result["shortages"][0]["shortage_quantity"], 200)
        self.assertEqual(result["inventory_preview"][0]["remaining_quantity"], 0)
        self.assertEqual(inventory[0]["quantity"], 500)


class TestFlaskApiAndPreservation(unittest.TestCase):
    """Tests for Phase 2 endpoints, preview-only file safety, and existing routes."""

    def setUp(self):
        self.client = app.test_client()

    def test_existing_dashboard_and_api_endpoints_still_work(self):
        with self.client.get("/") as root_resp:
            self.assertEqual(root_resp.status_code, 200)
        with self.client.get("/css/style.css") as css_resp:
            self.assertEqual(css_resp.status_code, 200)
        with self.client.get("/js/app.js") as js_resp:
            self.assertEqual(js_resp.status_code, 200)

        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "ok")

        dashboard = self.client.get("/api/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        dash_json = dashboard.get_json()
        self.assertEqual(dash_json["disasters_count"], 4)
        self.assertEqual(dash_json["pending_requests_count"], 3)
        self.assertEqual(dash_json["available_vehicles_count"], 3)
        self.assertEqual(dash_json["inventory_records_count"], 5)

        disasters = self.client.get("/api/disasters")
        self.assertEqual(disasters.status_code, 200)
        self.assertEqual(disasters.get_json()["count"], 4)

    def test_impact_assessment_and_supply_allocation_endpoints_preview_only(self):
        inv_path = Path(DATA_DIR) / "inventory.json"
        req_path = Path(DATA_DIR) / "requests.json"
        inv_before = inv_path.read_text(encoding="utf-8")
        req_before = req_path.read_text(encoding="utf-8")

        impact_resp = self.client.post("/api/agents/impact-assessment")
        self.assertEqual(impact_resp.status_code, 200)
        impact_json = impact_resp.get_json()
        self.assertEqual(impact_json["data_mode"], "SIMULATED DEMO DATA")
        self.assertEqual(impact_json["assessed_count"], 4)

        supply_resp = self.client.post("/api/agents/supply-allocation")
        self.assertEqual(supply_resp.status_code, 200)
        supply_json = supply_resp.get_json()
        self.assertTrue(supply_json["preview_only"])
        self.assertFalse(supply_json["files_modified"])
        self.assertEqual(supply_json["data_mode"], "SIMULATED DEMO DATA")

        # Ensure demo JSON files were not modified on disk.
        self.assertEqual(inv_path.read_text(encoding="utf-8"), inv_before)
        self.assertEqual(req_path.read_text(encoding="utf-8"), req_before)


if __name__ == "__main__":
    unittest.main()
