from __future__ import annotations

import json
from pathlib import Path
import unittest

from edge.cieq.policy import PolicyAdapter

ROOT = Path(__file__).resolve().parents[2]
DEPLOYMENT = ROOT / "ml/results/rl/full_control/deployment"


class AgentAFullControlPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = PolicyAdapter.load(DEPLOYMENT / "policy_manifest.json")
        cls.report = json.loads((DEPLOYMENT / "parity_report.json").read_text())

    def test_manifest_and_thousand_golden_vectors_validate(self):
        self.assertEqual("cieq-full-control-ppo-seed42-v1.1.0", self.policy.manifest["model_version"])
        self.assertEqual(["fan", "light", "window1", "window2"], self.policy.manifest["action_order"])
        self.assertEqual(1000, self.report["vectors_checked"])
        self.assertEqual(0, self.report["action_mismatches"])
        self.assertTrue(self.report["passed"])

    def test_safety_gate_stays_closed_despite_loadable_export(self):
        manifest = self.policy.manifest
        self.assertTrue(manifest["deployable"])
        self.assertFalse(manifest["safety_gate_passed"])
        self.assertIsNone(manifest["selected_model"])
        self.assertFalse(manifest["physical_control_approved"])
        self.assertFalse(manifest["automatic_outputs_enabled"])
        self.assertEqual("shadow_only", manifest["deployment_mode"])


if __name__ == "__main__":
    unittest.main()
