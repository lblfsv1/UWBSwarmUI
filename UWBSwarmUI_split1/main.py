import argparse
import math
from pathlib import Path
import time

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


def update_demo_fleet(elapsed_s):
    vehicles.update_pose("A4:F2", 2.5, 2.5, vehicles.get_my_heading(), is_self=True)
    vehicles.update_pose(
        "B8:19",
        2.5 + 3.5 * math.cos(elapsed_s * 0.6),
        2.5 + 3.5 * math.sin(elapsed_s * 0.6),
        (math.degrees(elapsed_s * 0.6) + 90.0) % 360.0,
    )
    vehicles.update_pose(
        "C1:04",
        2.5 + 8.5 * math.cos(-elapsed_s * 0.35),
        2.5 + 8.5 * math.sin(-elapsed_s * 0.35),
        (math.degrees(-elapsed_s * 0.35) - 90.0) % 360.0,
    )


def resolve_serial_port(requested_port):
    if requested_port:
        return requested_port
    for candidate in ("/dev/serial0", "/dev/ttyACM0", "/dev/ttyUSB0"):
        if Path(candidate).exists():
            return candidate
    return None


def main():
    parser = argparse.ArgumentParser(description="UWB Swarm Forklift Monitor")
    parser.add_argument(
        "--port",
        default=None,
        help="Serial port (default: auto-detect /dev/serial0, /dev/ttyACM0, /dev/ttyUSB0)",
    )
    parser.add_argument("--baud", type=int, default=115200, help="Serial baud rate")
    parser.add_argument("--demo", action="store_true", help="Run with simulated forklift poses")
    args = parser.parse_args()

    display = config.create_display()
    ui = UserInterface(display)
    communication = None
    demo_mode = args.demo

    if not demo_mode:
        port = resolve_serial_port(args.port)
        if port is None:
            print("No serial port found (/dev/serial0, /dev/ttyACM0, /dev/ttyUSB0); starting in demo mode.")
            demo_mode = True
        else:
            try:
                communication = SerialCommunication(port=port, baudrate=args.baud)
                communication.start()
            except serial.SerialException as error:
                print(f"Could not open {port} ({error}); starting in demo mode.")
                demo_mode = True

    try:
        start_time = time.monotonic()
        running = True
        while running:
            if demo_mode:
                update_demo_fleet(time.monotonic() - start_time)
            else:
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
    finally:
        if communication is not None:
            communication.close()
        pygame.quit()


if __name__ == "__main__":
    main()