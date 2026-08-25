"""Shared fixtures.

Deliberately minimal: every test builds the exact state it reasons about, so a failure
points at one behaviour rather than at a shared scenario that drifted.
"""

from __future__ import annotations

from typing import Dict, Optional

from v2xguard.schemas import LABEL_BENIGN, MessageEvent
from v2xguard.sim.backend import StepResult, VehicleState


def make_event(
    *,
    sim_time_ms: int = 0,
    receive_time_ms: Optional[int] = None,
    x_m: float = 0.0,
    y_m: float = 0.0,
    speed_mps: float = 10.0,
    accel_mps2: float = 0.0,
    heading_deg: float = 0.0,
    sequence_no: int = 1,
    label: str = LABEL_BENIGN,
    sender_id: str = "veh_07",
    receiver_id: str = "ego_01",
    **kwargs,
) -> MessageEvent:
    """A structurally valid benign CAM. ``receive_time_ms`` defaults to zero-latency."""
    return MessageEvent(
        run_id="test:run",
        scenario_id="test_scenario",
        sim_time_ms=sim_time_ms,
        receive_time_ms=sim_time_ms if receive_time_ms is None else receive_time_ms,
        sender_id=sender_id,
        receiver_id=receiver_id,
        x_m=x_m,
        y_m=y_m,
        speed_mps=speed_mps,
        accel_mps2=accel_mps2,
        heading_deg=heading_deg,
        sequence_no=sequence_no,
        label=label,
        **kwargs,
    )


def make_state(
    vehicle_id: str = "ego_01",
    x_m: float = 0.0,
    y_m: float = 0.0,
    speed_mps: float = 10.0,
    accel_mps2: float = 0.0,
    heading_deg: float = 90.0,
    length_m: float = 4.5,
    width_m: float = 1.8,
) -> VehicleState:
    return VehicleState(
        vehicle_id=vehicle_id,
        x_m=x_m,
        y_m=y_m,
        speed_mps=speed_mps,
        accel_mps2=accel_mps2,
        heading_deg=heading_deg,
        length_m=length_m,
        width_m=width_m,
    )


#: The blind-intersection footprint half-extents, precomputed for readable assertions.
#: North-bound vehicle: (0.9, 2.25). East-bound vehicle: (2.25, 0.9).
NORTHBOUND_HALF = (0.9, 2.25)
EASTBOUND_HALF = (2.25, 0.9)


def make_step(
    time_ms: int,
    states: Dict[str, VehicleState],
    *,
    collision: bool = False,
    done: bool = False,
) -> StepResult:
    """One simulation step. ``done`` defaults to False so tests need only state what they mean."""
    return StepResult(time_ms=time_ms, states=states, collision=collision, done=done)


def crossing_trace(positions, *, collision_from_ms: Optional[int] = None):
    """A north-bound ego and an east-bound remote, both at 10 m/s.

    ``positions`` is a sequence of ``(time_ms, ego_y_m, remote_x_m)``. Building the trace
    directly rather than running the simulator keeps metric tests independent of the
    controller, so a metric failure cannot be mistaken for a control failure.
    """
    trace = []
    for time_ms, ego_y, remote_x in positions:
        trace.append(
            make_step(
                time_ms,
                {
                    "ego_01": make_state(
                        "ego_01", x_m=0.0, y_m=ego_y, speed_mps=10.0, heading_deg=90.0
                    ),
                    "veh_07": make_state(
                        "veh_07", x_m=remote_x, y_m=0.0, speed_mps=10.0, heading_deg=0.0
                    ),
                },
                collision=(collision_from_ms is not None and time_ms >= collision_from_ms),
            )
        )
    return trace
