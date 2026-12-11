"""Pygame fullscreen radar UI for the Forklift Proximity Warning System."""
import sys
import math
import time
import random
from array import array
from pathlib import Path
from datetime import datetime
import pygame
import config

try:
    import winsound
except ImportError:
    winsound = None


class ForkliftUI:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 1, 512)
        pygame.init()

        self.buzzer = self._create_buzzer()
        self.audio_ready = (self.buzzer is not None) or (
            winsound is not None and sys.platform.startswith('win')
        )
        self.last_beep_ms = None

        self.screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.display.set_caption('UWB Fullscreen Position Map')
        pygame.mouse.set_visible(False)
        self.width, self.height = self.screen.get_size()
        self.clock = pygame.time.Clock()

        self.font_big = pygame.font.SysFont(None, 34)
        self.font_mid = pygame.font.SysFont(None, 26)
        self.font_small = pygame.font.SysFont(None, 21)
        self.font_alert = pygame.font.SysFont(None, 32)

        self.base_dir = Path(__file__).resolve().parent
        self.host_image = self._load_sprite(config.HOST_SPRITE)
        self.peer_image_pool = [
            img for path in config.PEER_SPRITES
            if (img := self._load_sprite(path)) is not None
        ]
        self.assigned_sprites = {}  # mac -> pygame.Surface | None

    def _load_sprite(self, rel_path: str):
        path = self.base_dir / rel_path
        if not path.exists():
            return None
        img = pygame.image.load(str(path)).convert_alpha()
        img = pygame.transform.smoothscale(img, config.SPRITE_SIZE)
        img.lock()
        for xx in range(img.get_width()):
            for yy in range(img.get_height()):
                r, g, b, _ = img.get_at((xx, yy))
                if min(r, g, b) > config.WHITE_KEY_THRESHOLD:
                    img.set_at((xx, yy), (255, 255, 255, 0))
        img.unlock()
        return img

    def _get_peer_sprite(self, mac: str):
        if mac not in self.assigned_sprites:
            if self.peer_image_pool:
                self.assigned_sprites[mac] = random.choice(self.peer_image_pool)
            else:
                self.assigned_sprites[mac] = None
        return self.assigned_sprites[mac]

    def _create_buzzer(self):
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
                sample = int(
                    32767
                    * config.BUZZER_VOLUME
                    * fade
                    * math.sin(2 * math.pi * config.BUZZER_FREQUENCY * i / rate)
                )
                samples.extend([sample] * channels)
            return pygame.mixer.Sound(buffer=samples.tobytes())
        except (pygame.error, RuntimeError) as exc:
            print(f'Audio unavailable: {exc}')
            return None

    def _trigger_red_sound(self):
        if self.buzzer is not None:
            self.buzzer.stop()
            self.buzzer.play()
            return
        if winsound is not None and sys.platform.startswith('win'):
            try:
                winsound.Beep(config.BUZZER_FREQUENCY, 120)
                return
            except RuntimeError:
                pass
        print('\a', end='', flush=True)

    def handle_alert_sound(self, level: str | None):
        now_ms = pygame.time.get_ticks()
        if level != 'RED':
            self.last_beep_ms = None
            if self.buzzer is not None:
                self.buzzer.stop()
            return
        if not self.audio_ready:
            return
        if self.last_beep_ms is None or (now_ms - self.last_beep_ms) >= config.RED_BEEP_INTERVAL_MS:
            self._trigger_red_sound()
            self.last_beep_ms = now_ms

    @staticmethod
    def is_blink_on() -> bool:
        return int(time.monotonic() / config.BLINK_INTERVAL_SEC) % 2 == 0

    @staticmethod
    def status_color(d: float):
        if d < config.RED_ZONE_M:
            return config.RED
        if d < config.YELLOW_ZONE_M:
            return config.YELLOW
        return config.GREEN

    @staticmethod
    def get_closest_threat(peers: list[dict]):
        closest = None
        for p in peers:
            d = p['distance']
            if d < config.RED_ZONE_M:
                level = 'RED'
            elif d < config.YELLOW_ZONE_M:
                level = 'YELLOW'
            else:
                continue
            if closest is None or d < closest[1]:
                closest = (p['mac'], d, level)
        return closest

    def _draw_text(self, text, font, color, x, y):
        self.screen.blit(font.render(str(text), True, color), (int(x), int(y)))

    def _draw_centered_text(self, text, font, color, cx, cy):
        surf = font.render(str(text), True, color)
        self.screen.blit(surf, surf.get_rect(center=(int(cx), int(cy))))

    def _draw_box(self, rect, fill_color):
        pygame.draw.rect(self.screen, fill_color, rect, border_radius=8)
        pygame.draw.rect(self.screen, config.BORDER, rect, 2, border_radius=8)

    def _marker_radius(self, img, size=1.0) -> int:
        if img is not None:
            w = img.get_width() * size
            h = img.get_height() * size
            return max(12, int(round(max(w, h) * 0.5)))
        return max(12, int(round(20.0 * size)))

    def _draw_forklift(self, img, pos, heading, size=1.0, is_self=False):
        if img is not None:
            scaled = img
            if size != 1.0:
                scaled = pygame.transform.smoothscale(
                    img,
                    (max(1, int(img.get_width() * size)), max(1, int(img.get_height() * size))),
                )
            rotated = pygame.transform.rotate(scaled, -heading)
            self.screen.blit(rotated, rotated.get_rect(center=(int(pos[0]), int(pos[1]))))
        else:
            points = [(0, -20 * size), (-12 * size, 15 * size), (0, 9 * size), (12 * size, 15 * size)]
            theta = math.radians(heading)
            transformed = [
                (
                    int(pos[0] + px * math.cos(theta) - py * math.sin(theta)),
                    int(pos[1] + px * math.sin(theta) + py * math.cos(theta)),
                )
                for px, py in points
            ]
            pygame.draw.polygon(self.screen, config.GREEN if is_self else config.BLACK, transformed)

    def draw_header(self, threat):
        self._draw_text('FORKLIFT SWARM MONITOR', self.font_big, config.BLACK, 18, 14)
        self._draw_text('PROXIMITY WARNING SYSTEM', self.font_small, config.GRAY, 18, 45)
        self._draw_text(datetime.now().strftime('%H:%M:%S'), self.font_small, config.BLACK, self.width - 98, 22)

        if threat is not None:
            mac, dist_m, level = threat
            banner_color = config.RED if level == 'RED' else config.YELLOW
            text_color = (255, 255, 255) if level == 'RED' else config.BLACK
            banner_rect = pygame.Rect(280, 12, self.width - 390, 52)
            pygame.draw.rect(self.screen, banner_color, banner_rect, border_radius=6)
            pygame.draw.rect(self.screen, banner_color, banner_rect, 2, border_radius=6)
            short_id = mac[-5:] if len(mac) > 5 else mac
            msg = f'CAUTION ! FORKLIFT {short_id} is {dist_m:.1f}M away'
            self._draw_centered_text(
                msg, self.font_alert, text_color, banner_rect.centerx, banner_rect.centery
            )

    def draw_calibration(self, telemetry):
        cx = self.width // 2
        cy = int(self.height * 0.43)
        self._draw_centered_text('HEADING CALIBRATION', self.font_big, config.GREEN, cx, self.height * 0.19)
        pygame.draw.line(self.screen, config.GRAY, (cx - 75, cy), (cx + 75, cy), 2)
        pygame.draw.line(self.screen, config.GREEN, (cx, cy + 65), (cx, cy - 85), 3)
        pygame.draw.polygon(self.screen, config.GREEN, [(cx, cy - 100), (cx - 10, cy - 80), (cx + 10, cy - 80)])
        self._draw_forklift(self.host_image, (cx, cy), 0.0, 1.2, is_self=True)
        self._draw_centered_text('Point the vehicle toward +Y.', self.font_big, config.BLACK, cx, self.height * 0.64)

        own_mac = telemetry.own_pose.get('mac')
        if telemetry.imu_ready() and own_mac in telemetry.raw_headings:
            raw_h = telemetry.raw_headings[own_mac]
            self._draw_centered_text(f'Current IMU Heading: {raw_h:.2f} deg', self.font_mid, config.GRAY, cx, self.height * 0.73)
            self._draw_centered_text('Press ENTER to calibrate', self.font_mid, config.GREEN, cx, self.height * 0.82)
        else:
            self._draw_centered_text('Waiting for fresh IMU data from host...', self.font_mid, config.YELLOW, cx, self.height * 0.73)
            self._draw_centered_text('Calibration unavailable', self.font_mid, config.GRAY, cx, self.height * 0.82)
        self._draw_centered_text('ESC: Exit', self.font_small, config.GRAY, cx, self.height * 0.91)

    def draw_radar(self, telemetry, peers: list[dict], threat):
        level = threat[2] if threat is not None else None
        blink_on = self.is_blink_on()
        blink_active = level in ('RED', 'YELLOW') and blink_on
        active_fill = (
            config.BLINK_RED_BG
            if (level == 'RED' and blink_active)
            else (config.BLINK_YELLOW_BG if (level == 'YELLOW' and blink_active) else config.PANEL_BG)
        )

        margin = 18
        top_y = 78
        radar_panel = pygame.Rect(margin, top_y, self.width - 2 * margin, self.height - top_y - margin)
        self._draw_box(radar_panel, active_fill)

        pad = 16
        radar_rect = pygame.Rect(
            radar_panel.x + pad,
            radar_panel.y + pad,
            radar_panel.width - 2 * pad,
            radar_panel.height - 2 * pad,
        )
        center = radar_rect.center
        max_radius_px = max(20, min(radar_rect.width, radar_rect.height) // 2 - 14)
        scale = max_radius_px / config.MAP_RANGE

        # 5m grid lines
        for m in range(-30, 35, 5):
            px = round(center[0] + m * scale)
            py = round(center[1] - m * scale)
            if radar_rect.left <= px <= radar_rect.right:
                pygame.draw.line(self.screen, config.GRID, (px, radar_rect.top), (px, radar_rect.bottom), 1)
            if radar_rect.top <= py <= radar_rect.bottom:
                pygame.draw.line(self.screen, config.GRID, (radar_rect.left, py), (radar_rect.right, py), 1)

        # Crosshairs
        pygame.draw.line(self.screen, config.GRAY, (radar_rect.left, center[1]), (radar_rect.right, center[1]), 1)
        pygame.draw.line(self.screen, config.GRAY, (center[0], radar_rect.top), (center[0], radar_rect.bottom), 1)

        # Range rings [5, 10, 20, 30]
        for ring_m, ring_color in config.RADAR_RINGS:
            radius_px = max(1, round(ring_m * scale))
            if ring_m == config.YELLOW_ZONE_M and level == 'YELLOW':
                draw_ring_color = config.YELLOW_BRIGHT if blink_on else config.YELLOW_DIM
                ring_width = 5 if blink_on else 2
            else:
                draw_ring_color = ring_color
                ring_width = 2

            pygame.draw.circle(self.screen, draw_ring_color, center, radius_px, ring_width)
            self._draw_text(
                f'{int(ring_m)} m',
                self.font_small,
                draw_ring_color,
                center[0] + radius_px + 6,
                center[1] - 20,
            )

        old_clip = self.screen.get_clip()
        self.screen.set_clip(radar_rect)

        # Clean up sprite assignments for timed-out MACs
        active_macs = {p['mac'] for p in peers}
        for stale_mac in list(self.assigned_sprites.keys()):
            if stale_mac not in active_macs:
                self.assigned_sprites.pop(stale_mac, None)

        # Plot peer forklifts
        for p in peers:
            mac = p['mac']
            d = p['distance']
            rx, ry = p['rx'], p['ry']
            filtered_d = math.hypot(rx, ry)
            is_out_of_range = d >= config.MAX_DISTANCE

            if is_out_of_range and filtered_d > 0.0:
                plot_x = (rx / filtered_d) * config.MAX_DISTANCE
                plot_y = (ry / filtered_d) * config.MAX_DISTANCE
            else:
                plot_x, plot_y = rx, ry

            px = center[0] + plot_x * scale
            py = center[1] - plot_y * scale
            sprite = self._get_peer_sprite(mac)
            short_id = mac[-5:] if len(mac) > 5 else mac

            if is_out_of_range:
                dot_r = self._marker_radius(sprite, 1.05)
                pygame.draw.circle(self.screen, config.GREEN, (int(px), int(py)), dot_r, 0)
                label_offset_x = dot_r + 8
            else:
                self._draw_forklift(sprite, (px, py), p['rel_heading'], 1.05, is_self=False)
                label_offset_x = 24

            label_color = config.GREEN if is_out_of_range else self.status_color(d)
            label = f'{short_id} ({d:.1f} m MAX)' if is_out_of_range else f'{short_id} ({d:.1f} m)'
            self._draw_text(label, self.font_small, label_color, px + label_offset_x, py - 10)

        # Draw own forklift (YOU) at center
        if telemetry.has_own_pose:
            self._draw_forklift(self.host_image, center, 0.0, 1.15, is_self=True)
            self._draw_text('YOU', self.font_mid, config.BLACK, center[0] - 18, center[1] + 34)

        self.screen.set_clip(old_clip)

    def render(self, telemetry):
        peers = [] if telemetry.calibrating else telemetry.get_relative_peers()
        threat = None if telemetry.calibrating else self.get_closest_threat(peers)
        self.handle_alert_sound(threat[2] if threat is not None else None)

        if threat is not None and self.is_blink_on():
            self.screen.fill(config.BLINK_RED_BG if threat[2] == 'RED' else config.BLINK_YELLOW_BG)
        else:
            self.screen.fill(config.BG)

        self.draw_header(threat)
        if telemetry.calibrating:
            self.draw_calibration(telemetry)
        else:
            self.draw_radar(telemetry, peers, threat)

        pygame.display.flip()
        self.clock.tick(config.FPS)

    def shutdown(self):
        if self.buzzer is not None:
            self.buzzer.stop()
        pygame.quit()