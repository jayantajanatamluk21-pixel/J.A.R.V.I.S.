"""Shared microphone device discovery for multi-mic / virtual-mic setups."""
import os
from typing import List, Optional


def get_mic_device_indices() -> List[Optional[int]]:
    """
    Returns a list of sounddevice input indices to monitor.
    - MIC_DEVICE_INDEX="1,2" -> [1, 2]
    - MIC_DEVICE_INDEX="2"   -> [2]
    - MIC_DEVICE_INDEX="auto" (or unset) -> auto-detects active physical & virtual mics
    """
    raw = os.getenv("MIC_DEVICE_INDEX", "auto").strip()
    if raw and raw.lower() != "auto":
        indices: List[Optional[int]] = []
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                indices.append(int(part))
        if indices:
            return indices

    try:
        import sounddevice as sd
        devices = sd.query_devices()
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else sd.default.device
        selected: List[Optional[int]] = []
        seen_prefixes = set()

        # Prefer MME hostapi (hostapi == 0) to avoid duplicate WASAPI/WDM-KS entries
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) <= 0:
                continue
            if dev.get("hostapi", 0) != 0:
                continue
            name = dev.get("name", "")
            low = name.lower()
            if any(skip in low for skip in ("sound mapper", "primary sound", "stereo mix", "line in")):
                continue
            prefix = low[:14]
            if prefix not in seen_prefixes:
                seen_prefixes.add(prefix)
                selected.append(idx)

        if isinstance(default_in, int) and default_in >= 0 and default_in not in selected:
            dname = devices[default_in].get("name", "").lower()
            if "sound mapper" not in dname and "primary sound" not in dname:
                selected.insert(0, default_in)

        return selected if selected else [None]
    except Exception:
        return [None]
