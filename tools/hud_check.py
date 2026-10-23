"""Checks in game that the room-attempt counter never covers the pill/card slot.

For each window size it resizes the running Isaac window, runs `conch hud`, then
poses pocket items through the Magic Conch queue (`conch hud pose`, see
magic_conch_hud_test.lua) and captures the client area for each pose with the
counter shown and hidden. Pixel differences give exact masks:

    counter = empty pockets, counter on  vs  empty pockets, counter off
    pocket  = scenario,      counter off vs  empty pockets, counter off

A pose fails if any counter pixel lies within --margin points of a pocket pixel,
or if a mask is empty (the setup did not show up). The window and the player's
pockets are restored afterwards, also on errors.

    python tools/hud_check.py                       # all sizes and poses
    python tools/hud_check.py --sizes 1280x720 --poses pill,card

Requires Windows, a run in progress with this mod loaded, Pillow and numpy.
Refuses to start while a Conch's Blessing `conch_test` bench is running (--force).
HUD Offset cannot be set from Lua, so the live in-game value is tested.
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import re
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

SIZES = ["2560x1440", "1920x1080", "1280x720", "1366x768", "1600x900", "1024x768", "1920x1200", "2560x1080"]
POSES = ["pill", "card", "long_card", "rune", "soul", "two_pockets", "pocket_active"]
REGION = (220, 130)  # bottom-right area analysed, in points
DIFF_THRESHOLD = 40  # summed RGB difference that counts as a changed pixel

MOD_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = MOD_DIR.parents[1] / "data" / re.sub(r"_\d+$", "", MOD_DIR.name)

user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except OSError:
    pass
# Handles are pointer-sized; without these declarations ctypes truncates them to int.
for function, restype, argtypes in [
    (user32.GetDC, wt.HDC, [wt.HWND]),
    (user32.ReleaseDC, ctypes.c_int, [wt.HWND, wt.HDC]),
    (user32.PrintWindow, wt.BOOL, [wt.HWND, wt.HDC, wt.UINT]),
    (user32.GetWindowRect, wt.BOOL, [wt.HWND, ctypes.POINTER(wt.RECT)]),
    (user32.GetClientRect, wt.BOOL, [wt.HWND, ctypes.POINTER(wt.RECT)]),
    (user32.GetWindowLongW, wt.LONG, [wt.HWND, ctypes.c_int]),
    (user32.AdjustWindowRectEx, wt.BOOL, [ctypes.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD]),
    (user32.SetWindowPos, wt.BOOL, [wt.HWND, wt.HWND] + [ctypes.c_int] * 4 + [wt.UINT]),
    (user32.MonitorFromWindow, wt.HMONITOR, [wt.HWND, wt.DWORD]),
    (user32.GetMonitorInfoW, wt.BOOL, [wt.HMONITOR, ctypes.c_void_p]),
    (user32.GetWindowTextW, ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
    (user32.IsWindowVisible, wt.BOOL, [wt.HWND]),
    (gdi32.CreateCompatibleDC, wt.HDC, [wt.HDC]),
    (gdi32.CreateCompatibleBitmap, wt.HBITMAP, [wt.HDC, ctypes.c_int, ctypes.c_int]),
    (gdi32.SelectObject, wt.HGDIOBJ, [wt.HDC, wt.HGDIOBJ]),
    (gdi32.GetDIBits, ctypes.c_int, [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p, ctypes.c_void_p, wt.UINT]),
    (gdi32.DeleteObject, wt.BOOL, [wt.HGDIOBJ]),
    (gdi32.DeleteDC, wt.BOOL, [wt.HDC]),
]:
    function.restype, function.argtypes = restype, argtypes


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


def find_window():
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def visit(hwnd, _):
        title = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, title, 256)
        if user32.IsWindowVisible(hwnd) and title.value.startswith("The Binding of Isaac"):
            found.append(hwnd)
        return True

    user32.EnumWindows(visit, 0)
    if not found:
        sys.exit("Isaac window not found")
    return found[0]


def window_rect(hwnd):
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect.left, rect.top, rect.right, rect.bottom


def resize_client(hwnd, width, height):
    """Sets the client area to width x height, kept on the window's monitor where it fits."""
    rect = wt.RECT(0, 0, width, height)
    user32.AdjustWindowRectEx(ctypes.byref(rect), user32.GetWindowLongW(hwnd, -16), False,
                              user32.GetWindowLongW(hwnd, -20))
    outer_w, outer_h = rect.right - rect.left, rect.bottom - rect.top
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
    work = info.rcWork
    left, top, _, _ = window_rect(hwnd)

    def place(start, low, high, size):
        if size > high - low:
            return high - size  # wider than the monitor: spill toward the previous one
        return min(max(start, low), high - size)

    x = place(left, work.left, work.right, outer_w)
    y = max(work.top, place(top, work.top, work.bottom, outer_h))
    user32.SetWindowPos(hwnd, None, x, y, outer_w, outer_h, 0x0014)  # SWP_NOZORDER | SWP_NOACTIVATE


def restore_window(hwnd, rect):
    left, top, right, bottom = rect
    user32.SetWindowPos(hwnd, None, left, top, right - left, bottom - top, 0x0014)


def capture(hwnd):
    """Client area via PrintWindow(PW_CLIENTONLY | PW_RENDERFULLCONTENT); works without focusing the game."""
    rect = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    width, height = rect.right, rect.bottom
    window_dc = user32.GetDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    gdi32.SelectObject(memory_dc, bitmap)
    user32.PrintWindow(hwnd, memory_dc, 3)
    header = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=width, biHeight=-height,
                              biPlanes=1, biBitCount=32)
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory_dc, bitmap, 0, height, buffer, ctypes.byref(header), 0)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memory_dc)
    user32.ReleaseDC(hwnd, window_dc)
    return Image.frombuffer("RGB", (width, height), buffer, "raw", "BGRX", 0, 1).copy()


def documents_dir():
    path = ctypes.create_unicode_buffer(260)
    ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, path)  # CSIDL_PERSONAL
    return Path(path.value)


def find_log():
    games = documents_dir() / "My Games"
    logs = [games / name / "log.txt" for name in ("Binding of Isaac Repentance+", "Binding of Isaac Repentance")]
    logs = [log for log in logs if log.exists()]
    if not logs:
        sys.exit("log.txt not found under " + str(games))
    return max(logs, key=lambda log: log.stat().st_mtime)


class Game:
    def __init__(self, log, slot):
        self.log, self.queue = log, DATA_DIR / f"save{slot}.dat"
        self.seq = int(time.time()) % 100000

    def bench_running(self):
        with open(self.log, "rb") as handle:
            handle.seek(max(0, self.log.stat().st_size - 4_000_000))
            text = handle.read().decode("utf-8", "replace")
        marks = re.findall(r"== conch_test[^\n]*? (START|END)", text)
        return bool(marks) and marks[-1] == "START"

    def run(self, command, done, timeout=15):
        """Queues a console command and returns the first new log line matching done."""
        start = self.log.stat().st_size
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(self.queue, "a", encoding="utf-8") as handle:
            handle.write("\n__MCQ__CMD|" + command + "\n")
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(0.1)
            with open(self.log, "rb") as handle:
                handle.seek(start)
                text = handle.read().decode("utf-8", "replace")
            match = re.search(done, text)
            if match:
                return match, text
        raise TimeoutError(f"no {done!r} in log.txt {timeout}s after queueing {command!r} "
                           "(run paused, no run in progress, or the mod not reloaded?)")

    def reload(self):
        self.run("luamod " + MOD_DIR.name, r"Running Lua Script: [^\r\n]*" + re.escape(MOD_DIR.name))
        time.sleep(1.0)

    def pose(self, name, visibility):
        self.seq += 1
        match, _ = self.run(f"conch hud pose {self.seq} {name} {visibility}",
                            rf"POSE {self.seq} \S+ \S+ READY ([^\r\n]*)|POSE {self.seq} FAIL[^\r\n]*")
        if "READY" not in match.group(0):
            raise RuntimeError(match.group(0))
        return match.group(1)

    def restore(self):
        self.seq += 1
        match, _ = self.run(f"conch hud pose {self.seq} restore", rf"POSE {self.seq} restore READY ([^\r\n]*)")
        return match.group(1)


def screen_points(ready):
    width, height = re.search(r"screen (\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)", ready).groups()
    return float(width), float(height)


def corner(image, scale):
    width, height = image.size
    return image.crop((width - int(REGION[0] * scale), height - int(REGION[1] * scale), width, height))


def changed(a, b):
    diff = np.asarray(ImageChops.difference(a, b), dtype=np.int32).sum(axis=2)
    return diff > DIFF_THRESHOLD


def bbox_points(mask, scale):
    ys, xs = np.nonzero(mask)
    if not len(xs):
        return None
    height, width = mask.shape
    # distances from the right and bottom edges, in points: (left, right, top, bottom)
    return tuple(round(float(v) / scale, 1) for v in (width - xs.min(), width - 1 - xs.max(), height - ys.min(), height - 1 - ys.max()))


def clearance(counter, pocket, scale):
    """Empty points between the nearest counter and pocket pixels (negative: they overlap)."""
    cy, cx = np.nonzero(counter)
    py, px = np.nonzero(pocket)
    if not len(cx) or not len(px):
        return None
    reach = int(20 * scale)  # only pocket pixels near the counter matter
    near = (px >= cx.min() - reach) & (px <= cx.max() + reach) & (py >= cy.min() - reach) & (py <= cy.max() + reach)
    py, px = py[near], px[near]
    if not len(px):
        return 20.0
    best = np.inf
    for start in range(0, len(cx), 512):
        dx = cx[start:start + 512, None] - px[None, :]
        dy = cy[start:start + 512, None] - py[None, :]
        best = min(best, float(np.sqrt(dx * dx + dy * dy).min()))
    return round((best - 1) / scale, 2)


def counter_box(ready, crop_size, image_size, scale):
    """Corner-crop pixel box around the counter (type label, icon, "99/INF") from the READY layout."""
    text_x, _, icon_x, icon_y = (int(v) for v in re.search(r"text (-?\d+),(-?\d+) icon (-?\d+),(-?\d+)", ready).groups())
    origin_x, origin_y = image_size[0] - crop_size[0], image_size[1] - crop_size[1]
    left, top = (icon_x - 20) * scale - origin_x, (icon_y - 36) * scale - origin_y
    right, bottom = (text_x + 60) * scale - origin_x, (icon_y + 10) * scale - origin_y
    box = np.zeros((crop_size[1], crop_size[0]), dtype=bool)
    box[max(0, int(top)):max(0, int(bottom)), max(0, int(left)):max(0, int(right))] = True
    return box


def check(empty_off, empty_on, pose_off, pose_on, box, scale, margin):
    """Counter pixels change in both on/off pairs inside its box, so moving room objects drop out."""
    counter = box & changed(empty_on, empty_off) & changed(pose_on, pose_off)
    pocket = changed(pose_off, empty_off)
    grow = int(round(margin * scale)) * 2 + 1
    near = np.asarray(Image.fromarray(pocket.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(grow))) > 0
    touching = int((counter & near).sum())
    problems = []
    if not counter.any():
        problems.append("counter not visible")
    if not pocket.any():
        problems.append("pocket item not visible (setup failed?)")
    if touching:
        problems.append(f"{touching} counter pixels within {margin} pt of the pocket item")
    return not problems, problems, counter, pocket


def annotate(image, counter, pocket, label):
    out = image.convert("RGB")
    overlay = np.asarray(out).copy()
    overlay[pocket] = (overlay[pocket] * 0.4 + np.array([255, 0, 160]) * 0.6).astype(np.uint8)
    overlay[counter] = (overlay[counter] * 0.4 + np.array([0, 230, 255]) * 0.6).astype(np.uint8)
    out = Image.fromarray(overlay)
    draw = ImageDraw.Draw(out)
    draw.rectangle((0, 0, out.width, 16), fill=(0, 0, 0))
    draw.text((4, 2), label, fill=(255, 255, 255))
    return out


def sheet(images, columns, path):
    cell_w, cell_h = 440, 260
    rows = (len(images) + columns - 1) // columns
    canvas = Image.new("RGB", (columns * (cell_w + 8) + 8, rows * (cell_h + 8) + 8), (32, 32, 32))
    for index, image in enumerate(images):
        image = image.resize((cell_w, cell_h), Image.NEAREST)
        canvas.paste(image, (8 + index % columns * (cell_w + 8), 8 + index // columns * (cell_h + 8)))
    canvas.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sizes", default=",".join(SIZES), help="client sizes, comma separated")
    parser.add_argument("--poses", default=",".join(POSES), help="pocket poses, comma separated")
    parser.add_argument("--margin", type=float, default=1.0, help="required clearance in points")
    parser.add_argument("--slot", type=int, default=1, choices=(1, 2, 3), help="save slot the game uses")
    parser.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "magic_conch_hud_check"),
                        help="capture folder")
    parser.add_argument("--force", action="store_true", help="start even while a conch_test bench runs")
    parser.add_argument("--reload", action="store_true", help="luamod this mod first (after Lua edits)")
    args = parser.parse_args()

    game = Game(find_log(), args.slot)
    if game.bench_running() and not args.force:
        sys.exit("A conch_test bench is running in game (log.txt START without END); wait for it or pass --force.")
    hwnd = find_window()
    if args.reload:
        game.reload()
    original = window_rect(hwnd)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        for size in args.sizes.split(","):
            width, height = (int(v) for v in size.lower().split("x"))
            resize_client(hwnd, width, height)
            time.sleep(1.0)
            hud, text = game.run("conch hud", r"\[MC HUD TEST\] END: (\d+) PASS, (\d+) FAIL")
            for line in re.findall(r"\[MC HUD TEST\] FAIL [^\r\n]*", text):
                print("   ", line)
            results.append((size, "conch hud", hud.group(2) == "0", f"{hud.group(1)} PASS, {hud.group(2)} FAIL"))
            ready = game.pose("empty", "off")
            empty_off = capture(hwnd)
            game.pose("empty", "on")
            empty_on = capture(hwnd)
            empty_off.save(out / f"{size}_empty_off.png")
            empty_on.save(out / f"{size}_empty_on.png")
            scale = empty_off.width / screen_points(ready)[0]
            print(f"== {size}: {ready.split(' cards ')[0]}")
            empty_off_c, empty_on_c = corner(empty_off, scale), corner(empty_on, scale)
            panels = []
            for name in args.poses.split(","):
                ready = game.pose(name, "off")
                pose_off = capture(hwnd)
                game.pose(name, "on")
                pose_on = capture(hwnd)
                pose_off.save(out / f"{size}_{name}_off.png")
                pose_on.save(out / f"{size}_{name}_on.png")
                box = counter_box(ready, empty_off_c.size, empty_off.size, scale)
                ok, problems, counter, pocket = check(empty_off_c, empty_on_c, corner(pose_off, scale),
                                                      corner(pose_on, scale), box, scale, args.margin)
                gap = clearance(counter, pocket, scale)
                detail = f"clearance {gap} pt"
                if problems:
                    detail += "; " + "; ".join(problems)
                else:
                    detail += (f"; counter {bbox_points(counter, scale)} pocket {bbox_points(pocket, scale)}"
                               " (left, right, top, bottom from the corner, pt)")
                results.append((size, name, ok, detail))
                print(f"{'PASS' if ok else 'FAIL'} {size} {name}: {detail}")
                panels.append(annotate(corner(pose_on, scale), counter, pocket, f"{size} {name} {'PASS' if ok else 'FAIL'}"))
            sheet(panels, 4, out / f"sheet_{size}.png")
    finally:
        try:
            print("restore:", game.restore())
        finally:
            restore_window(hwnd, original)
    failed = [r for r in results if not r[2]]
    print(f"\n== hud_check END: {len(results) - len(failed)} PASS, {len(failed)} FAIL ==")
    for size, name, _, detail in failed:
        print(f"  FAIL {size} {name}: {detail}")
    print("captures and sheets:", out)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
