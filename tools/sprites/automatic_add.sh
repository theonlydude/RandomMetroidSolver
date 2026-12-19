#!/usr/bin/env bash
# Automatically add a custom sprite sheet: extract poses, pick one, choose its
# position among the sprites of its group, install it.
#
# Usage: tools/sprites/automatic_add.sh [--commit] <display_name> <sprite_sheet.png> <author> <group>
#
# Options:
#   --commit, -c   run the git commit for the new sprite instead of only displaying the command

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

usage() {
    echo "Usage: $0 [--commit] <display_name> <sprite_sheet.png> <author> <group>" >&2
    echo "  --commit, -c   run the git commit instead of only displaying the command" >&2
}

do_commit=0
positional=()
for arg in "$@"; do
    case "$arg" in
        -c|--commit) do_commit=1 ;;
        *) positional+=("$arg") ;;
    esac
done

if [ "${#positional[@]}" -ne 4 ]; then
    usage
    exit 1
fi

display_name="${positional[0]}"
sprite_sheet="${positional[1]}"
author="${positional[2]}"
group="${positional[3]}"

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
log "Sprite sheet: $sprite_sheet (name: '$name', display name: '$display_name', author: '$author', group: '$group')"

# Copy sprite sheet to varia_custom_sprites/sprite_sheets/
log "Copying sprite sheet to varia_custom_sprites/sprite_sheets/${name}.png"
cp "$sprite_sheet" "varia_custom_sprites/sprite_sheets/${name}.png"
check_rc $? "copy sprite sheet"

# Directory for extracted poses
poses_dir="${name}_poses"

# Extract poses from the sprite sheet
log "Extracting poses into ${poses_dir}"
python3 tools/sprites/extract_poses.py "$sprite_sheet" "$poses_dir" --max-size 40x60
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

# Ask the user where to place the new sprite among the sprites of its group;
# outputs JSON {"position": x} with x the 0-based index of the new sprite in
# its group's list ("Samus" sprites are before "Custom" ones in the list).
log "Choosing the position of '${name}' among the '${group}' sprites"
order_json="$(python3 tools/sprites/choose_order.py "$name" "$group")"
check_rc $? "choose position"

order_position="$(printf '%s' "$order_json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["position"])')"
if ! [[ "$order_position" =~ ^[0-9]+$ ]]; then
    log "ERROR: could not parse position from choose_order output: $order_json"
    exit 1
fi
log "Chosen position: $order_position"

# Update customSprites and customSpritesOrder in varia_custom_sprites/custom_sprites.py
log "Updating varia_custom_sprites/custom_sprites.py"
python3 - "$name" "$display_name" "$author" "$group" "$order_position" <<'PYEOF'
import json
import os
import re
import sys

name, display_name, author, group, order_position = sys.argv[1:6]
order_position = int(order_position)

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

def add_comma_if_missing(idx, floor):
    """Ensure the last non-empty line between floor and idx ends with a comma.

    floor is the region's opening line, which must never be modified.
    """
    for k in range(idx - 1, floor, -1):
        stripped = lines[k].rstrip()
        if not stripped:
            continue
        if not stripped.endswith(","):
            lines[k] = stripped + ",\n"
        return

sprites_start, sprites_idx = find_region("customSprites = {")
order_start, order_idx = find_region("customSpritesOrder = [")

# Check whether the entry already exists in each region (both quote styles occur)
escaped_name = re.escape(name)
sprites_entry_re = re.compile(r"^\s*['\"]%s['\"]\s*:" % escaped_name)
order_entry_re = re.compile(r"^\s*['\"]%s['\"]\s*,?\s*$" % escaped_name)

in_sprites = any(sprites_entry_re.match(lines[i]) for i in range(sprites_start + 1, sprites_idx))
in_order = any(order_entry_re.match(lines[i]) for i in range(order_start + 1, order_idx))

if in_sprites and in_order:
    print("Entry '%s' already present in %s; nothing to update." % (name, path))
    raise SystemExit(0)

if not in_order:
    # "Samus" entries come before "Custom" ones in customSpritesOrder. Place the new
    # entry at the chosen position within its group: right before the group entry
    # currently at that position, or after the last entry of the group.
    order_insert_idx = order_idx
    key_re = re.compile(r"^\s*['\"]([^'\"]+)['\"]\s*:")
    group_keys = set()
    for i in range(sprites_start + 1, sprites_idx):
        m = key_re.match(lines[i])
        if m and re.search(r'"group":\s*"%s"' % group, lines[i]):
            group_keys.add(m.group(1).lower())
    entry_re = re.compile(r"^\s*['\"]([^'\"]+)['\"]\s*,?\s*$")
    # Keep only entries that have a PNG in varia_custom_sprites/samus_sprites/
    # (case-insensitive), matching the list displayed by choose_order.py.
    png_stems = {f[:-4].lower() for f in os.listdir("varia_custom_sprites/samus_sprites")
                 if f.lower().endswith(".png")}
    group_lines = []
    for i in range(order_start + 1, order_idx):
        m = entry_re.match(lines[i])
        if m and m.group(1).lower() in group_keys and m.group(1).lower() in png_stems:
            group_lines.append(i)
    if not group_lines:
        raise SystemExit("ERROR: no '%s' entry found in customSpritesOrder" % group)
    if order_position < len(group_lines):
        order_insert_idx = group_lines[order_position]
    else:
        last_group = group_lines[-1]
        if not lines[last_group].rstrip().endswith(","):
            lines[last_group] = lines[last_group].rstrip() + ",\n"
        order_insert_idx = last_group + 1

    # Insert the later position first so the earlier index stays valid
    add_comma_if_missing(order_insert_idx, order_start)
    lines.insert(order_insert_idx, "    %s,\n" % json.dumps(name))
    print("Added '%s' to customSpritesOrder." % name)

if not in_sprites:
    add_comma_if_missing(sprites_idx, sprites_start)
    entry = "%s: %s\n" % (json.dumps(name), json.dumps({
        "name": display_name,
        "desc": "%s by %s" % (name, author),
        "author": author,
        "group": group,
    }))
    lines.insert(sprites_idx, "    " + entry)
    print("Added '%s' to customSprites." % name)

with open(path, "w", encoding="utf-8") as f:
    f.writelines(lines)
PYEOF
check_rc $? "update custom_sprites.py"

# Git actions in the varia_custom_sprites submodule
log "Running git actions in varia_custom_sprites/"
cd "varia_custom_sprites/" || { log "ERROR: cannot cd to varia_custom_sprites/"; exit 1; }

log "Setting permissions on the new sprite files"
chmod 644 "patches/samus/${name}.ips" "samus_sprites/${name}.png" "sprite_palettes/${name}.py" "sprite_sheets/${name}.png"
check_rc $? "chmod new files"

log "Staging the new sprite files"
git add "patches/samus/${name}.ips" "samus_sprites/${name}.png" "sprite_palettes/${name}.py" "sprite_sheets/${name}.png"
check_rc $? "git add new files"

commit_cmd=(git commit -m "sprite: add ${name} by ${author}"
    "patches/samus/${name}.ips" "samus_sprites/${name}.png"
    "sprite_palettes/${name}.py" "sprite_sheets/${name}.png" "custom_sprites.py")

if [ "$do_commit" -eq 1 ]; then
    log "Committing the new sprite files"
    "${commit_cmd[@]}"
    check_rc $? "git commit"
else
    log "Next step (to run manually): ${commit_cmd[*]}"
fi

log "Done: sprite '$name' added successfully (author: $author, group: $group)."
