"""Offline tests for mapclean (reflection artefact removal) and mapimg.build_clean.

Every map here is made up by code (a walled two-room house plus a made-up reflection), never a real home.
Layers follow mapimg.decode_cells: `room` folds wall cells into their room id (0 outside, 1..63 room,
254 floor), `image` marks those wall cells 255.
"""
from mova_local import mapclean, mapimg

GRID = 50  # mm per cell
W, H = 140, 100
WALL = 255
A, B = 1, 2


def house():
    """Two walled rooms side by side: A is x 20..58, B is x 60..99, both y 20..59; wall ring one cell thick.
    Returns (room, image) as bytearrays of W*H."""
    room, image = bytearray(W * H), bytearray(W * H)
    for y in range(19, 61):
        for x in range(19, 101):
            i = y * W + x
            ring = x in (19, 100, 59) or y in (19, 60)
            rid = A if x < 60 else B
            room[i] = rid
            image[i] = WALL if ring else rid
    return room, image


def floor_cells(room):
    return sum(1 for v in room if v)


def add_door_and_fan(room, image):
    """A made-up reflection above room A: a doorway gap in its top wall and a fan of phantom floor above it
    with no walls around it (what a mirror or a window does to the lidar)."""
    for x in range(36, 44):
        i = 19 * W + x
        image[i] = room[i] = A
    length, half_width = 17, 14
    for k in range(length):
        half = int(1 + half_width * k / length)
        y = 18 - k
        for x in range(40 - half, 40 + half + 1):
            room[y * W + x] = A
            image[y * W + x] = A


def test_isolated_walled_rooms_are_kept_whole():
    room, image = house()
    out, core, stats = mapclean.clean_cells(room, image, W, H, GRID)
    walled_floor = sum(1 for i in range(W * H) if room[i] and image[i] != WALL)
    assert sum(core) >= 0.97 * walled_floor
    assert {A, B} <= set(out)


def test_reflection_fan_is_removed_and_house_kept():
    room, image = house()
    walled = floor_cells(room)
    add_door_and_fan(room, image)
    assert floor_cells(room) > walled
    out, core, stats = mapclean.clean_cells(room, image, W, H, GRID)
    fan_left = sum(1 for y in range(0, 17) for x in range(W) if core[y * W + x])
    assert fan_left == 0
    kept_house = sum(1 for y in range(20, 60) for x in range(20, 100) if core[y * W + x])
    assert kept_house >= 0.95 * (40 * 80)
    assert stats["clean_floor_cells"] < stats["raw_floor_cells"]


def test_window_funnel_beyond_the_wall_is_removed():
    room, image = house()
    for x in range(100, 120):
        half = 1 + (x - 100) // 2
        for y in range(40 - half, 40 + half + 1):
            room[y * W + x] = B
            image[y * W + x] = B
    out, core, stats = mapclean.clean_cells(room, image, W, H, GRID)
    assert sum(1 for y in range(H) for x in range(104, W) if core[y * W + x]) == 0


def test_build_clean_keeps_scale_and_recomputes_the_boxes():
    room, image = house()
    add_door_and_fan(room, image)
    rooms = {str(A): {"color_index": 0, "x0": 0, "y0": 0, "x1": 1, "y1": 1, "x": 0, "y": 0},
             str(B): {"color_index": 1, "x0": 0, "y0": 0, "x1": 1, "y1": 1, "x": 0, "y": 0}}
    saved = mapimg.SavedMap(1, "A", -1000, -500, GRID, W, H, bytes(room), rooms, None,
                            mapimg.render(image, W, H, {A: 0, B: 1}, 2), 2, [], "t0")
    clean, stats = mapimg.build_clean(saved, bytes(image), "t1")
    assert (clean.left, clean.top, clean.grid, clean.width, clean.height, clean.scale) == \
           (saved.left, saved.top, saved.grid, saved.width, saved.height, saved.scale)
    assert clean.png != saved.png and clean.png[:4] == b"\x89PNG"
    assert clean.updated_at == "t1"
    # room A's box no longer reaches up into the fan: the fan covered rows 2..18, so the raw box starts at
    # row 2; the cleaned one starts at most a doorway stub above the wall (row 19)
    raw_y0 = saved.top + mapimg.bounds(room, W, H)[A][1] * GRID
    assert clean.rooms[str(A)]["y0"] - raw_y0 >= 12 * GRID
    assert saved.rooms[str(A)]["y0"] == 0  # the original is untouched


def test_build_clean_returns_none_when_no_floor_is_left():
    saved = mapimg.SavedMap(1, "A", 0, 0, GRID, W, H, bytes(W * H), {}, None, b"", 2, [], None)
    assert mapimg.build_clean(saved, bytes(W * H)) is None
