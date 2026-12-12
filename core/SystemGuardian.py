"""
SystemGuardian.py
-----------------
Autonomous background health and hardware monitor for J.A.R.V.I.S.
Monitors CPU, RAM, Disk, and Battery levels.
Provides proactive alerts and the Daily Briefing Protocol.
"""

import time
import datetime
import threading
import psutil
from backend.config import settings

Username = settings.user_name
AssistantName = settings.assistant_name

_last_ram_warning = 0
_last_battery_warning = 0


def get_system_health() -> dict:
    """Returns real-time hardware metrics using native C engine where available."""
    try:
        from core.NativeEngine import get_fast_metrics
        nm = get_fast_metrics()
        cpu_pct = nm["cpu_pct"]
        ram_pct = nm["ram_pct"]
        ram_free_gb = nm["ram_free_gb"]
    except Exception:
        cpu_pct = psutil.cpu_percent(interval=0.2)
        ram = psutil.virtual_memory()
        ram_pct = ram.percent
        ram_free_gb = round(ram.available / (1024 ** 3), 2)

    disk = psutil.disk_usage("C:\\")
    battery = psutil.sensors_battery()
    bat_pct = battery.percent if battery else None
    power_plugged = battery.power_plugged if battery else None

    # Top memory consumer process
    top_proc = "None"
    try:
        procs = sorted(psutil.process_iter(['name', 'memory_percent']), key=lambda p: p.info.get('memory_percent') or 0, reverse=True)
        if procs:
            top_proc = procs[0].info.get('name', 'Unknown')
    except Exception:
        pass

    return {
        "cpu_pct": cpu_pct,
        "ram_pct": ram_pct,
        "ram_free_gb": ram_free_gb,
        "disk_free_gb": round(disk.free / (1024 ** 3), 1),
        "battery_pct": bat_pct,
        "battery_charging": power_plugged,
        "top_process": top_proc,
    }


def get_system_health_report() -> str:
    """Formatted human-readable health summary."""
    h = get_system_health()
    report = (
        f"Sir, system diagnostics report:\n"
        f"• CPU Load: {h['cpu_pct']}%\n"
        f"• Memory Utilization: {h['ram_pct']}% ({h['ram_free_gb']} GB available)\n"
        f"• C: Drive Space: {h['disk_free_gb']} GB free\n"
        f"• Highest Consumption Process: {h['top_process']}"
    )
    if h['battery_pct'] is not None:
        status = "Charging" if h['battery_charging'] else "Discharging"
        report += f"\n• Battery: {h['battery_pct']}% ({status})"
    else:
        report += "\n• Battery: No battery detected (running on AC power)"
    return report


def get_daily_briefing() -> str:
    """The morning/daily protocol briefing."""
    now = datetime.datetime.now()
    h = get_system_health()
    greeting = "Good morning" if now.hour < 12 else ("Good afternoon" if now.hour < 18 else "Good evening")
    user_salutation = f", {Username}" if Username and Username.lower() != "sir" else ", Sir"

    msg = (
        f"{greeting}{user_salutation}. All operational systems are functional.\n"
        f"Today is {now.strftime('%A, %B %d, %Y')}, current time is {now.strftime('%I:%M %p')}.\n"
        f"Memory utilization is at {h['ram_pct']}%, with {h['ram_free_gb']} GB available. "
    )
    if h['battery_pct'] is not None and not h['battery_charging'] and h['battery_pct'] < 30:
        msg += f"Warning: your battery is at {h['battery_pct']}%, please consider connecting your power adapter."
    else:
        msg += "Workstation performance is optimal. Standing by for your instructions."
    return msg


def check_proactive_alerts(alert_callback=None):
    """Checks for critical threshold breaches and triggers proactive alerts."""
    global _last_ram_warning, _last_battery_warning
    now = time.time()
    h = get_system_health()

    # RAM > 90% check (cooldown: 5 minutes)
    if h["ram_pct"] >= 90 and (now - _last_ram_warning > 300):
        _last_ram_warning = now
        msg = f"Sir, warning: Memory usage has reached {h['ram_pct']}%. Process '{h['top_process']}' is consuming significant memory."
        if alert_callback:
            alert_callback(msg)

    # Battery < 20% discharging check (cooldown: 10 minutes)
    if h["battery_pct"] is not None and not h["battery_charging"] and h["battery_pct"] <= 20 and (now - _last_battery_warning > 600):
        _last_battery_warning = now
        msg = f"Sir, battery alert: Power level has dropped to {h['battery_pct']}%. Please connect your charger."
        if alert_callback:
            alert_callback(msg)


def start_guardian_thread(alert_callback=None):
    """Starts the background monitoring daemon."""
    def _loop():
        while True:
            try:
                check_proactive_alerts(alert_callback)
            except Exception:
                pass
            time.sleep(30)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
    return t


if __name__ == "__main__":
    print(get_system_health_report())
    print("\n" + get_daily_briefing())
