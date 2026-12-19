/* Host check of the patched SDL3 dummy drivers (macOS or Linux): the hooks a title would provide are defined here,
   and the program checks that SDL really calls them.   cc test/host_test.c -I$SDL/include -L$SDL_BUILD -lSDL3 */
#include <SDL3/SDL.h>
#include <stdio.h>

/* Mach-O (macOS) cannot leave a weak reference unresolved, so the video hooks are stubbed too; on the PS5 (ELF) they may be absent. */
void *demo_ps5_vk_proc(void *instance, const char *name) { (void)instance; (void)name; return 0; }
int demo_ps5_vk_surface(void *instance, int w, int h, unsigned long long *surface) { (void)instance; (void)w; (void)h; (void)surface; return 1; }

static int audio_calls, audio_frames;
void demo_ps5_audio_play(const void *frames, int count) { (void)frames; audio_calls++; audio_frames += count; SDL_Delay(2); } /* the real hook blocks at the console's pace */
void demo_ps5_display_size(int *w, int *h, int *hz) { *w = 1920; *h = 1080; *hz = 60; }

int main(void) {
    SDL_SetHint(SDL_HINT_VIDEO_DRIVER, "dummy");
    SDL_SetHint(SDL_HINT_AUDIO_DRIVER, "dummy");
    if (!SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_JOYSTICK)) { printf("FAIL init: %s\n", SDL_GetError()); return 1; }
    int count = 0;
    SDL_DisplayID *displays = SDL_GetDisplays(&count);
    const SDL_DisplayMode *mode = count ? SDL_GetDesktopDisplayMode(displays[0]) : NULL;
    printf("desktop mode: %dx%d @ %.0f Hz\n", mode ? mode->w : 0, mode ? mode->h : 0, mode ? mode->refresh_rate : 0);
    int ok = mode && mode->w == 1920 && mode->h == 1080;

    SDL_AudioSpec want = { SDL_AUDIO_F32, 6, 44100 };   /* a game asking for something else: the device is forced to 48 kHz S16 stereo */
    SDL_AudioStream *stream = SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK, &want, NULL, NULL);
    if (!stream) { printf("FAIL audio: %s\n", SDL_GetError()); return 1; }
    SDL_ResumeAudioStreamDevice(stream);
    static float silence[6 * 4096];
    for (int i = 0; i < 40 && audio_calls < 20; i++) { SDL_PutAudioStreamData(stream, silence, sizeof silence); SDL_Delay(10); }
    printf("audio hook: %d calls, %d frames\n", audio_calls, audio_frames);
    ok = ok && audio_calls >= 20;

    SDL_VirtualJoystickDesc desc; SDL_INIT_INTERFACE(&desc);
    desc.type = SDL_JOYSTICK_TYPE_GAMEPAD; desc.naxes = SDL_GAMEPAD_AXIS_COUNT; desc.nbuttons = SDL_GAMEPAD_BUTTON_COUNT;
    SDL_JoystickID id = SDL_AttachVirtualJoystick(&desc);
    printf("virtual joystick: %s\n", id ? "attached" : SDL_GetError());
    ok = ok && id;
    printf(ok ? "PASS\n" : "FAIL\n");
    return ok ? 0 : 1;
}
