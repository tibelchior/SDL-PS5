#!/bin/bash
# Applies the patches to copies of SDL and checks on the host (macOS or Linux) that the hooks are really called.
#   test/run-host-tests.sh sdl3 /path/to/SDL3-source
#   test/run-host-tests.sh sdl2 /path/to/SDL2-source
# Needs cmake, ninja and a C compiler. Nothing here needs a console.
set -e
kind=$1; src=$2
[ -d "$src" ] && [ -n "$kind" ] || { sed -n 2,5p "$0"; exit 1; }
here=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
rsync -a --exclude .git "$src"/ "$work/sdl/"
python3 "$here/patches/$kind.py" "$work/sdl" --prefix demo_ps5
python3 "$here/patches/$kind.py" "$work/sdl" --prefix demo_ps5 >/dev/null   # a second run must change nothing
cmake -S "$work/sdl" -B "$work/b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSDL_SHARED=OFF -DSDL_STATIC=ON \
    -DSDL_TEST=OFF -DSDL_TESTS=OFF -DSDL_TEST_LIBRARY=OFF -DSDL_EXAMPLES=OFF -DSDL_VULKAN=ON -DSDL_VIRTUAL_JOYSTICK=ON \
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5 > "$work/configure.log" 2>&1 || { tail -20 "$work/configure.log"; exit 1; }
cmake --build "$work/b" > "$work/build.log" 2>&1 || { grep -E "error" "$work/build.log" | head; exit 1; }
if [ "$(uname)" = Darwin ]; then
  libs="-framework Security -framework UserNotifications -framework Cocoa -framework IOKit -framework CoreFoundation -framework CoreAudio -framework AudioToolbox -framework CoreVideo -framework Carbon -framework ForceFeedback -framework GameController -framework CoreHaptics -framework Metal -framework QuartzCore -framework UniformTypeIdentifiers -framework CoreMedia -framework AVFoundation -framework Foundation -lobjc -liconv"
else
  libs="-lm -ldl -lpthread"
fi
test_c=host_test.c; [ "$kind" = sdl2 ] && test_c=host_test2.c
lib=$(ls "$work"/b/libSDL[23].a)
cc "$here/test/$test_c" -I"$work/sdl/include" -I"$work/b/include" -I"$work/b/include-config-release" "$lib" $libs -o "$work/test"
"$work/test"
echo "(work folder: $work)"
