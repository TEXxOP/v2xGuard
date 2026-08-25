"""Append-only evidence store, content hashing and canonical encoding.

Auditability is a claim this project makes, so it needs a test: the digest must be of
exactly the bytes on disk, and a finalised artefact must be impossible to extend or
overwrite through the API.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests._util import make_event
from v2xguard.msglab.store import (
    EventStore,
    RunManifest,
    StoreClosedError,
    canonical_json,
    hash_config,
    read_events,
    verify_events,
    write_jsonl,
    write_manifest,
)
from v2xguard.schemas import SchemaError


class TestCanonicalEncoding(unittest.TestCase):
    def test_key_order_does_not_change_the_encoding(self):
        self.assertEqual(
            canonical_json({"b": 1, "a": 2}), canonical_json({"a": 2, "b": 1})
        )

    def test_equal_configs_hash_equally_and_different_ones_do_not(self):
        self.assertEqual(hash_config({"a": 1}), hash_config({"a": 1}))
        self.assertNotEqual(hash_config({"a": 1}), hash_config({"a": 1.0000001}))

    def test_encoding_is_compact_and_sorted(self):
        self.assertEqual(canonical_json({"b": 1, "a": [1, 2]}), '{"a":[1,2],"b":1}')


class TestEventStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_digest_matches_the_bytes_on_disk(self):
        path = self.root / "events.jsonl"
        store = EventStore(path)
        store.extend(make_event(sim_time_ms=i * 100, sequence_no=i + 1) for i in range(5))
        digest = store.close()
        self.assertEqual(store.count, 5)
        self.assertTrue(verify_events(path, digest))

    def test_tampering_is_detected(self):
        path = self.root / "events.jsonl"
        store = EventStore(path)
        store.append(make_event())
        digest = store.close()

        original = path.read_text(encoding="utf-8")
        path.write_text(original.replace('"x_m":0.0', '"x_m":1.0'), encoding="utf-8")
        self.assertFalse(verify_events(path, digest))

    def test_refuses_to_overwrite_an_existing_artefact(self):
        path = self.root / "events.jsonl"
        EventStore(path).close()
        with self.assertRaises(StoreClosedError):
            EventStore(path)

    def test_refuses_to_append_after_close(self):
        store = EventStore(self.root / "events.jsonl")
        store.close()
        with self.assertRaises(StoreClosedError):
            store.append(make_event())

    def test_validates_on_append_by_default(self):
        store = EventStore(self.root / "events.jsonl")
        with self.assertRaises(SchemaError):
            store.append(make_event(heading_deg=999.0))
        store.close()

    def test_round_trip_preserves_every_field(self):
        path = self.root / "events.jsonl"
        original = [
            make_event(sim_time_ms=i * 100, sequence_no=i + 1, x_m=float(i))
            for i in range(3)
        ]
        with EventStore(path) as store:
            store.extend(original)
        self.assertEqual(list(read_events(path)), original)

    def test_malformed_line_reports_its_position(self):
        path = self.root / "bad.jsonl"
        path.write_text('{"not":"an event"}\n', encoding="utf-8")
        with self.assertRaises(ValueError) as ctx:
            list(read_events(path))
        self.assertIn("bad.jsonl:1", str(ctx.exception))

    def test_blank_lines_are_tolerated(self):
        path = self.root / "gappy.jsonl"
        payload = canonical_json(make_event().to_dict())
        path.write_text(f"{payload}\n\n{payload}\n", encoding="utf-8")
        self.assertEqual(len(list(read_events(path))), 2)


class TestManifestWriting(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_manifest_is_written_as_sorted_json(self):
        manifest = RunManifest(
            run_id="r1",
            scenario_id="s1",
            seed=7,
            detector_id="combined",
            attack_level="benign",
            disturbance_level="nominal",
            config_hash="abc123",
        )
        target = write_manifest(manifest, self.root / "nested" / "m.json")
        payload = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual(payload["run_id"], "r1")
        self.assertEqual(payload["seed"], 7)
        self.assertIn("software_version", payload)

    def test_write_jsonl_creates_parents_and_one_line_per_row(self):
        target = write_jsonl(
            [{"a": 1}, {"a": 2}], self.root / "deep" / "nested" / "rows.jsonl"
        )
        lines = target.read_text(encoding="utf-8").strip().split("\n")
        self.assertEqual(lines, ['{"a":1}', '{"a":2}'])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
