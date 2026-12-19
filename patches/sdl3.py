#!/usr/bin/env python3
"""Patches SDL3 (3.4.x and 3.5.x tested) so its dummy drivers run on the PS5. Idempotent; apply it to a copy.

    patches/sdl3.py SDL_SOURCE_DIR --prefix mygame [--skip video|audio|joystick|gpu ...]

Every hook the patched SDL calls is a weak symbol named <prefix>_<name>, which your title provides (see glue/):
  video:    <prefix>_vk_proc(instance, name)            vkGetInstanceProcAddr for the linked-in RADV
            <prefix>_vk_surface(instance, w, h, &surface)   a VK_KHR_display surface
            <prefix>_display_size(&w, &h, &hz)          the desktop mode SDL reports
  audio:    <prefix>_audio_play(frames, count)          one mixed block of S16 stereo at 48 kHz; blocks at the console's pace
  gpu:      no hook: only logging and the conformance check (SDL_GPU)
  joystick: no hook: the virtual joystick no longer needs HIDAPI in SDL's CMake
Without the hooks (a host build) the patched SDL behaves as the stock dummy drivers.
"""
import argparse, pathlib, sys

ap = argparse.ArgumentParser()
ap.add_argument("root")
ap.add_argument("--prefix", required=True, help="symbol prefix of your title's hooks, e.g. sr_ps5")
ap.add_argument("--skip", action="append", default=[], choices=["video", "audio", "joystick", "gpu"])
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
    # ---- video: Vulkan on the console's display
    V = "src/video/dummy/SDL_nullvideo.c"
    patch(V, '#include "SDL_nullvideo.h"\n',
          '#include "SDL_nullvideo.h"\n'
          '#include "../SDL_vulkan_internal.h" /* PS5 */\n'
          '\n'
          '/* PS5: provided by the title (ps5_vulkan.cpp); weak so other builds link without them. */\n'
          'extern void *@P@_vk_proc(void *instance, const char *name) __attribute__((weak));\n'
          'extern int @P@_vk_surface(void *instance, int width, int height, unsigned long long *surface) __attribute__((weak));\n'
          'extern void @P@_display_size(int *width, int *height, int *hz) __attribute__((weak));\n',
          "@P@_vk_proc")
    patch(V, 'static bool DUMMY_SetWindowPosition(',
          '#ifdef SDL_VIDEO_VULKAN\n'
          'static bool DUMMY_Vulkan_LoadLibrary(SDL_VideoDevice *_this, const char *path)\n{\n'
          '    if (!@P@_vk_proc) {\n        return SDL_SetError("No Vulkan on this build");\n    }\n'
          '    _this->vulkan_config.vkGetInstanceProcAddr = (SDL_FunctionPointer)@P@_vk_proc;\n'
          '    _this->vulkan_config.vkEnumerateInstanceExtensionProperties = NULL;\n'
          '    SDL_strlcpy(_this->vulkan_config.loader_path, "(linked in)", sizeof(_this->vulkan_config.loader_path));\n'
          '    return true;\n}\n\n'
          'static void DUMMY_Vulkan_UnloadLibrary(SDL_VideoDevice *_this)\n{\n}\n\n'
          'static char const *const *DUMMY_Vulkan_GetInstanceExtensions(SDL_VideoDevice *_this, Uint32 *count)\n{\n'
          '    static const char *const names[] = { VK_KHR_SURFACE_EXTENSION_NAME, VK_KHR_DISPLAY_EXTENSION_NAME };\n'
          '    *count = SDL_arraysize(names);\n    return names;\n}\n\n'
          'static bool DUMMY_Vulkan_CreateSurface(SDL_VideoDevice *_this, SDL_Window *window, VkInstance instance,\n'
          '                                       const struct VkAllocationCallbacks *allocator, VkSurfaceKHR *surface)\n{\n'
          '    unsigned long long handle = 0;\n'
          '    if (!@P@_vk_surface || @P@_vk_surface((void *)instance, window->w, window->h, &handle) != 0) {\n'
          '        return SDL_SetError("The display surface could not be created");\n    }\n'
          '    *surface = (VkSurfaceKHR)(uintptr_t)handle;\n    return true;\n}\n\n'
          'static void DUMMY_Vulkan_DestroySurface(SDL_VideoDevice *_this, VkInstance instance, VkSurfaceKHR surface,\n'
          '                                        const struct VkAllocationCallbacks *allocator)\n{\n'
          '    PFN_vkDestroySurfaceKHR destroy = (PFN_vkDestroySurfaceKHR)@P@_vk_proc((void *)instance, "vkDestroySurfaceKHR");\n'
          '    if (destroy) {\n        destroy(instance, surface, allocator);\n    }\n}\n'
          '#endif\n\n'
          'static bool DUMMY_SetWindowPosition(',
          "DUMMY_Vulkan_LoadLibrary")
    patch(V, '    device->free = DUMMY_DeleteDevice;\n',
          '    device->free = DUMMY_DeleteDevice;\n'
          '#ifdef SDL_VIDEO_VULKAN\n'
          '    if (@P@_vk_proc) {\n'
          '        device->Vulkan_LoadLibrary = DUMMY_Vulkan_LoadLibrary;\n'
          '        device->Vulkan_UnloadLibrary = DUMMY_Vulkan_UnloadLibrary;\n'
          '        device->Vulkan_GetInstanceExtensions = DUMMY_Vulkan_GetInstanceExtensions;\n'
          '        device->Vulkan_CreateSurface = DUMMY_Vulkan_CreateSurface;\n'
          '        device->Vulkan_DestroySurface = DUMMY_Vulkan_DestroySurface;\n'
          '    }\n'
          '#endif\n',
          "device->Vulkan_LoadLibrary")
    patch(V, '    mode.w = 1024;\n    mode.h = 768;\n',
          '    mode.w = 1024;\n    mode.h = 768;\n'
          '    if (@P@_display_size) { /* PS5: the mode the title will scan out */\n'
          '        int hz = 60;\n        @P@_display_size(&mode.w, &mode.h, &hz);\n        mode.refresh_rate = (float)hz;\n    }\n',
          "@P@_display_size(&mode.w")


if "audio" not in args.skip:
    # ---- audio: the console's output
    A = "src/audio/dummy/SDL_dummyaudio.c"
    patch(A, 'static bool DUMMYAUDIO_WaitDevice(SDL_AudioDevice *device)\n{\n',
          '/* PS5: the title provides the console\'s audio output (ps5_io.cpp); it blocks at the console\'s pace. */\n'
          'extern void @P@_audio_play(const void *frames, int count) __attribute__((weak));\n\n'
          'static bool DUMMYAUDIO_PlayDevice(SDL_AudioDevice *device, const Uint8 *buffer, int buflen)\n{\n'
          '    @P@_audio_play(buffer, buflen / 4); /* S16 stereo frames */\n    return true;\n}\n\n'
          'static bool DUMMYAUDIO_WaitDevice(SDL_AudioDevice *device)\n{\n'
          '    if (@P@_audio_play && !device->recording) {\n        return true;\n    }\n',
          "DUMMYAUDIO_PlayDevice")
    patch(A, 'static bool DUMMYAUDIO_OpenDevice(SDL_AudioDevice *device)\n{\n',
          'static bool DUMMYAUDIO_OpenDevice(SDL_AudioDevice *device)\n{\n'
          '    if (@P@_audio_play && !device->recording) {\n'
          '        device->spec.format = SDL_AUDIO_S16;\n        device->spec.channels = 2;\n        device->spec.freq = 48000;\n'
          '        device->sample_frames = 1024;\n        SDL_UpdatedAudioDeviceFormat(device);\n    }\n',
          "device->sample_frames = 1024")
    patch(A, '    impl->GetDeviceBuf = DUMMYAUDIO_GetDeviceBuf;\n',
          '    impl->GetDeviceBuf = DUMMYAUDIO_GetDeviceBuf;\n    if (@P@_audio_play) {\n        impl->PlayDevice = DUMMYAUDIO_PlayDevice;\n    }\n',
          "impl->PlayDevice")

if "joystick" not in args.skip:
    # ---- joystick: the virtual joystick option is tied to HIDAPI in SDL's CMake; the title feeds it from scePad
    patch("CMakeLists.txt",
          'dep_option(SDL_VIRTUAL_JOYSTICK    "Enable the virtual-joystick driver" ON SDL_HIDAPI OFF)',
          'option(SDL_VIRTUAL_JOYSTICK "Enable the virtual-joystick driver" ON) # PS5: no HIDAPI dependency',
          "PS5: no HIDAPI dependency")

if "gpu" not in args.skip:
    # ---- SDL_GPU Vulkan: say why a physical device is refused (the console log is all there is to go on)
    G = "src/gpu/vulkan/SDL_gpu_vulkan.c"
    patch(G, "    if ((!deviceFeatures.independentBlend && features->desiredVulkan10DeviceFeatures.independentBlend) ||",
          '    SDL_LogWarn(SDL_LOG_CATEGORY_GPU, "PS5 device check: independentBlend %d imageCubeArray %d depthClamp %d shaderClipDistance %d drawIndirectFirstInstance %d sampleRateShading %d samplerAnisotropy %d",\n'
          '        (int)deviceFeatures.independentBlend, (int)deviceFeatures.imageCubeArray, (int)deviceFeatures.depthClamp, (int)deviceFeatures.shaderClipDistance,\n'
          '        (int)deviceFeatures.drawIndirectFirstInstance, (int)deviceFeatures.sampleRateShading, (int)deviceFeatures.samplerAnisotropy);\n'
          '    if ((!deviceFeatures.independentBlend && features->desiredVulkan10DeviceFeatures.independentBlend) ||',
          "PS5 device check")
    patch(G, "    allExtensionsSupported = CheckDeviceExtensions(\n        availableExtensions,\n        extensionCount,\n        physicalDeviceExtensions);\n",
          "    allExtensionsSupported = CheckDeviceExtensions(\n        availableExtensions,\n        extensionCount,\n        physicalDeviceExtensions);\n"
          '    SDL_LogWarn(SDL_LOG_CATEGORY_GPU, "PS5 device extensions: %u listed, swapchain %d maintenance1 %d", (unsigned)extensionCount,\n'
          '        (int)physicalDeviceExtensions->KHR_swapchain, (int)physicalDeviceExtensions->KHR_maintenance1);\n',
          "PS5 device extensions")
    patch(G, "        if (!supportsPresent ||\n            !(queueProps[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) {",
          '        SDL_LogWarn(SDL_LOG_CATEGORY_GPU, "PS5 queue family %u: flags 0x%x present %d", (unsigned)i, (unsigned)queueProps[i].queueFlags, (int)supportsPresent);\n'
          "        if (!supportsPresent ||\n            !(queueProps[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) {",
          "PS5 queue family")
    patch(G, "    if (renderer->requireHardwareAcceleration) {\n        if (deviceType != VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU &&",
          '    SDL_LogWarn(SDL_LOG_CATEGORY_GPU, "PS5 device rank: type %d conformant %d requireHardware %d", (int)deviceType, (int)isConformant, (int)renderer->requireHardwareAcceleration);\n'
          "    if (renderer->requireHardwareAcceleration) {\n        if (deviceType != VK_PHYSICAL_DEVICE_TYPE_DISCRETE_GPU &&",
          "PS5 device rank")
    # The console's RADV reports conformance 0 (it is not a certified driver), which SDL turns away.
    patch(G, "    if (!isConformant) {\n        return 0;\n    }",
          "    /* PS5: RADV on the console is not certified (conformanceVersion 0); it is the only GPU, so accept it. */\n    (void)isConformant;",
          "PS5: RADV on the console is not certified")

print("sdl3 patches ok")
