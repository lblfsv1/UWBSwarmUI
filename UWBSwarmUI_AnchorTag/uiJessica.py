import sys

import math

import time

from array import array

from pathlib import Path

from datetime import datetime

import pygame
 
try:

    import winsound

except ImportError:

    winsound = None
 
try:

    import serial

except ImportError:

    serial = None
 
# CSV: ID,x,y,heading (meters, meters, clockwise degrees from +Y)

SERIAL_PORT = '/dev/serial0'  # Change to /dev/ttyUSB0 or /dev/serial0 if needed

BAUDRATE = 115200

MAX_DISTANCE = 30.0

MAP_RANGE = 30.0  # Maximum displayed distance from own vehicle: 30 m

MY_HEADING = 0.0

VEHICLE_TIMEOUT = 5.0

ALLOWED_FORKLIFT_IDS = {'1', '2'}
 
# Alert thresholds (meters) and blink/buzzer settings

RED_ZONE_M = 5.0

YELLOW_ZONE_M = 10.0

BLINK_INTERVAL_SEC = 0.35

RED_BEEP_INTERVAL_MS = 350

BUZZER_FREQUENCY = 1200

BUZZER_VOLUME = 0.55
 
# Heading offset (Adjust this when you run the UI for the first time)

HEADING_OFFSET = 0.0

CALIBRATING = True

RAW_HEADINGS = {}

LAST_OWN_IMU = None

IMU_MAX_AGE = 2.0
 
pygame.mixer.pre_init(44100, -16, 1, 512)

pygame.init()
 
 
def create_buzzer():

    try:

        if pygame.mixer.get_init() is None:

            pygame.mixer.init(44100, -16, 1, 512)

        rate, fmt, channels = pygame.mixer.get_init()

        if fmt != -16:

            raise RuntimeError('16-bit audio required')

        duration_s = 0.16

        samples = array('h')

        num_samples = int(rate * duration_s)

        for i in range(num_samples):

            fade = min(1.0, i / (rate * 0.008), (num_samples - i) / (rate * 0.008))

            sample = int(32767 * BUZZER_VOLUME * fade * math.sin(2 * math.pi * BUZZER_FREQUENCY * i / rate))

            samples.extend([sample] * channels)

        return pygame.mixer.Sound(buffer=samples.tobytes())

    except (pygame.error, RuntimeError) as exc:

        print(f'Audio unavailable: {exc}')

        return None
 
 
buzzer = create_buzzer()

audio_ready = (buzzer is not None) or (winsound is not None and sys.platform.startswith('win'))

last_beep_ms = None
 
 
def trigger_red_sound():

    if buzzer is not None:

        buzzer.stop()

        buzzer.play()

        return

    if winsound is not None and sys.platform.startswith('win'):

        try:

            winsound.Beep(BUZZER_FREQUENCY, 120)

            return

        except RuntimeError:

            pass

    print('\a', end='', flush=True)
 
 
screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)

pygame.display.set_caption('UWB Fullscreen Position Map')

pygame.mouse.set_visible(False)

WIDTH, HEIGHT = screen.get_size()

clock = pygame.time.Clock()
 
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
 
font_big = pygame.font.SysFont(None, 34)

font_mid = pygame.font.SysFont(None, 26)

font_small = pygame.font.SysFont(None, 21)

font_alert = pygame.font.SysFont(None, 32)
 
RADAR_RINGS = [

    (5.0, RED),

    (10.0, YELLOW),

    (20.0, GREEN),

    (30.0, GREEN),

]
 
# CSV coordinates are absolute positions in a shared world coordinate system.

# Demo positions for 2 forklifts (ID 1 = own vehicle, ID 2 = second forklift).

vehicles = {

    '1': {'id': '1', 'x': 10.0, 'y': 5.0, 'heading': MY_HEADING},

    '2': {'id': '2', 'x': 13.0, 'y': 7.0, 'heading': 90.0},

}

last_seen = {}
 
# Existing forklift images are optional; missing images get a simple symbol.

image_paths = {

    '1': 'assets/green_forklift.jpg',

    '2': 'assets/redforklift2.jpg',

}

images = {}

for vid, name in image_paths.items():

    path = Path(__file__).resolve().parent / name

    if path.exists():

        img = pygame.image.load(str(path)).convert_alpha()

        img = pygame.transform.smoothscale(img, (32, 52))

        # White background -> transparent

        img.lock()

        for xx in range(img.get_width()):

            for yy in range(img.get_height()):

                r, g, b, a = img.get_at((xx, yy))

                if min(r, g, b) > 245:

                    img.set_at((xx, yy), (255, 255, 255, 0))

        img.unlock()

        images[vid] = img
 
 
def draw_text(text, font, color, x, y):

    screen.blit(font.render(str(text), True, color), (int(x), int(y)))
 
 
def draw_centered_text(text, font, color, center_x, center_y):

    surf = font.render(str(text), True, color)

    screen.blit(surf, surf.get_rect(center=(int(center_x), int(center_y))))
 
 
def relative_xy(vehicle):

    own = vehicles.get('1')

    if own is None:

        return vehicle['x'], vehicle['y']

    return vehicle['x'] - own['x'], vehicle['y'] - own['y']
 
 
def vehicle_frame_xy(vehicle):

    """World offset rotated into own heading frame (+Y is forward)."""

    dx, dy = relative_xy(vehicle)

    theta = math.radians(MY_HEADING)

    return (

        dx * math.cos(theta) - dy * math.sin(theta),

        dx * math.sin(theta) + dy * math.cos(theta),

    )
 
 
def distance(vehicle):

    dx, dy = relative_xy(vehicle)

    return math.hypot(dx, dy)
 
 
def status_color(d):

    if d < RED_ZONE_M:

        return RED

    if d < YELLOW_ZONE_M:

        return YELLOW

    return GREEN
 
 
def get_closest_threat():

    """Returns (vid, dist, level) for forklift 2 inside yellow zone, or None."""

    closest = None

    for vid, v in vehicles.items():

        if vid == '1' or vid not in ALLOWED_FORKLIFT_IDS:

            continue

        d = distance(v)

        if d < RED_ZONE_M:

            level = 'RED'

        elif d < YELLOW_ZONE_M:

            level = 'YELLOW'

        else:

            continue

        if closest is None or d < closest[1]:

            closest = (vid, d, level)

    return closest
 
 
def handle_alert_sound(level, now_ms):

    """Play buzzer only for RED zone alerts; yellow zone is visual only."""

    global last_beep_ms

    if level != 'RED':

        last_beep_ms = None

        if buzzer is not None:

            buzzer.stop()

        return

    if not audio_ready:

        return

    if last_beep_ms is None or (now_ms - last_beep_ms) >= RED_BEEP_INTERVAL_MS:

        trigger_red_sound()

        last_beep_ms = now_ms
 
 
def is_blink_on():

    return int(time.monotonic() / BLINK_INTERVAL_SEC) % 2 == 0
 
 
def forklift_marker_radius(vid, size=1.0):

    """Dot radius matching the drawn forklift marker size."""

    if vid in images:

        w = images[vid].get_width() * size

        h = images[vid].get_height() * size

        return max(12, int(round(max(w, h) * 0.5)))

    return max(12, int(round(20.0 * size)))
 
 
def draw_forklift(vid, pos, heading, size=1.0):

    # pygame.transform.rotate positive angles are CCW on screen.

    # Source vehicle image is assumed to face upward.

    if vid in images:

        img = images[vid]

        if size != 1.0:

            img = pygame.transform.smoothscale(

                img,

                (max(1, int(img.get_width() * size)), max(1, int(img.get_height() * size))),

            )

        img = pygame.transform.rotate(img, -heading)

        screen.blit(img, img.get_rect(center=(int(pos[0]), int(pos[1]))))

    else:

        # Arrow facing up at 0 deg; clockwise heading.

        points = [(0, -20 * size), (-12 * size, 15 * size), (0, 9 * size), (12 * size, 15 * size)]

        theta = math.radians(heading)

        transformed = [

            (

                int(pos[0] + px * math.cos(theta) - py * math.sin(theta)),

                int(pos[1] + px * math.sin(theta) + py * math.cos(theta)),

            )

            for px, py in points

        ]

        pygame.draw.polygon(screen, GREEN if vid == '1' else BLACK, transformed)
 
 
def draw_header(threat):

    draw_text('FORKLIFT SWARM MONITOR', font_big, BLACK, 18, 14)

    draw_text('PROXIMITY WARNING SYSTEM', font_small, GRAY, 18, 45)

    draw_text(datetime.now().strftime('%H:%M:%S'), font_small, BLACK, WIDTH - 98, 22)
 
    if threat is not None:

        vid, dist_m, level = threat

        banner_color = RED if level == 'RED' else YELLOW

        text_color = (255, 255, 255) if level == 'RED' else BLACK

        banner_rect = pygame.Rect(280, 12, WIDTH - 390, 52)

        # Keep the caution banner color solid without blinking.

        pygame.draw.rect(screen, banner_color, banner_rect, border_radius=6)

        pygame.draw.rect(screen, banner_color, banner_rect, 2, border_radius=6)

        msg = f'CAUTION ! FORKLIFT {vid} is {dist_m:.1f}M away'

        draw_centered_text(

            msg,

            font_alert,

            text_color,

            banner_rect.centerx,

            banner_rect.centery,

        )
 
 
def draw_box(rect, fill_color):

    pygame.draw.rect(screen, fill_color, rect, border_radius=8)

    pygame.draw.rect(screen, BORDER, rect, 2, border_radius=8)
 
 
def draw_radar(threat):

    level = threat[2] if threat is not None else None

    blink_on = is_blink_on()

    blink_active = level in ('RED', 'YELLOW') and blink_on

    active_fill = (

        BLINK_RED_BG

        if (level == 'RED' and blink_active)

        else (BLINK_YELLOW_BG if (level == 'YELLOW' and blink_active) else PANEL_BG)

    )
 
    margin = 18

    top_y = 78

    total_h = HEIGHT - top_y - margin

    total_w = WIDTH - 2 * margin
 
    radar_panel = pygame.Rect(margin, top_y, total_w, total_h)

    draw_box(radar_panel, active_fill)
 
    pad = 16

    radar_rect = pygame.Rect(

        radar_panel.x + pad,

        radar_panel.y + pad,

        radar_panel.width - 2 * pad,

        radar_panel.height - 2 * pad,

    )

    center = radar_rect.center

    max_radius_px = max(20, min(radar_rect.width, radar_rect.height) // 2 - 14)

    scale = max_radius_px / MAP_RANGE
 
    # Subtle grid lines every 5 m

    for m in range(-30, 35, 5):

        px = round(center[0] + m * scale)

        py = round(center[1] - m * scale)

        if radar_rect.left <= px <= radar_rect.right:

            pygame.draw.line(screen, GRID, (px, radar_rect.top), (px, radar_rect.bottom), 1)

        if radar_rect.top <= py <= radar_rect.bottom:

            pygame.draw.line(screen, GRID, (radar_rect.left, py), (radar_rect.right, py), 1)
 
    # Crosshair axes

    pygame.draw.line(screen, GRAY, (radar_rect.left, center[1]), (radar_rect.right, center[1]), 1)

    pygame.draw.line(screen, GRAY, (center[0], radar_rect.top), (center[0], radar_rect.bottom), 1)
 
    # Radar range rings: 5m (red), 10m (yellow, blinks when yellow alert is active), 20m (green), 30m (green)

    for ring_m, ring_color in RADAR_RINGS:

        radius_px = max(1, round(ring_m * scale))

        if ring_m == YELLOW_ZONE_M and level == 'YELLOW':

            draw_ring_color = YELLOW_BRIGHT if blink_on else YELLOW_DIM

            ring_width = 5 if blink_on else 2

        else:

            draw_ring_color = ring_color

            ring_width = 2
 
        pygame.draw.circle(screen, draw_ring_color, center, radius_px, ring_width)

        draw_text(

            f'{int(ring_m)} m',

            font_small,

            draw_ring_color,

            center[0] + radius_px + 6,

            center[1] - 20,

        )
 
    old_clip = screen.get_clip()

    screen.set_clip(radar_rect)
 
    # Draw forklift 2; project out-of-range / max-range readings onto the 30 m radar ring

    for vid, v in vehicles.items():

        if vid == '1' or vid not in ALLOWED_FORKLIFT_IDS:

            continue

        d = distance(v)

        rx, ry = vehicle_frame_xy(v)

        is_at_or_beyond_max = d >= MAX_DISTANCE
 
        if is_at_or_beyond_max and d > 0.0:

            ux, uy = rx / d, ry / d

            plot_x = ux * MAX_DISTANCE

            plot_y = uy * MAX_DISTANCE

        else:

            plot_x = rx

            plot_y = ry
 
        px = center[0] + plot_x * scale

        py = center[1] - plot_y * scale

        rel_heading = (v['heading'] - MY_HEADING) % 360
 
        if is_at_or_beyond_max:

            dot_r = forklift_marker_radius(vid, 1.05)

            pygame.draw.circle(screen, GREEN, (int(px), int(py)), dot_r, 0)

            label_offset_x = dot_r + 8

        else:

            draw_forklift(vid, (px, py), rel_heading, 1.05)

            label_offset_x = 24
 
        label_color = GREEN if is_at_or_beyond_max else status_color(d)

        label = f'{vid} ({d:.1f} m MAX)' if is_at_or_beyond_max else f'{vid} ({d:.1f} m)'

        draw_text(label, font_small, label_color, px + label_offset_x, py - 10)
 
    # Draw own vehicle (ID 1 / YOU) at center if present

    if '1' in vehicles:

        draw_forklift('1', center, 0.0, 1.15)

        draw_text('YOU', font_mid, BLACK, center[0] - 18, center[1] + 34)
 
    screen.set_clip(old_clip)
 
 
def imu_ready():

    return LAST_OWN_IMU is not None and time.monotonic() - LAST_OWN_IMU <= IMU_MAX_AGE
 
 
def draw_calibration():

    def centered(message, font, color, y):

        surface = font.render(message, True, color)

        screen.blit(surface, surface.get_rect(center=(WIDTH // 2, int(y))))
 
    cx = WIDTH // 2

    cy = int(HEIGHT * 0.43)

    centered('HEADING CALIBRATION', font_big, GREEN, HEIGHT * 0.19)

    pygame.draw.line(screen, GRAY, (cx - 75, cy), (cx + 75, cy), 2)

    pygame.draw.line(screen, GREEN, (cx, cy + 65), (cx, cy - 85), 3)

    pygame.draw.polygon(screen, GREEN, [(cx, cy - 100), (cx - 10, cy - 80), (cx + 10, cy - 80)])

    draw_forklift('1', (cx, cy), 0, 1.2)

    centered('Point the vehicle toward +Y.', font_big, BLACK, HEIGHT * 0.64)

    if imu_ready():

        centered(f'Current IMU Heading: {RAW_HEADINGS["1"]:.2f} deg', font_mid, GRAY, HEIGHT * 0.73)

        centered('Press ENTER to calibrate', font_mid, GREEN, HEIGHT * 0.82)

    else:

        centered('Waiting for fresh IMU data from ID 1...', font_mid, YELLOW, HEIGHT * 0.73)

        centered('Calibration unavailable', font_mid, GRAY, HEIGHT * 0.82)

    centered('ESC: Exit', font_small, GRAY, HEIGHT * 0.91)
 
 
def finish_calibration():

    global HEADING_OFFSET, CALIBRATING, MY_HEADING

    if not imu_ready():

        return

    HEADING_OFFSET = RAW_HEADINGS['1']

    for vid, raw_heading in RAW_HEADINGS.items():

        if vid in vehicles:

            vehicles[vid]['heading'] = (raw_heading - HEADING_OFFSET) % 360

    MY_HEADING = 0.0

    CALIBRATING = False

    print(f'Heading calibrated: offset = {HEADING_OFFSET:.2f} deg')
 
 
def remove_inactive_vehicles(now):

    for vid, timestamp in list(last_seen.items()):

        if now - timestamp >= VEHICLE_TIMEOUT:

            vehicles.pop(vid, None)

            last_seen.pop(vid, None)

            RAW_HEADINGS.pop(vid, None)
 
 
def update_csv(line):

    """Store incoming CSV pose for the 2 allowed forklifts even when at/beyond MAX_DISTANCE."""

    global MY_HEADING, LAST_OWN_IMU

    fields = [p.strip() for p in line.split(',')]

    if len(fields) != 4:

        return

    vid = fields[0]

    if vid not in ALLOWED_FORKLIFT_IDS:

        return

    try:

        x, y, heading = map(float, fields[1:])

        if not all(map(math.isfinite, (x, y, heading))):

            return

    except ValueError:

        return

    now = time.monotonic()

    if vid not in vehicles:

        vehicles[vid] = {'id': vid, 'x': 0.0, 'y': 0.0, 'heading': 0.0}

    last_seen[vid] = now

    RAW_HEADINGS[vid] = heading % 360

    if vid == '1':

        LAST_OWN_IMU = now

    heading = (heading - HEADING_OFFSET) % 360

    vehicles[vid].update(x=x, y=y, heading=heading)

    if vid == '1':

        MY_HEADING = heading % 360
 
 
ser = None

if serial is not None:

    try:

        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=0)

        ser.reset_input_buffer()

        # Clear demo entries so only forklifts reporting over serial are displayed.

        vehicles.clear()

        last_seen.clear()

        RAW_HEADINGS.clear()

    except (serial.SerialException, OSError) as exc:

        print(f'Serial unavailable; showing demo positions: {exc}')
 
rx_buffer = bytearray()

running = True

while running:

    if ser is not None:

        if ser.in_waiting:

            rx_buffer.extend(ser.read(min(ser.in_waiting, 4096)))

        for _ in range(100):

            end = rx_buffer.find(b'\n')

            if end == -1:

                break

            raw = bytes(rx_buffer[:end])

            del rx_buffer[:end + 1]

            update_csv(raw.decode('utf-8', errors='replace').strip())

        if len(rx_buffer) > 8192:

            rx_buffer.clear()

        remove_inactive_vehicles(time.monotonic())
 
    for event in pygame.event.get():

        if event.type == pygame.QUIT:

            running = False

        elif event.type == pygame.KEYDOWN:

            if event.key == pygame.K_ESCAPE:

                running = False

            elif CALIBRATING and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):

                finish_calibration()
 
    now_ms = pygame.time.get_ticks()

    threat = None if CALIBRATING else get_closest_threat()

    handle_alert_sound(threat[2] if threat is not None else None, now_ms)
 
    if threat is not None and is_blink_on():

        screen.fill(BLINK_RED_BG if threat[2] == 'RED' else BLINK_YELLOW_BG)

    else:

        screen.fill(BG)
 
    draw_header(threat)

    if CALIBRATING:

        draw_calibration()

    else:

        draw_radar(threat)

    pygame.display.flip()

    clock.tick(30)
 
if ser is not None:

    ser.close()

if buzzer is not None:

    buzzer.stop()

pygame.quit()
 
