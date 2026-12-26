"""
Smiley Local Windows Desktop Agent.

Maintains an authenticated outbound connection to the Smiley backend,
executes strictly whitelisted browser (Playwright) and Windows UI actions,
and never runs arbitrary shell or AI-generated scripts.
"""

import base64
import io
import os
import subprocess
import time
from typing import Any

import httpx
from dotenv import load_dotenv

load_dotenv()

API_URL = os.getenv("SMILEY_API_URL", "http://127.0.0.1:8000").rstrip("/")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
SUPABASE_EMAIL = os.getenv("SUPABASE_EMAIL", "")
SUPABASE_PASSWORD = os.getenv("SUPABASE_PASSWORD", "")
AGENT_ID = os.getenv("SMILEY_AGENT_ID", "")
AGENT_TOKEN = os.getenv("SMILEY_AGENT_TOKEN", "")
CDP_URL = os.getenv("CHROME_CDP_URL", "http://127.0.0.1:9222")

# Explicitly whitelisted Windows applications (never arbitrary shell commands)
WHITELISTED_APPS: dict[str, list[str]] = {
    "chrome": ["chrome.exe"],
    "vscode": ["code.cmd", "Code.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "whatsapp": ["explorer.exe", "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"],
}


def get_user_jwt() -> str:
    resp = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_KEY, "Content-Type": "application/json"},
        json={"email": SUPABASE_EMAIL, "password": SUPABASE_PASSWORD},
        timeout=15.0,
    )
    resp.raise_for_status()
    return str(resp.json()["access_token"])


def _execute_browser_action(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(CDP_URL)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
        except Exception:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()

        pages = context.pages
        page = pages[-1] if pages else context.new_page()

        if tool_name == "open_url":
            url = str(args.get("url") or "https://www.google.com")
            page.goto(url, wait_until="domcontentloaded")
            return {"url": page.url, "title": page.title()}
        if tool_name == "new_tab":
            new_page = context.new_page()
            if args.get("url"):
                new_page.goto(str(args["url"]), wait_until="domcontentloaded")
            return {"tabs_count": len(context.pages), "url": new_page.url}
        if tool_name == "close_tab":
            page.close()
            return {"tabs_count": len(context.pages)}
        if tool_name == "list_tabs":
            return {"tabs": [{"index": i, "title": pg.title(), "url": pg.url} for i, pg in enumerate(pages)]}
        if tool_name == "switch_tab":
            idx = int(args.get("index", 0))
            if 0 <= idx < len(pages):
                pages[idx].bring_to_front()
                return {"active_title": pages[idx].title()}
            raise ValueError("Tab index out of range")
    raise ValueError(f"Unsupported browser tool: {tool_name}")


def _execute_windows_action(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name == "open_app":
        app_key = str(args.get("app_name") or "").strip().lower()
        cmd = WHITELISTED_APPS.get(app_key)
        if not cmd:
            raise ValueError(f"App '{app_key}' is not in WHITELISTED_APPS.")
        subprocess.Popen(cmd, shell=False)
        return {"launched": app_key}

    if tool_name == "open_folder":
        path = str(args.get("path") or "").strip()
        if not path or not os.path.isdir(path):
            raise ValueError("Valid existing folder path is required.")
        os.startfile(path)  # noqa: S606
        return {"opened_folder": path}

    if tool_name in ("switch_window", "minimize_window", "maximize_window", "close_app"):
        from pywinauto import Desktop

        title_sub = str(args.get("title") or "").lower()
        windows = Desktop(backend="uia").windows()
        target = next((w for w in windows if title_sub and title_sub in w.window_text().lower()), None)
        if not target:
            raise ValueError(f"No window matching '{title_sub}' found.")
        if tool_name == "switch_window":
            target.set_focus()
        elif tool_name == "minimize_window":
            target.minimize()
        elif tool_name == "maximize_window":
            target.maximize()
        elif tool_name == "close_app":
            target.close()
        return {"window": target.window_text(), "action": tool_name}

    if tool_name == "capture_screen":
        from PIL import ImageGrab

        img = ImageGrab.grab()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return {"width": img.width, "height": img.height, "image_base64_preview": b64[:120] + "..."}

    raise ValueError(f"Unsupported desktop tool: {tool_name}")


def execute_command(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name in ("open_url", "new_tab", "close_tab", "switch_tab", "list_tabs"):
        return _execute_browser_action(tool_name, args)
    return _execute_windows_action(tool_name, args)


def main() -> None:
    if not all([SUPABASE_URL, SUPABASE_KEY, SUPABASE_EMAIL, SUPABASE_PASSWORD, AGENT_ID, AGENT_TOKEN]):
        raise RuntimeError("Missing required environment variables in desktop_agent/.env")

    jwt = get_user_jwt()
    print(f"Smiley Desktop Agent started for agent_id={AGENT_ID} -> {API_URL}")

    while True:
        try:
            headers = {"Authorization": f"Bearer {jwt}", "X-Agent-Token": AGENT_TOKEN}
            hb = httpx.post(
                f"{API_URL}/api/v1/desktop/agent/heartbeat",
                headers=headers,
                json={
                    "agent_id": AGENT_ID,
                    "status": "online",
                    "capabilities": {
                        "browser": "playwright",
                        "apps": sorted(WHITELISTED_APPS.keys()),
                    },
                },
                timeout=90.0,  # a sleeping Render server takes about a minute to wake
            )
            if hb.status_code == 401:
                jwt = get_user_jwt()
                continue
            hb.raise_for_status()
            for cmd in hb.json():
                cmd_id = cmd["id"]
                res_headers = {
                    "Authorization": f"Bearer {jwt}",
                    "X-Agent-Id": AGENT_ID,
                    "X-Agent-Token": AGENT_TOKEN,
                }
                try:
                    out = execute_command(cmd["tool_name"], cmd.get("arguments") or {})
                    httpx.post(
                        f"{API_URL}/api/v1/desktop/agent/commands/{cmd_id}/result",
                        headers=res_headers,
                        json={"status": "completed", "result": out},
                        timeout=15.0,
                    )
                except Exception as exc:
                    httpx.post(
                        f"{API_URL}/api/v1/desktop/agent/commands/{cmd_id}/result",
                        headers=res_headers,
                        json={"status": "failed", "error_message": str(exc)},
                        timeout=15.0,
                    )
        except Exception as exc:
            print(f"Heartbeat error: {exc}")
        time.sleep(3)


if __name__ == "__main__":
    main()
