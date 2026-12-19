# How it works

## Why the dummy drivers
SDL picks a video and an audio driver by name. On the PS5 none of the real ones (X11, Wayland, ALSA, PulseAudio,
HIDAPI...) has anything to talk to. The **dummy** drivers need nothing,
so the patches turn them into the console's drivers: a game keeps calling `SDL_CreateWindow`, `SDL_GPU...`,
`SDL_OpenAudioDevice`, `SDL_GetJoysticks` and never knows.

Select them with hints, before `SDL_Init`:

    SDL_SetHint(SDL_HINT_VIDEO_DRIVER, "dummy");
    SDL_SetHint(SDL_HINT_AUDIO_DRIVER, "dummy");

Use hints, not `setenv`: SDL keeps its own copy of the environment.

## Video, SDL3 (Vulkan)
RADV (the console's Vulkan driver from PS5_Mesa) is linked into the title; there is no Vulkan loader.
1. `Vulkan_LoadLibrary` gives SDL `<prefix>_vk_proc` as its `vkGetInstanceProcAddr`. That function forwards to
   RADV's `vk_icdGetInstanceProcAddr`, and is the single place every later Vulkan lookup passes (see below).
2. `Vulkan_GetInstanceExtensions` reports `VK_KHR_surface` and `VK_KHR_display`.
3. `Vulkan_CreateSurface` calls `<prefix>_vk_surface`: it lists the display's modes, takes the one that matches the
   window size exactly (best refresh rate), else the smallest that holds it, else the largest, and makes a display
   plane surface.
4. The desktop mode SDL reports comes from `<prefix>_display_size`, so a game that sizes its window from the desktop
   comes up at the resolution you chose (the ports read 1080, 1440 or 2160 from a file in the title's data folder).

Because every Vulkan function the game or SDL_GPU uses is looked up through step 1, the title can **wrap** any of
them: the glue wraps `vkQueuePresentKHR` (to dismiss the launch splash after the first frame and log frame pacing);
other ports added GPU timestamp queries around `vkBeginCommandBuffer`/`vkEndCommandBuffer` and an overlay drawn just
before present.

## Video, SDL2 (software)
SDL2 games that draw into `SDL_GetWindowSurface` or use the software `SDL_Renderer` end every frame in the dummy
driver's `UpdateWindowFramebuffer`. The patch calls `<prefix>_present(pixels, w, h, pitch)` there; the title copies
or scales the 32-bit pixels to the display. The desktop mode (stock: 1024x768) comes from `<prefix>_display_size`.

## Audio
The patch forces the device to 48 kHz, 16-bit, stereo, 1024 frames, and hands each mixed block to
`<prefix>_audio_play`. That function writes to `sceAudioOutOutput` in 256-frame grains, which **blocks**, so the
game's audio thread runs at the console's pace and its clock stays right. A game that asks for another format or
rate is converted by SDL (the SDL3 host test opens a 6-channel 44.1 kHz float stream to check that).

SDL3: `PlayDevice` is added and `WaitDevice` returns at once. SDL2: the stock dummy driver never plays (it returns no
device buffer and only sleeps), so the patch adds the buffer, `PlayDevice` and `WaitDevice`.

## Controller
`scePad` is polled every 4 ms on its own thread and mirrored into an SDL **virtual joystick** of type gamepad, with
every SDL gamepad button and axis. The game opens it like any pad (most take the first one SDL lists). SDL's CMake ties
the virtual joystick to HIDAPI; the patch removes that dependency so it can stay on when HIDAPI is off.

## Leaving
`sdlps5_quit` asks the system to close the title with `sceSystemServiceLoadExec("exit")`. Do not let the game return
from `main` and run destructors: tearing the Vulkan objects down faults inside RADV.
