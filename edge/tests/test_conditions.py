import unittest

from edge.cieq.conditions import LocalConditionController


def observation(*, temp=22.0, lux=100.0, gas=10.0, sound=10.0, motion=True):
    values = {
        "temperature_c": temp,
        "light_lux": lux,
        "gas_index": gas,
        "sound_percentage": sound,
        "motion_recent": motion,
    }
    return {
        **values,
        "quality": {key: "ok" for key in values if key != "motion_recent"},
    }


class ConditionControllerTests(unittest.TestCase):
    def test_temperature_fan_is_bounded_to_ten_seconds_and_rearms(self):
        controller = LocalConditionController()
        controller.step(observation(temp=22.0), 0.0)
        self.assertEqual(controller.step(observation(temp=23.0), 1.0).action[0], 1)
        self.assertEqual(controller.step(observation(temp=23.0), 10.0).action[0], 1)
        self.assertEqual(controller.step(observation(temp=23.0), 12.0).action[0], 0)
        controller.step(observation(temp=22.0), 13.0)
        self.assertEqual(controller.step(observation(temp=23.0), 14.0).action[0], 1)

    def test_pir_off_has_priority_over_lighting(self):
        controller = LocalConditionController()
        controller.step(observation(lux=10.0, motion=True), 0.0)
        result = controller.step(observation(lux=10.0, motion=False), 1.0)
        self.assertEqual(result.action[1], 0)
        self.assertIn("pir_no_motion_light_off_priority", result.reasons)

    def test_gas_window_request_closes_after_three_seconds(self):
        controller = LocalConditionController()
        self.assertEqual(controller.step(observation(gas=50.0), 0.0).action[2:], (1, 1))
        self.assertEqual(controller.step(observation(gas=50.0), 3.1).action[2:], (0, 0))

    def test_noise_is_notification_only_with_hysteresis(self):
        controller = LocalConditionController()
        result = controller.step(observation(sound=31.0), 0.0)
        self.assertEqual(result.action, (0, 0, 0, 0))
        self.assertEqual(result.notifications[0]["code"], "excessive_noise")
        self.assertEqual(result.notifications[0]["status"], "active")
        self.assertFalse(controller.step(observation(sound=27.0), 1.0).notifications)
        self.assertEqual(controller.step(observation(sound=24.0), 2.0).notifications[0]["status"], "resolved")

    def test_invalid_inputs_do_not_request_outputs(self):
        controller = LocalConditionController()
        sample = observation(temp=None, lux=None, gas=None, sound=None)
        sample["quality"] = {key: "missing" for key in sample["quality"]}
        self.assertEqual(controller.step(sample, 0.0).action, (0, 0, 0, 0))


if __name__ == "__main__":
    unittest.main()
