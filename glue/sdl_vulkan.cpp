// Vulkan for SDL (SDL3 and SDL_GPU, or any SDL3 program that calls SDL_Vulkan_*) on the console.
// RADV is linked into the title (no loader): the patched dummy video driver gets its functions from <prefix>_vk_proc
// and its surface from <prefix>_vk_surface (VK_KHR_display on the one display). Build with -DSDLPS5_PREFIX=yourgame.
//
// The first presented frame also dismisses the launch splash: vkQueuePresentKHR (taken through vkGetDeviceProcAddr)
// is wrapped for that, the order the other ports found to work. Every 300 presented frames one line of pacing
// (average, slowest, how many took over 20 and 33 ms) goes to stderr.
//
// Optional: write 1080, 1440 or 2160 in the environment variable SDLPS5_OUTPUT_HEIGHT before SDL starts (the ports read
// a file named `output` in the title's data folder and set it) to choose the desktop mode; 16:9, default 1080.
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>

#include <chrono>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "sdl_ps5.h"

extern "C" VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vk_icdGetInstanceProcAddr(VkInstance instance, const char *name);
extern "C" int sceSystemServiceHideSplashScreen(void);

// What a loader-less Vulkan consumer calls.
extern "C" VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance instance, const char *name) {
    return vk_icdGetInstanceProcAddr(instance, name);
}

namespace {
void say(const char *format, ...) __attribute__((format(printf, 1, 2)));
void say(const char *format, ...) {
    char text[512];
    va_list args;
    va_start(args, format);
    std::vsnprintf(text, sizeof text, format, args);
    va_end(args);
    std::fprintf(stderr, "[sdl-ps5 vulkan] %s\n", text);
}

int wanted_height() {
    const char *text = std::getenv("SDLPS5_OUTPUT_HEIGHT");
    const long v = text ? std::strtol(text, nullptr, 10) : 0;
    return v >= 480 && v <= 4320 ? int(v) : 1080;
}

PFN_vkGetDeviceProcAddr real_get_device_proc = nullptr;
PFN_vkQueuePresentKHR real_present = nullptr;

VKAPI_ATTR VkResult VKAPI_CALL present_and_dismiss(VkQueue queue, const VkPresentInfoKHR *info) {
    // Frame pacing in the log: every 300 presented frames, the average and the slowest, and how many took over 20 and 33 ms.
    static auto last = std::chrono::steady_clock::now();
    static int frames = 0, over20 = 0, over33 = 0;
    static double sum = 0, worst = 0;
    const VkResult result = real_present(queue, info);
    {
        const auto now = std::chrono::steady_clock::now();
        const double ms = std::chrono::duration<double, std::milli>(now - last).count();
        last = now;
        frames++;
        sum += ms;
        if (ms > worst) worst = ms;
        if (ms > 20.0) over20++;
        if (ms > 33.5) over33++;
        if (frames == 300) {
            say("frames: 300 in %.0f ms (avg %.1f), worst %.1f ms, over 20 ms: %d, over 33 ms: %d", sum, sum / 300, worst, over20, over33);
            frames = over20 = over33 = 0;
            sum = worst = 0;
        }
    }
    static bool done = false;
    if (!done) {
        done = true;
        say("first frame presented (%d); splash dismissed: %d", int(result), sceSystemServiceHideSplashScreen());
    }
    return result;
}

VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL get_device_proc(VkDevice device, const char *name) {
    PFN_vkVoidFunction fn = real_get_device_proc(device, name);
    if (fn && std::strcmp(name, "vkQueuePresentKHR") == 0) {
        real_present = reinterpret_cast<PFN_vkQueuePresentKHR>(fn);
        return reinterpret_cast<PFN_vkVoidFunction>(present_and_dismiss);
    }
    return fn;
}
// The driver's lookups, with the splash wrapper above on vkGetDeviceProcAddr.
VKAPI_ATTR PFN_vkVoidFunction VKAPI_CALL splash_proc(VkInstance instance, const char *name) {
    PFN_vkVoidFunction fn = vk_icdGetInstanceProcAddr(instance, name);
    if (fn && std::strcmp(name, "vkGetDeviceProcAddr") == 0) {
        real_get_device_proc = reinterpret_cast<PFN_vkGetDeviceProcAddr>(fn);
        return reinterpret_cast<PFN_vkVoidFunction>(get_device_proc);
    }
    return fn;
}
}  // namespace

// SDL's Vulkan driver (SDL_GPU or SDL_Vulkan_*) owns the swapchain; every lookup it makes comes through here.
extern "C" void *SDLPS5_HOOK(vk_proc)(void *instance, const char *name) {
    return reinterpret_cast<void *>(splash_proc(static_cast<VkInstance>(instance), name));
}

// The desktop mode SDL reports: 16:9 at the height asked for (data/output), 60 Hz.
extern "C" void SDLPS5_HOOK(display_size)(int *width, int *height, int *hz) {
    *height = wanted_height();
    *width = *height * 16 / 9;
    *hz = 60;
    say("window and display mode wanted: %dx%d", *width, *height);
}

// VK_KHR_display surface of a size: the display's mode that matches exactly (best refresh), else the smallest
// that holds it, else the largest.
extern "C" int SDLPS5_HOOK(vk_surface)(void *instance_handle, int want_w, int want_h, unsigned long long *out) {
    auto instance = static_cast<VkInstance>(instance_handle);
    auto get = [&](const char *name) { return vk_icdGetInstanceProcAddr(instance, name); };
    auto enumerate = reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(get("vkEnumeratePhysicalDevices"));
    auto display_props = reinterpret_cast<PFN_vkGetPhysicalDeviceDisplayPropertiesKHR>(get("vkGetPhysicalDeviceDisplayPropertiesKHR"));
    auto mode_props = reinterpret_cast<PFN_vkGetDisplayModePropertiesKHR>(get("vkGetDisplayModePropertiesKHR"));
    auto create = reinterpret_cast<PFN_vkCreateDisplayPlaneSurfaceKHR>(get("vkCreateDisplayPlaneSurfaceKHR"));
    if (!enumerate || !display_props || !mode_props || !create) {
        say("display functions missing");
        return 1;
    }
    VkPhysicalDevice physical = VK_NULL_HANDLE;
    uint32_t count = 1;
    VkResult r = enumerate(instance, &count, &physical);
    if ((r != VK_SUCCESS && r != VK_INCOMPLETE) || count < 1) {
        say("no physical device (%d)", int(r));
        return 2;
    }
    VkDisplayPropertiesKHR display{};
    count = 1;
    r = display_props(physical, &count, &display);
    if ((r != VK_SUCCESS && r != VK_INCOMPLETE) || count < 1) {
        say("no display (%d)", int(r));
        return 3;
    }
    VkDisplayModePropertiesKHR modes[32];
    count = 32;
    r = mode_props(physical, display.display, &count, modes);
    if ((r != VK_SUCCESS && r != VK_INCOMPLETE) || count < 1) {
        say("no display modes (%d)", int(r));
        return 4;
    }
    uint32_t best = 0;
    bool exact = false, have = false;
    uint64_t best_area = 0;
    for (uint32_t i = 0; i < count; ++i) {
        const auto &p = modes[i].parameters;
        say("display mode %u: %ux%u at %.3f Hz", i, p.visibleRegion.width, p.visibleRegion.height, p.refreshRate / 1000.0);
        const uint64_t area = uint64_t(p.visibleRegion.width) * p.visibleRegion.height;
        const bool same = int(p.visibleRegion.width) == want_w && int(p.visibleRegion.height) == want_h;
        const bool holds = int(p.visibleRegion.width) >= want_w && int(p.visibleRegion.height) >= want_h;
        if (same) {
            if (!exact || p.refreshRate > modes[best].parameters.refreshRate) best = i;
            exact = have = true;
        } else if (!exact && holds && (!have || area < best_area)) {
            best = i; best_area = area; have = true;
        }
    }
    if (!have)
        for (uint32_t i = 0; i < count; ++i) {
            const auto &p = modes[i].parameters;
            const uint64_t area = uint64_t(p.visibleRegion.width) * p.visibleRegion.height;
            if (area > best_area) { best = i; best_area = area; }
        }
    VkDisplaySurfaceCreateInfoKHR sci{VK_STRUCTURE_TYPE_DISPLAY_SURFACE_CREATE_INFO_KHR};
    sci.displayMode = modes[best].displayMode;
    sci.transform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;
    sci.globalAlpha = 1.0f;
    sci.alphaMode = VK_DISPLAY_PLANE_ALPHA_OPAQUE_BIT_KHR;
    sci.imageExtent = modes[best].parameters.visibleRegion;
    VkSurfaceKHR surface = VK_NULL_HANDLE;
    r = create(instance, &sci, nullptr, &surface);
    if (r != VK_SUCCESS) {
        say("vkCreateDisplayPlaneSurfaceKHR failed: %d", int(r));
        return 5;
    }
    say("display surface %ux%u (mode %u%s) for a %dx%d window", sci.imageExtent.width, sci.imageExtent.height, best,
        exact ? "" : ", not an exact match", want_w, want_h);
    *out = reinterpret_cast<unsigned long long>(surface);
    return 0;
}
