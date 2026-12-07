import math
import time

STALE_TIMEOUT_S = 3.0

_self_id = None
_my_pose = {
    "x": 0.0,
    "y": 0.0,
    "heading": 0.0,
}

# Dynamic dictionary keyed by vehicle_id string:
# { "2": {"id": "2", "x": ..., "y": ..., "distance": ..., "heading": ..., "last_seen": ...} }
vehicles = {}


def get_self_id():
    return _self_id


def get_my_heading():
    return _my_pose["heading"]


def get_my_pose():
    return _my_pose


def set_my_heading(heading):
    _my_pose["heading"] = float(heading) % 360.0


def adjust_my_heading(amount):
    set_my_heading(_my_pose["heading"] + amount)


def get_vehicle(vehicle_id):
    return vehicles.get(str(vehicle_id).strip())


def get_other_vehicles():
    now = time.monotonic()
    active = []
    stale_ids = []

    for vid, v in vehicles.items():
        if vid == _self_id or (now - v["last_seen"]) > STALE_TIMEOUT_S:
            stale_ids.append(vid)
        else:
            active.append(v)

    for vid in stale_ids:
        del vehicles[vid]

    # Sort consistently by ID (numeric if possible, otherwise alphabetical)
    active.sort(key=lambda item: (0, int(item["id"])) if item["id"].isdigit() else (1, item["id"]))
    return active


def update_pose(vehicle_id, x, y, heading, is_self=False):
    global _self_id

    vid = str(vehicle_id).strip()
    if vid.upper().startswith("N"):
        is_self = True
        vid = vid[1:].strip()

    if not vid:
        return False

    fx, fy, ftheta = float(x), float(y), float(heading) % 360.0

    if is_self or vid == _self_id:
        _self_id = vid
        vehicles.pop(vid, None)  # Ensure self is never listed as a neighbor

        _my_pose["x"] = fx
        _my_pose["y"] = fy
        _my_pose["heading"] = ftheta

        # Recompute Euclidean distances to all active neighbors
        for v in vehicles.values():
            v["distance"] = math.hypot(v["x"] - fx, v["y"] - fy)
        return True

    dist = math.hypot(fx - _my_pose["x"], fy - _my_pose["y"])
    vehicles[vid] = {
        "id": vid,
        "x": fx,
        "y": fy,
        "distance": dist,
        "heading": ftheta,
        "last_seen": time.monotonic(),
    }
    return True


def relative_position(other_x, other_y):
    """Returns (forward_m, right_m) of another forklift relative to YOU."""
    dx = other_x - _my_pose["x"]
    dy = other_y - _my_pose["y"]
    theta_rad = math.radians(_my_pose["heading"])

    forward = dx * math.sin(theta_rad) + dy * math.cos(theta_rad)
    right = dx * math.cos(theta_rad) - dy * math.sin(theta_rad)
    return forward, right


def relative_heading(my_heading, other_heading):
    return (other_heading - my_heading + 180.0) % 360.0 - 180.0


def relative_direction(angle):
    if -22.5 <= angle < 22.5:
        return "SAME"
    if 22.5 <= angle < 67.5:
        return "RIGHT 45"
    if 67.5 <= angle < 112.5:
        return "RIGHT"
    if 112.5 <= angle < 157.5:
        return "BACK RIGHT"
    if angle >= 157.5 or angle < -157.5:
        return "OPPOSITE"
    if -157.5 <= angle < -112.5:
        return "BACK LEFT"
    if -112.5 <= angle < -67.5:
        return "LEFT"
    if -67.5 <= angle < -22.5:
        return "LEFT 45"
    return ""