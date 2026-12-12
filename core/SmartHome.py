"""
SmartHome.py — Smart Home / IoT Control Module for J.A.R.V.I.S
===============================================================
Provides natural-language-driven control over multiple IoT platforms.

Environment Variables
---------------------
Philips Hue:
    HUE_BRIDGE_IP   — IP address of the Hue Bridge (e.g. 192.168.1.10)
    HUE_USERNAME    — Hue API username / developer token

Home Assistant:
    HA_URL          — Full base URL of Home Assistant (e.g. http://homeassistant.local:8123)
    HA_TOKEN        — Long-Lived Access Token from your HA profile

TP-Link Kasa:
    KASA_DEVICE_IPS — Comma-separated IPs for Kasa plugs (e.g. 192.168.1.20,192.168.1.21)
                      Leave blank to let the library auto-discover on the LAN.

Generic HTTP REST:
    HTTP_DEVICE_NAME_URL — Mapping of device-name → control URL, encoded as JSON in .env
                           e.g. {"desk_lamp":"http://192.168.1.30/api/toggle"}

All imports for optional libraries are wrapped in try/except so this module
loads cleanly even when none of the IoT libraries are installed.
"""

from __future__ import annotations

import os
import re
import json
import asyncio
import threading
import time
import logging
from typing import Optional, Dict, Any, List

# ── optional library imports (all guarded) ────────────────────────────────────

# Philips Hue
try:
    from phue import Bridge as HueBridge
    _HUE_AVAILABLE = True
except ImportError:
    HueBridge = None  # type: ignore
    _HUE_AVAILABLE = False

# TP-Link Kasa
try:
    from kasa import SmartPlug, SmartBulb, SmartStrip, Discover
    _KASA_AVAILABLE = True
except ImportError:
    SmartPlug = SmartBulb = SmartStrip = Discover = None  # type: ignore
    _KASA_AVAILABLE = False

# HTTP requests (stdlib urllib used as fallback, but requests is nicer)
try:
    import requests as _requests
    _REQUESTS_AVAILABLE = True
except ImportError:
    _requests = None  # type: ignore
    _REQUESTS_AVAILABLE = False

# dotenv
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# ── logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("SmartHome")

# ── env vars ──────────────────────────────────────────────────────────────────
HUE_BRIDGE_IP  = os.getenv("HUE_BRIDGE_IP", "").strip()
HUE_USERNAME   = os.getenv("HUE_USERNAME", "").strip()
HA_URL         = os.getenv("HA_URL", "").strip().rstrip("/")
HA_TOKEN       = os.getenv("HA_TOKEN", "").strip()
KASA_DEVICE_IPS = [ip.strip() for ip in os.getenv("KASA_DEVICE_IPS", "").split(",") if ip.strip()]
HTTP_DEVICE_MAP_RAW = os.getenv("HTTP_DEVICE_NAME_URL", "").strip()

# ── in-memory simulated device state (demo / fallback) ────────────────────────
_SIMULATED_STATE: Dict[str, Dict[str, Any]] = {
    "living room lights": {"type": "light",  "on": False, "brightness": 100, "color": "white"},
    "bedroom lights":     {"type": "light",  "on": False, "brightness": 100, "color": "white"},
    "desk lamp":          {"type": "light",  "on": False, "brightness": 100, "color": "white"},
    "fan":                {"type": "plug",   "on": False},
    "AC":                 {"type": "plug",   "on": False},
    "TV":                 {"type": "plug",   "on": False},
    "thermostat":         {"type": "climate","temperature": 22},
}

# Colour name → Hue XY / HA colour name mapping
_COLOR_MAP: Dict[str, Dict[str, Any]] = {
    "red":    {"xy": [0.675, 0.322], "ha": "red"},
    "blue":   {"xy": [0.167, 0.040], "ha": "blue"},
    "green":  {"xy": [0.408, 0.517], "ha": "green"},
    "warm":   {"xy": [0.526, 0.413], "ha": "warm_white"},
    "cool":   {"xy": [0.233, 0.330], "ha": "cool_white"},
    "white":  {"xy": [0.313, 0.329], "ha": "white"},
    "purple": {"xy": [0.252, 0.102], "ha": "purple"},
    "yellow": {"xy": [0.431, 0.455], "ha": "yellow"},
    "orange": {"xy": [0.561, 0.403], "ha": "orange"},
    "pink":   {"xy": [0.385, 0.187], "ha": "pink"},
}

# ── helper: HTTP request ──────────────────────────────────────────────────────

def _http_get(url: str, headers: dict = None, timeout: int = 5) -> Optional[dict]:
    """Perform a GET request; returns parsed JSON or None on failure."""
    try:
        if _REQUESTS_AVAILABLE:
            r = _requests.get(url, headers=headers or {}, timeout=timeout)
            r.raise_for_status()
            return r.json() if r.content else {}
        else:
            import urllib.request, urllib.error
            req = urllib.request.Request(url, headers=headers or {})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
    except Exception as exc:
        logger.debug("HTTP GET %s failed: %s", url, exc)
        return None


def _http_post(url: str, data: dict = None, headers: dict = None, timeout: int = 5) -> Optional[dict]:
    """Perform a POST request; returns parsed JSON or None on failure."""
    try:
        payload = json.dumps(data or {}).encode()
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(headers or {})
        if _REQUESTS_AVAILABLE:
            r = _requests.post(url, json=data or {}, headers=hdrs, timeout=timeout)
            r.raise_for_status()
            return r.json() if r.content else {}
        else:
            import urllib.request
            req = urllib.request.Request(url, data=payload, headers=hdrs, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode())
    except Exception as exc:
        logger.debug("HTTP POST %s failed: %s", url, exc)
        return None

# ── Philips Hue helpers ───────────────────────────────────────────────────────

_hue_bridge: Optional[Any] = None
_hue_connected: bool = False

def _get_hue_bridge():
    global _hue_bridge, _hue_connected
    if _hue_connected:
        return _hue_bridge
    if not _HUE_AVAILABLE or not HUE_BRIDGE_IP:
        return None
    try:
        if HUE_USERNAME:
            bridge = HueBridge(HUE_BRIDGE_IP, username=HUE_USERNAME)
        else:
            bridge = HueBridge(HUE_BRIDGE_IP)
        bridge.connect()
        _hue_bridge = bridge
        _hue_connected = True
        logger.info("Philips Hue bridge connected at %s", HUE_BRIDGE_IP)
    except Exception as exc:
        logger.warning("Hue bridge connection failed: %s", exc)
        _hue_bridge = None
    return _hue_bridge


def _hue_control_lights(action: str, brightness: int = None, color: str = None, room: str = None) -> str:
    bridge = _get_hue_bridge()
    if bridge is None:
        return None  # let caller fall through to simulation

    try:
        lights = bridge.lights
        if room:
            lights = [l for l in lights if room.lower() in l.name.lower()]
        if not lights:
            lights = bridge.lights

        for light in lights:
            if action == "on":
                light.on = True
            elif action == "off":
                light.on = False
            elif action == "dim" and brightness is not None:
                light.on = True
                light.brightness = int(brightness / 100 * 254)
            if brightness is not None and action not in ("dim",):
                light.brightness = int(brightness / 100 * 254)
            if color and color.lower() in _COLOR_MAP:
                light.on = True
                light.xy = _COLOR_MAP[color.lower()]["xy"]

        room_str = f" in {room}" if room else ""
        return f"Philips Hue lights{room_str} turned {action}."
    except Exception as exc:
        logger.error("Hue control error: %s", exc)
        return f"Hue error: {exc}"

# ── TP-Link Kasa helpers ──────────────────────────────────────────────────────

_kasa_devices: Dict[str, Any] = {}  # alias → device object
_kasa_initialized = False

def _init_kasa():
    global _kasa_devices, _kasa_initialized
    if _kasa_initialized or not _KASA_AVAILABLE:
        return

    async def _discover():
        devices = {}
        if KASA_DEVICE_IPS:
            for ip in KASA_DEVICE_IPS:
                try:
                    dev = SmartPlug(ip)
                    await dev.update()
                    devices[dev.alias.lower()] = dev
                    logger.info("Kasa device: %s @ %s", dev.alias, ip)
                except Exception as exc:
                    logger.warning("Kasa IP %s: %s", ip, exc)
        else:
            try:
                found = await Discover.discover()
                for ip, dev in found.items():
                    await dev.update()
                    devices[dev.alias.lower()] = dev
                    logger.info("Kasa discovered: %s @ %s", dev.alias, ip)
            except Exception as exc:
                logger.warning("Kasa discovery failed: %s", exc)
        return devices

    try:
        loop = asyncio.new_event_loop()
        _kasa_devices = loop.run_until_complete(_discover())
        loop.close()
    except Exception as exc:
        logger.warning("Kasa init error: %s", exc)
    _kasa_initialized = True


def _kasa_control_plug(device_name: str, action: str) -> Optional[str]:
    _init_kasa()
    if not _kasa_devices:
        return None  # fall through to simulation

    key = device_name.lower()
    # fuzzy match
    target = next((v for k, v in _kasa_devices.items() if key in k or k in key), None)
    if target is None:
        return f"Kasa device '{device_name}' not found. Available: {', '.join(_kasa_devices.keys())}"

    async def _toggle(dev, act):
        await dev.update()
        if act == "on":
            await dev.turn_on()
        else:
            await dev.turn_off()

    try:
        loop = asyncio.new_event_loop()
        loop.run_until_complete(_toggle(target, action))
        loop.close()
        return f"Kasa plug '{device_name}' turned {action}."
    except Exception as exc:
        logger.error("Kasa control error: %s", exc)
        return f"Kasa error: {exc}"

# ── Home Assistant helpers ────────────────────────────────────────────────────

def _ha_headers() -> dict:
    return {"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"}


def _ha_control_lights(action: str, brightness: int = None, color: str = None, room: str = None) -> Optional[str]:
    if not HA_URL or not HA_TOKEN:
        return None

    service_data: Dict[str, Any] = {}
    if room:
        # Try to target area — requires area_id or entity_id containing room name
        service_data["area_id"] = room.lower().replace(" ", "_")
    else:
        service_data["entity_id"] = "all"  # all lights (requires HA group or script)

    if action == "on":
        if brightness is not None:
            service_data["brightness_pct"] = brightness
        if color and color.lower() in _COLOR_MAP:
            service_data["color_name"] = _COLOR_MAP[color.lower()]["ha"]
        url = f"{HA_URL}/api/services/light/turn_on"
    elif action == "off":
        url = f"{HA_URL}/api/services/light/turn_off"
    elif action == "dim" and brightness is not None:
        service_data["brightness_pct"] = brightness
        url = f"{HA_URL}/api/services/light/turn_on"
    else:
        url = f"{HA_URL}/api/services/light/turn_on"

    result = _http_post(url, service_data, _ha_headers())
    if result is not None:
        room_str = f" in {room}" if room else ""
        return f"Home Assistant: lights{room_str} turned {action}."
    return f"Home Assistant: could not reach {HA_URL}."


def _ha_control_entity(entity_id: str, action: str) -> Optional[str]:
    """Turn on/off any HA entity."""
    if not HA_URL or not HA_TOKEN:
        return None
    service = "turn_on" if action == "on" else "turn_off"
    domain = entity_id.split(".")[0] if "." in entity_id else "homeassistant"
    url = f"{HA_URL}/api/services/{domain}/{service}"
    result = _http_post(url, {"entity_id": entity_id}, _ha_headers())
    if result is not None:
        return f"Home Assistant: {entity_id} turned {action}."
    return None


def _ha_set_temperature(temp: int) -> Optional[str]:
    if not HA_URL or not HA_TOKEN:
        return None
    url = f"{HA_URL}/api/services/climate/set_temperature"
    result = _http_post(url, {"entity_id": "climate.thermostat", "temperature": temp}, _ha_headers())
    if result is not None:
        return f"Home Assistant: thermostat set to {temp}°C."
    return None


def _ha_get_states() -> Optional[List[dict]]:
    if not HA_URL or not HA_TOKEN:
        return None
    return _http_get(f"{HA_URL}/api/states", _ha_headers())

# ── Generic HTTP REST helpers ─────────────────────────────────────────────────

_http_device_map: Dict[str, str] = {}

def _load_http_device_map():
    global _http_device_map
    if HTTP_DEVICE_MAP_RAW:
        try:
            _http_device_map = json.loads(HTTP_DEVICE_MAP_RAW)
        except json.JSONDecodeError:
            logger.warning("HTTP_DEVICE_NAME_URL is not valid JSON, skipping.")

_load_http_device_map()


def _http_control_device(device_name: str, action: str) -> Optional[str]:
    key = device_name.lower().replace(" ", "_")
    url = _http_device_map.get(key)
    if not url:
        return None
    result = _http_post(url, {"action": action})
    if result is not None:
        return f"HTTP device '{device_name}' turned {action} via REST."
    return f"HTTP device '{device_name}': no response from {url}."

# ── Simulated state helpers ───────────────────────────────────────────────────

def _sim_control_light(action: str, brightness: int = None, color: str = None, room: str = None) -> str:
    """Update in-memory simulated light state."""
    targets = []
    if room:
        targets = [k for k in _SIMULATED_STATE if room.lower() in k and _SIMULATED_STATE[k]["type"] == "light"]
    if not targets:
        targets = [k for k in _SIMULATED_STATE if _SIMULATED_STATE[k]["type"] == "light"]

    for t in targets:
        dev = _SIMULATED_STATE[t]
        if action == "on":
            dev["on"] = True
        elif action == "off":
            dev["on"] = False
        elif action == "dim" and brightness is not None:
            dev["on"] = True
            dev["brightness"] = brightness
        if brightness is not None:
            dev["brightness"] = brightness
        if color:
            dev["color"] = color
            dev["on"] = True

    room_str = f" in {room}" if room else ""
    note = " [simulated — no hardware configured]"
    if action in ("on", "off"):
        return f"Lights{room_str} turned {action}.{note}"
    elif action == "dim":
        return f"Lights{room_str} dimmed to {brightness}%.{note}"
    elif color:
        return f"Lights{room_str} set to {color}.{note}"
    return f"Lights{room_str} updated.{note}"


def _sim_control_plug(device_name: str, action: str) -> str:
    key = device_name.lower()
    for k in _SIMULATED_STATE:
        if key in k or k in key:
            _SIMULATED_STATE[k]["on"] = (action == "on")
            return f"'{device_name}' turned {action}. [simulated — no hardware configured]"
    _SIMULATED_STATE[key] = {"type": "plug", "on": (action == "on")}
    return f"'{device_name}' turned {action}. [simulated]"


def _configured_platforms() -> List[str]:
    platforms = []

    if HUE_BRIDGE_IP and HUE_USERNAME and _HUE_AVAILABLE:
        platforms.append("Philips Hue")
    if HA_URL and HA_TOKEN:
        platforms.append("Home Assistant")
    if KASA_DEVICE_IPS and _KASA_AVAILABLE:
        platforms.append("TP-Link Kasa")
    if _http_device_map:
        platforms.append("Generic HTTP REST")
    return platforms


def get_smart_home_status() -> dict:
    return {
        "configured_platforms": _configured_platforms(),
        "simulated_devices": {key: dict(value) for key, value in _SIMULATED_STATE.items()},
        "hardware_connected": bool(_configured_platforms()),
    }


def control_lights(action: str, brightness: int | None = None, color: str | None = None, room: str | None = None) -> str:
    for handler in (_ha_control_lights, _hue_control_lights):
        try:
            result = handler(action, brightness, color, room)
            if result:
                return result
        except Exception as exc:
            logger.warning("Smart light provider failed: %s", type(exc).__name__)
    return _sim_control_light(action, brightness, color, room)


def control_plug(device_name: str, action: str) -> str:
    result = _http_control_device(device_name, action)
    if result:
        return result
    result = _kasa_control_plug(device_name, action)
    if result:
        return result
    if HA_URL and HA_TOKEN:
        states = _ha_get_states() or []
        key = device_name.lower().replace(" ", "_")
        for state in states:
            entity_id = str(state.get("entity_id", ""))
            if key in entity_id.lower():
                result = _ha_control_entity(entity_id, action)
                if result:
                    return result
    return _sim_control_plug(device_name, action)


def handle_smart_home_query(query: str) -> str:
    q = str(query or "").strip()
    low = q.lower()
    if not q:
        return "Please specify a smart-home action, Sir."
    if "status" in low or "devices" in low:
        status = get_smart_home_status()
        configured = ", ".join(status["configured_platforms"]) or "none"
        return f"Smart-home status: configured platforms: {configured}. No device command was sent."

    temp_match = re.search(r"(?:set|change)\s+(?:the\s+)?temperature\s+(?:to\s+)?(\d{1,2})", low)
    if temp_match:
        temp = max(10, min(35, int(temp_match.group(1))))
        result = _ha_set_temperature(temp)
        return result or f"No Home Assistant thermostat is configured. Requested temperature: {temp}°C."

    action = "on" if any(x in low for x in ("turn on", "switch on", "enable")) else "off" if any(x in low for x in ("turn off", "switch off", "disable")) else None
    if "dim" in low:
        action = "dim"
    if action is None:
        return "Please say whether to turn a device on or off, dim lights, or set a temperature, Sir."

    bright_match = re.search(r"(\d{1,3})\s*%", low)
    brightness = max(1, min(100, int(bright_match.group(1)))) if bright_match else None
    color = next((name for name in _COLOR_MAP if name in low), None)
    room = next((name for name in ("living room", "bedroom", "kitchen", "office", "desk") if name in low), None)
    if any(w in low for w in ("light", "lamp", "bulb")):
        return control_lights(action, brightness, color, room)

    device = next((name for name in ("fan", "ac", "air conditioner", "tv", "plug", "socket") if name in low), "device")
    return control_plug(device, action)
