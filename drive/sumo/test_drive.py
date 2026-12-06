"""Integration checks for DriveGuard's simulated alerts and controls."""
import time
import unittest

from server import CityEngine


class DriveSimulationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = CityEngine()
        cls.engine.start()
        cls.wait_for(lambda state: state.get("status") == "ready", timeout=15)

    @classmethod
    def tearDownClass(cls):
        cls.engine.close()

    @classmethod
    def wait_for(cls, predicate, timeout=8):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = cls.engine.read()
            if state.get("status") == "error":
                raise AssertionError(state.get("error"))
            if predicate(state):
                return state
            time.sleep(0.05)
        raise AssertionError(f"Timed out; latest state: {cls.engine.read()}")

    def send(self, **command):
        result = self.engine.send(command)
        self.assertTrue(result.get("ok"), result)

    def test_pothole_report_and_auto_brake(self):
        self.send(action="scenario", scenario="pothole")
        state = self.engine.read()
        self.assertEqual(state["warnings"]["CAR-01"]["kind"], "pothole")
        self.assertFalse(state["auto_brake"]["enabled"])
        self.send(action="auto_brake", enabled=True, vehicle="CAR-01")
        self.send(action="play")
        state = self.wait_for(lambda item: item.get("auto_brake", {}).get("applied"))
        self.assertEqual(state["auto_brake"]["reason"], "pothole")
        self.assertEqual(state["auto_brake"]["vehicle"], "CAR-01")
        self.send(action="pause")
        self.send(action="restart")
        self.assertFalse(self.engine.read()["auto_brake"]["enabled"])

    def test_rear_end_warning_and_slowdown(self):
        self.send(action="scenario", scenario="rearend")
        state = self.engine.read()
        self.assertEqual(state["warnings"]["CAR-01"]["kind"], "collision")
        self.assertEqual(state["warnings"]["CAR-01"]["other"], "CAR-02")
        self.send(action="auto_brake", enabled=True, vehicle="CAR-01")
        self.send(action="play")
        state = self.wait_for(lambda item: item.get("auto_brake", {}).get("applied"))
        self.assertEqual(state["auto_brake"]["reason"], "collision")
        self.assertFalse(state["impact"])

    def test_intersection_warning_and_braking(self):
        self.send(action="scenario", scenario="conflict")
        state = self.engine.read()
        self.assertEqual(state["warnings"]["CAR-01"]["kind"], "collision")
        self.assertEqual(state["warnings"]["CAR-01"]["other"], "CAR-02")
        self.send(action="auto_brake", enabled=True, vehicle="CAR-01")
        self.send(action="play")
        state = self.wait_for(lambda item: item.get("auto_brake", {}).get("applied"))
        self.assertEqual(state["auto_brake"]["reason"], "collision")
        self.assertFalse(state["impact"])

    def test_closure_has_detour(self):
        self.send(action="scenario", scenario="closure")
        state = self.engine.read()
        self.assertIsNotNone(state["incident"])
        self.assertTrue(any(car["id"] == "CAR-01" for car in state["vehicles"]))
        self.assertFalse(state["auto_brake"]["enabled"])


if __name__ == "__main__":
    unittest.main()
