from datetime import datetime
from pathlib import Path
import random

import pygame

import config
import utils
import vehicles


class UserInterface:
    def __init__(self, display):
        self.screen = display["screen"]
        self.width = display["width"]
        self.height = display["height"]
        self.left_width = display["left_width"]
        self.right_x = display["right_x"]
        self.right_width = display["right_width"]
        self.radar_center = display["radar_center"]
        self.radar_radius = display["radar_radius"]
        self.fonts = display["fonts"]

        self.sprite_pool = self._load_sprite_pool()
        self.assigned_sprites = {}  # Maps dynamic vehicle_id -> index in self.sprite_pool

    def _load_sprite_pool(self):
        assets_dir = Path(__file__).resolve().parent / "assets"
        filenames = [
            "red_forklift.jpg",
            "blue_forklift.jpg",
            "yellow_forklift.jpg",
            "purple_forklift.jpg",
        ]
        pool = []

        for filename in filenames:
            image = pygame.image.load(str(assets_dir / filename)).convert_alpha()
            image = self._remove_white_background(image)
            image = pygame.transform.scale(image, (42, 70))
            rotated_cache = {
                angle: pygame.transform.rotate(image, -angle)
                for angle in range(0, 360, 5)
            }
            pool.append(rotated_cache)

        return pool

    def _get_sprite_index(self, vehicle_id):
        vid = str(vehicle_id)
        if vid not in self.assigned_sprites:
            used_indices = set(self.assigned_sprites.values())
            unused_indices = [i for i in range(len(self.sprite_pool)) if i not in used_indices]
            choices = unused_indices if unused_indices else list(range(len(self.sprite_pool)))
            self.assigned_sprites[vid] = random.choice(choices)
        return self.assigned_sprites[vid]

    @staticmethod
    def _remove_white_background(image):
        image = image.copy()
        image.lock()

        for x in range(image.get_width()):
            for y in range(image.get_height()):
                r, g, b, _ = image.get_at((x, y))
                if r > 245 and g > 245 and b > 245:
                    image.set_at((x, y), (255, 255, 255, 0))

        image.unlock()
        return image

    def draw_text(self, text, font, color, x, y):
        surface = font.render(str(text), True, color)
        self.screen.blit(surface, (x, y))

    def draw_panel(self, rect, border_color=config.GREEN_DARK):
        pygame.draw.rect(self.screen, config.PANEL_BG, rect, border_radius=8)
        pygame.draw.rect(self.screen, border_color, rect, 2, border_radius=8)

    def draw_grid(self):
        for x in range(0, self.left_width, 40):
            pygame.draw.line(self.screen, config.GRID, (x, 70), (x, self.height), 1)

        for y in range(70, self.height, 40):
            pygame.draw.line(self.screen, config.GRID, (0, y), (self.left_width, y), 1)

    def draw_car_image(self, vehicle_id, center, angle):
        display_angle = int(round(angle / 5.0) * 5) % 360
        sprite_idx = self._get_sprite_index(vehicle_id)
        rotated = self.sprite_pool[sprite_idx][display_angle]
        self.screen.blit(rotated, rotated.get_rect(center=center))

    def draw_header(self):
        self.draw_text("FORKLIFT SWARM MONITOR", self.fonts["big"], config.WHITE, 20, 12)
        self.draw_text("PROXIMITY WARNING SYSTEM", self.fonts["small"], config.GRAY, 20, 45)
        self.draw_text(datetime.now().strftime("%H:%M:%S"), self.fonts["small"], config.WHITE, self.width - 90, 20)

        self_id = vehicles.get_self_id() or "?"
        self.draw_text(
            f"YOU (ID {self_id}) Heading: {vehicles.get_my_heading():.0f} deg",
            self.fonts["small"],
            config.GREEN,
            self.right_x + 12,
            50,
        )

    def draw_radar(self):
        cx, cy = self.radar_center
        pygame.draw.line(self.screen, config.GRAY, (cx - self.radar_radius, cy), (cx + self.radar_radius, cy), 1)
        pygame.draw.line(self.screen, config.GRAY, (cx, cy - self.radar_radius), (cx, cy + self.radar_radius), 1)

        for ring_m in (5.0, 10.0, 15.0):
            r_px = utils.distance_to_pixel(ring_m, self.radar_radius)
            pygame.draw.circle(self.screen, config.GRID, self.radar_center, r_px, 1)

        scale = self.radar_radius / config.MAX_DISTANCE
        for vehicle in vehicles.get_other_vehicles():
            status = utils.get_status(vehicle["distance"])
            color = utils.get_status_color(status)
            forward_m, right_m = vehicles.relative_position(vehicle["x"], vehicle["y"])
            px = int(cx + right_m * scale)
            py = int(cy - forward_m * scale)

            rel_angle = vehicles.relative_heading(vehicles.get_my_heading(), vehicle["heading"])
            self.draw_car_image(vehicle["id"], (px, py), rel_angle)
            self.draw_text(f'ID {vehicle["id"]}', self.fonts["small"], color, px + 22, py - 10)

        self_id = vehicles.get_self_id() or "SELF"
        self.draw_car_image(self_id, (cx, cy), 0)
        self.draw_text(f"YOU ({self_id})", self.fonts["small"], config.WHITE, cx - 28, cy + 40)

    def draw_vehicle_list(self):
        x = self.right_x + 12
        panel_width = self.right_width - 24
        other_vehicles = vehicles.get_other_vehicles()

        self.draw_text(f"VEHICLES ({len(other_vehicles)})", self.fonts["mid"], config.WHITE, x, 80)
        y = 110
        max_y = self.height - 135  # Reserve bottom area for the collision warning banner

        for vehicle in other_vehicles:
            if y + 105 > max_y:
                break

            status = utils.get_status(vehicle["distance"])
            color = utils.get_status_color(status)
            relative = vehicles.relative_heading(vehicles.get_my_heading(), vehicle["heading"])
            direction = vehicles.relative_direction(relative)
            rect = pygame.Rect(x, y, panel_width, 105)

            self.draw_panel(rect, color)
            self.draw_text(f'VEHICLE {vehicle["id"]}', self.fonts["mid"], color, x + 12, y + 10)
            self.draw_text(status, self.fonts["small"], color, x + 135, y + 13)
            self.draw_text(f'Distance: {vehicle["distance"]:.1f} m', self.fonts["small"], config.WHITE, x + 12, y + 42)
            self.draw_text(f"Relative: {relative:+.0f} deg", self.fonts["small"], config.WHITE, x + 12, y + 65)
            self.draw_text(direction, self.fonts["tiny"], config.GRAY, x + 12, y + 85)
            self.draw_car_image(vehicle["id"], (x + panel_width - 48, y + 55), relative)
            y += 115

    def draw_warning(self):
        dangerous = [
            v for v in vehicles.get_other_vehicles()
            if utils.get_status(v["distance"]) == "DANGER"
        ]
        if not dangerous:
            return

        vehicle = min(dangerous, key=lambda item: item["distance"])
        x = self.right_x + 12
        warning_y = self.height - 125
        self.draw_panel(pygame.Rect(x, warning_y, self.right_width - 24, 110), config.RED)
        self.draw_text("!! COLLISION RISK", self.fonts["mid"], config.RED, x + 12, warning_y + 13)
        self.draw_text(f'VEHICLE {vehicle["id"]}', self.fonts["small"], config.WHITE, x + 12, warning_y + 50)
        self.draw_text(f'Distance: {vehicle["distance"]:.1f} m', self.fonts["small"], config.WHITE, x + 12, warning_y + 75)

    def draw(self):
        self.screen.fill(config.BG)
        self.draw_grid()
        self.draw_header()
        self.draw_radar()
        self.draw_vehicle_list()
        self.draw_warning()