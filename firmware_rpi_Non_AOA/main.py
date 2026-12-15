"""Main entry point for the Forklift Proximity Warning System."""
import pygame
from serial_reader import TelemetryManager
from ui import ForkliftUI
from gpiozero import Button

CALIBRATION_PIN = 18
calibration_button = Button(
        CALIBRATION_PIN,
        pull_up=True,
        bounce_time=0.05
)
previous_button_state = False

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
        
        button_state = calibration_button.is_pressed

        if button_state and not previous_button_state:
            if telemetry.calibrating:
                telemetry.finish_calibration()

        previous_button_state = button_state

        ui.render(telemetry)

    calibration_button.close()
    telemetry.close()
    ui.shutdown()


if __name__ == '__main__':
    main()
