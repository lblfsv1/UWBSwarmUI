import pygame
import serial

import config
import vehicles
from serial_comm import SerialCommunication
from ui import UserInterface


def handle_keydown(key):
    if key == pygame.K_LEFT:
        vehicles.adjust_my_heading(-10)
    elif key == pygame.K_RIGHT:
        vehicles.adjust_my_heading(10)
    elif key in (pygame.K_UP, pygame.K_DOWN):
        vehicle_c = vehicles.get_vehicle("C")
        if vehicle_c is not None:
            change = -0.5 if key == pygame.K_UP else 0.5
            vehicle_c["distance"] = max(
                0.5,
                min(config.MAX_DISTANCE, vehicle_c["distance"] + change),
            )


def main():
    display = config.create_display()
    ui = UserInterface(display)
    communication = None

    try:
        communication = SerialCommunication()
        communication.start()

        running = True
        while running:
            communication.update()

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    else:
                        handle_keydown(event.key)

            ui.draw()
            pygame.display.flip()
            display["clock"].tick(config.FPS)

    except serial.SerialException as error:
        print(f"Serial communication error: {error}")
    finally:
        if communication is not None:
            communication.close()
        pygame.quit()


if __name__ == "__main__":
    main()
