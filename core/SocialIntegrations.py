"""
SocialIntegrations.py
---------------------
Voice-triggered messaging & productivity actions, built ONLY on methods that
are legitimate and won't get your accounts locked:

  - WhatsApp : pywhatkit opens YOUR already-logged-in WhatsApp Web session
               and sends a message to a contact. This is the same thing a
               human does by hand, just automated - no password, no token,
               no scraping of other people's data.
  - GitHub   : official GitHub REST API (needs your GITHUB_TOKEN).
               Can read repos/PRs (already in SystemPermissions.py) and,
               here, create an issue or a gist on your behalf.
  - Notion   : official Notion API (needs your NOTION_TOKEN). Can append a
               line to a database/page you configure.

What this deliberately does NOT do, and why
---------------------------------------------
"Full control" of Facebook/Instagram/X/etc. (auto-posting as you, auto-DMing
your contacts, reading your private feed) is NOT implemented, because the
only ways to do that without the official, reviewed API are:
  1. Browser automation that logs in with your saved password and clicks
     around the site pretending to be you, or
  2. Reverse-engineered private endpoints.
Both violate those platforms' Terms of Service and routinely get accounts
flagged or banned, and (1) also means storing your raw password in a config
file on disk - a real security risk. That trade-off isn't worth it, so this
project sticks to each platform's official API within its approved scope:
  - Facebook/Instagram: Meta's Graph API can post to a PAGE you manage once
    you complete Meta's free App Review - see SETUP.md. It cannot act on a
    personal profile.
  - X/Twitter: the free API tier allows posting from your own account with
    your own developer keys - add your keys to .env and extend
    send_tweet() below the same way the WhatsApp function is written.
"""

import os
import datetime
from dotenv import dotenv_values

import core.Contacts as Contacts
import core.WhatsAppAutoChat as WhatsAppAutoChat
from backend.config import settings

env_vars = dotenv_values(".env")
GITHUB_TOKEN = env_vars.get("GITHUB_TOKEN")
NOTION_TOKEN = env_vars.get("NOTION_TOKEN")
NOTION_DATABASE_ID = env_vars.get("NotionDatabaseId") or env_vars.get("NOTION_DATABASE_ID")


def _speak_alert(text: str) -> None:
    """Lets the WhatsApp auto-chat background thread surface a line through
    the normal JARVIS GUI/voice output, without SocialIntegrations needing
    a hard import-time dependency on the frontend."""
    try:
        from frontend.GUI import ShowTextToScreen
        from core.TextToSpeech import TextToSpeech
        ShowTextToScreen(f"{settings.assistant_name} : {text}")
        TextToSpeech(text)
    except Exception as e:
        print(f"[SocialIntegrations] alert error: {e}")


def resolve_contact_number(name_or_number: str) -> "tuple[str, str]":
    """Returns (phone_number, display_name). Raises ValueError if an unknown
    name was given (no raw digits, and not in the saved contact book)."""
    raw = name_or_number.strip()
    digits_only = raw.replace(" ", "").replace("-", "")
    if digits_only.lstrip("+").isdigit() and len(digits_only.lstrip("+")) >= 7:
        return digits_only, raw
    number = Contacts.get_number(raw)
    if number:
        return number, raw
    raise ValueError(
        f"Sir, I don't have a number saved for {raw}. Say something like "
        f"'add contact {raw} number +919876543210' first."
    )


# ---- WhatsApp ---------------------------------------------------------

def send_whatsapp_message(phone_number: str, message: str) -> str:
    """
    phone_number must include country code, e.g. +919876543210
    Opens WhatsApp Web (you must already be logged in once in your default
    browser) and sends instantly. A browser tab will visibly pop up - that
    is pywhatkit's normal, transparent behaviour, not a bug.
    """
    try:
        import pywhatkit
        pywhatkit.sendwhatmsg_instantly(phone_number, message, wait_time=15, tab_close=True)
        return f"Message sent to {phone_number} over WhatsApp, Sir."
    except Exception as e:
        return f"Sir, I could not send that WhatsApp message: {e}"


# ---- GitHub -------------------------------------------------------------

def create_github_issue(repo_full_name: str, title: str, body: str = "") -> str:
    """repo_full_name like 'yourname/yourrepo'"""
    if not GITHUB_TOKEN:
        return "Sir, GITHUB_TOKEN is not configured in .env."
    import requests
    url = f"https://api.github.com/repos/{repo_full_name}/issues"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    r = requests.post(url, headers=headers, json={"title": title, "body": body}, timeout=10)
    if r.status_code == 201:
        return f"Issue '{title}' created on {repo_full_name}, Sir."
    return f"Sir, GitHub returned status {r.status_code}: {r.text[:200]}"


# ---- Notion ---------------------------------------------------------------

def add_notion_task(title: str) -> str:
    if not NOTION_TOKEN or not NOTION_DATABASE_ID:
        return "Sir, NOTION_TOKEN / NotionDatabaseId are not configured in .env."
    import requests
    url = "https://api.notion.com/v1/pages"
    headers = {
        "Authorization": f"Bearer {NOTION_TOKEN}",
        "Notion-Version": "2022-06-28",
        "Content-Type": "application/json",
    }
    payload = {
        "parent": {"database_id": NOTION_DATABASE_ID},
        "properties": {"Name": {"title": [{"text": {"content": title}}]}},
    }
    r = requests.post(url, headers=headers, json=payload, timeout=10)
    if r.status_code == 200:
        return f"Added '{title}' to your Notion database, Sir."
    return f"Sir, Notion returned status {r.status_code}: {r.text[:200]}"


# ---- Natural-language router used by Main.py ------------------------------
import re

# Single one-off message, to a raw phone number OR a saved contact name:
#   "send whatsapp message to +919876543210 saying running late"
#   "send a whatsapp message to Sreyan saying running late"
#   "whatsapp Sreyan saying hey what's up"
#   "tell Sreyan on whatsapp I'm on my way"
_WA_RE = re.compile(
    r"(?:send|whatsapp)\s+(?:a\s+)?(?:whatsapp\s+)?message\s+to\s+(\+?[\w][\w\s-]{1,30}?)\s*(?:saying|that says|:)?\s*(.*)",
    re.I,
)
_WA_TELL_RE = re.compile(
    r"(?:tell|text|message)\s+([\w\s]{2,30}?)\s+on\s+whatsapp\s*(?:saying|that says|:)?\s*(.*)",
    re.I,
)

# Saving a contact: "add contact Sreyan number +919876543210"
_WA_ADD_CONTACT_RE = re.compile(
    r"(?:add|save)\s+(?:a\s+)?contact\s+([\w\s]{2,30}?)\s+(?:number|phone|as)\s*(\+?\d[\d\s-]{6,})",
    re.I,
)

# Ongoing back-and-forth relay with a named contact via WhatsApp Desktop:
#   "talk to Sreyan on whatsapp" / "chat with my friend Sreyan on whatsapp"
_WA_TALK_RE = re.compile(
    r"(?:talk\s+(?:to|with)|chat\s+with|start\s+chatting\s+with|have\s+a\s+conversation\s+with)\s+"
    r"(?:my\s+friend\s+)?([\w\s]{2,30}?)\s+on\s+whatsapp",
    re.I,
)
_WA_STOP_TALK_RE = re.compile(
    r"stop\s+(?:talking\s+to|chatting\s+with)\s+([\w\s]{2,30}?)\s+on\s+whatsapp",
    re.I,
)

_GH_ISSUE_RE = re.compile(r"create (?:a )?(?:github )?issue (?:on|in) ([\w.-]+/[\w.-]+)\s*(?:titled|called|:)?\s*(.*)", re.I)
_NOTION_ADD_RE = re.compile(r"add (?:a )?(?:notion )?task\s*(?:called|titled|:)?\s*(.*)", re.I)


def handle_command(query: str):
    """Returns (handled: bool, requires_sensitive: bool, action_fn)."""

    # Stop an active auto-chat first, so "stop talking to X on whatsapp"
    # never gets mistaken for "talk to X on whatsapp".
    m = _WA_STOP_TALK_RE.search(query)
    if m:
        name = m.group(1).strip()
        return True, False, lambda: WhatsAppAutoChat.stop_auto_chat(name)

    m = _WA_TALK_RE.search(query)
    if m:
        name = m.group(1).strip()
        return True, True, lambda: WhatsAppAutoChat.start_auto_chat(
            name, username=settings.user_name, alert_callback=_speak_alert
        )

    m = _WA_ADD_CONTACT_RE.search(query)
    if m:
        name, number = m.group(1).strip(), m.group(2).strip()
        return True, False, lambda: Contacts.add_contact(name, number)

    m = _WA_RE.search(query) or _WA_TELL_RE.search(query)
    if m:
        target, msg = m.group(1).strip(), (m.group(2).strip() or "Hello from JARVIS!")

        def _send():
            try:
                number, display_name = resolve_contact_number(target)
            except ValueError as e:
                return str(e)
            return send_whatsapp_message(number, msg)

        return True, True, _send

    m = _GH_ISSUE_RE.search(query)
    if m:
        repo, title = m.group(1), (m.group(2).strip() or "New issue from JARVIS")
        return True, True, lambda: create_github_issue(repo, title)

    m = _NOTION_ADD_RE.search(query)
    if m:
        title = m.group(1).strip() or f"Task {datetime.datetime.now():%Y-%m-%d %H:%M}"
        return True, True, lambda: add_notion_task(title)

    return False, False, None