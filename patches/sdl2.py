#!/usr/bin/env python3
"""Patches SDL2 (2.28.x tested) so its dummy drivers run on the PS5. Idempotent; apply it to a copy.

    patches/sdl2.py SDL_SOURCE_DIR --prefix mygame [--skip video|audio|joystick ...]

Hooks your title provides (weak symbols named <prefix>_<name>, see glue/):
  video:    <prefix>_present(pixels, w, h, pitch)       every SDL_UpdateWindowSurface / software SDL_Renderer frame (XRGB8888)
            <prefix>_display_size(&w, &h, &hz)          the desktop mode SDL reports (stock dummy: 1024x768)
  audio:    <prefix>_audio_play(frames, count)          one mixed block of S16 stereo at 48 kHz; blocks at the console's pace
            <prefix>_log(text)                          optional: one-line audio diagnostics
  joystick: no hook: the virtual joystick no longer needs HIDAPI in SDL's CMake
Without the hooks (a host build) the patched SDL behaves as the stock dummy drivers.
"""
import argparse, pathlib, sys

ap = argparse.ArgumentParser()
ap.add_argument("root")
ap.add_argument("--prefix", required=True, help="symbol prefix of your title's hooks, e.g. ut_ps5")
ap.add_argument("--skip", action="append", default=[], choices=["video", "audio", "joystick"])
args = ap.parse_args()
root = pathlib.Path(args.root)
P = args.prefix

def patch(path, old, new, marker):
    old, new, marker = (t.replace("@P@", P) for t in (old, new, marker))
    p = root / path
    s = p.read_text()
    if marker in s:
        return
    if old not in s:
        sys.exit(f"patch anchor not found in {path}: {old[:60]!r}")
    p.write_text(s.replace(old, new, 1))

if "video" not in args.skip:
    # --- video
    patch("src/video/dummy/SDL_nullframebuffer.c",
          '    /* Send the data to the display */\n',
          '    /* Send the data to the display */\n'
          '    if (@P@_present) { /* PS5 */\n'
          '        @P@_present(surface->pixels, surface->w, surface->h, surface->pitch);\n'
          '    }\n',
          "@P@_present(surface")
    patch("src/video/dummy/SDL_nullframebuffer.c",
          'int SDL_DUMMY_UpdateWindowFramebuffer(',
          '/* PS5: provided by the title (ps5_present.cpp); weak so other builds link without it. */\n'
          'extern void @P@_present(const void *pixels, int width, int height, int pitch) __attribute__((weak));\n\n'
          'int SDL_DUMMY_UpdateWindowFramebuffer(',
          "extern void @P@_present")


    # --- display size: the stock dummy driver reports 1024x768; the title says what it will scan out
    patch("src/video/dummy/SDL_nullvideo.c", '#include "SDL_nullvideo.h"\n',
          '#include "SDL_nullvideo.h"\n'
          'extern void @P@_display_size(int *width, int *height, int *hz) __attribute__((weak)); /* PS5 */\n',
          "extern void @P@_display_size")
    patch("src/video/dummy/SDL_nullvideo.c", '    mode.w = 1024;\n    mode.h = 768;\n',
          '    mode.w = 1024;\n    mode.h = 768;\n'
          '    if (@P@_display_size) { /* PS5 */\n        int hz = 60;\n        @P@_display_size(&mode.w, &mode.h, &hz);\n        mode.refresh_rate = hz;\n    }\n',
          "@P@_display_size(&mode.w")

if "audio" not in args.skip:
    # --- audio
    patch("src/audio/dummy/SDL_dummyaudio.c",
          'static int DUMMYAUDIO_OpenDevice(_THIS, const char *devname)\n{\n',
          '/* PS5: the title provides the console\'s audio output (ps5_io.cpp). */\n'
          'extern void @P@_audio_play(const void *frames, int count) __attribute__((weak));\n\n'
          '/* SDL only plays when the driver hands out a device buffer (the default returns NULL: it just sleeps). */\n'
          'static Uint8 *ps5_buf; static int ps5_buf_size;\n'
          'static Uint8 *DUMMYAUDIO_GetDeviceBuf(_THIS)\n{\n'
          '    if (!@P@_audio_play) return NULL;\n'
          '    if (!ps5_buf || ps5_buf_size != (int)_this->spec.size) {\n'
          '        SDL_free(ps5_buf);\n        ps5_buf_size = (int)_this->spec.size;\n        ps5_buf = (Uint8 *)SDL_calloc(1, ps5_buf_size);\n'
          '    }\n    return ps5_buf;\n}\n\n'
          'static void DUMMYAUDIO_PlayDevice(_THIS)\n{\n'
          '    if (@P@_audio_play && ps5_buf) {\n'
          '        @P@_audio_play(ps5_buf, _this->spec.size / 4); /* S16 stereo frames; blocks at the console\'s pace */\n'
          '    }\n}\n\n'
          'static void DUMMYAUDIO_WaitDevice(_THIS)\n{\n'
          '    if (!@P@_audio_play) {\n        SDL_Delay((_this->spec.samples * 1000) / _this->spec.freq);\n    }\n}\n\n'
          'static int DUMMYAUDIO_OpenDevice(_THIS, const char *devname)\n{\n'
          '    if (@P@_audio_play && !_this->iscapture) {\n'
          '        _this->spec.format = AUDIO_S16SYS;\n        _this->spec.channels = 2;\n'
          '        _this->spec.freq = 48000;\n        _this->spec.samples = 1024;\n    }\n',
          "DUMMYAUDIO_PlayDevice")
    patch("src/audio/dummy/SDL_dummyaudio.c",
          '    impl->OpenDevice = DUMMYAUDIO_OpenDevice;\n',
          '    impl->OpenDevice = DUMMYAUDIO_OpenDevice;\n    impl->GetDeviceBuf = DUMMYAUDIO_GetDeviceBuf;\n    impl->PlayDevice = DUMMYAUDIO_PlayDevice;\n    impl->WaitDevice = DUMMYAUDIO_WaitDevice;\n',
          "impl->PlayDevice")

    # --- audio diagnostics: one line when the device opens, and the first/500th play call (@P@_log -> the title log)
    patch("src/audio/dummy/SDL_dummyaudio.c",
          'extern void @P@_audio_play(const void *frames, int count) __attribute__((weak));\n',
          'extern void @P@_audio_play(const void *frames, int count) __attribute__((weak));\n'
          'extern void @P@_log(const char *text) __attribute__((weak));\n'
          'static void ps5_audio_note(const char *what, int a, int b, int c, int d) {\n'
          '    char line[160];\n'
          '    if (@P@_log) { SDL_snprintf(line, sizeof line, "[sdl audio] %s %d %d %d %d", what, a, b, c, d); @P@_log(line); }\n'
          '}\n',
          "ps5_audio_note")
    patch("src/audio/dummy/SDL_dummyaudio.c",
          '        _this->spec.freq = 48000;\n        _this->spec.samples = 1024;\n    }\n',
          '        _this->spec.freq = 48000;\n        _this->spec.samples = 1024;\n    }\n'
          '    ps5_audio_note("open device, hook/freq/channels/samples", @P@_audio_play != 0, _this->spec.freq, _this->spec.channels, _this->spec.samples);\n',
          "open device, hook")

if "joystick" not in args.skip:
    # --- joystick: the virtual joystick option is tied to HIDAPI; the title feeds it from scePad
    patch("CMakeLists.txt",
          'dep_option(SDL_VIRTUAL_JOYSTICK    "Enable the virtual-joystick driver" ON SDL_HIDAPI OFF)',
          'option(SDL_VIRTUAL_JOYSTICK "Enable the virtual-joystick driver" ON) # PS5: no HIDAPI dependency',
          "PS5: no HIDAPI dependency")

print("sdl2 patches ok")
