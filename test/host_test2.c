/* Host check of the patched SDL2 dummy drivers (see host_test.c for SDL3). */
#include <SDL2/SDL.h>
#include <stdio.h>

static int audio_calls, presents, last_w, last_h;
void demo_ps5_audio_play(const void *frames, int count) { (void)frames; (void)count; audio_calls++; SDL_Delay(5); }
void demo_ps5_present(const void *pixels, int w, int h, int pitch) { (void)pixels; (void)pitch; presents++; last_w = w; last_h = h; }
void demo_ps5_display_size(int *w, int *h, int *hz) { *w = 1920; *h = 1080; *hz = 60; }
void demo_ps5_log(const char *text) { printf("log: %s\n", text); }

int main(void) {
    SDL_SetHint(SDL_HINT_VIDEODRIVER, "dummy");
    SDL_SetHint("SDL_AUDIODRIVER", "dummy");
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_JOYSTICK) != 0) { printf("FAIL init: %s\n", SDL_GetError()); return 1; }
    SDL_DisplayMode mode;
    SDL_GetDesktopDisplayMode(0, &mode);
    printf("desktop mode: %dx%d\n", mode.w, mode.h);
    int ok = mode.w == 1920 && mode.h == 1080;
    SDL_Window *window = SDL_CreateWindow("t", 0, 0, 640, 480, 0);
    SDL_Surface *surface = SDL_GetWindowSurface(window);
    for (int i = 0; i < 3; i++) SDL_UpdateWindowSurface(window);
    printf("present hook: %d calls, %dx%d\n", presents, last_w, last_h);
    ok = ok && presents == 3 && last_w == 640;
    (void)surface;
    SDL_AudioSpec want = {0}, have;
    want.freq = 44100; want.format = AUDIO_F32; want.channels = 2; want.samples = 512;
    SDL_AudioDeviceID dev = SDL_OpenAudioDevice(NULL, 0, &want, &have, SDL_AUDIO_ALLOW_ANY_CHANGE);
    SDL_PauseAudioDevice(dev, 0);
    SDL_Delay(300);
    printf("audio hook: %d calls; device %d Hz, %d channels\n", audio_calls, have.freq, have.channels);
    ok = ok && audio_calls > 10;
    int id = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX, SDL_CONTROLLER_BUTTON_MAX, 0);
    printf("virtual joystick: %s\n", id >= 0 ? "attached" : SDL_GetError());
    ok = ok && id >= 0;
    printf(ok ? "PASS\n" : "FAIL\n");
    return ok ? 0 : 1;
}
