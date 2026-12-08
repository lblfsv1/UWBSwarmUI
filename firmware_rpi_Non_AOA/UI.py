"""Original Pygame radar presentation, separated from tracking logic."""
import math
from pathlib import Path
from datetime import datetime
import pygame


def makeUI():
    global screen, WIDTH, HEIGHT, clock
    global BG, PANEL_BG, GREEN, GREEN_DARK, YELLOW, RED, WHITE, GRAY, GRID
    global font_big, font_mid, font_small, font_tiny
    global LEFT_WIDTH, RIGHT_X, RIGHT_WIDTH, RADAR_CENTER, RADAR_RADIUS, images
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


    return clock


def draw_text(text, font, color, x, y):
    screen.blit(font.render(str(text), True, color), (int(x), int(y)))


def status_color(d, warning_distance, yellow_distance):
    return RED if d <= warning_distance else YELLOW if d <= yellow_distance else GREEN


def draw_forklift(vid, pos, heading, size=1.0, *, host_id):
    # pygame.transform.rotate positive angles are CCW on screen.
    # Source vehicle image is assumed to face upward.
    image_key = '1' if vid == host_id else vid
    if image_key in images:
        img = images[image_key]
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
        pygame.draw.polygon(screen, GREEN if vid == host_id else WHITE, transformed)


def draw_header():
    draw_text('FORKLIFT SWARM MONITOR', font_big, WHITE, 20, 12)
    draw_text('PROXIMITY WARNING SYSTEM', font_small, GRAY, 20, 45)
    draw_text(datetime.now().strftime('%H:%M:%S'), font_small, WHITE, WIDTH-95, 20)
