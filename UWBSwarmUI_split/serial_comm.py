import serial
import vehicles


class SerialCommunication:
    def __init__(self, port="/dev/serial0", baudrate=115200, timeout=0.05):
        self.ser = serial.Serial(
            port,
            baudrate=baudrate,
            timeout=timeout,
        )

    def start(self):
        self.ser.reset_input_buffer()
        self.ser.write(b"START\n")

    def update(self, max_lines=30):
        processed = 0

        while self.ser.in_waiting > 0 and processed < max_lines:
            raw_line = self.ser.readline()
            processed += 1

            try:
                line = raw_line.decode("utf-8").strip()
            except UnicodeDecodeError:
                continue

            if not line:
                continue

            data = [item.strip() for item in line.split(",")]

            try:
                if len(data) == 4:
                    raw_id = data[0]
                    is_self = raw_id.upper().startswith("N")
                    clean_id = raw_id[1:].strip() if is_self else raw_id
                    vehicles.update_pose(clean_id, data[1], data[2], data[3], is_self=is_self)
                elif len(data) == 1:
                    vehicles.set_my_heading(data[0])
            except ValueError:
                continue

    def close(self):
        if self.ser.is_open:
            self.ser.close()