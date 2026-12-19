// Shared by the glue files. Build them with -DSDLPS5_PREFIX=yourgame: the hooks are then yourgame_vk_proc,
// yourgame_vk_surface, yourgame_display_size, yourgame_audio_play, which the patched SDL (patches/sdl3.py --prefix
// yourgame) declares as weak symbols.
#pragma once
#ifndef SDLPS5_PREFIX
#error "define SDLPS5_PREFIX, e.g. -DSDLPS5_PREFIX=yourgame (the --prefix given to patches/sdl3.py)"
#endif
#define SDLPS5_CAT2(a, b) a##_##b
#define SDLPS5_CAT(a, b) SDLPS5_CAT2(a, b)
#define SDLPS5_HOOK(name) SDLPS5_CAT(SDLPS5_PREFIX, name)
