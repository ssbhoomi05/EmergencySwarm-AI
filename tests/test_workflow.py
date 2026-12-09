"""API tests for the combined /api/workflow/full endpoint."""

import unittest
from pathlib import Path

from app import DATA_DIR, app


class TestFullWorkflowApi(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_full_workflow_returns_all_three_agent_results(self):
        resp = self.client.post("/api/workflow/full")
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()

        self.assertEqual(body["workflow"], "FullEmergencyResponse")
        self.assertTrue(body["preview_only"])
        self.assertFalse(body["files_modified"])
        self.assertEqual(
            body["steps_completed"],
            ["impact_assessment", "supply_allocation", "vehicle_assignment"],
        )
        self.assertIn("assessments", body["impact_assessment"])
        self.assertIn("allocations", body["supply_allocation"])
        self.assertIn("assignments", body["vehicle_assignment"])

    def test_summary_matches_agent_results(self):
        body = self.client.post("/api/workflow/full").get_json()
        summary = body["summary"]

        self.assertEqual(
            summary["requests_assessed"],
            body["impact_assessment"]["assessed_count"],
        )
        self.assertEqual(
            summary["vehicles_assigned"],
            len(body["vehicle_assignment"]["assignments"]),
        )

    def test_in_transit_vehicle_never_assigned(self):
        body = self.client.post("/api/workflow/full").get_json()
        assigned = {a["vehicle_id"] for a in body["vehicle_assignment"]["assignments"]}
        self.assertNotIn("VEH-SIM-003", assigned)

    def test_invalid_body_returns_400(self):
        resp = self.client.post(
            "/api/workflow/full",
            data="{invalid json",
            content_type="application/json",
        )
        self.assertEqual(resp.status_code, 400)

    def test_data_files_not_modified(self):
        names = ["inventory.json", "requests.json", "vehicles.json", "disasters.json"]
        before = {n: (Path(DATA_DIR) / n).read_text(encoding="utf-8") for n in names}

        self.client.post("/api/workflow/full")

        for n in names:
            self.assertEqual((Path(DATA_DIR) / n).read_text(encoding="utf-8"), before[n])


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)