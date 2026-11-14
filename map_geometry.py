"""Map geometry shared by runtime and editor."""
FOOT_HALF_WIDTH = 13
FOOT_HALF_DEPTH = 9


def footprint(data):
    x, y = data["position"]
    x += data.get("footprintOffset", 0)
    width, depth = data["footprint"]
    return x - width / 2, y, x + width / 2, y + depth


def object_size(data, image_width, image_height):
    if "size" in data:
        return data["size"]
    width = data["width"]
    return width, image_height * width / image_width


def feet_overlap(x, y, rect):
    left, bottom, right, top = rect
    return (x - FOOT_HALF_WIDTH < right and x + FOOT_HALF_WIDTH > left
            and y - FOOT_HALF_DEPTH < top and y + FOOT_HALF_DEPTH > bottom)
