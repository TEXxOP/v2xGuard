"""Serve a small, repeatable SUMO district to the Expo presentation app.

Run with the repository's SUMO-enabled Python environment. TraCI is owned by
one simulation thread; HTTP workers only read snapshots and enqueue controls.
"""
from __future__ import annotations

import argparse
from collections import deque
import hmac
import ipaddress
import json
import math
import os
import queue
import signal
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

import sumolib
import traci

from predictor import MovingObject, conflict, network_conflicts


ROOT = Path(__file__).resolve().parent
NET_FILE = ROOT / "city.net.xml"
STEP = 0.1
ORIGIN = 187.5
SCENARIOS = {
    "conflict": {"title": "Intersection", "description": "Two vehicles approach an intersection on conflicting paths."},
    "flow": {"title": "Normal traffic", "description": "SUMO's normal driver model manages the intersections."},
    "closure": {"title": "Road closure", "description": "A simulated closure diverts the selected route around the block."},
    "pothole": {"title": "Pothole ahead", "description": "A simulated road report marks a pothole on CAR-01's route."},
    "rearend": {"title": "Slow vehicle ahead", "description": "CAR-01 approaches a slow-moving vehicle in the same lane."},
}


def allowed_origin(origin: str | None) -> bool:
    """Browser origins are opt-in on Render; native clients send no Origin."""
    if not origin:
        return True
    allowed = {value.strip().rstrip("/") for value in os.getenv("DRIVEGUARD_ALLOWED_ORIGINS", "").split(",") if value.strip()}
    if origin in allowed:
        return True
    if os.getenv("DRIVEGUARD_ALLOW_LOCAL_ORIGINS", "1") != "1":
        return False
    parsed = urlparse(origin)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        return False
    if parsed.hostname == "localhost":
        return True
    try:
        address = ipaddress.ip_address(parsed.hostname)
        return address.is_loopback or address.is_private
    except ValueError:
        return False
VEHICLES = [
    ("CAR-01", ["B2C2", "C2D2", "D2E2"], 18, 12.0),
    ("CAR-02", ["C1C2", "C2C3", "C3C4"], 18, 12.0),
    ("CAR-03", ["A1B1", "B1C1", "C1D1", "D1E1"], 18, 9.5),
    ("CAR-04", ["E3D3", "D3C3", "C3B3", "B3A3"], 24, 10.0),
    ("CAR-05", ["B0B1", "B1B2", "B2B3", "B3B4"], 30, 9.0),
    ("CAR-06", ["D4D3", "D3D2", "D2D1", "D1D0"], 25, 10.0),
    ("CAR-07", ["A4B4", "B4C4", "C4D4", "D4E4"], 14, 8.5),
    ("CAR-08", ["E0D0", "D0C0", "C0B0", "B0A0"], 24, 9.0),
    ("CAR-09", ["A3B3", "B3C3", "C3D3", "D3E3"], 10, 9.5),
    ("CAR-10", ["E1D1", "D1C1", "C1B1", "B1A1"], 12, 8.5),
]


class CityEngine:
    def __init__(self) -> None:
        self.commands: queue.Queue = queue.Queue(maxsize=128)
        self.lock = threading.Lock()
        self.snapshot = {"status": "starting", "vehicles": [], "conflicts": []}
        self.error: str | None = None
        self.stopping = threading.Event()
        self.running = False
        self.scenario = "flow"
        self.auto_enabled = False
        self.auto_vehicle = "CAR-01"
        self.auto_applied = False
        self.auto_reason = None
        self.impact: list[str] = []
        self.sequence = 0
        self.history: deque = deque(maxlen=5)
        self.net = sumolib.net.readNet(str(NET_FILE))
        self.thread = threading.Thread(target=self._run, name="sumo-city", daemon=True)

    def start(self) -> None:
        self.thread.start()

    def close(self) -> None:
        self.stopping.set()
        self.thread.join(timeout=5)

    def read(self) -> dict:
        with self.lock:
            return self.snapshot

    def send(self, command: dict) -> dict:
        if not self.thread.is_alive() or self.read().get("status") != "ready":
            return {"ok": False, "error": "SUMO is not ready"}
        done = threading.Event()
        result: dict = {}
        try:
            self.commands.put_nowait((command, done, result))
        except queue.Full:
            return {"ok": False, "error": "SUMO command queue is full"}
        if not done.wait(3):
            return {"ok": False, "error": "SUMO did not respond in time"}
        return result

    def _args(self) -> list[str]:
        return ["-n", str(NET_FILE), "--step-length", str(STEP),
                "--collision.action", "warn", "--collision.check-junctions", "true",
                "--time-to-teleport", "-1", "--no-step-log", "true",
                "--duration-log.disable", "true", "--no-warnings", "true"]

    def _reset(self, scenario: str, reload: bool = True) -> None:
        if reload:
            traci.load(self._args())
        self.scenario = scenario
        self.running = False
        self.auto_enabled = False
        self.auto_applied = False
        self.auto_reason = None
        self.impact = []
        self.history.clear()
        if scenario == "closure":
            traci.lane.setDisallowed("C2D2_0", ["passenger"])
        vehicle_specs = sorted(VEHICLES, key=lambda item: item[0] != "CAR-02") if scenario == "rearend" else VEHICLES
        for vehicle_id, edges, depart_pos, speed in vehicle_specs:
            if scenario == "pothole" and vehicle_id == "CAR-02":
                continue
            if scenario == "rearend" and vehicle_id == "CAR-02":
                edges, depart_pos, speed = ["B2C2", "C2D2", "D2E2"], 52, 2.0
            if scenario == "rearend" and vehicle_id == "CAR-01":
                # Insert safely first; the scripted approach speed is set below.
                speed = 0.0
            if scenario == "closure" and vehicle_id == "CAR-01":
                # Ask SUMO for a route after applying the simulated closure.
                edges = list(traci.simulation.findRoute("B2C2", "D2E2", vType="DEFAULT_VEHTYPE").edges)
                if not edges or "C2D2" in edges:
                    raise RuntimeError("SUMO could not find a route around the closed lane")
            route_id = f"route-{vehicle_id}"
            traci.route.add(route_id, edges)
            traci.vehicle.add(vehicle_id, route_id, depart="now",
                              departPos=str(depart_pos), departSpeed=str(speed))
        traci.simulationStep()
        if scenario == "conflict":
            # Only these two demonstration actors ignore SUMO's normal yielding.
            for vehicle_id in ("CAR-01", "CAR-02"):
                if vehicle_id in traci.vehicle.getIDList():
                    traci.vehicle.setSpeedMode(vehicle_id, 0)
                    traci.vehicle.setSpeed(vehicle_id, 12.0)
        if scenario == "rearend":
            for vehicle_id, speed in (("CAR-01", 12.0), ("CAR-02", 2.0)):
                if vehicle_id in traci.vehicle.getIDList():
                    traci.vehicle.setSpeedMode(vehicle_id, 0)
                    traci.vehicle.setSpeed(vehicle_id, speed)
        self._snapshot()
        # Warm up the deterministic 200 ms message channel before presenting
        # the paused scene, so its first packets have actually been delivered.
        for _ in range(2):
            traci.simulationStep()
            self._snapshot()

    def _route_points(self, vehicle_id: str, centre: tuple[float, float]) -> list[list[float]]:
        edges = traci.vehicle.getRoute(vehicle_id)
        index = max(0, traci.vehicle.getRouteIndex(vehicle_id))
        points = [[round(centre[0], 2), round(centre[1], 2)]]
        for i, edge_id in enumerate(edges[index:]):
            edge = self.net.getEdge(edge_id)
            shape = edge.getShape(includeJunctions=True)
            # Current position already covers the beginning of the current edge.
            for x, y in (shape[-1:] if i == 0 else shape):
                points.append([round(x - ORIGIN, 2), round(y - ORIGIN, 2)])
        return points

    def _snapshot(self) -> None:
        vehicles = []
        moving = []
        for vehicle_id in sorted(traci.vehicle.getIDList()):
            fx, fy = traci.vehicle.getPosition(vehicle_id)
            heading = traci.vehicle.getAngle(vehicle_id)
            length = traci.vehicle.getLength(vehicle_id)
            width = traci.vehicle.getWidth(vehicle_id)
            speed = traci.vehicle.getSpeed(vehicle_id)
            angle = math.radians(heading)
            x = fx - 0.5 * length * math.sin(angle) - ORIGIN
            y = fy - 0.5 * length * math.cos(angle) - ORIGIN
            moving.append(MovingObject(vehicle_id, x, y, speed, heading, length, width))
            vehicles.append({
                "id": vehicle_id, "x": round(x, 2), "y": round(y, 2),
                "speed": round(speed, 2), "heading": round(heading, 1),
                "acceleration": round(traci.vehicle.getAcceleration(vehicle_id), 2),
                "length": round(length, 2), "width": round(width, 2),
                "route": self._route_points(vehicle_id, (x, y)),
            })
        conflicts = network_conflicts(moving)
        current_time = round(traci.simulation.getTime(), 1)
        current_by_id = {vehicle.id: vehicle for vehicle in moving}
        if not self.history or self.history[-1][0] != current_time:
            self.history.append((current_time, current_by_id))
        delayed = next(((t, states) for t, states in reversed(self.history) if current_time - t >= 0.19), None)
        receiver_views = {}
        for receiver in moving:
            messages, predictions = [], []
            if delayed is not None:
                sent_time, sent_states = delayed
                old_receiver = sent_states.get(receiver.id)
                age = max(0.0, current_time - sent_time)
                if old_receiver is not None and age <= 0.6:
                    for sender_id, sent in sent_states.items():
                        actual = current_by_id.get(sender_id)
                        if sender_id == receiver.id or actual is None:
                            continue
                        if math.hypot(sent.x - old_receiver.x, sent.y - old_receiver.y) > 150:
                            continue
                        reported_y = sent.y
                        vx, vy = sent.velocity()
                        estimated = MovingObject(sender_id, sent.x + vx * age, reported_y + vy * age,
                                                 sent.speed, sent.heading, sent.length, sent.width)
                        predicted = conflict(receiver, estimated)
                        if predicted:
                            predictions.append(predicted)
                        messages.append({"sender": sender_id,
                                         "reported": [round(sent.x, 2), round(reported_y, 2)],
                                         "estimate": [round(estimated.x, 2), round(estimated.y, 2)],
                                         "speed": round(sent.speed, 2), "heading": round(sent.heading, 1),
                                         "age_s": round(age, 2),
                                         "raw_difference_m": round(math.hypot(sent.x - actual.x, reported_y - actual.y), 1),
                                         "distance_m": round(math.hypot(estimated.x - receiver.x, estimated.y - receiver.y), 1)})
            messages.sort(key=lambda item: item["distance_m"])
            predictions.sort(key=lambda item: item["time_s"])
            receiver_views[receiver.id] = {"messages": messages, "conflicts": predictions, "range_m": 150}
        # A hypothetical pedestrian starts at the west side of the south crosswalk.
        # This checks the same constant-speed model; it does not observe a person.
        pedestrian = MovingObject("crosswalk", -6.0, -9.0, 1.2, 90.0, 0.6, 0.6)
        crossing_conflicts = [c for vehicle in moving if (c := conflict(pedestrian, vehicle, horizon=10.0))]
        crossing_conflicts.sort(key=lambda item: item["time_s"])
        crossing = {"from": [-6, -9], "to": [6, -9],
                    "state": "unknown" if not moving else "conflict" if crossing_conflicts else "no_prediction",
                    "vehicle": crossing_conflicts[0]["b"] if crossing_conflicts else None,
                    "time_s": crossing_conflicts[0]["time_s"] if crossing_conflicts else None}
        incident = None
        if self.scenario == "closure":
            incident = {"title": "Simulated road closure", "edge": [[0, 0], [93.75, 0]],
                        "detail": "CAR-01 is routed around the closed eastbound block."}
        hazard = None
        if self.scenario == "pothole":
            hazard = {"type": "pothole", "point": [-25.0, -1.6], "source": "simulated road report"}
        warnings = {}
        for vehicle in moving:
            predictions = receiver_views[vehicle.id]["conflicts"]
            if predictions:
                prediction = predictions[0]
                warnings[vehicle.id] = {"kind": "collision", "time_s": prediction["time_s"],
                    "other": prediction["b"] if prediction["a"] == vehicle.id else prediction["a"]}
            if hazard:
                vx, vy = vehicle.velocity()
                direction_x, direction_y = (vx / vehicle.speed, vy / vehicle.speed) if vehicle.speed > 0.1 else (math.sin(math.radians(vehicle.heading)), math.cos(math.radians(vehicle.heading)))
                dx, dy = hazard["point"][0] - vehicle.x, hazard["point"][1] - vehicle.y
                ahead = dx * direction_x + dy * direction_y
                lateral = abs(dx * direction_y - dy * direction_x)
                if 0 <= ahead <= 65 and lateral < 5 and vehicle.id not in warnings:
                    warnings[vehicle.id] = {"kind": "pothole", "distance_m": round(ahead, 1)}
        self.sequence += 1
        result = {"status": "ready", "source": "SUMO", "scenario": self.scenario,
                  "scenario_title": SCENARIOS[self.scenario]["title"],
                  "description": SCENARIOS[self.scenario]["description"],
                  "time_s": current_time, "running": self.running,
                  "sequence": self.sequence, "vehicles": vehicles, "conflicts": conflicts,
                  "crossing": crossing, "incident": incident, "impact": self.impact,
                  "receiver_views": receiver_views, "hazard": hazard, "warnings": warnings,
                  "auto_brake": {"enabled": self.auto_enabled, "vehicle": self.auto_vehicle,
                                  "applied": self.auto_applied, "reason": self.auto_reason},
                  "bounds": [-200, -200, 200, 200], "step_s": STEP}
        with self.lock:
            self.snapshot = result

    def _handle(self, command: dict) -> dict:
        action = command.get("action")
        if action == "scenario":
            scenario = command.get("scenario")
            if scenario not in SCENARIOS:
                return {"ok": False, "error": "Unknown scenario"}
            self._reset(scenario)
        elif action == "restart":
            self._reset(self.scenario)
        elif action == "play":
            if self.impact:
                self._reset(self.scenario)
            self.running = True
        elif action == "pause":
            self.running = False
        elif action == "slow":
            vehicle_id = command.get("vehicle")
            if vehicle_id not in traci.vehicle.getIDList():
                return {"ok": False, "error": "That vehicle is no longer in the simulation"}
            traci.vehicle.slowDown(vehicle_id, 2.0, 3.0)
        elif action == "auto_brake":
            enabled, vehicle_id = command.get("enabled"), command.get("vehicle")
            if not isinstance(enabled, bool) or vehicle_id not in traci.vehicle.getIDList():
                return {"ok": False, "error": "Choose an active vehicle and a valid brake setting"}
            self.auto_enabled, self.auto_vehicle = enabled, vehicle_id
            self.auto_applied, self.auto_reason = False, None
        else:
            return {"ok": False, "error": "Unknown action"}
        self._snapshot()
        return {"ok": True}

    def _run(self) -> None:
        try:
            traci.start([sumolib.checkBinary("sumo"), *self._args()])
            self._reset("flow", reload=False)
            deadline = time.monotonic()
            last_probe = deadline
            while not self.stopping.is_set():
                try:
                    while True:
                        command, done, result = self.commands.get_nowait()
                        try:
                            result.update(self._handle(command))
                        except Exception as exc:
                            result.update({"ok": False, "error": str(exc)})
                        finally:
                            done.set()
                except queue.Empty:
                    pass
                now = time.monotonic()
                if self.running and now >= deadline:
                    traci.simulationStep()
                    hits = traci.simulation.getCollidingVehiclesIDList()
                    if hits:
                        self.impact = sorted(set(hits))
                        self.running = False
                    self._snapshot()
                    if self.auto_enabled and not self.auto_applied:
                        warning = self.read().get("warnings", {}).get(self.auto_vehicle)
                        if warning and ((warning["kind"] == "collision" and warning["time_s"] <= 2.5)
                                        or (warning["kind"] == "pothole" and warning["distance_m"] <= 20)):
                            if self.auto_vehicle in traci.vehicle.getIDList():
                                traci.vehicle.slowDown(self.auto_vehicle, 1.5, 2.0)
                                self.auto_applied, self.auto_reason = True, warning["kind"]
                                self._snapshot()
                    deadline = max(deadline + STEP, now + STEP * 0.5)
                elif not self.running:
                    deadline = now
                    # A paused simulation still needs to detect a lost SUMO process.
                    if now - last_probe >= 2:
                        traci.simulation.getTime()
                        last_probe = now
                time.sleep(0.02)
        except Exception as exc:
            self.error = str(exc)
            with self.lock:
                self.snapshot = {"status": "error", "error": str(exc), "vehicles": [], "conflicts": []}
            print(f"SUMO engine error: {exc}", flush=True)
        finally:
            try:
                traci.close()
            except Exception:
                pass


class Handler(BaseHTTPRequestHandler):
    engine: CityEngine

    def _cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin and allowed_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.send_header("Cache-Control", "no-store")

    def _json(self, data: dict, status: int = 200) -> None:
        payload = json.dumps(data, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self) -> None:
        if not allowed_origin(self.headers.get("Origin")):
            self._json({"ok": False, "error": "Origin not allowed"}, 403)
            return
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/health":
            ready = self.engine.thread.is_alive() and self.engine.read().get("status") == "ready"
            self._json({"status": "ready" if ready else "unavailable"}, 200 if ready else 503)
        elif path == "/api/state":
            self._json(self.engine.read())
        elif path == "/":
            self._json({"service": "V2X Guard SUMO demo", "state": "/api/state"})
        else:
            self._json({"ok": False, "error": "Not found"}, 404)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/control":
            self._json({"ok": False, "error": "Not found"}, 404)
            return
        if not allowed_origin(self.headers.get("Origin")):
            self._json({"ok": False, "error": "Origin not allowed"}, 403)
            return
        token = os.getenv("DRIVEGUARD_CONTROL_TOKEN", "")
        authorization = self.headers.get("Authorization", "")
        if token and not hmac.compare_digest(authorization.encode("utf-8"), f"Bearer {token}".encode("utf-8")):
            self._json({"ok": False, "error": "Control token required or invalid"}, 401)
            return
        if self.headers.get_content_type() != "application/json":
            self._json({"ok": False, "error": "Content-Type must be application/json"}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 4096:
                raise ValueError("Invalid request size")
            command = json.loads(self.rfile.read(length))
            if not isinstance(command, dict):
                raise ValueError("Expected an object")
            result = self.engine.send(command)
            unavailable = result.get("error") in ("SUMO is not ready", "SUMO command queue is full", "SUMO did not respond in time")
            self._json(result, 200 if result.get("ok") else 503 if unavailable else 400)
        except (ValueError, json.JSONDecodeError) as exc:
            self._json({"ok": False, "error": str(exc)}, 400)

    def log_message(self, format: str, *args: object) -> None:
        # Polling every 200 ms is intentionally quiet in the terminal.
        return


def main() -> None:
    if os.getenv("DRIVEGUARD_REQUIRE_TOKEN") == "1" and not os.getenv("DRIVEGUARD_CONTROL_TOKEN", ""):
        raise SystemExit("DRIVEGUARD_CONTROL_TOKEN must be set when token protection is required")
    parser = argparse.ArgumentParser(description="V2X Guard local SUMO district")
    parser.add_argument("--host", default="0.0.0.0", help="bind address (default: local network)")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8766")))
    args = parser.parse_args()
    engine = CityEngine()
    engine.start()
    Handler.engine = engine
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    def stop_server(_signum: int, _frame: object) -> None:
        threading.Thread(target=server.shutdown, daemon=True).start()
    signal.signal(signal.SIGTERM, stop_server)
    print(f"V2X Guard SUMO feed: http://127.0.0.1:{args.port}", flush=True)
    try:
        addresses = sorted({item[4][0] for item in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)})
        for address in addresses:
            if args.host == "0.0.0.0" and not address.startswith("127."):
                print(f"Phone on the same network: http://{address}:{args.port}", flush=True)
    except OSError:
        pass
    print("Simulation starts paused. Open the app and press Play.", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        engine.close()


if __name__ == "__main__":
    main()
