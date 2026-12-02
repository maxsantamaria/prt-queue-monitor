"""Count vehicles waiting in the PRT Huechuraba inspection lanes from one camera snapshot."""
from PIL import Image, ImageDraw

# All coordinates are pixels in the camera's 1920x1080 image.
# Area where waiting / in-inspection vehicles are counted: the lanes plus, at the far end,
# the left-turn path between the lanes and the inspection booth (all lanes turn left there).
# The top edge (y=540) stays below the parked row along the back fence; the bottom-left edge
# (y~605-610) stays above the spot right behind the booth where a car is often parked.
ZONE = [(780, 540), (1300, 540), (1920, 880), (1920, 1080),
        (1300, 1080), (1220, 993), (973, 640), (940, 610), (780, 605)]
# Spots inside ZONE that are occupied by parked cars, not the queue.
EXCLUDE = [
    [(1175, 500), (1270, 500), (1270, 570), (1175, 570)],  # silver car parked by the tree
    # Car parked right behind the booth. The booth hides its lower half, so its box is short and
    # its anchor can land inside ZONE. Ends at x=825: cars turning left pass further right.
    [(740, 585), (825, 585), (825, 620), (740, 620)],
]
# A box lying almost entirely inside a bigger counted box, with its bottom edge at about the
# same height (same distance from the camera), is the model boxing part of the same vehicle
# twice. A car partly hidden behind another sits further back, so its bottom edge is higher.
CONTAINED = 0.85
SAME_DEPTH_PX = 12
# Crop saved as the thumbnail (lanes area only).
CROP = (780, 440, 1920, 1080)
VEHICLE_CLASSES = [2, 3, 5, 7]  # COCO: car, motorcycle, bus, truck
# YOLO11m at full resolution with a low threshold: finds cars partly hidden behind other
# cars or trees at the far end, which yolov8s at 1280 px missed. Checked on all snapshots so
# far without double counts.
MODEL_NAME = "yolo11m.pt"
IMGSZ = 1920
CONF = 0.15


def _inside(p, poly):
    x, y = p
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def _anchor(box):
    """Point near the bottom-centre of a box: where the vehicle touches the ground."""
    x1, y1, x2, y2 = box
    return ((x1 + x2) / 2, y2 - 0.15 * (y2 - y1))


def is_counted(box):
    p = _anchor(box)
    return _inside(p, ZONE) and not any(_inside(p, e) for e in EXCLUDE)


def _area(b):
    return max(0, b[2] - b[0]) * max(0, b[3] - b[1])


def _is_part_of(small, big):
    """True if `small` is a second box on the same vehicle as `big`."""
    if _area(small) >= _area(big):
        return False
    inter = (max(small[0], big[0]), max(small[1], big[1]),
             min(small[2], big[2]), min(small[3], big[3]))
    return (_area(inter) >= CONTAINED * _area(small)
            and abs(small[3] - big[3]) <= SAME_DEPTH_PX)


def counted_boxes(boxes):
    """Indexes of boxes that count as separate vehicles in the queue."""
    inside = [i for i, b in enumerate(boxes) if is_counted(b)]
    return [i for i in inside
            if not any(j != i and _is_part_of(boxes[i], boxes[j]) for j in inside)]


def load_model():
    from ultralytics import YOLO
    return YOLO(MODEL_NAME)


def count(model, image_path):
    """Return (vehicle_count, annotated_thumbnail PIL image)."""
    r = model.predict(image_path, imgsz=IMGSZ, conf=CONF, classes=VEHICLE_CLASSES,
                      agnostic_nms=True, verbose=False)[0]
    im = Image.open(image_path).convert("RGB")
    d = ImageDraw.Draw(im)
    d.line(ZONE + [ZONE[0]], fill=(255, 255, 0), width=4)
    for e in EXCLUDE:
        d.line(e + [e[0]], fill=(255, 0, 0), width=3)
    boxes = r.boxes.xyxy.tolist()
    keep = set(counted_boxes(boxes))
    n = 0
    for i, (box, conf) in enumerate(zip(boxes, r.boxes.conf.tolist())):
        if i in keep:
            n += 1
            d.rectangle(box, outline=(0, 255, 0), width=4)
            d.text((box[0] + 3, box[1] + 3), f"{conf:.2f}", fill=(0, 255, 0))
        else:
            d.rectangle(box, outline=(150, 150, 150), width=2)
    thumb = im.crop(CROP)
    ImageDraw.Draw(thumb).text((10, 10), f"vehicles: {n}", fill=(255, 255, 0))
    return n, thumb
