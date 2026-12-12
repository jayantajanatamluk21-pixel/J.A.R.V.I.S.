/*
 * c_modules/jarvis_native.c
 * High-performance native C engine for J.A.R.V.I.S on Windows
 * Provides zero-overhead Win32 system diagnostics & audio energy calculation.
 */

#include <windows.h>
#include <psapi.h>
#include <math.h>

#ifdef __cdecl
#define EXPORT __declspec(dllexport)
#else
#define EXPORT
#endif

typedef struct {
    double cpu_percent;
    unsigned long long total_ram_mb;
    unsigned long long avail_ram_mb;
    unsigned long memory_load_percent;
} SystemMetrics;

static FILETIME prev_idle_time = {0};
static FILETIME prev_kernel_time = {0};
static FILETIME prev_user_time = {0};

static unsigned long long filetime_to_ull(const FILETIME* ft) {
    return (((unsigned long long)ft->dwHighDateTime) << 32) | ft->dwLowDateTime;
}

EXPORT void get_system_metrics(SystemMetrics* metrics) {
    if (!metrics) return;

    // 1. Memory metrics via GlobalMemoryStatusEx
    MEMORYSTATUSEX mem_status;
    mem_status.dwLength = sizeof(MEMORYSTATUSEX);
    if (GlobalMemoryStatusEx(&mem_status)) {
        metrics->memory_load_percent = mem_status.dwMemoryLoad;
        metrics->total_ram_mb = mem_status.ullTotalPhys / (1024 * 1024);
        metrics->avail_ram_mb = mem_status.ullAvailPhys / (1024 * 1024);
    }

    // 2. CPU load via GetSystemTimes
    FILETIME idle_time, kernel_time, user_time;
    if (GetSystemTimes(&idle_time, &kernel_time, &user_time)) {
        unsigned long long idle = filetime_to_ull(&idle_time);
        unsigned long long kernel = filetime_to_ull(&kernel_time);
        unsigned long long user = filetime_to_ull(&user_time);

        unsigned long long prev_idle = filetime_to_ull(&prev_idle_time);
        unsigned long long prev_kernel = filetime_to_ull(&prev_kernel_time);
        unsigned long long prev_user = filetime_to_ull(&prev_user_time);

        unsigned long long idle_diff = idle - prev_idle;
        unsigned long long kernel_diff = kernel - prev_kernel;
        unsigned long long user_diff = user - prev_user;
        unsigned long long total_diff = kernel_diff + user_diff;

        if (total_diff > 0 && prev_kernel > 0) {
            metrics->cpu_percent = ((double)(total_diff - idle_diff) / (double)total_diff) * 100.0;
            if (metrics->cpu_percent < 0.0) metrics->cpu_percent = 0.0;
            if (metrics->cpu_percent > 100.0) metrics->cpu_percent = 100.0;
        } else {
            metrics->cpu_percent = 0.0;
        }

        prev_idle_time = idle_time;
        prev_kernel_time = kernel_time;
        prev_user_time = user_time;
    }
}

// 3. Fast Audio RMS energy calculation for Real-Time VAD
EXPORT double calculate_rms(const short* samples, int num_samples) {
    if (!samples || num_samples <= 0) return 0.0;
    double sum = 0.0;
    for (int i = 0; i < num_samples; i++) {
        double val = (double)samples[i];
        sum += val * val;
    }
    return sqrt(sum / (double)num_samples);
}
