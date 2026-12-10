import math
from pathlib import Path
from datetime import datetime
import pygame

try:
    import serial
except ImportError:
    serial = None

# CSV: ID,x,y,heading (meters, meters, clockwise degrees from +Y)
SERIAL_PORT = '/dev/serial0'  # Change to /dev/ttyUSB0 if needed
BAUDRATE = 115200
MAX_DISTANCE = 2.0
MAP_RANGE = 2.0  # Maximum displayed distance from own vehicle: 2 m
MY_HEADING = 0.0
HEADING_STEP = 10.0  # Degrees per key press
TEST_HEADING_OVERRIDE = False  # True after left/right key is pressed

# Heading offset (Adjust this when you run the UI for the first time)
HEADING_OFFSET = 141.62

pygame.init()
screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
pygame.display.set_caption('UWB Fullscreen Position Map')
pygame.mouse.set_visible(False)
WIDTH, HEIGHT = screen.get_size()
clock = pygame.time.Clock()

BG = (4, 17, 20)
PANEL_BG = (6, 25, 28)
GREEN = (0, 255, 180)
GREEN_DARK = (0, 110, 90)
YELLOW = (255, 215, 0)
RED = (255, 70, 70)
WHITE = (230, 245, 245)
GRAY = (130, 170, 170)
GRID = (10, 55, 58)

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
    '1': {'id': '1', 'x': 10.0, 'y': 5.0, 'heading': MY_HEADING},
    '2': {'id': '2', 'x': 11.0, 'y': 5.6, 'heading': 90.0},
    #'3': {'id': '3', 'x': 9.2, 'y': 6.2, 'heading': 200.0}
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
    return (dx * math.cos(theta) - dy * math.sin(theta), dx * math.sin(theta) + dy * math.cos(theta))


def distance(vehicle):
    dx, dy = relative_xy(vehicle)
    return math.hypot(dx, dy)


def status_color(d):
    return RED if d < 3 else YELLOW if d < 7 else GREEN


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
    draw_forklift('1', RADAR_CENTER, MY_HEADING, 1.2)
    draw_text('YOU', font_mid, WHITE, cx-17, cy+43)


def draw_map():
    # Full-screen heading-up map: own vehicle fixed at center, always pointing up.
    panel = pygame.Rect(18, 78, WIDTH-36, HEIGHT-96)
    pygame.draw.rect(screen, PANEL_BG, panel, border_radius=8)
    pygame.draw.rect(screen, GREEN_DARK, panel, 2, border_radius=8)
    draw_text('POSITION MAP  |  YOU = (0, 0)', font_mid, WHITE, panel.x+16, panel.y+10)
    draw_text(f'FORWARD: up   YOU heading: {MY_HEADING:.0f} deg  |  LEFT/RIGHT: +/-10 deg  |  R: reset', font_small, GRAY, panel.x+16, panel.y+39)

    map_rect = pygame.Rect(panel.x+18, panel.y+68, panel.width-36, panel.height-88)
    pygame.draw.rect(screen, BG, map_rect)
    center = map_rect.center
    scale = min((map_rect.width/2-32)/MAP_RANGE,
                (map_rect.height/2-32)/MAP_RANGE)
    for i in range(-4, 5):
        m = i * 0.5
        px = round(center[0]+m*scale)
        py = round(center[1]-m*scale)
        pygame.draw.line(screen, GRID, (px, map_rect.top), (px, map_rect.bottom))
        pygame.draw.line(screen, GRID, (map_rect.left, py), (map_rect.right, py))
        draw_text(f"{m:g}", font_tiny, GRAY, px+3, center[1]+6)
        if m != 0:
            draw_text(f"{m:g}", font_tiny, GRAY, center[0]+6, py+3)
    # Concentric reference circles centered on YOU, spaced every 0.5 meters.
    # Draw behind vehicles and axis lines.
    for i in range(1, 5):
        radius_m = i * 0.5
        radius_px = round(radius_m * scale)
        pygame.draw.circle(screen, GREEN_DARK, center, radius_px, 2)
        # Put the radius label slightly above the right-hand intersection.
        draw_text(f'{radius_m} m', font_tiny, GRAY,
                  center[0] + radius_px + 5, center[1] - 22)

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
        draw_forklift(vid, (px, py), 0.0 if vid == '1' else (v['heading'] - MY_HEADING) % 360, 1.1)
        label = 'YOU' if vid == '1' else f'{vid} ({x:+.1f}, {y:+.1f})'
        draw_text(label, font_small, GREEN if vid == '1' else status_color(distance(v)), px+19, py+17)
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
        heading = (heading - HEADING_OFFSET) % 360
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

running = True
while running:
    if ser is not None:
        for _ in range(10):
            if not ser.in_waiting:
                break
            raw = ser.readline()
            if not raw.endswith(b'\n'):
                # readline() may return partial data with timeout=0.
                # Discard it rather than parsing a broken CSV row.
                continue
            update_csv(raw.decode('utf-8', errors='replace').strip())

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
                MY_HEADING = vehicles['1']['heading']

    screen.fill(BG)
    draw_header()
    draw_map()
    pygame.display.flip()
    clock.tick(30)

if ser is not None:
    ser.close()
pygame.quit()
