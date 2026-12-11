"""UART telemetry reader, pose manager, calibration, and filter pipeline."""
import math
import time
import config
from kalman_filter import KalmanFilter

try:
    import serial as pyserial
except ImportError:
    pyserial = None


def _parse_bool(token: str) -> bool | None:
    val = token.strip().lower()
    if val in ('1', 'true', 't', 'yes'):
        return True
    if val in ('0', 'false', 'f', 'no'):
        return False
    return None


class TelemetryManager:
    def __init__(self):
        self.ser = None
        self.rx_buffer = bytearray()
        self.live_serial_received = False

        # Host vehicle state [x0, y0, theta0] and peer dictionary keyed by MAC
        self.own_pose = {'mac': None, 'x': 0.0, 'y': 0.0, 'heading': 0.0}
        self.has_own_pose = False
        self.peers = {}  # mac -> {'mac', 'x', 'y', 'heading'}

        # Calibration & timeout tracking
        self.heading_offset = 0.0
        self.calibrating = config.REQUIRE_CALIBRATION
        self.raw_headings = {}
        self.last_own_imu = None
        self.last_seen = {}

        # Filter states keyed by MAC
        self.kf_filters = {}   # mac -> (KalmanFilter, last_timestamp)
        self.ema_poses = {}    # mac -> (x, y, heading)

        self._load_demo_data()
        self._connect_serial()

    def _load_demo_data(self):
        for mac, data in config.DEMO_VEHICLES.items():
            if data.get('is_self'):
                self.own_pose = {
                    'mac': mac,
                    'x': data['x'],
                    'y': data['y'],
                    'heading': data['heading'],
                }
                self.has_own_pose = True
            else:
                self.peers[mac] = {
                    'mac': mac,
                    'x': data['x'],
                    'y': data['y'],
                    'heading': data['heading'],
                }
                self._update_filters(mac, data['x'], data['y'], data['heading'], time.monotonic())

    def _connect_serial(self):
        if pyserial is None:
            print('pyserial not installed; running in demo mode.')
            return
        try:
            self.ser = pyserial.Serial(config.SERIAL_PORT, config.BAUDRATE, timeout=0)
            self.ser.reset_input_buffer()
            print(f'Connected to {config.SERIAL_PORT} at {config.BAUDRATE} baud.')
        except (pyserial.SerialException, OSError) as exc:
            self.ser = None
            print(f'Serial unavailable ({exc}); running in demo mode.')

    def poll(self):
        now = time.monotonic()
        if self.ser is not None:
            try:
                if self.ser.in_waiting:
                    self.rx_buffer.extend(self.ser.read(min(self.ser.in_waiting, 4096)))
                for _ in range(100):
                    end = self.rx_buffer.find(b'\n')
                    if end == -1:
                        break
                    raw = bytes(self.rx_buffer[:end])
                    del self.rx_buffer[:end + 1]
                    self._parse_line(raw.decode('utf-8', errors='replace').strip(), now)
                if len(self.rx_buffer) > 8192:
                    self.rx_buffer.clear()
            except (pyserial.SerialException, OSError) as exc:
                print(f'Serial read error: {exc}')

            if self.live_serial_received:
                self._remove_inactive_vehicles(now)

    def _parse_line(self, line: str, now: float):
        if not line:
            return
        fields = [p.strip() for p in line.split(',')]
        if len(fields) != config.CSV_FIELDS_COUNT:
            return

        mac = fields[0]
        if not mac:
            return

        is_self = _parse_bool(fields[4])
        if is_self is None:
            return

        try:
            x, y, raw_heading = map(float, fields[1:4])
            if not all(map(math.isfinite, (x, y, raw_heading))):
                return
        except ValueError:
            return

        # Clear demo vehicles on the first valid live serial packet
        if not self.live_serial_received:
            self.peers.clear()
            self.kf_filters.clear()
            self.ema_poses.clear()
            self.has_own_pose = False
            self.live_serial_received = True

        self.last_seen[mac] = now
        self.raw_headings[mac] = raw_heading % 360.0
        calibrated_heading = (raw_heading - self.heading_offset) % 360.0

        if is_self:
            self.last_own_imu = now
            self.own_pose = {
                'mac': mac,
                'x': x,
                'y': y,
                'heading': calibrated_heading,
            }
            self.has_own_pose = True
            self._update_ema(mac, x, y, calibrated_heading)
        else:
            self.peers[mac] = {
                'mac': mac,
                'x': x,
                'y': y,
                'heading': calibrated_heading,
            }
            self._update_filters(mac, x, y, calibrated_heading, now)

    def _update_ema(self, mac: str, x: float, y: float, heading: float):
        old = self.ema_poses.get(mac)
        if old is None:
            self.ema_poses[mac] = (x, y, heading % 360.0)
            return
        ox, oy, oh = old
        delta = (heading - oh + 180.0) % 360.0 - 180.0
        self.ema_poses[mac] = (
            ox + config.EMA_POSITION_ALPHA * (x - ox),
            oy + config.EMA_POSITION_ALPHA * (y - oy),
            (oh + config.EMA_HEADING_ALPHA * delta) % 360.0,
        )

    def _update_filters(self, mac: str, x: float, y: float, heading: float, now: float):
        self._update_ema(mac, x, y, heading)

        r = math.hypot(x, y)
        theta_deg = math.degrees(math.atan2(y, x))
        entry = self.kf_filters.get(mac)
        if entry is None:
            kf = KalmanFilter(
                r=r,
                theta_deg=theta_deg,
                accel_noise=config.KF_ACCEL_NOISE,
                sigma_r=config.KF_SIGMA_R,
                sigma_theta_deg=config.KF_SIGMA_THETA_DEG,
            )
            self.kf_filters[mac] = (kf, now)
            return

        kf, last_t = entry
        dt = now - last_t
        if dt > config.KF_MAX_DT:
            kf = KalmanFilter(
                r=r,
                theta_deg=theta_deg,
                accel_noise=config.KF_ACCEL_NOISE,
                sigma_r=config.KF_SIGMA_R,
                sigma_theta_deg=config.KF_SIGMA_THETA_DEG,
            )
        else:
            kf.predict(max(config.KF_MIN_DT, dt))
            kf.update(r, theta_deg)
        self.kf_filters[mac] = (kf, now)

    def _remove_inactive_vehicles(self, now: float):
        for mac, ts in list(self.last_seen.items()):
            if now - ts >= config.VEHICLE_TIMEOUT:
                self.last_seen.pop(mac, None)
                self.raw_headings.pop(mac, None)
                self.peers.pop(mac, None)
                self.kf_filters.pop(mac, None)
                self.ema_poses.pop(mac, None)
                if self.own_pose.get('mac') == mac:
                    self.has_own_pose = False

    def imu_ready(self) -> bool:
        return (
            self.last_own_imu is not None
            and (time.monotonic() - self.last_own_imu) <= config.IMU_MAX_AGE
        )

    def finish_calibration(self) -> bool:
        own_mac = self.own_pose.get('mac')
        if not self.imu_ready() or own_mac not in self.raw_headings:
            return False

        self.heading_offset = self.raw_headings[own_mac]
        self.own_pose['heading'] = 0.0
        for mac, raw_h in self.raw_headings.items():
            if mac in self.peers:
                self.peers[mac]['heading'] = (raw_h - self.heading_offset) % 360.0

        self.ema_poses.clear()
        if self.has_own_pose:
            self._update_ema(own_mac, self.own_pose['x'], self.own_pose['y'], 0.0)
        for mac, p in self.peers.items():
            self._update_ema(mac, p['x'], p['y'], p['heading'])

        self.calibrating = False
        print(f'Heading calibrated: offset = {self.heading_offset:.2f} deg')
        return True

    def get_own_pose(self) -> tuple[float, float, float]:
        """Returns [x0, y0, theta0]."""
        own_mac = self.own_pose.get('mac')
        if config.FILTER_MODE == 'ema' and own_mac in self.ema_poses:
            return self.ema_poses[own_mac]
        return self.own_pose['x'], self.own_pose['y'], self.own_pose['heading']

    def get_relative_peers(self) -> list[dict]:
        """
        Computes peer poses relative to own [x0, y0, theta0]:
        - Raw distance used for safety thresholds
        - Filtered & heading-rotated (rx, ry, rel_heading) used for radar plotting
        """
        if not self.has_own_pose:
            return []

        x0, y0, theta0 = self.get_own_pose()
        raw_x0, raw_y0 = self.own_pose['x'], self.own_pose['y']
        theta_rad = math.radians(theta0)
        cos_t, sin_t = math.cos(theta_rad), math.sin(theta_rad)

        results = []
        for mac, peer in self.peers.items():
            # True unsmoothed distance for safety alerts
            raw_dist = math.hypot(peer['x'] - raw_x0, peer['y'] - raw_y0)

            # Filtered pose selection for display
            px, py, p_heading = peer['x'], peer['y'], peer['heading']
            if config.FILTER_MODE == 'kalman' and mac in self.kf_filters:
                kf, _ = self.kf_filters[mac]
                px, py = kf.x, kf.y
            elif config.FILTER_MODE == 'ema' and mac in self.ema_poses:
                px, py, p_heading = self.ema_poses[mac]

            # Translate [x - x0, y - y0] and rotate into heading-up vehicle frame
            dx = px - x0
            dy = py - y0
            rx = dx * cos_t - dy * sin_t
            ry = dx * sin_t + dy * cos_t
            rel_heading = (p_heading - theta0) % 360.0

            results.append({
                'mac': mac,
                'rx': rx,
                'ry': ry,
                'rel_heading': rel_heading,
                'distance': raw_dist,
            })

        return results

    def close(self):
        if self.ser is not None:
            self.ser.close()