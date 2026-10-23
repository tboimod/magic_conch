"""The pixel check in tools/hud_check.py on synthetic captures (no game needed).

Run: python tests/test_hud_check.py  (Windows; requires Pillow and numpy)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import hud_check  # noqa: E402

SCALE = 3


def frame(counter=None, pocket=None):
    """A 220x130-point corner with textured floor; boxes are (left, top, right, bottom) in points."""
    image = Image.new("RGB", (220 * SCALE, 130 * SCALE))
    draw = ImageDraw.Draw(image)
    for y in range(0, image.height, 6):
        draw.line((0, y, image.width, y), fill=(90 + y % 30, 60, 40))
    # The counter renders in MC_POST_RENDER, after (on top of) the game HUD.
    for box, color in ((pocket, (255, 255, 255)), (counter, (153, 153, 153))):
        if box:
            draw.rectangle(tuple(v * SCALE for v in box), fill=color)
    return image


BOX = np.ones((130 * SCALE, 220 * SCALE), dtype=bool)


def run(counter, pocket, margin=1.0, box=BOX, pose_noise=None):
    empty_off, empty_on = frame(), frame(counter=counter)
    pose_off = frame(pocket=pocket)
    pose_on = frame(counter=counter, pocket=pocket)
    if pose_noise:  # a room object seen at a different place in two captures
        left, top, right, bottom = pose_noise
        for image, shift in ((empty_on, 0), (pose_off, 30)):
            ImageDraw.Draw(image).rectangle(tuple(v * SCALE for v in (left + shift, top, right + shift, bottom)),
                                            fill=(200, 40, 40))
    return hud_check.check(empty_off, empty_on, pose_off, pose_on, box, SCALE, margin)


COUNTER = (148, 90, 177, 99)  # glyphs 40..31 points above the bottom edge
cases = [
    ("2 pt above the card", (150, 101, 200, 120), True),
    ("touching from below", (150, 100, 200, 120), False),
    ("overlapping like 1280x720 before the fix", (150, 96, 200, 120), False),
    ("beside it with 3 pt to spare", (180, 80, 210, 120), True),
    ("less than 1 pt to the side", (178, 80, 210, 120), False),
]
for label, pocket, expected in cases:
    ok, problems, counter_mask, pocket_mask = run(COUNTER, pocket)
    assert ok == expected, (label, problems)
    assert counter_mask.sum() and pocket_mask.sum()

ok, problems, _, _ = run(COUNTER, None)
assert not ok and "pocket item not visible" in problems[0]
ok, problems, _, _ = run(None, (150, 101, 200, 120))
assert not ok and "counter not visible" in problems[0]
ok, _, _, _ = run(COUNTER, (150, 98, 200, 120), margin=0)
assert not ok, "pixel overlap must fail even with no margin"

mask = run(COUNTER, (150, 101, 200, 120))[2]
assert hud_check.bbox_points(mask, SCALE) == (72.0, 42.7, 40.0, 30.7)

# A room object moving between captures is not counted as counter: it changes in only one on/off pair.
ok, problems, counter_mask, _ = run(COUNTER, (150, 101, 200, 120), pose_noise=(10, 10, 30, 30))
assert ok, problems
assert counter_mask[:, :100 * SCALE].sum() == 0
# Pixels outside the counter's box never count as counter.
box = np.zeros_like(BOX)
box[85 * SCALE:105 * SCALE, 140 * SCALE:185 * SCALE] = True
noisy_on = frame(counter=COUNTER)
ImageDraw.Draw(noisy_on).rectangle((10 * SCALE, 10 * SCALE, 30 * SCALE, 30 * SCALE), fill=(200, 40, 40))
ok, _, counter_mask, _ = hud_check.check(frame(), noisy_on, frame(pocket=(10, 10, 30, 30)),
                                         frame(counter=COUNTER, pocket=(10, 10, 30, 30)), box, SCALE, 1.0)
assert ok and counter_mask[:, :140 * SCALE].sum() == 0

# Clearance in empty points between the nearest pixels; negative when they overlap.
counter_mask, pocket_mask = run(COUNTER, (150, 101, 200, 120))[2:]
assert hud_check.clearance(counter_mask, pocket_mask, SCALE) == round(5 / SCALE, 2)  # rows 298..302 empty
counter_mask, pocket_mask = run(COUNTER, (150, 96, 200, 120))[2:]
assert hud_check.clearance(counter_mask, pocket_mask, SCALE) < 0
print("PASS: pixel check passes 2+ pt clearance and fails touching, overlapping, missing counter or pocket; "
      "moving room objects and pixels outside the counter box are ignored; clearance is reported in points")
