import math
from array import array
from pathlib import Path
from datetime import datetime
import pygame

try:
    import serial
except ImportError:
    serial = None

# CSV: ID,x,y,heading (meters, meters, clockwise degrees from +Y)
SERIAL_PORT = 'COM10'  # Change to /dev/ttyUSB0 if needed
BAUDRATE = 115200
MAX_DISTANCE = 20.0
MAP_RANGE = 20.0  # Maximum displayed distance from own vehicle: 2 m
MY_HEADING = 0.0
HEADING_STEP = 10.0  # Degrees per key press
TEST_HEADING_OVERRIDE = False  # True after left/right key is pressed

# Prototype warning settings (center-to-center distance, meters).
WARNING_DISTANCE = 5.0
WARNING_RELEASE_DISTANCE = 5.5
YELLOW_WARNING_DISTANCE = 10.0
YELLOW_FLASH_INTERVAL_MS = 500
RED_FLASH_INTERVAL_MS = 200
ICON_SCALE = 1.5  # Previously 1.1
BUZZER_FREQUENCY = 1000
BUZZER_VOLUME = 0.35

pygame.mixer.pre_init(44100, -16, 1, 512)
pygame.init()

def create_buzzer():
    try:
        if pygame.mixer.get_init() is None:
            pygame.mixer.init(44100, -16, 1, 512)
        rate, fmt, channels = pygame.mixer.get_init()
        if fmt != -16:
            raise RuntimeError('16-bit audio required')
        samples = array('h')
        for i in range(int(rate * 0.25)):
            fade = min(1.0, i / (rate * 0.01), (rate * 0.25 - i) / (rate * 0.01))
            sample = int(32767 * BUZZER_VOLUME * fade * math.sin(2 * math.pi * BUZZER_FREQUENCY * i / rate))
            samples.extend([sample] * channels)
        return pygame.mixer.Sound(buffer=samples.tobytes())
    except (pygame.error, RuntimeError) as exc:
        print(f'Audio unavailable: {exc}')
        return None

buzzer = create_buzzer()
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
vehicles = {
    '1': {'id': '0', 'x': 0.0, 'y': 0.0, 'heading': MY_HEADING},
    '2': {'id': 'A', 'x': 12.0, 'y': 5.0, 'heading': 90.0},
    '3': {'id': 'B', 'x': -8.0, 'y': 10.0, 'heading': 200.0}
}

# Existing forklift images are optional; missing images get a simple symbol.
image_paths = {
    '1': 'assets/green_forklift.jpg',
    '2': 'assets/redforklift2.jpg',
    '3': 'assets/blueforklift2.jpg'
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
    own = vehicles['1']
    return vehicle['x'] - own['x'], vehicle['y'] - own['y']

def vehicle_frame_xy(vehicle):
    """World offset rotated into own heading frame (+Y is forward)."""
    dx, dy = relative_xy(vehicle)
    theta = math.radians(MY_HEADING)
    return (dx * math.cos(theta) - dy * math.sin(theta),
            dx * math.sin(theta) + dy * math.cos(theta))


def distance(vehicle):
    dx, dy = relative_xy(vehicle)
    return math.hypot(dx, dy)


def status_color(d):
    return RED if d <= WARNING_DISTANCE else YELLOW if d <= 10.0 else GREEN


def draw_forklift(vid, pos, heading, size=1.0):
    # pygame.transform.rotate positive angles are CCW on screen.
    # Source vehicle image is assumed to face upward.
    if vid in images:
        img = images[vid]
        if size != 1.0:
            img = pygame.transform.smoothscale(img, (max(1, int(img.get_width()*size)), max(1, int(img.get_height()*size))))
        img = pygame.transform.rotate(img, -heading)
        screen.blit(img, img.get_rect(center=(int(pos[0]), int(pos[1]))))
    else:
        # Arrow facing up at 0 deg; clockwise heading.
        points = [(0, -20*size), (-12*size, 15*size), (0, 9*size), (12*size, 15*size)]
        theta = math.radians(heading)
        transformed = [(int(pos[0] + px*math.cos(theta) - py*math.sin(theta)),
                        int(pos[1] + px*math.sin(theta) + py*math.cos(theta))) for px, py in points]
        pygame.draw.polygon(screen, GREEN if vid == '1' else WHITE, transformed)


def draw_header():
    draw_text('FORKLIFT SWARM MONITOR', font_big, WHITE, 20, 12)
    draw_text('PROXIMITY WARNING SYSTEM', font_small, GRAY, 20, 45)
    draw_text(datetime.now().strftime('%H:%M:%S'), font_small, WHITE, WIDTH-95, 20)


def draw_radar():
    cx, cy = RADAR_CENTER
    pygame.draw.line(screen, GRAY, (cx-RADAR_RADIUS, cy), (cx+RADAR_RADIUS, cy), 1)
    pygame.draw.line(screen, GRAY, (cx, cy-RADAR_RADIUS), (cx, cy+RADAR_RADIUS), 1)
    for vid, v in vehicles.items():
        if vid == '1':
            continue
        d = distance(v)
        radius = round(d/MAX_DISTANCE*RADAR_RADIUS)
        if radius > RADAR_RADIUS:
            continue
        color = status_color(d)
        pygame.draw.circle(screen, color, (cx, cy), max(1, radius), 3)
        draw_text(f'{vid}  {d:.1f} m', font_mid, color, cx+radius-25, cy-18)
    draw_forklift('0', RADAR_CENTER, MY_HEADING, 1.2)
    draw_text('YOU', font_mid, WHITE, cx-17, cy+43)


def draw_map(flash_on=False):
    # Full-screen heading-up map: own vehicle fixed at center, always pointing up.
    panel = pygame.Rect(18, 78, WIDTH-36, HEIGHT-96)
    panel_color = PANEL_BG

    if flash_on == 'red':
        panel_color = (255, 60, 60)
    elif flash_on == 'yellow':
        panel_color = (255, 220, 60)

    pygame.draw.rect(screen, panel_color, panel, border_radius=8)
    pygame.draw.rect(screen, GREEN_DARK, panel, 2, border_radius=8)
    draw_text('POSITION MAP  |  YOU = (0, 0)', font_mid, WHITE, panel.x+16, panel.y+10)
    draw_text(f'FORWARD: up   YOU heading: {MY_HEADING:.0f} deg  |  LEFT/RIGHT: +/-10 deg  |  R: reset', font_small, GRAY, panel.x+16, panel.y+39)

    map_rect = pygame.Rect(panel.x+18, panel.y+68, panel.width-36, panel.height-88)
    map_color = BG

    if flash_on == 'red':
        map_color = (255, 80, 80)
    elif flash_on == 'yellow':
        map_color = (255, 230, 80)

    pygame.draw.rect(screen, map_color, map_rect)
    center = map_rect.center
    margin = 50
    scale = min((map_rect.width/2-margin)/MAP_RANGE,
                (map_rect.height/2-margin)/MAP_RANGE)

    for i in range(-4, 5):
        m = i * 5.0
        px = round(center[0] + m * scale)
        py = round(center[1] - m * scale)

        pygame.draw.line(screen, GRID,
                         (px, map_rect.top),
                         (px, map_rect.bottom))

        pygame.draw.line(screen, GRID,
                         (map_rect.left, py),
                         (map_rect.right, py))


    # Colored reference circles
    for radius_m, circle_color in [
        (5.0, (255, 0, 0)),
        (10.0, (255, 200, 0)),
        (15.0, (0, 160, 0)),
        (20.0, (0, 160, 0))
    ]:
        radius_px = round(radius_m * scale)

        pygame.draw.circle(screen, circle_color,
                           center, radius_px, 4)

        draw_text(f'{radius_m:g} m',
                  font_tiny, circle_color,
                  center[0] + radius_px + 5,
                  center[1] - 22)

    pygame.draw.line(screen, GRAY, (map_rect.left, center[1]), (map_rect.right, center[1]), 2)
    pygame.draw.line(screen, GRAY, (center[0], map_rect.top), (center[0], map_rect.bottom), 2)

    draw_text('RIGHT', font_small, GREEN, map_rect.right-68, center[1]-24)
    draw_text('FORWARD', font_small, GREEN, center[0]+12, map_rect.top+6)

    old_clip = screen.get_clip()
    screen.set_clip(map_rect)

    for vid, v in vehicles.items():
        x, y = vehicle_frame_xy(v)

        if math.hypot(x, y) > MAX_DISTANCE and vid != "1":
            continue

        px, py = center[0]+x*scale, center[1]-y*scale

        if not map_rect.collidepoint(px, py):
            continue

        draw_forklift(vid, (px, py), 0.0 if vid == '1' else (v['heading'] - MY_HEADING) % 360, ICON_SCALE)

        label = 'YOU' if vid == '1' else str(vid)
        draw_text(label, font_small, GREEN if vid == '1' else status_color(distance(v)), px+29, py+25)

    screen.set_clip(old_clip)


def update_csv(line):
    global MY_HEADING, TEST_HEADING_OVERRIDE
    fields = [p.strip() for p in line.split(',')]
    if len(fields) != 4:
        return
    vid = fields[0]
    if not vid:
        return
    try:
        x, y, heading = map(float, fields[1:])
        if not all(map(math.isfinite, (x, y, heading))):
            return
    except ValueError:
        return
    if vid not in vehicles:
        vehicles[vid] = {'id': vid, 'x': 0, 'y': 0, 'heading': 0}
    vehicles[vid].update(x=x, y=y, heading=heading % 360)
    if vid == '1' and not TEST_HEADING_OVERRIDE:
        MY_HEADING = heading % 360


ser = None
if serial is not None:
    try:
        ser = serial.Serial(SERIAL_PORT, BAUDRATE, timeout=0)
        ser.reset_input_buffer()
    except (serial.SerialException, OSError) as exc:
        print(f'Serial unavailable; showing demo positions: {exc}')

# Demo controls are only enabled when no serial connection exists.
# Live mode does not use fabricated vehicle coordinates.
if ser is not None:
    vehicles.clear()

serial_buffer = bytearray()
running = True
while running:
    if ser is not None:
        serial_buffer.extend(ser.read(min(ser.in_waiting, 4096)))
        while b'\n' in serial_buffer:
            raw, _, remaining = serial_buffer.partition(b'\n')
            serial_buffer = bytearray(remaining)
            update_csv(raw.decode('utf-8', errors='replace').strip())
        if len(serial_buffer) > 4096:
            serial_buffer.clear()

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
                MY_HEADING = vehicles.get('1', {}).get('heading', 0.0)
            elif ser is None and event.key in (pygame.K_t, pygame.K_y, pygame.K_n):

                if event.key == pygame.K_t:
                    test_distance = 3.0
                elif event.key == pygame.K_y:
                    test_distance = 8.0
                else:
                    test_distance = 18.0

                vehicles['2']['x'] = vehicles['1']['x'] + test_distance
                vehicles['2']['y'] = vehicles['1']['y']

    now = pygame.time.get_ticks()
    nearest = min((distance(v) for vid, v in vehicles.items() if vid != '1'), default=math.inf) if '1' in vehicles else math.inf
    threshold = WARNING_RELEASE_DISTANCE if warning_active else WARNING_DISTANCE
    new_warning = nearest <= threshold
    if new_warning and not warning_active:
        warning_started = now
        last_beep = None
    if not new_warning and warning_active and buzzer is not None:
        buzzer.stop()
    warning_active = new_warning
    flash_on = None

    if warning_active:
        if ((now - warning_started) // RED_FLASH_INTERVAL_MS) % 2 == 0:
            flash_on = 'red'

    elif nearest <= YELLOW_WARNING_DISTANCE:
        if (now // YELLOW_FLASH_INTERVAL_MS) % 2 == 0:
            flash_on = 'yellow'
    if warning_active and buzzer is not None and (last_beep is None or now - last_beep >= 1000):
        buzzer.play()
        last_beep = now

        if flash_on == 'red':
          screen.fill((255, 60, 60))

        elif flash_on == 'yellow':
          screen.fill((255, 220, 60))

    else:
         screen.fill(BG)
    draw_header()
    if '1' in vehicles:
        draw_map(flash_on)
    else:
        draw_text('WAITING FOR OWN VEHICLE DATA', font_big, YELLOW, 20, 100)
    if warning_active:
        label = f'WARNING!  VEHICLE NEARBY: {nearest:.2f} m'
        surface = font_big.render(label, True, WHITE)
        rect = surface.get_rect(midtop=(WIDTH // 2, 10))
        pygame.draw.rect(screen, (155, 20, 25), rect.inflate(20, 10), border_radius=5)
        screen.blit(surface, rect)
    if ser is None:
        draw_text('DEMO MODE | T: near / N: far', font_small, YELLOW, 20, HEIGHT-20)
    if buzzer is None:
        draw_text('AUDIO UNAVAILABLE', font_small, YELLOW, WIDTH-180, HEIGHT-20)
    pygame.display.flip()
    clock.tick(30)

if ser is not None:
    ser.close()
if buzzer is not None:
    buzzer.stop()
pygame.quit()
