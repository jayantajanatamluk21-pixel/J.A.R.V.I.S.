"""
core/Contacts.py — tiny name -> phone number book for WhatsApp commands.

Stored at data/contacts.json as {"name lowercased": "+countrycode number"}.
This is intentionally simple: it only backs the WhatsApp sender/auto-chat
commands in SocialIntegrations.py, not a general address book.
"""

import json
import re
from pathlib import Path
from typing import Optional, Dict

_PATH = Path(__file__).resolve().parent.parent / "data" / "contacts.json"


def _load() -> Dict[str, str]:
    try:
        if _PATH.exists():
            with open(_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save(data: Dict[str, str]) -> None:
    _PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def all_contacts() -> Dict[str, str]:
    return dict(_load())


def get_number(name: str) -> Optional[str]:
    """Case-insensitive exact-name lookup."""
    data = _load()
    return data.get(name.strip().lower())


def add_contact(name: str, number: str) -> str:
    name_clean = name.strip()
    number_clean = re.sub(r"[\s-]", "", number.strip())
    if not re.fullmatch(r"\+?\d{7,15}", number_clean):
        return f"Sir, '{number}' doesn't look like a valid phone number — include the country code, e.g. +919876543210."
    if not number_clean.startswith("+"):
        number_clean = "+" + number_clean
    data = _load()
    data[name_clean.lower()] = number_clean
    _save(data)
    return f"Saved {name_clean} as {number_clean}, Sir."


def remove_contact(name: str) -> str:
    data = _load()
    key = name.strip().lower()
    if key in data:
        del data[key]
        _save(data)
        return f"Removed {name} from your contacts, Sir."
    return f"Sir, I don't have {name} saved."