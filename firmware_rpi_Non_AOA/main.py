"""Main entry point for the Forklift Proximity Warning System."""
import pygame
from serial_reader import TelemetryManager
from ui import ForkliftUI


def main():
    telemetry = TelemetryManager()
    ui = ForkliftUI()
    running = True

    while running:
        telemetry.poll()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif telemetry.calibrating and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    telemetry.finish_calibration()

        ui.render(telemetry)

    telemetry.close()
    ui.shutdown()


if __name__ == '__main__':
    main()