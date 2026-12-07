# UWB Swarm UI - split version

## Folder structure

```text
UWBSwarmUI_split/
├── main.py          # Startup, event loop, shutdown
├── config.py        # Colors, display, fonts, layout
├── vehicles.py      # Vehicle data and heading calculations
├── serial_comm.py   # UART setup and CSV parsing
├── utils.py         # Distance and warning helpers
├── ui.py            # All drawing and image preparation
├── requirements.txt
└── assets/
    ├── redforklift2.jpg
    ├── blueforklift2.jpg
    └── yellowforklift2.jpg
```

Copy the existing `assets` folder beside `main.py`, then run:

```bash
python3 -m pip install -r requirements.txt
python3 main.py
```

The default serial port remains `/dev/ttyACM0`. Change the `port` default in
`serial_comm.py` if the ESP32 appears under another device name.
