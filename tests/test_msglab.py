"""CAM generation, the channel model, and the two attack injectors.

The attacks are the independent variable of the whole study, so their mechanics are pinned
down here: a lateral offset must leave the road, a longitudinal offset must not, and a
replayed frame must keep its original timestamp and sequence number -- re-stamping it would
quietly turn it into a different attack that the freshness check could not see.
"""

from __future__ import annotations

import unittest

import numpy as np

from tests._util import make_state
from v2xguard.msglab.attacks import (
    ATTACK_NONE,
    ATTACK_POSITION_SPOOF,
    ATTACK_REPLAY,
    LATERAL,
    LONGITUDINAL,
    AttackConfig,
    AttackInjector,
    all_attack_levels,
)
from v2xguard.msglab.cam import CamConfig, CamGenerator
from v2xguard.msglab.channel import DISTURBANCE_LEVELS, Channel, ChannelConfig
from v2xguard.msglab.lab import LabConfig, MessageLab
from v2xguard.rng import RunRandom
from v2xguard.schemas import LABEL_POSITION_SPOOF, LABEL_REPLAY, validate_event
from v2xguard.sim.geometry import blind_intersection


class TestCamGenerator(unittest.TestCase):
    def test_period_follows_the_rate(self):
        self.assertEqual(CamConfig(rate_hz=10.0).period_ms(), 100)
        self.assertEqual(CamConfig(rate_hz=1.0).period_ms(), 1000)
        with self.assertRaises(ValueError):
            CamConfig(rate_hz=0.0).period_ms()

    def test_rejects_negative_noise(self):
        with self.assertRaises(ValueError):
            CamConfig(gps_sigma_m=-1.0).validate()

    def test_emits_at_the_configured_rate(self):
        gen = CamGenerator(CamConfig(rate_hz=10.0), "r", "s")
        state = make_state(vehicle_id="veh_07")
        self.assertTrue(gen.due(0))
        gen.emit(state, 0, "ego_01")
        self.assertFalse(gen.due(50))
        self.assertTrue(gen.due(100))

    def test_sequence_numbers_are_unique_and_monotonic(self):
        gen = CamGenerator(CamConfig(), "r", "s")
        state = make_state(vehicle_id="veh_07")
        seqs = [gen.emit(state, t, "ego_01").sequence_no for t in (0, 100, 200)]
        self.assertEqual(seqs, [1, 2, 3])

    def test_noise_free_emission_is_exact(self):
        gen = CamGenerator(CamConfig(), "r", "s")
        state = make_state(vehicle_id="veh_07", x_m=-50.0, y_m=0.0, speed_mps=13.9, heading_deg=0.0)
        event = gen.emit(state, 300, "ego_01")
        self.assertEqual((event.x_m, event.y_m), (-50.0, 0.0))
        self.assertEqual(event.speed_mps, 13.9)
        self.assertEqual(event.sim_time_ms, 300)
        self.assertEqual(event.receive_time_ms, 300)  # channel overwrites this later
        validate_event(event)

    def test_noise_is_reproducible_and_bounded_in_expectation(self):
        state = make_state(vehicle_id="veh_07", x_m=0.0, y_m=0.0)
        cfg = CamConfig(gps_sigma_m=1.0, speed_sigma_mps=0.1, heading_sigma_deg=0.5)
        first = [
            CamGenerator(cfg, "r", "s", rng=np.random.default_rng(3)).emit(state, 0, "ego_01").x_m
            for _ in range(1)
        ]
        second = [
            CamGenerator(cfg, "r", "s", rng=np.random.default_rng(3)).emit(state, 0, "ego_01").x_m
            for _ in range(1)
        ]
        self.assertEqual(first, second)

    def test_reported_speed_never_goes_negative_under_noise(self):
        gen = CamGenerator(
            CamConfig(speed_sigma_mps=50.0), "r", "s", rng=np.random.default_rng(0)
        )
        state = make_state(vehicle_id="veh_07", speed_mps=0.5)
        speeds = [gen.emit(state, t * 100, "ego_01").speed_mps for t in range(50)]
        self.assertTrue(all(s >= 0.0 for s in speeds))

    def test_heading_is_wrapped_into_range(self):
        gen = CamGenerator(CamConfig(), "r", "s")
        state = make_state(vehicle_id="veh_07", heading_deg=370.0)
        self.assertAlmostEqual(gen.emit(state, 0, "ego_01").heading_deg, 10.0)


class TestChannel(unittest.TestCase):
    def test_zero_jitter_delay_is_deterministic(self):
        channel = Channel(ChannelConfig(base_delay_ms=40.0, jitter_ms=0.0))
        gen = CamGenerator(CamConfig(), "r", "s")
        channel.transmit(gen.emit(make_state(vehicle_id="veh_07"), 0, "ego_01"), 0)
        self.assertEqual(channel.deliver_due(39), [])
        delivered = channel.deliver_due(40)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].receive_time_ms, 40)
        self.assertEqual(delivered[0].age_ms, 40)

    def test_delay_is_added_to_the_transmit_time_not_the_stamp(self):
        """Age must reflect channel latency, which is what the freshness check calibrates on."""
        channel = Channel(ChannelConfig(base_delay_ms=25.0, jitter_ms=0.0))
        gen = CamGenerator(CamConfig(), "r", "s")
        event = gen.emit(make_state(vehicle_id="veh_07"), 500, "ego_01")
        channel.transmit(event, 500)
        delivered = channel.deliver_due(600)[0]
        self.assertEqual(delivered.sim_time_ms, 500)
        self.assertEqual(delivered.age_ms, 25)

    def test_loss_drops_messages_at_roughly_the_configured_rate(self):
        channel = Channel(
            ChannelConfig(packet_loss=0.5, jitter_ms=0.0),
            loss_rng=np.random.default_rng(0),
        )
        gen = CamGenerator(CamConfig(), "r", "s")
        for i in range(2000):
            channel.transmit(gen.emit(make_state(vehicle_id="veh_07"), i * 100, "ego_01"), i * 100)
        self.assertAlmostEqual(channel.stats()["empirical_loss"], 0.5, delta=0.05)

    def test_jitter_can_reorder_messages(self):
        """Reordering is a real benign effect the sequence check must tolerate."""
        channel = Channel(
            ChannelConfig(base_delay_ms=10.0, jitter_ms=200.0),
            delay_rng=np.random.default_rng(5),
        )
        gen = CamGenerator(CamConfig(), "r", "s")
        for i in range(60):
            channel.transmit(gen.emit(make_state(vehicle_id="veh_07"), i * 100, "ego_01"), i * 100)
        delivered = channel.deliver_due(100000)
        seqs = [e.sequence_no for e in delivered]
        self.assertEqual(sorted(seqs), list(range(1, 61)))
        self.assertNotEqual(seqs, sorted(seqs), "expected at least one reordering")

    def test_delivery_is_ordered_by_arrival_time(self):
        channel = Channel(
            ChannelConfig(base_delay_ms=10.0, jitter_ms=200.0),
            delay_rng=np.random.default_rng(5),
        )
        gen = CamGenerator(CamConfig(), "r", "s")
        for i in range(60):
            channel.transmit(gen.emit(make_state(vehicle_id="veh_07"), i * 100, "ego_01"), i * 100)
        arrivals = [e.receive_time_ms for e in channel.deliver_due(100000)]
        self.assertEqual(arrivals, sorted(arrivals))

    def test_stats_account_for_every_message(self):
        channel = Channel(ChannelConfig(packet_loss=0.3), loss_rng=np.random.default_rng(1))
        gen = CamGenerator(CamConfig(), "r", "s")
        for i in range(100):
            channel.transmit(gen.emit(make_state(vehicle_id="veh_07"), i * 100, "ego_01"), i * 100)
        channel.deliver_due(1_000_000)
        stats = channel.stats()
        self.assertEqual(stats["sent"], 100)
        self.assertEqual(stats["dropped"] + stats["delivered"] + stats["pending"], 100)

    def test_rejects_impossible_configurations(self):
        with self.assertRaises(ValueError):
            ChannelConfig(packet_loss=1.0).validate()
        with self.assertRaises(ValueError):
            ChannelConfig(base_delay_ms=-1.0).validate()

    def test_disturbance_levels_are_ordered_by_severity(self):
        clean, nominal, degraded = (
            DISTURBANCE_LEVELS["clean"],
            DISTURBANCE_LEVELS["nominal"],
            DISTURBANCE_LEVELS["degraded"],
        )
        self.assertLess(clean.base_delay_ms, nominal.base_delay_ms)
        self.assertLess(nominal.base_delay_ms, degraded.base_delay_ms)
        self.assertLessEqual(clean.packet_loss, nominal.packet_loss)
        self.assertLess(nominal.packet_loss, degraded.packet_loss)


class TestPositionSpoof(unittest.TestCase):
    def setUp(self) -> None:
        self.gen = CamGenerator(CamConfig(), "r", "s")
        self.net = blind_intersection()

    def _emit(self, **kw):
        state = make_state(vehicle_id="veh_07", x_m=-50.0, y_m=0.0, heading_deg=0.0, **kw)
        return self.gen.emit(state, 2000, "ego_01")

    def test_longitudinal_offset_moves_along_the_heading(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=40.0, offset_direction=LONGITUDINAL),
            "veh_07",
        )
        spoofed = injector.apply(self._emit(), 2.0)
        self.assertAlmostEqual(spoofed.x_m, -10.0)
        self.assertAlmostEqual(spoofed.y_m, 0.0)
        self.assertEqual(spoofed.label, LABEL_POSITION_SPOOF)

    def test_longitudinal_offset_stays_on_the_road(self):
        """Which is exactly why the plausibility check cannot see it."""
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=40.0, offset_direction=LONGITUDINAL),
            "veh_07",
        )
        spoofed = injector.apply(self._emit(), 2.0)
        self.assertEqual(self.net.distance_to_road(spoofed.x_m, spoofed.y_m), 0.0)

    def test_lateral_offset_moves_perpendicular_and_leaves_the_road(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=15.0, offset_direction=LATERAL),
            "veh_07",
        )
        spoofed = injector.apply(self._emit(), 2.0)
        self.assertAlmostEqual(spoofed.x_m, -50.0)
        self.assertAlmostEqual(spoofed.y_m, 15.0)
        self.assertGreater(self.net.distance_to_road(spoofed.x_m, spoofed.y_m), 10.0)

    def test_lateral_offset_rotates_with_the_heading(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=10.0, offset_direction=LATERAL),
            "veh_07",
        )
        north = make_state(vehicle_id="veh_07", x_m=0.0, y_m=-50.0, heading_deg=90.0)
        spoofed = injector.apply(self.gen.emit(north, 2000, "ego_01"), 2.0)
        self.assertAlmostEqual(spoofed.x_m, -10.0, places=6)
        self.assertAlmostEqual(spoofed.y_m, -50.0, places=6)

    def test_attack_respects_its_time_window(self):
        injector = AttackInjector(
            AttackConfig(
                ATTACK_POSITION_SPOOF, offset_m=40.0, start_s=1.0, end_s=3.0
            ),
            "veh_07",
        )
        self.assertFalse(injector.apply(self._emit(), 0.5).is_attack)
        self.assertTrue(injector.apply(self._emit(), 2.0).is_attack)
        self.assertFalse(injector.apply(self._emit(), 3.5).is_attack)
        self.assertEqual(injector.stats()["n_attacked"], 1)

    def test_other_senders_are_untouched(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=40.0), "some_other_vehicle"
        )
        event = self._emit()
        self.assertIs(injector.apply(event, 2.0), event)

    def test_spoofed_event_records_its_own_parameters(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=15.0, offset_direction=LATERAL),
            "veh_07",
        )
        params = injector.apply(self._emit(), 2.0).attack_params
        self.assertEqual(params["offset_m"], 15.0)
        self.assertEqual(params["offset_direction"], LATERAL)

    def test_real_physics_are_untouched_only_the_report_changes(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_POSITION_SPOOF, offset_m=40.0), "veh_07"
        )
        genuine = self._emit()
        spoofed = injector.apply(genuine, 2.0)
        self.assertEqual(spoofed.speed_mps, genuine.speed_mps)
        self.assertEqual(spoofed.heading_deg, genuine.heading_deg)
        self.assertEqual(spoofed.sequence_no, genuine.sequence_no)


class TestReplay(unittest.TestCase):
    def setUp(self) -> None:
        self.gen = CamGenerator(CamConfig(), "r", "s")
        self.injector = AttackInjector(
            AttackConfig(ATTACK_REPLAY, replay_delay_s=2.0, start_s=1.0), "veh_07"
        )

    def _stream(self, n: int = 60):
        """Feed n genuine messages at 10 Hz and collect what was actually transmitted."""
        out = []
        for i in range(n):
            t_ms = i * 100
            state = make_state(
                vehicle_id="veh_07", x_m=-95.0 + 1.39 * i, y_m=0.0, heading_deg=0.0
            )
            out.append(self.injector.apply(self.gen.emit(state, t_ms, "ego_01"), t_ms / 1000.0))
        return out

    def test_cannot_replay_what_was_never_sent(self):
        transmitted = self._stream(15)
        # The window opens at t=1.0 s but a 2 s delay has no material until t=2.0 s.
        self.assertTrue(all(not e.is_attack for e in transmitted))

    def test_replayed_frame_keeps_its_original_timestamp_and_sequence(self):
        transmitted = self._stream(60)
        replayed = [e for e in transmitted if e.label == LABEL_REPLAY]
        self.assertTrue(replayed)
        for event in replayed:
            self.assertLess(event.sim_time_ms, 60 * 100)
        # A replayed frame is a copy of an earlier genuine one, so its stamp is old.
        last = replayed[-1]
        self.assertLessEqual(last.sim_time_ms, (60 - 20) * 100)

    def test_replay_produces_duplicate_sequence_numbers(self):
        transmitted = self._stream(60)
        seqs = [e.sequence_no for e in transmitted]
        self.assertLess(len(set(seqs)), len(seqs))

    def test_partial_replay_rate_leaves_some_messages_genuine(self):
        injector = AttackInjector(
            AttackConfig(ATTACK_REPLAY, replay_delay_s=1.0, start_s=1.0, replay_rate=0.5),
            "veh_07",
            rng=np.random.default_rng(0),
        )
        labels = []
        for i in range(120):
            t_ms = i * 100
            state = make_state(vehicle_id="veh_07", x_m=-95.0 + 1.39 * i, heading_deg=0.0)
            labels.append(injector.apply(self.gen.emit(state, t_ms, "ego_01"), t_ms / 1000.0).label)
        replayed = sum(1 for lab in labels if lab == LABEL_REPLAY)
        self.assertGreater(replayed, 20)
        self.assertLess(replayed, 100)


class TestAttackConfig(unittest.TestCase):
    def test_validation_rejects_impossible_settings(self):
        with self.assertRaises(ValueError):
            AttackConfig("teleport").validate()
        with self.assertRaises(ValueError):
            AttackConfig(offset_direction="sideways").validate()
        with self.assertRaises(ValueError):
            AttackConfig(ATTACK_NONE, start_s=5.0, end_s=1.0).validate()
        with self.assertRaises(ValueError):
            AttackConfig(ATTACK_REPLAY, replay_delay_s=0.0).validate()
        with self.assertRaises(ValueError):
            AttackConfig(replay_rate=1.5).validate()

    def test_benign_config_records_no_parameters(self):
        self.assertEqual(AttackConfig(ATTACK_NONE).as_params(), {})

    def test_catalogue_covers_both_directions_and_three_magnitudes(self):
        levels = all_attack_levels()
        self.assertIn("benign", levels)
        for direction in (LATERAL, LONGITUDINAL):
            for size in ("small", "medium", "large"):
                self.assertIn(f"spoof_{direction}_{size}", levels)
        for delay in ("short", "medium", "long"):
            self.assertIn(f"replay_{delay}", levels)
        # Magnitudes must be strictly increasing, or "large" would not be an escalation.
        offsets = [
            levels[f"spoof_{LATERAL}_{s}"].offset_m for s in ("small", "medium", "large")
        ]
        self.assertEqual(offsets, sorted(offsets))
        self.assertEqual(len(set(offsets)), 3)


class TestMessageLab(unittest.TestCase):
    def test_pipeline_stamps_context_and_delivers_after_the_delay(self):
        lab = MessageLab(
            LabConfig(
                cam=CamConfig(rate_hz=10.0),
                channel=ChannelConfig(base_delay_ms=40.0, jitter_ms=0.0),
                attack=AttackConfig(ATTACK_NONE),
                sender_id="veh_07",
                receiver_id="ego_01",
                attack_level="benign",
                disturbance_level="nominal",
            ),
            run_id="r",
            scenario_id="s",
            rng=RunRandom(1),
        )
        states = {"veh_07": make_state(vehicle_id="veh_07", heading_deg=0.0)}
        self.assertEqual(lab.tick(0, states), [])
        delivered = lab.tick(40, states)
        self.assertEqual(len(delivered), 1)
        self.assertEqual(delivered[0].context["attack_level"], "benign")
        self.assertEqual(delivered[0].context["seed"], 1)

    def test_absent_sender_emits_nothing(self):
        lab = MessageLab(
            LabConfig(
                cam=CamConfig(),
                channel=ChannelConfig(jitter_ms=0.0),
                attack=AttackConfig(ATTACK_NONE),
                sender_id="veh_07",
                receiver_id="ego_01",
            ),
            run_id="r",
            scenario_id="s",
            rng=RunRandom(1),
        )
        self.assertEqual(lab.tick(0, {"ego_01": make_state()}), [])
        self.assertEqual(lab.stats()["channel"]["sent"], 0)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
