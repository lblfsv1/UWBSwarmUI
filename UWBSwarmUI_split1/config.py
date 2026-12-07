import pygame


# Colors
BG = (4, 17, 20)
PANEL_BG = (6, 25, 28)
GREEN = (0, 255, 180)
GREEN_DARK = (0, 110, 90)
YELLOW = (255, 215, 0)
RED = (255, 70, 70)
WHITE = (230, 245, 245)
GRAY = (130, 170, 170)
GRID = (10, 55, 58)

MAX_DISTANCE = 15.0
FPS = 30


def create_display():
    """Initialize pygame and return all display-dependent settings."""
    pygame.init()

    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    pygame.display.set_caption("UWB Swarm System Monitor")
    pygame.mouse.set_visible(False)

    width, height = screen.get_size()
    left_width = int(width * 0.65)
    right_x = left_width
    right_width = width - left_width
    radar_center = (left_width // 2, height // 2 + 25)
    radar_radius = int(min(left_width, height) * 0.36)

    fonts = {
        "big": pygame.font.SysFont(None, 34),
        "mid": pygame.font.SysFont(None, 26),
        "small": pygame.font.SysFont(None, 20),
        "tiny": pygame.font.SysFont(None, 17),
    }

    return {
        "screen": screen,
        "width": width,
        "height": height,
        "left_width": left_width,
        "right_x": right_x,
        "right_width": right_width,
        "radar_center": radar_center,
        "radar_radius": radar_radius,
        "fonts": fonts,
        "clock": pygame.time.Clock(),
    }
