# SDL on the PS5

Patches, glue code and notes for running games that use **SDL2 or SDL3** as PS5 homebrew. They come from more than
a dozen ports (a software-rendered racer, an SDL_GPU game, a Vulkan arcade recompilation, a platformer, an adventure
engine, shooters and others) that all needed the same few things from SDL; each time, the previous port's patch was
copied and adapted.

It contains no game code or data and no copy of SDL.

## The idea
The console has no window system, no sound server and no HID layer for SDL to talk to. SDL's **dummy** video and audio
drivers already run anywhere, so the kit makes them useful:

| SDL part | What the patch does | What your title provides |
|---|---|---|
| dummy video (SDL3, Vulkan or SDL_GPU) | Vulkan loader, instance extensions and surface come from your title; desktop mode is the one you choose | `<prefix>_vk_proc`, `<prefix>_vk_surface`, `<prefix>_display_size` (all in [`glue/sdl_vulkan.cpp`](glue/sdl_vulkan.cpp)) |
| dummy video (SDL2, software or SDL_Renderer) | every `SDL_UpdateWindowSurface` frame is handed to you | `<prefix>_present`, `<prefix>_display_size` |
| dummy audio | every mixed block is handed to you; the call blocks at the console's pace | `<prefix>_audio_play` ([`glue/sdl_io.cpp`](glue/sdl_io.cpp), `sceAudioOut`) |
| virtual joystick | no longer tied to HIDAPI in SDL's CMake, so it builds | a thread that mirrors `scePad` into it ([`glue/sdl_io.cpp`](glue/sdl_io.cpp)) |
| SDL_GPU (SDL3) | accepts the console's uncertified RADV, and logs why a device is refused | nothing |

The hooks are weak symbols: without them the patched SDL is the stock dummy driver, so the same source builds on a
desktop for testing.

## What is here
| Path | Contents |
|---|---|
| `patches/sdl3.py`, `patches/sdl2.py` | idempotent patch scripts: `patches/sdl3.py SDL_DIR --prefix yourgame` |
| `glue/` | Vulkan surface and splash handling, pad and sound, a clean exit; built into your title with `-DSDLPS5_PREFIX=yourgame` |
| `test/` | one command that patches a copy of SDL, builds it on the host and checks the hooks are really called |
| `docs/` | [how it works](docs/how-it-works.md), [porting a game](docs/porting-your-game.md), [pitfalls](docs/pitfalls.md) (the part worth reading first) |

## Try it
Host check, no console needed (macOS or Linux with cmake, ninja and a C compiler):

    test/run-host-tests.sh sdl3 /path/to/SDL3-source
    test/run-host-tests.sh sdl2 /path/to/SDL2-source

Each run patches a copy, builds it, then runs a program that defines the hooks and checks that the desktop mode
is yours, audio blocks arrive at your function, presents arrive (SDL2) and a virtual joystick can be attached.

## Status
- Host tests pass on SDL 3.4.16, SDL 3.5.0 and SDL 2.28 (macOS, arm64). A second run of a patch script changes nothing.
- The patch logic is that of titles that ran on a console: the SDL3 Vulkan path (an SDL_GPU game at 1080p to 4K, an arcade
  recompilation at 50 to 60 fps), the SDL2 software path (several ports) and the sound and controller code. **This repository's generic, prefix-driven version of those scripts was not itself run on a
  console**, and the glue files were extracted from the working ones, syntax-checked on the host, and not rebuilt
  into a title here. Expect to fix small things when you first use them.
- SDL 3.4 and 3.5 take the same patch; an SDL release that changes the dummy drivers will make an anchor fail, and
  the script stops with the text it could not find rather than half-patching.

## Using it in your project
1. Copy SDL's source to your build tree and run the patch script with your prefix.
2. Build SDL for the console's toolchain file (see [porting-your-game](docs/porting-your-game.md) for the options
   the ports used) and link it with the glue files, defining `SDLPS5_PREFIX`.
3. Before SDL starts, `SDL_SetHint(SDL_HINT_VIDEO_DRIVER, "dummy")` and the same for audio (hints, not `setenv`).
4. Call `sdlps5_input_start()` once, and `sdlps5_quit(code)` when the game ends.

## License
BSD 2-Clause, copyright (c) 2026 tibelchior: see [LICENSE](LICENSE). Use it freely, including in your own
programs, and keep the copyright notice and license text with the source and with anything you build from it.
A mention of **tibelchior** in your credits is appreciated.

This covers this repository's own code and notes. SDL and the PS5 toolchain keep their own licenses
(see [NOTICE.md](NOTICE.md)).
