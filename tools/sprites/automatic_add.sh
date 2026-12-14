#!/usr/bin/env bash
# Automatically add a custom sprite sheet: extract poses, pick one, install it.
#
# Usage: tools/sprites/automatic_add.sh <display_name> <sprite_sheet.png> <author> <group>

set -u

log() {
    echo "[automatic_add] $*"
}

check_rc() {
    local rc=$1
    local step=$2
    if [ "$rc" -ne 0 ]; then
        log "ERROR: step '$step' failed (return code $rc). Aborting."
        exit "$rc"
    fi
}

if [ "$#" -ne 4 ]; then
    echo "Usage: $0 <display_name> <sprite_sheet.png> <author> <group>" >&2
    exit 1
fi

display_name="$1"
sprite_sheet="$2"
author="$3"
group="$4"

if [ "$group" != "Samus" ] && [ "$group" != "Custom" ]; then
    echo "ERROR: invalid group '$group' (must be 'Samus' or 'Custom')." >&2
    exit 1
fi

# Change working directory to RandomMetroidSolver/ (this script lives in tools/sprites/)
script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$script_dir/../.." || { log "ERROR: cannot cd to RandomMetroidSolver/"; exit 1; }

log "Working directory: $(pwd)"

# Extract filename without the .png extension
name="$(basename "$sprite_sheet" .png)"
if [ -z "$name" ]; then
    log "ERROR: could not extract a name from '$sprite_sheet'."
    exit 1
fi
name_lower="${name,,}"
log "Sprite sheet: $sprite_sheet (name: '$name', display name: '$display_name', author: '$author', group: '$group')"

# Copy sprite sheet to varia_custom_sprites/sprite_sheets/
log "Copying sprite sheet to varia_custom_sprites/sprite_sheets/${name}.png"
cp "$sprite_sheet" "varia_custom_sprites/sprite_sheets/${name}.png"
check_rc $? "copy sprite sheet"

# Directory for extracted poses
poses_dir="${name}_poses"

# Extract poses from the sprite sheet
log "Extracting poses into ${poses_dir}"
python3 tools/sprites/extract_poses.py "$sprite_sheet" "$poses_dir"
check_rc $? "extract poses"

# Ask the user to choose a pose; outputs JSON {"pose": "path/to/pose.png"}
log "Choosing a pose from ${poses_dir}"
pose_json="$(python3 tools/sprites/choose_pose.py "$poses_dir")"
check_rc $? "choose pose"

pose_path="$(printf '%s' "$pose_json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["pose"])')"
if [ -z "$pose_path" ]; then
    log "ERROR: could not parse pose path from choose_pose output: $pose_json"
    exit 1
fi
log "Chosen pose: ${poses_dir}/${pose_path}"

# Copy the chosen pose as the custom Samus sprite
log "Copying chosen pose to varia_custom_sprites/samus_sprites/${name}.png"
cp "${poses_dir}/${pose_path}" "varia_custom_sprites/samus_sprites/${name}.png"
check_rc $? "copy chosen pose"

# Resize thumbnails
log "Resizing thumbnails"
tools/resizeThumbnails.sh varia_custom_sprites/samus_sprites
check_rc $? "resize thumbnails"

# Generate sprite patches
log "Generating sprite patches"
tools/gen_sprite_patches.sh "varia_custom_sprites/sprite_sheets/${name}.png"
check_rc $? "gen sprite patches"

# Clean up the temporary poses directory
log "Removing ${poses_dir}"
rm -rf "$poses_dir"
check_rc $? "remove poses directory"

# Update customSprites and customSpritesOrder in varia_custom_sprites/custom_sprites.py
log "Updating varia_custom_sprites/custom_sprites.py"
python3 - "$name_lower" "$name" "$display_name" "$author" "$group" <<'PYEOF'
import json
import re
import sys

name_lower, name, display_name, author, group = sys.argv[1:6]

path = "varia_custom_sprites/custom_sprites.py"
with open(path, "r", encoding="utf-8") as f:
    lines = f.readlines()

def find_region(open_marker):
    """(start, end) indices: the opening line and the column-0 closing line following it."""
    start = None
    for i, line in enumerate(lines):
        if line.startswith(open_marker):
            start = i
            break
    if start is None:
        raise SystemExit("ERROR: marker '%s' not found in %s" % (open_marker, path))
    closer = "}" if open_marker.rstrip().endswith("{") else "]"
    for j in range(start + 1, len(lines)):
        if lines[j].rstrip("\n") == closer:
            return start, j
    raise SystemExit("ERROR: closing '%s' for '%s' not found in %s" % (closer, open_marker, path))

def add_comma_if_missing(idx):
    """Ensure the last non-empty line before idx ends with a comma."""
    for k in range(idx - 1, -1, -1):
        stripped = lines[k].rstrip()
        if not stripped:
            continue
        if not stripped.endswith(","):
            lines[k] = stripped + ",\n"
        return

sprites_start, sprites_idx = find_region("customSprites = {")
order_start, order_idx = find_region("customSpritesOrder = [")

# Check whether the entry already exists in each region (both quote styles occur)
escaped_name = re.escape(name_lower)
sprites_entry_re = re.compile(r"^\s*['\"]%s['\"]\s*:" % escaped_name)
order_entry_re = re.compile(r"^\s*['\"]%s['\"]\s*,?\s*$" % escaped_name)

in_sprites = any(sprites_entry_re.match(lines[i]) for i in range(sprites_start + 1, sprites_idx))
in_order = any(order_entry_re.match(lines[i]) for i in range(order_start + 1, order_idx))

if in_sprites and in_order:
    print("Entry '%s' already present in %s; nothing to update." % (name_lower, path))
    raise SystemExit(0)

if not in_order:
    # "Samus" entries come before "Custom" ones in customSpritesOrder: insert the
    # new entry right after the latest "Samus" entry; otherwise append at the end.
    order_insert_idx = order_idx
    if group == "Samus":
        key_re = re.compile(r"^\s*['\"]([^'\"]+)['\"]\s*:")
        samus_keys = set()
        for i in range(sprites_start + 1, sprites_idx):
            m = key_re.match(lines[i])
            if m and re.search(r'"group":\s*"Samus"', lines[i]):
                samus_keys.add(m.group(1))
        entry_re = re.compile(r"^\s*['\"]([^'\"]+)['\"]\s*,?\s*$")
        last_samus = None
        for i in range(order_start + 1, order_idx):
            m = entry_re.match(lines[i])
            if m and m.group(1) in samus_keys:
                last_samus = i
        if last_samus is None:
            raise SystemExit("ERROR: no 'Samus' entry found in customSpritesOrder")
        if not lines[last_samus].rstrip().endswith(","):
            lines[last_samus] = lines[last_samus].rstrip() + ",\n"
        order_insert_idx = last_samus + 1

    # Insert the later position first so the earlier index stays valid
    add_comma_if_missing(order_insert_idx)
    lines.insert(order_insert_idx, "    %s,\n" % json.dumps(name_lower))
    print("Added '%s' to customSpritesOrder." % name_lower)

if not in_sprites:
    add_comma_if_missing(sprites_idx)
    entry = "%s: %s\n" % (json.dumps(name_lower), json.dumps({
        "name": display_name,
        "desc": "%s by %s" % (name, author),
        "author": author,
        "group": group,
    }))
    lines.insert(sprites_idx, "    " + entry)
    print("Added '%s' to customSprites." % name_lower)

with open(path, "w", encoding="utf-8") as f:
    f.writelines(lines)
PYEOF
check_rc $? "update custom_sprites.py"

# Git actions in the varia_custom_sprites submodule
log "Running git actions in varia_custom_sprites/"
cd "varia_custom_sprites/" || { log "ERROR: cannot cd to varia_custom_sprites/"; exit 1; }

log "Setting permissions on the new sprite files"
chmod 644 "patches/samus/${name_lower}.ips" "samus_sprites/${name_lower}.png" "sprite_palettes/${name_lower}.py" "sprite_sheets/${name_lower}.png"
check_rc $? "chmod new files"

log "Staging the new sprite files"
git add "patches/samus/${name_lower}.ips" "samus_sprites/${name_lower}.png" "sprite_palettes/${name_lower}.py" "sprite_sheets/${name_lower}.png"
check_rc $? "git add new files"

log "Next step (to run manually): git commit -m \"sprite: add ${name} by ${author}\" patches/samus/${name_lower}.ips samus_sprites/${name_lower}.png sprite_palettes/${name_lower}.py sprite_sheets/${name_lower}.png custom_sprites.py"

log "Done: sprite '$name' added successfully (author: $author, group: $group)."
