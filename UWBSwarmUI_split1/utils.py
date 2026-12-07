import config


def distance_to_pixel(distance, radar_radius):
    return int(distance / config.MAX_DISTANCE * radar_radius)


def get_status(distance):
    if distance < 5.0:
        return "DANGER"
    if distance < 10.0:
        return "CAUTION"
    return "NORMAL"


def get_status_color(status):
    return {
        "NORMAL": config.GREEN,
        "CAUTION": config.YELLOW,
        "DANGER": config.RED,
    }.get(status, config.WHITE)
