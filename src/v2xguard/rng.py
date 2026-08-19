"""Reproducible random-number management.

Design requirement from the synopsis: runs must be reproducible from a seed, and
factor changes must not silently perturb unrelated stochastic streams.

A single shared generator would violate that: raising the packet-loss rate consumes a
different number of draws and shifts every subsequent GPS-noise sample, so two runs
that should differ in one factor would differ in all of them. Independent substreams
derived from one root seed via ``SeedSequence.spawn`` avoid this, which is what makes
the paired per-seed comparisons in the evaluation plan legitimate.
"""

from __future__ import annotations

from typing import Dict, Iterable

import numpy as np

#: Named substreams. Order is frozen -- appending is safe, reordering breaks old seeds.
STREAM_NAMES: tuple[str, ...] = (
    "gps_noise",
    "channel_delay",
    "channel_loss",
    "attack",
    "scenario",
    "reserved_1",
)


class RunRandom:
    """Container of independent per-purpose generators for one simulation run."""

    def __init__(self, seed: int, stream_names: Iterable[str] = STREAM_NAMES) -> None:
        if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)):
            raise TypeError(f"seed must be an int, got {type(seed).__name__}")
        if seed < 0:
            raise ValueError(f"seed must be non-negative, got {seed}")

        self.seed = int(seed)
        self._names = tuple(stream_names)
        root = np.random.SeedSequence(self.seed)
        children = root.spawn(len(self._names))
        self._streams: Dict[str, np.random.Generator] = {
            name: np.random.default_rng(child)
            for name, child in zip(self._names, children)
        }

    def stream(self, name: str) -> np.random.Generator:
        """Return the generator for ``name``, failing loudly on typos."""
        try:
            return self._streams[name]
        except KeyError:
            raise KeyError(
                f"unknown random stream {name!r}; known streams: {sorted(self._streams)}"
            ) from None

    # Convenience accessors used by the message laboratory.
    @property
    def gps_noise(self) -> np.random.Generator:
        return self.stream("gps_noise")

    @property
    def channel_delay(self) -> np.random.Generator:
        return self.stream("channel_delay")

    @property
    def channel_loss(self) -> np.random.Generator:
        return self.stream("channel_loss")

    @property
    def attack(self) -> np.random.Generator:
        return self.stream("attack")

    @property
    def scenario(self) -> np.random.Generator:
        return self.stream("scenario")

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"RunRandom(seed={self.seed}, streams={len(self._streams)})"


def split_seeds(
    all_seeds: Iterable[int], n_calibration: int
) -> tuple[tuple[int, ...], tuple[int, ...]]:
    """Split seeds into (calibration, test) by *run*, never by row.

    The synopsis requires run-level splitting so that near-identical consecutive time
    steps cannot leak between calibration and test. Test seeds are reserved *before*
    calibration runs happen, so thresholds can never be tuned on evaluation data.
    """
    seeds = tuple(int(s) for s in all_seeds)
    if len(set(seeds)) != len(seeds):
        raise ValueError("duplicate seeds requested")
    if not 0 < n_calibration < len(seeds):
        raise ValueError(
            f"n_calibration must be in (0, {len(seeds)}), got {n_calibration}"
        )
    return seeds[:n_calibration], seeds[n_calibration:]


__all__ = ["RunRandom", "STREAM_NAMES", "split_seeds"]
