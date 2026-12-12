"""
core/NativeEngine.py — High-Performance Native C Bridge for J.A.R.V.I.S
Calls c_modules/jarvis_native.dll for zero-overhead Win32 system diagnostics & audio DSP.
Falls back gracefully to Python builtins if the C binary is unavailable.
"""

import os
import ctypes
from pathlib import Path

_dll_path = Path(__file__).resolve().parent.parent / "c_modules" / "jarvis_native.dll"
_dll = None

class _NativeMetrics(ctypes.Structure):
    _fields_ = [
        ("cpu_percent", ctypes.c_double),
        ("total_ram_mb", ctypes.c_ulonglong),
        ("avail_ram_mb", ctypes.c_ulonglong),
        ("memory_load_percent", ctypes.c_ulong),
    ]

try:
    if _dll_path.exists():
        _dll = ctypes.CDLL(str(_dll_path))
        _dll.get_system_metrics.argtypes = [ctypes.POINTER(_NativeMetrics)]
        _dll.get_system_metrics.restype = None
        _dll.calculate_rms.argtypes = [ctypes.POINTER(ctypes.c_short), ctypes.c_int]
        _dll.calculate_rms.restype = ctypes.c_double
except Exception as e:
    print(f"[NativeEngine] C module initialization notice: {e}")
    _dll = None


def is_native_available() -> bool:
    """Returns True if the compiled C engine is active."""
    return _dll is not None


def get_fast_metrics() -> dict:
    """Returns instantaneous Win32 system hardware metrics in <0.05ms."""
    if _dll:
        m = _NativeMetrics()
        _dll.get_system_metrics(ctypes.byref(m))
        return {
            "ram_pct": int(m.memory_load_percent),
            "ram_free_gb": round(m.avail_ram_mb / 1024.0, 2),
            "ram_total_gb": round(m.total_ram_mb / 1024.0, 2),
            "cpu_pct": round(m.cpu_percent, 1),
            "engine": "native_c"
        }
    # Fallback to psutil
    import psutil
    vm = psutil.virtual_memory()
    return {
        "ram_pct": int(vm.percent),
        "ram_free_gb": round(vm.available / (1024 ** 3), 2),
        "ram_total_gb": round(vm.total / (1024 ** 3), 2),
        "cpu_pct": psutil.cpu_percent(interval=None),
        "engine": "python_psutil"
    }


def compute_audio_rms(samples_array) -> float:
    """Fast audio buffer RMS calculation via C pointer."""
    if _dll and hasattr(samples_array, "ctypes"):
        try:
            ptr = samples_array.ctypes.data_as(ctypes.POINTER(ctypes.c_short))
            return float(_dll.calculate_rms(ptr, len(samples_array)))
        except Exception:
            pass
    import numpy as np
    return float(np.sqrt(np.mean(samples_array.astype(np.float32) ** 2)))
