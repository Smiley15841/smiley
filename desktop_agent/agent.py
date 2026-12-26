"""
Smiley 2.0 Local Windows Desktop Agent.

Maintains an authenticated outbound connection to the Smiley backend,
supports visible (default) and background execution modes, and executes
strictly allowlisted browser (Playwright), file, dev, and Windows UI actions.
Never runs arbitrary shell or AI-generated scripts.
"""

import base64
import difflib
import io
import os
from pathlib import Path
import shutil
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

# Strictly allowlisted dev commands (no arbitrary powershell/cmd/bash)
ALLOWED_DEV_COMMANDS: dict[str, list[str]] = {
    "pytest": ["pytest", "-q"],
    "npm_build": ["npm.cmd", "run", "build"],
    "npm_typecheck": ["npm.cmd", "run", "typecheck"],
    "npm_test": ["npm.cmd", "test"],
    "git_status": ["git", "status", "--short"],
    "git_diff": ["git", "diff", "--stat"],
    "git_log": ["git", "log", "-n", "10", "--oneline"],
}


def _get_allowed_roots() -> list[Path]:
    env_roots = os.getenv("SMILEY_ALLOWED_ROOTS", "").strip()
    if env_roots:
        return [Path(p.strip()).resolve() for p in env_roots.split(";") if p.strip()]
    home = Path.home()
    return [
        (home / "Documents").resolve(),
        (home / "Desktop").resolve(),
        (home / ".gemini" / "antigravity" / "scratch").resolve(),
    ]


def _resolve_safe_path(raw_path: str) -> Path:
    if not raw_path or not raw_path.strip():
        raise ValueError("Path is required.")
    candidate = Path(raw_path.strip()).expanduser().resolve()
    roots = _get_allowed_roots()
    if not any(candidate == r or r in candidate.parents for r in roots):
        raise ValueError(f"Path '{candidate}' is outside SMILEY_ALLOWED_ROOTS.")
    return candidate


def get_user_jwt() -> str:
    resp = httpx.post(
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        headers={"apikey": SUPABASE_KEY, "Content-Type": "application/json"},
        json={"email": SUPABASE_EMAIL, "password": SUPABASE_PASSWORD},
        timeout=15.0,
    )
    resp.raise_for_status()
    return str(resp.json()["access_token"])


def _execute_browser_action(tool_name: str, args: dict[str, Any], execution_mode: str) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    headless = execution_mode == "background"
    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(CDP_URL)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
        except Exception:
            browser = p.chromium.launch(headless=headless)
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
        if tool_name == "read_page":
            text = page.inner_text("body")[:8000]
            return {"url": page.url, "title": page.title(), "text": text}
        if tool_name == "fill_form":
            fields = args.get("fields") or {}
            if not isinstance(fields, dict):
                raise ValueError("fields must be a selector->value dict.")
            for selector, val in fields.items():
                page.fill(str(selector), str(val))
            if args.get("submit_selector"):
                page.click(str(args["submit_selector"]))
            return {"url": page.url, "filled_selectors": list(fields.keys())}
    raise ValueError(f"Unsupported browser tool: {tool_name}")


def _execute_file_action(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name == "search_files":
        root = _resolve_safe_path(str(args.get("root") or _get_allowed_roots()[-1]))
        pattern = str(args.get("pattern") or "*").strip()
        matches = [str(p) for p in root.rglob(pattern) if ".venv" not in p.parts and "node_modules" not in p.parts][:50]
        return {"root": str(root), "count": len(matches), "files": matches}

    if tool_name == "read_file":
        path = _resolve_safe_path(str(args.get("path") or ""))
        if not path.is_file():
            raise ValueError(f"File not found: {path}")
        content = path.read_text(encoding="utf-8", errors="replace")[:20000]
        return {"path": str(path), "size": path.stat().st_size, "content": content}

    if tool_name == "write_file":
        path = _resolve_safe_path(str(args.get("path") or ""))
        new_content = str(args.get("content") or "")
        old_content = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
        diff = "".join(
            difflib.unified_diff(
                old_content.splitlines(keepends=True),
                new_content.splitlines(keepends=True),
                fromfile=f"a/{path.name}",
                tofile=f"b/{path.name}",
            )
        )[:4000]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new_content, encoding="utf-8")
        return {"path": str(path), "bytes_written": len(new_content.encode("utf-8")), "diff": diff}

    if tool_name == "organize_files":
        op = str(args.get("operation") or "move").lower()
        src = _resolve_safe_path(str(args.get("source") or ""))
        dst = _resolve_safe_path(str(args.get("destination") or ""))
        dst.parent.mkdir(parents=True, exist_ok=True)
        if op in ("move", "rename"):
            shutil.move(str(src), str(dst))
        elif op == "copy":
            if src.is_dir():
                shutil.copytree(str(src), str(dst), dirs_exist_ok=True)
            else:
                shutil.copy2(str(src), str(dst))
        else:
            raise ValueError(f"Unsupported organize operation: {op}")
        return {"operation": op, "source": str(src), "destination": str(dst)}

    if tool_name == "delete_file":
        path = _resolve_safe_path(str(args.get("path") or ""))
        if not path.is_file():
            raise ValueError(f"File not found: {path}")
        path.unlink()
        return {"deleted": str(path)}

    raise ValueError(f"Unsupported file tool: {tool_name}")


def _execute_dev_action(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name == "open_vscode_project":
        folder = _resolve_safe_path(str(args.get("path") or ""))
        if not folder.is_dir():
            raise ValueError(f"Project folder not found: {folder}")
        subprocess.Popen(["code.cmd", str(folder)], shell=False)
        return {"opened_in_vscode": str(folder)}

    if tool_name == "run_dev_command":
        cmd_key = str(args.get("command") or "").strip()
        cmd = ALLOWED_DEV_COMMANDS.get(cmd_key)
        if not cmd:
            raise ValueError(f"Command '{cmd_key}' is not in ALLOWED_DEV_COMMANDS.")
        cwd = _resolve_safe_path(str(args.get("cwd") or _get_allowed_roots()[-1]))
        if not cwd.is_dir():
            raise ValueError(f"Invalid working directory: {cwd}")
        proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=60, shell=False)
        return {
            "command": cmd_key,
            "cwd": str(cwd),
            "returncode": proc.returncode,
            "stdout": proc.stdout[-4000:],
            "stderr": proc.stderr[-2000:],
        }

    raise ValueError(f"Unsupported dev tool: {tool_name}")


def _execute_windows_action(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    if tool_name == "open_app":
        app_key = str(args.get("app_name") or "").strip().lower()
        cmd = WHITELISTED_APPS.get(app_key)
        if not cmd:
            raise ValueError(f"App '{app_key}' is not in WHITELISTED_APPS.")
        subprocess.Popen(cmd, shell=False)
        return {"launched": app_key}

    if tool_name == "open_folder":
        path = _resolve_safe_path(str(args.get("path") or ""))
        if not path.is_dir():
            raise ValueError("Valid existing folder path is required.")
        os.startfile(str(path))  # noqa: S606
        return {"opened_folder": str(path)}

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

    if tool_name == "input_action":
        from pywinauto import keyboard, mouse

        kind = str(args.get("kind") or "").lower()
        if kind == "click":
            x, y = int(args["x"]), int(args["y"])
            mouse.click(coords=(x, y))
            return {"clicked": [x, y]}
        if kind == "scroll":
            x, y = int(args.get("x", 500)), int(args.get("y", 500))
            dist = int(args.get("wheel_dist", -3))
            mouse.scroll(coords=(x, y), wheel_dist=dist)
            return {"scrolled": dist}
        if kind == "type":
            text = str(args.get("text") or "")
            keyboard.send_keys(text, with_spaces=True)
            return {"typed_chars": len(text)}
        raise ValueError(f"Unsupported input_action kind: {kind}")

    if tool_name == "capture_screen":
        from PIL import ImageGrab

        img = ImageGrab.grab()
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return {"width": img.width, "height": img.height, "image_base64": b64}

    raise ValueError(f"Unsupported desktop tool: {tool_name}")


def execute_command(tool_name: str, args: dict[str, Any], execution_mode: str = "visible") -> dict[str, Any]:
    if tool_name in ("open_url", "new_tab", "close_tab", "switch_tab", "list_tabs", "read_page", "fill_form"):
        return _execute_browser_action(tool_name, args, execution_mode)
    if tool_name in ("search_files", "read_file", "write_file", "organize_files", "delete_file"):
        return _execute_file_action(tool_name, args)
    if tool_name in ("open_vscode_project", "run_dev_command"):
        return _execute_dev_action(tool_name, args)
    return _execute_windows_action(tool_name, args)


def main() -> None:
    if not all([SUPABASE_URL, SUPABASE_KEY, SUPABASE_EMAIL, SUPABASE_PASSWORD, AGENT_ID, AGENT_TOKEN]):
        raise RuntimeError("Missing required environment variables in desktop_agent/.env")

    jwt = get_user_jwt()
    print(f"Smiley 2.0 Desktop Agent started for agent_id={AGENT_ID} -> {API_URL}")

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
                        "dev_commands": sorted(ALLOWED_DEV_COMMANDS.keys()),
                        "modes": ["visible", "background"],
                    },
                },
                timeout=90.0,
            )
            if hb.status_code == 401:
                jwt = get_user_jwt()
                continue
            hb.raise_for_status()
            for cmd in hb.json():
                cmd_id = cmd["id"]
                mode = cmd.get("execution_mode", "visible")
                res_headers = {
                    "Authorization": f"Bearer {jwt}",
                    "X-Agent-Id": AGENT_ID,
                    "X-Agent-Token": AGENT_TOKEN,
                }
                try:
                    httpx.post(
                        f"{API_URL}/api/v1/desktop/agent/commands/{cmd_id}/result",
                        headers=res_headers,
                        json={"status": "running", "result": {"execution_mode": mode}},
                        timeout=10.0,
                    )
                    out = execute_command(cmd["tool_name"], cmd.get("arguments") or {}, execution_mode=mode)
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
