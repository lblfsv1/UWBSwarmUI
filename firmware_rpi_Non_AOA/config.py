"""Central configuration for the UWB Forklift Proximity Warning System."""

# ==========================================
# SERIAL & TELEMETRY SETTINGS
# ==========================================
# Raspberry Pi hardware UART: '/dev/serial0' | USB-UART: '/dev/ttyUSB0' | Windows: 'COM3'
SERIAL_PORT = '/dev/serial0'
BAUDRATE = 115200
CSV_FIELDS_COUNT = 5  # "MAC, x, y, theta, is_self"

# ==========================================
# RADAR, RANGE & TIMEOUT THRESHOLDS
# ==========================================
MAX_DISTANCE = 20.0        # Distances are in meters
MAP_RANGE = 20.0
RED_ZONE_M = 0
YELLOW_ZONE_M = 10.0
VEHICLE_TIMEOUT = 5.0      # Drop inactive forklifts if no packet arrives in this time
IMU_MAX_AGE = 2.0          # Max age of host IMU reading allowed during calibration (s)

# ==========================================
# FILTERING & SMOOTHING PARAMETERS
# ==========================================
# Filter mode: 'kalman', 'ema', or 'none'
FILTER_MODE = 'none'

# 4-State Constant-Velocity Kalman Filter (kalman_filter.py)
KF_ACCEL_NOISE = 1.2       # Process noise standard deviation (m/s^2)
KF_SIGMA_R = 0.15          # UWB range measurement noise (m)
KF_SIGMA_THETA_DEG = 4.0   # Heading / angle measurement noise (deg)
KF_MIN_DT = 0.01           # Minimum time step clamp (s)
KF_MAX_DT = 1.0            # Maximum time step clamp before resetting filter (s)

# Display-Only Exponential Moving Average (EMA)
EMA_POSITION_ALPHA = 0.3
EMA_HEADING_ALPHA = 0.2

# ==========================================
# VISUAL ALERTS & AUDIO BUZZER
# ==========================================
FPS = 30
BLINK_INTERVAL_SEC = 0.35
RED_BEEP_INTERVAL_MS = 350
BUZZER_FREQUENCY = 1200    # Hz
BUZZER_VOLUME = 0.55       # 0.0 to 1.0

# ==========================================
# WHITE THEME COLOR PALETTE (RGB)
# ==========================================
BG = (255, 255, 255)
PANEL_BG = (255, 255, 255)
BLINK_RED_BG = (255, 195, 195)
BLINK_YELLOW_BG = (255, 243, 185)

GREEN = (0, 150, 70)
YELLOW = (210, 155, 0)
YELLOW_BRIGHT = (255, 215, 0)
YELLOW_DIM = (235, 210, 120)
RED = (210, 35, 35)
BLACK = (20, 20, 20)
GRAY = (95, 105, 110)
GRID = (225, 230, 232)
BORDER = (160, 170, 175)

# Concentric radar rings: (radius_meters, color)
RADAR_RINGS = [
    (RED_ZONE_M, RED),
    (YELLOW_ZONE_M, YELLOW),
    (20.0, GREEN),
    (MAP_RANGE, GREEN),
]

# ==========================================
# SPRITES & ASSETS
# ==========================================
HOST_SPRITE = 'assets/green_forklift.jpg'
PEER_SPRITES = [
    'assets/redforklift2.jpg',
    'assets/blueforklift2.jpg',
]
SPRITE_SIZE = (32, 52)
WHITE_KEY_THRESHOLD = 245  # Pixels with min(R, G, B) > threshold become transparent

# ==========================================
# DEMO / FALLBACK POSITIONS (Used when serial is unavailable)
# ==========================================
DEMO_VEHICLES = {
    'AA:BB:CC:00:00:01': {'mac': 'AA:BB:CC:00:00:01', 'x': 10.0, 'y': 5.0, 'heading': 0.0, 'is_self': True},
    'AA:BB:CC:00:00:02': {'mac': 'AA:BB:CC:00:00:02', 'x': 13.0, 'y': 7.0, 'heading': 90.0, 'is_self': False},
    'AA:BB:CC:00:00:03': {'mac': 'AA:BB:CC:00:00:03', 'x': 45.0, 'y': 25.0, 'heading': 200.0, 'is_self': False},
}


# ==========================================
# IMU Callibration
# ==========================================
REQUIRE_CALIBRATION = True  # Set True when connected to live ESP32 + IMU
#CALIBRATION_PIN = 17
#calibration_button = Button(
#        CALIBRATION_PIN,
#        pull_up=True,
#        bounce_time=0.05
#)
#previous_button_state = False
