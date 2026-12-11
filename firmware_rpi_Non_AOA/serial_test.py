"""Serial monitor & packet validator for reading live ESP32 telemetry."""
import sys
import time
import serial
import config


def main():
    port = sys.argv[1] if len(sys.argv) > 1 else config.SERIAL_PORT
    baud = int(sys.argv[2]) if len(sys.argv) > 2 else config.BAUDRATE

    print(f"Opening {port} at {baud} baud... (Press Ctrl+C to stop)")
    try:
        ser = serial.Serial(port, baud, timeout=0.5)
        ser.reset_input_buffer()
    except (serial.SerialException, OSError) as exc:
        print(f"Failed to open {port}: {exc}")
        return

    try:
        while True:
            raw = ser.readline()
            if not raw:
                continue

            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue

            ts = time.strftime("%H:%M:%S")
            fields = [p.strip() for p in line.split(",")]
            status = "OK" if len(fields) == config.CSV_FIELDS_COUNT else f"WARN ({len(fields)} fields)"
            print(f"[{ts}] [{status}] {line}")

    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()