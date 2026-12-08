import math
import sys
import time
from kalman_filter import KalmanFilter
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
 
# CSV from ESP32 SerialToPi.cpp:
#   Self:  N<MAC_TAIL>,x_m,y_m,heading_deg  (e.g. NA4:CF,1.250,-0.400,90.5)
#   Other: <MAC_TAIL>,x_m,y_m,heading_deg   (e.g. 1B:82,3.000,2.000,45.0)
SERIAL_PORT = 'COM4' if sys.platform.startswith('win') else '/dev/serial0'  # Change to '/dev/ttyUSB0' if using USB
BAUDRATE = 115200
MAX_DISTANCE = 30.0
MAP_RANGE = 30.0  # Maximum displayed distance from own vehicle: 30 m
MY_HEADING = 0.0
HEADING_STEP = 10.0  # Degrees per key press
TEST_HEADING_OVERRIDE = False  # True after left/right key is pressed
 
# Prototype warning settings (center-to-center distance, meters).
WARNING_DISTANCE = 5.0
WARNING_RELEASE_DISTANCE = 5.5
YELLOW_WARNING_DISTANCE = 10.0
YELLOW_FLASH_INTERVAL_MS = 500
RED_FLASH_INTERVAL_MS = 100
RED_BEEP_INTERVAL_MS = 350
ICON_SCALE = 0.8  # Smaller forklift markers for a clearer range map
BUZZER_FREQUENCY = 1200
BUZZER_VOLUME = 0.55
 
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
        for i in range(int(rate * duration_s)):
            fade = min(1.0, i / (rate * 0.008), (rate * duration_s - i) / (rate * 0.008))
            sample = int(32767 * BUZZER_VOLUME * fade * math.sin(2 * math.pi * BUZZER_FREQUENCY * i / rate))
            samples.extend([sample] * channels)
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except (pygame.error, RuntimeError) as exc:
        print(f'Audio unavailable: {exc}')
        return None
 
 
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
 
 
buzzer = create_buzzer()
audio_ready = (buzzer is not None) or (winsound is not None and sys.platform.startswith('win'))
warning_active = False
warning_started = 0
last_beep = None
 
screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
pygame.display.set_caption('UWB Fullscreen Position Map')
pygame.mouse.set_visible(False)
WIDTH, HEIGHT = screen.get_size()
clock = pygame.time.Clock()
 
BG = (255, 255, 255)
PANEL_BG = (245, 245, 245)
GREEN = (0, 130, 70)
GREEN_DARK = (100, 100, 100)
YELLOW = (180, 120, 0)
RED = (200, 0, 0)
WHITE = (0, 0, 0)
GRAY = (80, 80, 80)
GRID = (210, 210, 210)
 
font_big = pygame.font.SysFont(None, 34)
font_mid = pygame.font.SysFont(None, 26)
font_small = pygame.font.SysFont(None, 20)
font_tiny = pygame.font.SysFont(None, 17)
 
LEFT_WIDTH = int(WIDTH * 0.65)
RIGHT_X = LEFT_WIDTH
RIGHT_WIDTH = WIDTH - LEFT_WIDTH
RADAR_CENTER = (LEFT_WIDTH // 2, HEIGHT // 2 + 25)
RADAR_RADIUS = int(min(LEFT_WIDTH, HEIGHT) * 0.36)
 
# CSV coordinates are absolute positions in a shared world coordinate system.
HOST_ID = '1'
vehicles = {
    '1': {'id': '1', 'x': 0.0, 'y': 0.0, 'heading': MY_HEADING},
    '2': {'id': '2', 'x': 12.0, 'y': 5.0, 'heading': 90.0},
    '3': {'id': '3', 'x': -8.0, 'y': 10.0, 'heading': 200.0},
}
neighbor_sprites = {'2': '2', '3': '3'}
 
# Existing forklift images are optional; missing images get a simple symbol.
image_paths = {
    '1': 'assets/green_forklift.jpg',
    '2': 'assets/redforklift2.jpg',
    '3': 'assets/blueforklift2.jpg',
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
 
 
def relative_xy(vehicle):
    own = vehicles[HOST_ID]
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
    return RED if d <= WARNING_DISTANCE else YELLOW if d <= YELLOW_WARNING_DISTANCE else GREEN
 
 
def get_sprite_key(vid):
    if vid == HOST_ID:
        return '1'
    if vid not in neighbor_sprites:
        neighbor_sprites[vid] = '2' if len(neighbor_sprites) % 2 == 0 else '3'
    return neighbor_sprites[vid]
 
 
def draw_forklift(vid, pos, heading, size=1.0):
    # pygame.transform.rotate positive angles are CCW on screen.
    # Source vehicle image is assumed to face upward.
    sprite_key = get_sprite_key(vid)
    if sprite_key in images:
        img = images[sprite_key]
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
        pygame.draw.polygon(screen, GREEN if vid == HOST_ID else WHITE, transformed)
 
 
def draw_header():
    draw_text('FORKLIFT SWARM MONITOR', font_big, WHITE, 20, 12)
    draw_text('PROXIMITY WARNING SYSTEM', font_small, GRAY, 20, 45)
    draw_text(datetime.now().strftime('%H:%M:%S'), font_small, WHITE, WIDTH - 95, 20)
 
 
def draw_radar():
    cx, cy = RADAR_CENTER
    pygame.draw.line(screen, GRAY, (cx - RADAR_RADIUS, cy), (cx + RADAR_RADIUS, cy), 1)
    pygame.draw.line(screen, GRAY, (cx, cy - RADAR_RADIUS), (cx, cy + RADAR_RADIUS), 1)
    for vid, v in vehicles.items():
        if vid == HOST_ID:
            continue
        d = distance(v)
        radius = round(d / MAX_DISTANCE * RADAR_RADIUS)
        if radius > RADAR_RADIUS:
            continue
        color = status_color(d)
        pygame.draw.circle(screen, color, (cx, cy), max(1, radius), 3)
        draw_text(f'{vid}  {d:.1f} m', font_mid, color, cx + radius - 25, cy - 18)
    draw_forklift(HOST_ID, RADAR_CENTER, MY_HEADING, 1.2)
 
 
def draw_map(flash_on=False):
    # Full-screen heading-up map: own vehicle fixed at center, always pointing up.
    panel = pygame.Rect(4, 62, WIDTH - 8, HEIGHT - 86)
    panel_color = PANEL_BG
 
    if flash_on == 'red':
        panel_color = (255, 45, 45)
    elif flash_on == 'yellow':
        panel_color = (255, 220, 60)
 
    pygame.draw.rect(screen, panel_color, panel, border_radius=8)
    pygame.draw.rect(screen, GREEN_DARK, panel, 2, border_radius=8)
 
    map_rect = pygame.Rect(panel.x + 4, panel.y + 4, panel.width - 8, panel.height - 8)
    map_color = BG
 
    if flash_on == 'red':
        map_color = (255, 75, 75)
    elif flash_on == 'yellow':
        map_color = (255, 230, 80)
 
    pygame.draw.rect(screen, map_color, map_rect)
    center = map_rect.center
    margin = 0
    scale = min((map_rect.width / 2 - margin) / MAP_RANGE, (map_rect.height / 2 - margin) / MAP_RANGE)
 
    for i in range(-8, 9):
        m = i * 10.0
        px = round(center[0] + m * scale)
        py = round(center[1] - m * scale)
 
        pygame.draw.line(screen, GRID, (px, map_rect.top), (px, map_rect.bottom))
        pygame.draw.line(screen, GRID, (map_rect.left, py), (map_rect.right, py))
 
    pygame.draw.line(screen, GRAY, (map_rect.left, center[1]), (map_rect.right, center[1]), 2)
    pygame.draw.line(screen, GRAY, (center[0], map_rect.top), (center[0], map_rect.bottom), 2)
 
    # Enlarged, high-visibility range circles: red 5 m, yellow 10 m,
    # green 20 m, and outermost green 30 m.
    circle_data = [
        (5.0, RED, 6),
        (10.0, YELLOW, 6),
        (20.0, (0, 160, 0), 6),
        (30.0, (0, 110, 0), 7),
    ]
 
    for radius_m, circle_color, stroke_w in circle_data:
        radius_px = round(radius_m * scale)
        pygame.draw.circle(screen, circle_color, center, radius_px, stroke_w)
 
    old_clip = screen.get_clip()
    screen.set_clip(map_rect)
 
    for vid, v in vehicles.items():
        x, y = vehicle_frame_xy(v)
        actual_distance = math.hypot(x, y)
 
        # Vehicles beyond 30 m are shown as larger dots on the outermost 30 m circle.
        # Their direction is preserved while their plotted distance is capped.
        if actual_distance > MAX_DISTANCE and vid != HOST_ID:
            projection_scale = MAX_DISTANCE / actual_distance
            x *= projection_scale
            y *= projection_scale
            px = center[0] + x * scale
            py = center[1] - y * scale
 
            if not map_rect.collidepoint(px, py):
                continue
 
            dot_color = status_color(actual_distance)
            pygame.draw.circle(screen, (255, 255, 255), (round(px), round(py)), 15)
            pygame.draw.circle(screen, dot_color, (round(px), round(py)), 11)
            continue
 
        px, py = center[0] + x * scale, center[1] - y * scale
 
        if not map_rect.collidepoint(px, py):
            continue
 
        draw_forklift(
            vid,
            (px, py),
            0.0 if vid == HOST_ID else (v['heading'] - MY_HEADING) % 360,
            ICON_SCALE,
        )
 
    screen.set_clip(old_clip)
 
    # Place distance labels along the x-axis without a background box.
    for radius_m, circle_color, _ in circle_data:
        radius_px = round(radius_m * scale)
        label_x = center[0] + radius_px + 6
        label_y = center[1] - 20
        draw_text(f'{radius_m:g} m', font_mid, circle_color, label_x, label_y)
 
 
# One independent position filter per forklift, in world coordinates.
position_filters = {}
last_seen = {}
VEHICLE_TIMEOUT = 5.0
 
 
def remove_inactive_vehicles(now):
    global HOST_ID
    for vid, timestamp in list(last_seen.items()):
        if now - timestamp >= VEHICLE_TIMEOUT:
            vehicles.pop(vid, None)
            position_filters.pop(vid, None)
            last_seen.pop(vid, None)
            neighbor_sprites.pop(vid, None)
            if vid == HOST_ID:
                HOST_ID = None
 
 
def update_csv(line):
    global MY_HEADING, TEST_HEADING_OVERRIDE, HOST_ID
    print('ESP32 RECEIVED:', line)
    fields = [p.strip() for p in line.split(',')]
    if len(fields) != 4:
        print('Ignored packet: expected ID,x,y,heading')
        return
    raw_id = fields[0]
    if not raw_id:
        return
 
    # ESP32 prefixes own vehicle ID with 'N' (e.g. "NA4:CF"); neighbors have no prefix.
    is_self = raw_id.startswith('N')
    vid = raw_id[1:] if is_self else raw_id
    if not vid:
        return
 
    try:
        x, y, heading = map(float, fields[1:])
        if not all(map(math.isfinite, (x, y, heading))):
            return
    except ValueError:
        print('Ignored packet: x, y, and heading must be numeric')
        return
 
    if is_self:
        HOST_ID = vid
 
    now = time.monotonic()
    # Convert the measured world position to polar coordinates for the
    # KalmanFilter API. The filter internally estimates Cartesian x and y.
    r, theta = KalmanFilter.cartesian_to_polar(x, y)
    if vid not in position_filters or now - last_seen[vid] >= VEHICLE_TIMEOUT:
        position_filters[vid] = KalmanFilter(r, theta)
    else:
        kf = position_filters[vid]
        kf.predict(now - last_seen[vid])
        kf.update(r, theta)
    kf = position_filters[vid]
    last_seen[vid] = now
    if vid not in vehicles:
        vehicles[vid] = {'id': vid, 'x': 0.0, 'y': 0.0, 'heading': 0.0}
    vehicles[vid].update(x=kf.x, y=kf.y, heading=heading % 360)
    if vid == HOST_ID and not TEST_HEADING_OVERRIDE:
        MY_HEADING = heading % 360
 
 
ser = None
if serial is not None:
    try:
        print(f'Connecting to ESP32 on {SERIAL_PORT}...')
        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=0.1)
 
        # Opening the serial port may reset the ESP32.
        time.sleep(2)
        ser.reset_input_buffer()
 
        print('ESP32 CONNECTED SUCCESSFULLY')
        print(f'Port: {SERIAL_PORT} | Baud rate: {BAUDRATE}')
        print('Waiting for newline-terminated CSV packets...')
    except (serial.SerialException, OSError) as exc:
        print('SERIAL CONNECTION FAILED:', exc)
        ser = None
else:
    print('PySerial is not installed. Install it with: pip install pyserial')
 
# In live mode, do not mix demo positions with actual ESP32 measurements.
if ser is not None:
    vehicles.clear()
    neighbor_sprites.clear()
    HOST_ID = None
 
serial_buffer = bytearray()
running = True
while running:
    if ser is not None:
        try:
            waiting = ser.in_waiting
            if waiting:
                serial_buffer.extend(ser.read(min(waiting, 4096)))
 
            while b'\n' in serial_buffer:
                raw, _, remaining = serial_buffer.partition(b'\n')
                serial_buffer = bytearray(remaining)
                update_csv(raw.decode('utf-8', errors='replace').strip())
 
            if len(serial_buffer) > 4096:
                print('Serial buffer overflow; clearing incomplete packet')
                serial_buffer.clear()
 
        except (serial.SerialException, OSError) as exc:
            print('SERIAL READ ERROR:', exc)
            try:
                ser.close()
            except Exception:
                pass
            ser = None
 
    if ser is not None:
        remove_inactive_vehicles(time.monotonic())
 
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_LEFT:
                TEST_HEADING_OVERRIDE = True
                MY_HEADING = (MY_HEADING - HEADING_STEP) % 360
            elif event.key == pygame.K_RIGHT:
                TEST_HEADING_OVERRIDE = True
                MY_HEADING = (MY_HEADING + HEADING_STEP) % 360
            elif event.key == pygame.K_r:
                TEST_HEADING_OVERRIDE = False
                MY_HEADING = vehicles.get(HOST_ID, {}).get('heading', 0.0) if HOST_ID else 0.0
            elif ser is None and event.key in (pygame.K_t, pygame.K_y, pygame.K_n):
                if event.key == pygame.K_t:
                    test_distance = 3.0
                elif event.key == pygame.K_y:
                    test_distance = 8.0
                else:
                    test_distance = 18.0
 
                if HOST_ID in vehicles and '2' in vehicles:
                    vehicles['2']['x'] = vehicles[HOST_ID]['x'] + test_distance
                    vehicles['2']['y'] = vehicles[HOST_ID]['y']
 
    now = pygame.time.get_ticks()
    host_ready = HOST_ID is not None and HOST_ID in vehicles
    nearest = (
        min((distance(v) for vid, v in vehicles.items() if vid != HOST_ID), default=math.inf)
        if host_ready
        else math.inf
    )
    # Red critical zone: activate at 5 m and release after 5.5 m
    # to prevent rapid on/off switching around the boundary.
    threshold = WARNING_RELEASE_DISTANCE if warning_active else WARNING_DISTANCE
    new_warning = nearest <= threshold
 
    if new_warning and not warning_active:
        warning_started = now
        last_beep = None
 
    if not new_warning and warning_active and buzzer is not None:
        buzzer.stop()
 
    warning_active = new_warning
    caution_active = (not warning_active) and nearest <= YELLOW_WARNING_DISTANCE
    flash_on = None
 
    if warning_active:
        if ((now - warning_started) // RED_FLASH_INTERVAL_MS) % 2 == 0:
            flash_on = 'red'
    elif caution_active:
        if (now // YELLOW_FLASH_INTERVAL_MS) % 2 == 0:
            flash_on = 'yellow'
 
    # The buzzer is reserved for the red critical zone only.
    if warning_active and (last_beep is None or now - last_beep >= RED_BEEP_INTERVAL_MS):
        trigger_red_sound()
        last_beep = now
 
    if flash_on == 'red':
        screen.fill((255, 45, 45))
    elif flash_on == 'yellow':
        screen.fill((255, 220, 60))
    else:
        screen.fill(BG)
    draw_header()
    if host_ready:
        draw_map(flash_on)
    else:
        draw_text('WAITING FOR OWN VEHICLE DATA', font_big, YELLOW, 20, 100)
    if warning_active:
        label = f'CRITICAL WARNING! VEHICLE NEARBY: {nearest:.2f} m'
        surface = font_big.render(label, True, WHITE)
        rect = surface.get_rect(midtop=(WIDTH // 2, 10))
        pygame.draw.rect(screen, (155, 20, 25), rect.inflate(20, 10), border_radius=5)
        screen.blit(surface, rect)
    elif caution_active:
        label = f'CAUTION! VEHICLE NEARBY: {nearest:.2f} m'
        surface = font_big.render(label, True, (80, 55, 0))
        rect = surface.get_rect(midtop=(WIDTH // 2, 10))
        pygame.draw.rect(screen, (255, 210, 40), rect.inflate(20, 10), border_radius=5)
        screen.blit(surface, rect)
    if ser is None:
        draw_text('DEMO MODE | T: near / Y: medium / N: far', font_small, YELLOW, 20, HEIGHT - 20)
    elif not last_seen:
        draw_text('ESP32 CONNECTED - WAITING FOR FORKLIFT DATA', font_small, RED, 20, HEIGHT - 20)
    else:
        draw_text(
            'LIVE DATA RECEIVING | FORKLIFTS: ' + str(len(last_seen)),
            font_small,
            GREEN,
            20,
            HEIGHT - 20,
        )
    if not audio_ready:
        draw_text('AUDIO UNAVAILABLE', font_small, YELLOW, WIDTH - 180, HEIGHT - 20)
    pygame.display.flip()
    clock.tick(30)
 
if ser is not None:
    try:
        ser.close()
    except (serial.SerialException, OSError):
        pass
if buzzer is not None:
    buzzer.stop()
pygame.quit()
