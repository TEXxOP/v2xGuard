"""Event schema, validation, and detector-decision invariants.

The schema layer is the one place that must *not* do detection work: an attacked message is
structurally valid and physically suspicious, and conflating those would let the validator
silently filter the data the detectors are supposed to be measured on.
"""

from __future__ import annotations

import json
import unittest

from tests._util import make_event
from v2xguard.schemas import (
    EVENT_JSON_SCHEMA,
    LABEL_POSITION_SPOOF,
    Decision,
    MessageEvent,
    ReasonCode,
    SchemaError,
    validate_event,
)


class TestMessageEvent(unittest.TestCase):
    def test_age_is_receiver_minus_sender_time(self):
        event = make_event(sim_time_ms=1000, receive_time_ms=1040)
        self.assertEqual(event.age_ms, 40)

    def test_negative_age_is_data_not_an_error(self):
        """A mis-stamped or replayed frame can look like it arrived before it was sent."""
        event = make_event(sim_time_ms=1000, receive_time_ms=900)
        self.assertEqual(event.age_ms, -100)
        validate_event(event)  # must not raise: this is evidence, not corruption

    def test_is_attack_covers_every_non_benign_label(self):
        self.assertFalse(make_event().is_attack)
        self.assertTrue(
            make_event(
                label=LABEL_POSITION_SPOOF, attack_params={"attack_type": "position_spoof"}
            ).is_attack
        )

    def test_round_trip_through_dict(self):
        event = make_event(sim_time_ms=500, x_m=12.5)
        restored = MessageEvent.from_dict(event.to_dict())
        self.assertEqual(restored, event)

    def test_unknown_field_is_rejected_loudly(self):
        payload = make_event().to_dict()
        payload["velocity_mps"] = 3.0
        with self.assertRaises(SchemaError):
            MessageEvent.from_dict(payload)


class TestValidateEvent(unittest.TestCase):
    def test_accepts_a_well_formed_event(self):
        event = make_event()
        self.assertIs(validate_event(event), event)

    def test_rejects_non_integer_timestamps(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(sim_time_ms=100.5))  # type: ignore[arg-type]

    def test_rejects_booleans_masquerading_as_integers(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(sequence_no=True))  # type: ignore[arg-type]

    def test_rejects_negative_timestamps_and_sequence_numbers(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(sim_time_ms=-1))
        with self.assertRaises(SchemaError):
            validate_event(make_event(sequence_no=-1))

    def test_rejects_non_finite_kinematics(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(speed_mps=float("inf")))
        with self.assertRaises(SchemaError):
            validate_event(make_event(x_m=float("nan")))

    def test_heading_must_be_normalised(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(heading_deg=360.0))
        with self.assertRaises(SchemaError):
            validate_event(make_event(heading_deg=-1.0))
        validate_event(make_event(heading_deg=359.999))

    def test_heading_check_can_be_relaxed_for_raw_captures(self):
        validate_event(make_event(heading_deg=400.0), strict_heading=False)

    def test_rejects_unknown_labels(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(label="mystery"))

    def test_receiver_must_not_be_the_sender(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(sender_id="a", receiver_id="a"))

    def test_label_and_attack_params_must_agree(self):
        with self.assertRaises(SchemaError):
            validate_event(make_event(attack_params={"attack_type": "position_spoof"}))
        with self.assertRaises(SchemaError):
            validate_event(make_event(label=LABEL_POSITION_SPOOF))
        validate_event(
            make_event(label=LABEL_POSITION_SPOOF, attack_params={"offset_m": 5.0})
        )

    def test_json_schema_mirrors_the_dataclass_fields(self):
        """The exported JSON Schema is used by CI, so drift would silence that check."""
        declared = set(EVENT_JSON_SCHEMA["properties"])
        actual = set(MessageEvent.__dataclass_fields__)
        self.assertEqual(declared, actual)

    def test_json_schema_validates_a_real_event(self):
        try:
            import jsonschema
        except ImportError:  # pragma: no cover - optional dependency
            self.skipTest("jsonschema not installed")
        payload = json.loads(json.dumps(make_event().to_dict()))
        jsonschema.validate(payload, EVENT_JSON_SCHEMA)


class TestDecision(unittest.TestCase):
    def test_flag_requires_a_reason(self):
        with self.assertRaises(SchemaError):
            Decision(flag=True, score=2.0, reasons=[])

    def test_reason_codes_must_be_registered(self):
        with self.assertRaises(SchemaError):
            Decision(flag=True, score=2.0, reasons=["LOOKS_ODD"])

    def test_score_must_be_finite(self):
        with self.assertRaises(SchemaError):
            Decision(flag=True, score=float("inf"), reasons=[ReasonCode.OFF_ROAD])

    def test_unflagged_decision_needs_no_reason(self):
        decision = Decision(flag=False, score=0.4)
        self.assertEqual(decision.reasons, [])

    def test_to_dict_is_json_serialisable_and_rounded(self):
        decision = Decision(
            flag=True,
            score=1.23456789,
            reasons=[ReasonCode.TRAJ_RESIDUAL],
            components={"residual_m": 1.23456789},
            thresholds={"tau_r_m": 1.0},
            detector_id="trajectory",
        )
        payload = decision.to_dict()
        json.dumps(payload)  # must not raise
        self.assertEqual(payload["score"], 1.234568)
        self.assertEqual(payload["components"]["residual_m"], 1.234568)
        self.assertEqual(payload["detector_id"], "trajectory")


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
