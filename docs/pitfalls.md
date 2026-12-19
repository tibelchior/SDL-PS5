# Pitfalls

Each of these cost at least one console run (a person copies files over, plays, and sends back a log). Most are
about what SDL assumes the system has. The last section is not SDL, but every SDL port met it.

## Set up
- **Hints, not `setenv`.** SDL keeps its own copy of the environment, so `setenv("SDL_VIDEODRIVER", ...)` after
  start-up is ignored. `SDL_SetHint(SDL_HINT_VIDEO_DRIVER, "dummy")` works.
- **The virtual joystick is tied to HIDAPI in SDL's CMake** (`dep_option(SDL_VIRTUAL_JOYSTICK ... SDL_HIDAPI)`).
  With HIDAPI off it silently disappears and the game finds no pad. Patched in both scripts.
- **SDL built without haptics fails `SDL_InitSubSystem(JOYSTICK | HAPTIC)`**, and a program that asks for both at once
  quits at input start-up. One port shimmed the call: try again without `SDL_INIT_HAPTIC` if the first call fails.
- **A released trigger is -32768, not 0.** Initialise both trigger axes of the virtual pad to the bottom of the
  range, or every game sees the triggers half pressed. `scePad` gives 0..255; map with `v * 65535 / 255 - 32768`.
- **Do not name your own log like the game's.** SDL's messages and the glue's go to stderr (the title's `ps5.log`);
  one game also writes `mdk.log`, and sharing a name hid half of the story.

## Audio
- **SDL2's dummy audio driver never plays.** It has no device buffer (`GetDeviceBuf` returns NULL) and only sleeps.
  A hook placed only on `PlayDevice` is never reached. The patch supplies a buffer and the three calls.
- **Block in the hook.** If `<prefix>_audio_play` returns at once, the game's audio thread spins and the game's
  clock (often driven by audio) runs fast. `sceAudioOutOutput` blocks per 256-frame grain; if the output could not be
  opened, sleep for the block's duration instead of returning.
- **The mix may be quiet.** An arcade board's mix peaked near 7% of full scale, which is correct for the board and
  too low for a television. `SDL_SetAudioStreamGain` in the game, with a user setting, solved it. Check the level
  before blaming the console.

## Vulkan and SDL_GPU
- **SDL_GPU refuses the console's GPU.** RADV on the console reports conformance version 0 (it is not a certified
  driver) and SDL turns such devices away. The patch accepts it, and also logs, once per start, which feature,
  extension or queue family check a device failed: that was the only way to find the reason.
- **No loader**: hand SDL `vkGetInstanceProcAddr` yourself and set `vkEnumerateInstanceExtensionProperties = NULL`
  in SDL's Vulkan config, as the patch does.
- **The surface size must be a display mode.** Ask `vkGetDisplayModePropertiesKHR`; do not assume the window size is
  one. An exact match is best, then the smallest that holds the window.
- **Dismiss the splash after the first presented frame**, by wrapping `vkQueuePresentKHR` obtained through
  `vkGetDeviceProcAddr`; that is the order the ports found to work.
- **Tear-down faults.** Destroying Vulkan objects in destructors at exit crashed inside RADV (seen on a game's Quit
  item). Save, then `sdlps5_quit`.
- **Your lookup function is a free hook.** Everything the game or SDL_GPU calls passes through `<prefix>_vk_proc`:
  wrap present for pacing, add timestamp queries to measure the GPU (a port's GPU readout stayed at 0% until the
  queries were put on the command buffers the game actually used), or draw an overlay before present.

## Display
- **The stock dummy desktop mode is 1024x768.** A game that sizes itself from the desktop is then 4:3 on a 16:9
  television. Report your own mode with `<prefix>_display_size`.
- **Software SDL2 games** often draw a small picture (640x480) and let SDL scale it. Decide where scaling happens
  (in the game via the desktop mode, or in your `<prefix>_present`) and keep the aspect ratio.

## Controller
- The pad sample is 120 bytes with `connected` at offset 0x4c; the top bit of `buttons` (0x80000000) means the system
  menu has taken the controller. Treat both as "released".
- Opening the pad can fail at first; retry about once a second (the glue does).
- **Rumble and triggers bypass SDL**: the virtual joystick does not reach the motors. One port called
  `scePadSetVibration` directly (two motors, 0 to 255) after `scePadSetVibrationMode`. Tune by playing: drive-board
  force commands of an arcade game turned out to be steering forces, and the pad buzzed on every turn; impacts were
  found instead from the car's speed dropping sharply. Adaptive trigger resistance was built, then removed at the player's request as too heavy.

## Not SDL, but met in every SDL port
- The platform library already wraps `pthread_create`: do not add your own.
- No floating-point `std::from_chars`: use `strtof`.
- `lstat` (and so `std::filesystem::symlink_status`) is refused on the title's own files: use `stat`/`status`.
- There is no executable path: return `/app0/eboot.bin` where code asks for it.
- `pathconf` needs a stub (4096 for `_PC_PATH_MAX`); so does `setpgid`.
- A `dlerror` stub that always returns text makes callers treat every `dlopen` as failed: return a message only when
  something failed.
- Before guessing at a console failure, read the platform library's notes (`libc.h` and `src/*.c` in
  PS5_PayloadSDK) and what other ports did. They list the calls that fault or are refused in titles.
