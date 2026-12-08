import math
import numpy as np

class KalmanFilter:

    def __init__(self, r: float,
                 theta_deg: float,
                 accel_noise: float = 1.2,
                 sigma_r: float = 0.15,
                 sigma_theta_deg: float = 4.0) -> None:


        x, y = self.polar_to_cartesian(r, theta_deg)

        # state vector [x, y, vx, vy]
        self.state = np.array([x, y, 0.0, 0.0], dtype=float)

        self.sigma_r = sigma_r
        self.sigma_theta = math.radians(sigma_theta_deg)
        self.q_var = accel_noise ** 2

        # State Covariance Matrix, uncertainty of each state variable
        self.P = np.array([
            [0.25, 0.0,  0.0, 0.0],
            [0.0,  0.25, 0.0, 0.0],
            [0.0,  0.0,  1.0, 0.0],
            [0.0,  0.0,  0.0, 1.0],
        ], dtype=float)

        # Observation Matrix, multiple with self.state to get [x, y]^T
        self.H = np.array([
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
            ], dtype=float)

# --------------------------------------------------

    @property
    def x(self) -> float:
        return float(self.state[0])


    @property
    def y(self) -> float:
        return float(self.state[1])


    @property
    def vx(self) -> float:
        return float(self.state[2])
    

    @property
    def vy(self) -> float:
        return float(self.state[3])
    
# --------------------------------------------------

    @staticmethod
    def polar_to_cartesian(r: float, theta_deg: float) -> tuple[float, float]:
        theta_rad = math.radians(theta_deg)

        return r*math.cos(theta_rad), r*math.sin(theta_rad)

# --------------------------------------------------

    @staticmethod
    def cartesian_to_polar(x: float, y: float) -> tuple[float, float]:
        theta_rad = math.atan2(y, x)

        return math.hypot(x, y), math.degrees(theta_rad)

# --------------------------------------------------

    def predict(self, dt: float) -> None:

        # Get State Transition Matrix F and Noise Covariance Matrix Q
        F = np.array([
            [1.0, 0.0, dt,  0.0],
            [0.0, 1.0, 0.0, dt ],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
        ], dtype=float)

        dt2 = dt**2
        dt3 = 0.5 * (dt**3)
        dt4 = 0.25 * (dt**4)

        Q = self.q_var * np.array([
            [dt4, 0.0, dt3, 0.0],
            [0.0, dt4, 0.0, dt3],
            [dt3, 0.0, dt2, 0.0],
            [0.0, dt3, 0.0, dt2],
        ], dtype=float)

    # Propagate state and covariance forward
        self.state = F @ self.state             # X_k+1 = F * X_k
        self.P = F @ self.P @ F.T + Q

# --------------------------------------------------

    def update(self, real_r: float, real_theta_deg: float) -> None:

        # Actual reading
        zx, zy = self.polar_to_cartesian(real_r, real_theta_deg)
        z = np.array([zx, zy], dtype=float)

        # Estimated error (Innovation)
        y = z - (self.H @ self.state)

        # Inovation Covariance
        R = self._measurement_covariance(real_r, real_theta_deg)
        S = self.H @ self.P @ self.H.T + R

        # Finding the Kalman Gain and correcting the predicted value
        K = self.P @ self.H.T @ np.linalg.inv(S)
        self.state = self.state + (K @ y)

        # Updating the Covariance Matrix so uncertainty is reduced after measurement
        I = np.eye(4)
        self.P = (I - K @ self.H) @ self.P

# --------------------------------------------------

    def _measurement_covariance(self, r: float, theta_deg: float) -> np.ndarray:

        r_eff = max(r, 0.3)
        rad = math.radians(theta_deg)
        c, s = math.cos(rad), math.sin(rad)

        var_r = self.sigma_r ** 2
        var_t = (max(r, 0.3) * self.sigma_theta) ** 2        # Clamp r >= 0.3m to prevent singular matrix

        R_polar = np.array([
                    [var_r, 0.0 ],
                    [0.0, var_t],
                    ], dtype=float)

        J = np.array([
                    [c, -r_eff * s],
                    [s, r_eff * c],
                    ], dtype=float)

        return J @ R_polar @ J.T

# --------------------------------------------------

    def get_polar(self) -> tuple[float, float]:
        return self.cartesian_to_polar(self.x, self.y)