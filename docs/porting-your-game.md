# Porting your game

## 1. Does it fit?
- **SDL2 and software drawing** (surface or `SDL_Renderer` software): easiest: no GPU work, only a present hook.
- **SDL3 with SDL_GPU or Vulkan**: the console's Vulkan (RADV) is real, but check the feature list the log prints
  (see pitfalls). Shaders must exist as SPIR-V; one port needed Microsoft's DXC for HLSL and ran it on the host.
- **OpenGL or Direct3D through SDL**: not covered. A GL ES-on-Vulkan layer exists as a separate project
  (GLES-PS5-GPU).
- Check licences first: the kit does not change that a built title contains the game's code.

## 2. Get it running on a desktop first
Build the game for the host with its own SDL and note what it needs: data folder, config files, command line. The
ports used a host build with `--frames N --capture file.ppm`-style options to test headless; anything similar saves
console runs.

## 3. Patch and build SDL
    python3 patches/sdl3.py build/SDL --prefix mygame     # or patches/sdl2.py
Add `--skip video|audio|joystick|gpu` for parts you do not want (a game that only needs sound uses the audio patch
alone).

Build SDL with the console toolchain file from PS5_PayloadSDK (`toolchain/prospero.cmake`), static. For SDL2 the
ports used these options, all of which are about switching off what the console lacks:

    -DSDL_SHARED=OFF -DSDL_STATIC=ON -DSDL_TEST=OFF
    -DSDL_X11=OFF -DSDL_WAYLAND=OFF -DSDL_KMSDRM=OFF -DSDL_OPENGL=OFF -DSDL_OPENGLES=OFF -DSDL_VULKAN=OFF
    -DSDL_DUMMYVIDEO=ON -DSDL_DUMMYAUDIO=ON -DSDL_DISKAUDIO=OFF
    -DSDL_OSS=OFF -DSDL_ALSA=OFF -DSDL_PULSEAUDIO=OFF -DSDL_PIPEWIRE=OFF -DSDL_JACK=OFF -DSDL_SNDIO=OFF
    -DSDL_DBUS=OFF -DSDL_IBUS=OFF -DSDL_LIBUDEV=OFF -DSDL_HIDAPI=OFF -DSDL_HAPTIC=OFF -DSDL_SENSOR=OFF
    -DSDL_VIRTUAL_JOYSTICK=ON

The SDL3 ports built SDL as part of the game's own CMake project with the same toolchain file (so `SDL_VULKAN` stays
on there: the patched dummy driver needs `SDL_VIDEO_VULKAN`).

## 4. Link the glue
Compile `glue/sdl_vulkan.cpp` (SDL3 Vulkan only) and `glue/sdl_io.cpp` with `-DSDLPS5_PREFIX=mygame`, and link them
with RADV (`vk_icdGetInstanceProcAddr`) and the SDK's `sceAudioOut`, `scePad`, `sceUserService` libraries. SDL2
titles need their own `mygame_present` and `mygame_display_size`; the glue's pad code is SDL3, and the SDL2 equivalent
is `SDL_JoystickAttachVirtual` with `SDL_JoystickSetVirtualAxis/Button`.

In your startup, before the game: set the two hints, set `SDLPS5_OUTPUT_HEIGHT` if you offer a choice, call
`sdlps5_input_start()`. In the game's exit path, after saving: `sdlps5_quit(code)`.

## 5. First console run: what to ask of the log
Put one line in the log for each of: display modes found and the one chosen; SDL's own warnings (set
`SDL_HINT_LOGGING` to `*=info,gpu=debug,video=debug` while bringing it up); sound output opened; controller
opened and connected; frame pacing. A first run that only answers "does it start" is a wasted run.
