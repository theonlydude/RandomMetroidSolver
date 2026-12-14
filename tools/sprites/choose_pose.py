#!/usr/bin/env python3
"""Let the user pick one pose from a directory of pose PNGs.

Usage: python3 choose_pose.py <poses_dir>

<poses_dir> contains one subdirectory per category, each holding pose PNGs.
Poses are matched against samus_poses.json (next to this script); a trailing
suit suffix (_power, _varia, _gravity) is ignored when matching. On startup
one random pose per category is displayed; the user selects a single pose and
presses "choose", which prints {"pose": "category/pose_name.png"} to stdout
and exits with status 0. "reroll" picks a new random pose per category.
"""

import json
import random
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf

POSES_FILE = Path(__file__).parent / "samus_poses.json"

COLUMNS = 6  # pose cells per row in the grid

# Draw a border around every pose cell so the grid lines are visible.
CSS = b"""
radiobutton {
    border: 1px solid alpha(currentColor, 0.35);
}
"""


def load_known_poses():
    """Return {category: set(pose stems)} from samus_poses.json."""
    with open(POSES_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return {cat: {p["name"] for p in entries} for cat, entries in data.items()}


def collect_categories(poses_dir, known):
    """Scan poses_dir and return {category: [png filenames]} matched to the JSON."""
    categories = {}

    def matches_json(stem, cat):
        """True if the stem (or the stem without a suit suffix) is a known pose."""
        if stem in known[cat]:
            return True
        for suffix in ("_power", "_varia", "_gravity"):
            if stem.endswith(suffix) and stem[:-len(suffix)] in known[cat]:
                return True
        return False

    for cat_dir in sorted(p for p in poses_dir.iterdir() if p.is_dir()):
        pngs = sorted(p.name for p in cat_dir.iterdir() if p.suffix.lower() == ".png")
        if not pngs:
            continue
        if cat_dir.name in known:
            matched = [n for n in pngs if matches_json(n[:-4], cat_dir.name)]
            unmatched = [n for n in pngs if not matches_json(n[:-4], cat_dir.name)]
            if unmatched:
                print(f"warning: {cat_dir.name}: not in {POSES_FILE.name}: {unmatched}",
                      file=sys.stderr)
        else:
            print(f"warning: category {cat_dir.name!r} not in {POSES_FILE.name}",
                  file=sys.stderr)
            matched = pngs
        if matched:
            categories[cat_dir.name] = matched
    return categories


class PoseChooser:
    def __init__(self, poses_dir):
        self.poses_dir = poses_dir
        self.known = load_known_poses()
        self.categories = collect_categories(poses_dir, self.known)
        if not self.categories:
            sys.exit(f"no poses found in {poses_dir}")

        self.window = Gtk.Window(title="Choose a pose")
        self.window.connect("destroy", Gtk.main_quit)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.grid = Gtk.Grid()
        self.radio_buttons = []  # (radio, category, filename)
        self.build_grid()

        # size the window so all pose cells fit without scrolling
        self.fit_window(set_default=True)

        buttons = Gtk.Box(spacing=12, orientation=Gtk.Orientation.HORIZONTAL)
        buttons.set_homogeneous(False)
        reroll = Gtk.Button(label="reroll")
        reroll.connect("clicked", self.on_reroll)
        choose = Gtk.Button(label="choose")
        choose.connect("clicked", self.on_choose)
        buttons.pack_start(Gtk.Box(), True, True, 0)  # spacer
        buttons.pack_start(reroll, False, False, 0)
        buttons.pack_start(choose, False, False, 0)
        buttons.pack_start(Gtk.Box(), True, True, 0)  # spacer

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroller.add(self.grid)
        outer.pack_start(scroller, True, True, 8)
        outer.pack_start(buttons, False, False, 8)
        self.window.add(outer)

        self.window.show_all()

    def build_grid(self):
        for widget in self.grid.get_children():
            self.grid.remove(widget)
        self.radio_buttons = []

        for col, (category, files) in enumerate(sorted(self.categories.items())):
            filename = random.choice(files)
            if not self.radio_buttons:
                radio = Gtk.RadioButton()
            else:
                radio = Gtk.RadioButton.new_from_widget(self.radio_buttons[0][0])
            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            path = self.poses_dir / category / filename
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                str(path), -1, 128, True)
            vbox.pack_start(Gtk.Image.new_from_pixbuf(pixbuf), False, False, 0)
            vbox.pack_start(Gtk.Label(label=category), False, False, 0)
            radio.add(vbox)
            self.grid.attach(radio, col % COLUMNS, col // COLUMNS, 1, 1)
            self.radio_buttons.append((radio, category, filename))

    def fit_window(self, set_default=False):
        """Resize the window so every pose cell fits without scrolling."""
        self.grid.show_all()  # children need sizing before their natural size is meaningful
        _, natural = self.grid.get_preferred_size()
        width = max(int(natural.width) + 40, 600)
        height = max(int(natural.height) + 120, 400)
        if set_default:
            self.window.set_default_size(width, height)
        else:
            # window is already mapped: set_default_size has no effect,
            # so resize directly and never shrink below the current size
            cur_w, cur_h = self.window.get_size()
            self.window.resize(max(width, cur_w), max(height, cur_h))

    def on_reroll(self, _button):
        self.build_grid()
        self.fit_window()
        self.window.show_all()

    def on_choose(self, _button):
        for radio, category, filename in self.radio_buttons:
            if radio.get_active():
                print(json.dumps({"pose": f"{category}/{filename}"}))
                Gtk.main_quit()
                return
        # nothing selected: pick randomly
        radio, category, filename = random.choice(self.radio_buttons)
        print(json.dumps({"pose": f"{category}/{filename}"}))
        Gtk.main_quit()

    def run(self):
        Gtk.main()


def main():
    if len(sys.argv) != 2:
        sys.exit(f"usage: {sys.argv[0]} <poses_dir>")
    poses_dir = Path(sys.argv[1])
    if not poses_dir.is_dir():
        sys.exit(f"not a directory: {poses_dir}")
    PoseChooser(poses_dir).run()


if __name__ == "__main__":
    main()