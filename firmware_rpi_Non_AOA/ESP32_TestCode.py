
# ESP32: Simulated UWB forklift sensor data
# Compatible with MicroPython and standard Python
# CSV format: ID,x,y,angle

import random
import time

# ==========================================
# CROSS-PLATFORM TIME FUNCTIONS
# ==========================================

if hasattr(time, "ticks_ms"):

    # MicroPython (ESP32)
    ticks_ms = time.ticks_ms
    ticks_diff = time.ticks_diff
    sleep_ms = time.sleep_ms

else:

    # Standard Python (Windows / Raspberry Pi)
    def ticks_ms():
        return int(time.monotonic() * 1000)

    def ticks_diff(now, last):
        return now - last

    def sleep_ms(ms):
        time.sleep(ms / 1000.0)


# ==========================================
# CONFIGURATION
# ==========================================

UPDATE_MS = 100

NOISE_XY = 0.05
NOISE_HEADING = 1.0

POSITION_STEP = 0.05
ANGLE_STEP = 0.5

ADD_NOISE = True
MOVE_HOST = False

MIN_POSITION = -8.0
MAX_POSITION = 8.0


# ==========================================
# INITIAL FORKLIFT POSITIONS
# ==========================================

vehicles = {
    "001": {
        "x": 0.0,
        "y": 0.0,
        "angle": 0.0
    },

    "002": {
        "x": 3.0,
        "y": 2.0,
        "angle": 45.0
    },

    "003": {
        "x": -4.0,
        "y": 5.0,
        "angle": 90.0
    }
}


# ==========================================
# RANDOM MEASUREMENT NOISE
# ==========================================

def noise(amplitude):
    return (2.0 * random.random() - 1.0) * amplitude


# ==========================================
# LIMIT POSITION RANGE
# ==========================================

def clamp(value, minimum, maximum):
    return max(minimum, min(maximum, value))


# ==========================================
# UPDATE FORKLIFT POSITION
# ==========================================

def update_vehicle(vehicle):

    # Small random position changes
    vehicle["x"] += noise(POSITION_STEP)
    vehicle["y"] += noise(POSITION_STEP)

    # Small random angle changes
    vehicle["angle"] += noise(ANGLE_STEP)

    # Limit X position
    vehicle["x"] = clamp(
        vehicle["x"],
        MIN_POSITION,
        MAX_POSITION
    )

    # Limit Y position
    vehicle["y"] = clamp(
        vehicle["y"],
        MIN_POSITION,
        MAX_POSITION
    )

    # Normalize angle to 0-360 degrees
    vehicle["angle"] %= 360.0


# ==========================================
# SIMULATE AND TRANSMIT UWB SENSOR DATA
# ==========================================

def send_vehicle(vid, vehicle):

    x = vehicle["x"]
    y = vehicle["y"]
    angle = vehicle["angle"]

    # Add simulated UWB measurement noise
    if ADD_NOISE:

        x += noise(NOISE_XY)
        y += noise(NOISE_XY)
        angle += noise(NOISE_HEADING)

    # Normalize heading
    angle %= 360.0

    # CSV format: ID,x,y,angle
    print("%s,%.3f,%.3f,%.2f" % (
        vid,
        x,
        y,
        angle
    ))


# ==========================================
# INITIALIZATION
# ==========================================

last = ticks_ms()


# ==========================================
# MAIN LOOP
# ==========================================

while True:

    now = ticks_ms()
    dt = ticks_diff(now, last)

    if dt < UPDATE_MS:
        sleep_ms(5)
        continue

    last = now

    # --------------------------------------
    # FORKLIFT 001: HOST VEHICLE
    # --------------------------------------

    if MOVE_HOST:
        update_vehicle(vehicles["001"])

    send_vehicle("001", vehicles["001"])

    # --------------------------------------
    # FORKLIFT 002
    # --------------------------------------

    update_vehicle(vehicles["002"])
    send_vehicle("002", vehicles["002"])

    # --------------------------------------
    # FORKLIFT 003
    # --------------------------------------

    update_vehicle(vehicles["003"])
    send_vehicle("003", vehicles["003"])
