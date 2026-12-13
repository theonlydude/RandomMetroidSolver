#!/bin/bash

[ -z "$SPRITE_SOMETHING" ] && SPRITE_SOMETHING=../SpriteSomething
[ -z "$SPRITE_PATCHES" ] && SPRITE_PATCHES=varia_custom_sprites/patches/samus
[ -z "$VANILLA" ] && VANILLA=vanilla.sfc
[ -z "$PYTHON" ] && PYTHON=python3

sheets=$*

[ -z "$sheets" ] && sheets=varia_custom_sprites/sprite_sheets/*.png

set -e

SPRITE_IMAGE=localhost/spritesomething:1.70-flo

# use podman with the sprite image if podman and the image are available
use_podman=0
if command -v podman > /dev/null 2>&1; then
    if podman image exists $SPRITE_IMAGE > /dev/null 2>&1; then
        use_podman=1
    fi
fi

# X11 access for SpriteSomething's GUI toolkit inside the container
x11_opts=()
if [ -n "$DISPLAY" ]; then
    x11_opts+=(-e DISPLAY -v /tmp/.X11-unix:/tmp/.X11-unix:ro)
fi
x11_auth=${XAUTHORITY:-$HOME/.Xauthority}
if [ -f "$x11_auth" ]; then
    x11_opts+=(-e XAUTHORITY=$x11_auth -v $x11_auth:$x11_auth:ro)
fi

# args: sheet, inject rom
function runSpriteSomething() {
    sheet_abs=$(readlink -f $1)
    rom_abs=$(readlink -f $2)
    if [ $use_podman -eq 1 ]; then
        # mount sheet (read-only) and ROM (read-write) at their host paths, plus X11
        podman run --rm "${x11_opts[@]}" -v $sheet_abs:$sheet_abs:ro -v $rom_abs:$rom_abs $SPRITE_IMAGE --cli=1 --sprite=$sheet_abs --mode=inject --dest-filename=$rom_abs --src-filename=$rom_abs
    else
        (
	    cd $SPRITE_SOMETHING
	    python3 SpriteSomething.py --cli=1 --sprite=$sheet_abs --mode=inject --dest-filename=$rom_abs --src-filename=$rom_abs
        )
    fi
}

zero_rom=zero.sfc
ff_rom=ff.sfc

tmp_zero_rom=$(mktemp)
tmp_ff_rom=$(mktemp)

# base ROMs vanilla appended with 0s/FFs up until 4MB
# (we keep a vanilla base for ROM detection by SpriteSomething)
cp $VANILLA ${zero_rom}
cp $VANILLA ${ff_rom}

cat /dev/zero | head -c 1048576 >> ${zero_rom}
cat /dev/zero | tr '\0' '\377' | head -c 1048576 >> ${ff_rom} # ff octal

for sheet in $sheets; do
    sprite=$(basename $sheet .png)
    echo "****** $sprite ******"
    cp $zero_rom $tmp_zero_rom
    cp $ff_rom $tmp_ff_rom
    echo "*** Injecting into zero ROM ..."
    runSpriteSomething $sheet $tmp_zero_rom
    echo "*** Injecting into FF ROM ..."
    runSpriteSomething $sheet $tmp_ff_rom
    ips=${SPRITE_PATCHES}/${sprite}.ips
    echo "*** Generating IPS ..."
    tools/complete_ips.py $VANILLA $tmp_zero_rom $tmp_ff_rom $ips
    tools/clean_sprite_ips.py $ips
    ln -s ${tmp_zero_rom} ${sprite}.sfc
    echo "*** Generating palettes ..."
    tools/gen_sprite_palettes.sh ${sprite}.sfc
    unlink ${sprite}.sfc
    rm -f ${tmp_zero_rom} ${tmp_ff_rom}
done

rm -f ${zero_rom} ${ff_rom}
