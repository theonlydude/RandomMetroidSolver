#!/usr/bin/env python3
"""Let the user choose the position of a new sprite in customSpritesOrder.

Usage: python3 choose_order.py <name_lower> <group> [custom_sprites_path]

Displays every PNG of varia_custom_sprites/samus_sprites/ belonging to <group>
(in customSpritesOrder order from custom_sprites.py, default
varia_custom_sprites/custom_sprites.py relative to the current directory) in a
grid of 8 columns with a vertical scrollbar, the new sprite (name_lower) shown
last. Only the new sprite's cell can be drag & dropped: dropping it on a cell
moves it to that position, shifting the old image and every entry after it one
position to the right; the move can be repeated as many times as wanted.
Pressing "choose" prints {"position": x} to stdout, where x is the 0-based
index of the new sprite in its group's list, and exits with status 0.
Closing the window exits with a non-zero status.
"""

import ast
import json
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GdkPixbuf

SPRITES_DIR = Path("varia_custom_sprites/samus_sprites")
DEFAULT_SPRITES_PY = Path("varia_custom_sprites/custom_sprites.py")

COLUMNS = 8       # grid cells per row
THUMB_HEIGHT = 96  # displayed thumbnail height in pixels

# Draw a border around every cell so the grid lines are visible.
CSS = b"""
.cell {
    border: 1px solid alpha(currentColor, 0.35);
}
.cell-new {
    border: 2px solid #3584e4;
    background-color: alpha(#3584e4, 0.15);
}
"""


def load_sprites_data(sprites_py):
    """Return (groups, order) parsed from custom_sprites.py.

    groups: {lowercased sprite key: group name} from the customSprites dict.
    order: [sprite keys] from the customSpritesOrder list.
    """
    with open(sprites_py, encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=str(sprites_py))
    sprites = order = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "customSprites":
                sprites = ast.literal_eval(node.value)
            elif node.targets[0].id == "customSpritesOrder":
                order = ast.literal_eval(node.value)
    if sprites is None or order is None:
        sys.exit(f"ERROR: customSprites/customSpritesOrder not found in {sprites_py}")
    groups = {k.lower(): v.get("group") for k, v in sprites.items()}
    return groups, order


class OrderChooser:
    def __init__(self, name_lower, group, sprites_py):
        self.name_lower = name_lower.lower()
        self.group = group
        self.sprites_py = sprites_py

        groups, order = load_sprites_data(sprites_py)
        if not SPRITES_DIR.is_dir():
            sys.exit(f"ERROR: {SPRITES_DIR} not found (run from the repository root)")
        # Map lowercased stems to the actual PNG files (filesystems are case-sensitive).
        pngs = {p.stem.lower(): p for p in SPRITES_DIR.glob("*.png")}

        # Group entries in customSpritesOrder order, keeping only those with a PNG.
        self.entries = []
        for key in order:
            k = key.lower()
            if k == self.name_lower:
                continue  # re-run: the new sprite is re-appended at the end
            if groups.get(k) == group and k in pngs:
                self.entries.append(pngs[k].stem)
        if self.name_lower not in pngs:
            sys.exit(f"ERROR: no PNG named {self.name_lower}.png in {SPRITES_DIR}")
        self.new_stem = pngs[self.name_lower].stem
        # Display order: existing group entries, new sprite last.
        self.order = self.entries + [self.new_stem]

        self.window = Gtk.Window(title=f"Choose the position of '{self.name_lower}' ({group})")
        self.window.connect("destroy", self.on_close)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            Gdk.Screen.get_default(), provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.grid = Gtk.Grid()
        self.scroller.add(self.grid)

        buttons = Gtk.Box(spacing=12, orientation=Gtk.Orientation.HORIZONTAL)
        choose = Gtk.Button(label="choose")
        choose.connect("clicked", self.on_choose)
        buttons.pack_start(Gtk.Box(), True, True, 0)  # spacer
        buttons.pack_start(choose, False, False, 0)
        buttons.pack_start(Gtk.Box(), True, True, 0)  # spacer

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.pack_start(self.scroller, True, True, 8)
        outer.pack_start(buttons, False, False, 8)
        self.window.add(outer)

        self.build_grid()
        self.fit_window()
        self.window.show_all()

    def fit_window(self):
        """Size the window so the 8 columns fit without horizontal scrolling."""
        self.grid.show_all()  # children need sizing before their natural size is meaningful
        _, natural = self.grid.get_preferred_size()
        cell_w = natural.width / COLUMNS
        self.window.set_default_size(int(cell_w * COLUMNS) + 60,
                                     min(int(natural.height) + 120, 900))

    def cell_widget(self, name):
        """Build one grid cell: thumbnail on top, name label underneath.

        The cell is a Gtk.EventBox because plain Gtk.Box cells own no X window
        and therefore never receive the button/motion events needed to start
        or receive a drag & drop.
        """
        is_new = name == self.new_stem
        ev = Gtk.EventBox()
        ev.get_style_context().add_class("cell")
        if is_new:
            ev.get_style_context().add_class("cell-new")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
            str(SPRITES_DIR / f"{name}.png"), -1, THUMB_HEIGHT, True)
        image = Gtk.Image.new_from_pixbuf(pixbuf)
        box.pack_start(image, False, False, 0)
        box.pack_start(Gtk.Label(label=name), False, False, 0)
        ev.add(box)

        if is_new:
            self.make_draggable(ev)
        self.make_drop_target(ev)
        return ev

    def make_draggable(self, widget):
        widget.drag_source_set(Gdk.ModifierType.BUTTON1_MASK,
                               [Gtk.TargetEntry.new("text/plain", Gtk.TargetFlags.SAME_APP, 0)],
                               Gdk.DragAction.MOVE)
        widget.connect("drag-data-get", self.on_drag_data_get)

    def make_drop_target(self, widget):
        target = Gtk.TargetEntry.new("text/plain", Gtk.TargetFlags.SAME_APP, 0)
        widget.drag_dest_set(Gtk.DestDefaults.ALL, [target], Gdk.DragAction.MOVE)
        widget.connect("drag-data-received", self.on_drag_data_received)

    def on_drag_data_get(self, _widget, _ctx, data, _info, _time):
        data.set_text(self.new_stem, -1)

    def on_drag_data_received(self, widget, _ctx, _x, _y, data, _info, _time):
        dropped = data.get_text().strip()
        if dropped != self.new_stem:
            Gtk.drag_failed(_ctx, True)
            return
        # Position of the drop target cell in the current display order.
        target_index = int(widget.get_name().split("-")[1])
        current_index = self.order.index(self.new_stem)
        if target_index != current_index:
            self.order.pop(current_index)
            self.order.insert(target_index, self.new_stem)
            self.build_grid()
            self.scroller.show_all()
        Gtk.drag_finish(_ctx, True, False, _time)

    def build_grid(self):
        for child in self.grid.get_children():
            self.grid.remove(child)
        self.grid.set_row_homogeneous(True)
        self.grid.set_column_homogeneous(True)
        for i, name in enumerate(self.order):
            cell = self.cell_widget(name)
            # Store the display index in the widget's stable C-level name:
            # Python wrappers of grid children are not guaranteed to keep
            # their identity between grid rebuilds.
            cell.set_name(f"cell-{i}")
            self.grid.attach(cell, i % COLUMNS, i // COLUMNS, 1, 1)

    def on_close(self, _window):
        # Closed without choosing: signal failure so automatic_add.sh aborts.
        print("ERROR: window closed without choosing a position.", file=sys.stderr)
        sys.exit(1)

    def on_choose(self, _button):
        print(json.dumps({"position": self.order.index(self.new_stem)}))
        Gtk.main_quit()

    def run(self):
        Gtk.main()


def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(f"usage: {sys.argv[0]} <name_lower> <group> [custom_sprites_path]")
    name_lower, group = sys.argv[1], sys.argv[2]
    if group not in ("Samus", "Custom"):
        sys.exit(f"ERROR: invalid group '{group}' (must be 'Samus' or 'Custom')")
    sprites_py = Path(sys.argv[3]) if len(sys.argv) == 4 else DEFAULT_SPRITES_PY
    OrderChooser(name_lower, group, sprites_py).run()


if __name__ == "__main__":
    main()