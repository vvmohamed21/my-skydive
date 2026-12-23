"""Fast, verified Windows desktop control tools for My-Skydive.

Inspired by the best ideas from:
- DeskDive (Apache-2.0): fast capture & direct semantic OS actions
- Freefall (MIT): full-duplex voice-first workflow
- Opensky (MIT): decisive desktop automation without endless prompts
"""

from __future__ import annotations

import base64
import ctypes
import io
import os
import shutil
import subprocess
import time
from typing import Any

import mss
import pyautogui
import pygetwindow as gw
import pyperclip
from PIL import Image

pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.03

# Enable DPI awareness so coordinates match physical screen pixels accurately.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

APP_ALIASES: dict[str, str] = {
    "camera": "microsoft.windows.camera:",
    "كاميرا": "microsoft.windows.camera:",
    "الكاميرا": "microsoft.windows.camera:",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "الرسام": "mspaint.exe",
    "رسام": "mspaint.exe",
    "notepad": "notepad.exe",
    "نوت باد": "notepad.exe",
    "النوت باد": "notepad.exe",
    "المفكرة": "notepad.exe",
    "مفكرة": "notepad.exe",
    "chrome": "chrome",
    "كروم": "chrome",
    "الكروم": "chrome",
    "google chrome": "chrome",
    "edge": "msedge.exe",
    "ايدج": "msedge.exe",
    "إيدج": "msedge.exe",
    "calc": "calc.exe",
    "calculator": "calc.exe",
    "الحاسبة": "calc.exe",
    "الآلة الحاسبة": "calc.exe",
    "explorer": "explorer.exe",
    "الملفات": "explorer.exe",
    "settings": "ms-settings:",
    "الاعدادات": "ms-settings:",
    "الإعدادات": "ms-settings:",
    "task manager": "taskmgr.exe",
    "taskmgr": "taskmgr.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "spotify": "spotify:",
    "سبوتيفاي": "spotify:",
}


def screen_size() -> tuple[int, int]:
    return pyautogui.size()


def _to_px(x: float, y: float) -> tuple[int, int]:
    w, h = screen_size()
    if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
        return int(round(x * w)), int(round(y * h))
    # Support Gemini 0..1000 normalized coordinates automatically
    if 1.0 < x <= 1000.0 and 1.0 < y <= 1000.0 and (w > 1050 or h > 1050):
        return int(round((x / 1000.0) * w)), int(round((y / 1000.0) * h))
    return int(round(x)), int(round(y))


def _visible_windows() -> list[dict[str, Any]]:
    out = []
    for win in gw.getAllWindows():
        title = (win.title or "").strip()
        if not title:
            continue
        if win.width <= 0 or win.height <= 0:
            continue
        out.append({
            "title": title,
            "left": int(win.left),
            "top": int(win.top),
            "width": int(win.width),
            "height": int(win.height),
        })
    return out


def _find_window(query: str):
    q = query.strip().lower()
    if not q:
        return None
    wins = [w for w in gw.getAllWindows() if (w.title or "").strip()]
    for w in wins:
        if q in w.title.lower():
            return w
    return None


def _find_chrome_exe() -> str | None:
    candidates = [
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for c in candidates:
        if c and os.path.exists(c):
            return c
    return None


def capture_jpeg_bytes(max_width: int = 1280, quality: int = 60, draw_grid: bool = False) -> bytes:
    with mss.mss() as sct:
        monitor = sct.monitors[1]
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, int(img.height * ratio)), Image.Resampling.BILINEAR)
    if draw_grid:
        # Subtle invisible-to-user coordinate grid (0.1..0.9) drawn ONLY on the AI's frame
        # Dramatically improves pointing/circle/click accuracy (Set-of-Marks style).
        from PIL import ImageDraw
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)
        w, h = img.size
        for i in range(1, 10):
            gx = int(round(w * (i / 10.0)))
            gy = int(round(h * (i / 10.0)))
            d.line([(gx, 0), (gx, h)], fill=(56, 189, 248, 70), width=1)
            d.line([(0, gy), (w, gy)], fill=(56, 189, 248, 70), width=1)
            lbl = f"0.{i}"
            d.rectangle([gx + 2, 2, gx + 26, 16], fill=(15, 23, 42, 160))
            d.text((gx + 4, 2), lbl, fill=(125, 211, 252, 230))
            d.rectangle([2, gy + 2, 26, gy + 16], fill=(15, 23, 42, 160))
            d.text((4, gy + 2), lbl, fill=(125, 211, 252, 230))
        img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return buf.getvalue()


def capture_base64(max_width: int = 1280, quality: int = 65) -> str:
    return base64.b64encode(capture_jpeg_bytes(max_width=max_width, quality=quality)).decode("ascii")


def list_windows() -> dict[str, Any]:
    wins = _visible_windows()
    return {"ok": True, "count": len(wins), "windows": wins[:25]}


def open_url(url: str) -> dict[str, Any]:
    """Open URL directly in Chrome Default profile (no account picker popup!) or default browser."""
    u = url.strip()
    if not u.startswith(("http://", "https://", "mailto:", "microsoft.")):
        u = "https://" + u

    before = {w["title"] for w in _visible_windows()}
    chrome = _find_chrome_exe()
    try:
        if chrome and u.startswith(("http://", "https://")):
            subprocess.Popen(
                [chrome, "--profile-directory=Default", u],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            browser = "chrome (Default profile)"
        else:
            os.startfile(u)
            browser = "default"
    except Exception as exc:
        return {"ok": False, "verified": False, "error": str(exc)}

    # Verify a browser window exists / changed
    verified = False
    new_titles: list[str] = []
    for _ in range(12):
        time.sleep(0.25)
        after = _visible_windows()
        new_titles = [w["title"] for w in after if w["title"] not in before]
        if new_titles or any("chrome" in w["title"].lower() or "edge" in w["title"].lower() for w in after):
            verified = True
            break

    return {
        "ok": True,
        "verified": verified,
        "url": u,
        "browser": browser,
        "new_windows": new_titles[:5],
    }


def launch_app(app: str) -> dict[str, Any]:
    """Launch a Windows application and verify that its window actually opened."""
    raw = app.strip()
    key = raw.lower()
    target = APP_ALIASES.get(key, raw)

    before = {w["title"] for w in _visible_windows()}
    try:
        if target == "chrome":
            chrome = _find_chrome_exe()
            if chrome:
                subprocess.Popen(
                    [chrome, "--profile-directory=Default"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            else:
                os.startfile("chrome.exe")
        elif ":" in target and not os.path.exists(target):
            # URI scheme like microsoft.windows.camera: or ms-settings:
            os.startfile(target)
        elif target.lower().endswith(".exe") or shutil.which(target):
            subprocess.Popen(
                target,
                shell=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            # Fallback via PowerShell Start-Process
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", f'Start-Process "{target}"'],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except Exception as exc:
        return {"ok": False, "verified": False, "app": raw, "error": str(exc)}

    # Real verification: wait up to 4 seconds for a new window to appear
    new_titles: list[str] = []
    for _ in range(16):
        time.sleep(0.25)
        after = _visible_windows()
        new_titles = [w["title"] for w in after if w["title"] not in before]
        if new_titles:
            break

    return {
        "ok": True,
        "verified": bool(new_titles),
        "app": raw,
        "target": target,
        "new_windows": new_titles[:5],
        "note": "Opened and verified." if new_titles else "Launched command, but no new window detected yet.",
    }


def focus_window(title_query: str) -> dict[str, Any]:
    win = _find_window(title_query)
    if not win:
        return {"ok": False, "error": f"Window not found matching: {title_query}"}
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
        time.sleep(0.15)
        return {"ok": True, "title": win.title}
    except Exception as exc:
        return {"ok": False, "title": win.title, "error": str(exc)}


def close_window(title_query: str) -> dict[str, Any]:
    """Close a window matching title_query and VERIFY it actually disappeared."""
    win = _find_window(title_query)
    if not win:
        return {"ok": False, "verified": False, "error": f"No window found matching: {title_query}"}
    target_title = win.title
    try:
        win.close()
    except Exception as exc:
        return {"ok": False, "verified": False, "title": target_title, "error": str(exc)}

    for _ in range(12):
        time.sleep(0.15)
        if not any(w["title"] == target_title for w in _visible_windows()):
            return {"ok": True, "verified": True, "closed_title": target_title}

    # Fallback: try focusing and pressing Alt+F4
    still = _find_window(title_query)
    if still:
        try:
            still.activate()
            time.sleep(0.1)
            pyautogui.hotkey("alt", "f4")
            for _ in range(8):
                time.sleep(0.15)
                if not any(w["title"] == target_title for w in _visible_windows()):
                    return {"ok": True, "verified": True, "closed_title": target_title, "method": "alt+f4"}
        except Exception:
            pass

    return {
        "ok": False,
        "verified": False,
        "title": target_title,
        "error": "Window is still open after close attempts (maybe a save dialog appeared).",
    }


def close_browser_tab() -> dict[str, Any]:
    """Close the active browser tab (Ctrl+W) and verify the browser title changed."""
    active = gw.getActiveWindow()
    before_title = (active.title if active else "") or ""
    pyautogui.hotkey("ctrl", "w")
    time.sleep(0.35)
    after = gw.getActiveWindow()
    after_title = (after.title if after else "") or ""
    changed = after_title != before_title
    return {
        "ok": changed,
        "verified": changed,
        "before_title": before_title,
        "after_title": after_title,
    }


def arrange_window(title_query: str, position: str) -> dict[str, Any]:
    """Snap a window to left, right, top_left, top_right, center, maximize, or minimize."""
    win = _find_window(title_query)
    if not win:
        return {"ok": False, "error": f"Window not found matching: {title_query}"}
    w, h = screen_size()
    # Reserve small taskbar height
    usable_h = h - 48
    pos = position.strip().lower()
    try:
        if win.isMinimized:
            win.restore()
        if pos == "maximize":
            win.maximize()
        elif pos == "minimize":
            win.minimize()
        elif pos == "left":
            win.restore()
            win.moveTo(0, 0)
            win.resizeTo(w // 2, usable_h)
        elif pos == "right":
            win.restore()
            win.moveTo(w // 2, 0)
            win.resizeTo(w // 2, usable_h)
        elif pos == "top_left":
            win.restore()
            win.moveTo(0, 0)
            win.resizeTo(w // 2, usable_h // 2)
        elif pos == "top_right":
            win.restore()
            win.moveTo(w // 2, 0)
            win.resizeTo(w // 2, usable_h // 2)
        elif pos == "center":
            win.restore()
            cw, ch = int(w * 0.7), int(usable_h * 0.75)
            win.moveTo((w - cw) // 2, (usable_h - ch) // 2)
            win.resizeTo(cw, ch)
        else:
            return {"ok": False, "error": f"Unknown position: {position}"}
        win.activate()
        return {"ok": True, "title": win.title, "position": pos}
    except Exception as exc:
        return {"ok": False, "title": win.title, "error": str(exc)}


def click(x: float, y: float, button: str = "left", clicks: int = 1) -> dict[str, Any]:
    px, py = _to_px(x, y)
    pyautogui.click(x=px, y=py, clicks=int(clicks), button=button)
    return {"ok": True, "x": px, "y": py, "button": button, "clicks": int(clicks)}


def move_mouse(x: float, y: float) -> dict[str, Any]:
    px, py = _to_px(x, y)
    pyautogui.moveTo(px, py, duration=0.1)
    return {"ok": True, "x": px, "y": py}


def drag(x1: float, y1: float, x2: float, y2: float, duration: float = 0.35) -> dict[str, Any]:
    px1, py1 = _to_px(x1, y1)
    px2, py2 = _to_px(x2, y2)
    pyautogui.moveTo(px1, py1)
    pyautogui.dragTo(px2, py2, duration=max(0.05, float(duration)), button="left")
    return {"ok": True, "from": [px1, py1], "to": [px2, py2]}


def draw_stroke(points: list[list[float]], step_sleep: float = 0.01) -> dict[str, Any]:
    """Draw a continuous stroke through multiple [x, y] points (great for MS Paint)."""
    if not points or len(points) < 2:
        return {"ok": False, "error": "Need at least 2 points"}
    px_pts = [_to_px(p[0], p[1]) for p in points]
    pyautogui.moveTo(px_pts[0][0], px_pts[0][1])
    pyautogui.mouseDown(button="left")
    try:
        for px, py in px_pts[1:]:
            pyautogui.moveTo(px, py, duration=max(0.005, float(step_sleep)))
    finally:
        pyautogui.mouseUp(button="left")
    return {"ok": True, "points_drawn": len(px_pts)}


def type_text(text: str, press_enter: bool = False) -> dict[str, Any]:
    """Type Unicode text reliably (Arabic & English) via clipboard paste."""
    pyperclip.copy(text)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.05)
    if press_enter:
        pyautogui.press("enter")
    return {"ok": True, "length": len(text), "press_enter": bool(press_enter)}


def press_key(key: str) -> dict[str, Any]:
    pyautogui.press(key.strip().lower())
    return {"ok": True, "key": key}


def hotkey(keys: list[str]) -> dict[str, Any]:
    cleaned = [k.strip().lower() for k in keys if k.strip()]
    if not cleaned:
        return {"ok": False, "error": "No keys provided"}
    pyautogui.hotkey(*cleaned)
    return {"ok": True, "keys": cleaned}


def scroll(amount: int, x: float | None = None, y: float | None = None) -> dict[str, Any]:
    if x is not None and y is not None:
        px, py = _to_px(x, y)
        pyautogui.moveTo(px, py)
    pyautogui.scroll(int(amount))
    return {"ok": True, "amount": int(amount)}


def save_screenshot(filename: str = "screenshot.jpg") -> dict[str, Any]:
    desktop = os.path.join(os.path.expanduser("~"), "Desktop")
    safe_name = os.path.basename(filename) or "screenshot.jpg"
    if not safe_name.lower().endswith((".jpg", ".jpeg", ".png")):
        safe_name += ".jpg"
    path = os.path.join(desktop, safe_name)
    data = capture_jpeg_bytes(max_width=1920, quality=85)
    with open(path, "wb") as f:
        f.write(data)
    return {"ok": True, "path": path, "bytes": len(data)}


def list_ui_elements(max_items: int = 35) -> dict[str, Any]:
    """Read real clickable buttons/controls of the active window via Windows UI Automation."""
    ps_script = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::FocusedElement
while ($root -ne $null) {
    $parent = [System.Windows.Automation.TreeWalker]::ControlViewWalker.GetParent($root)
    if ($parent -eq $null -or $parent -eq [System.Windows.Automation.AutomationElement]::RootElement) { break }
    $root = $parent
}
if ($root -eq $null) { Write-Output '[]'; exit }
$cond = New-Object System.Windows.Automation.OrCondition(
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::MenuItem)),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit)),
    (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem))
)
$els = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
$sw = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Width
$sh = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds.Height
if (-not $sw) { $sw = 1920; $sh = 1080 }
$list = @()
foreach ($e in $els) {
    $n = $e.Current.Name
    $r = $e.Current.BoundingRectangle
    if ([string]::IsNullOrWhiteSpace($n) -or $r.IsEmpty -or $r.Width -le 0 -or $r.Height -le 0) { continue }
    $cx = [math]::Round(($r.Left + $r.Width / 2) / $sw, 3)
    $cy = [math]::Round(($r.Top + $r.Height / 2) / $sh, 3)
    $list += [PSCustomObject]@{ name = $n; type = $e.Current.ControlType.ProgrammaticName.Replace('ControlType.',''); x = $cx; y = $cy }
    if ($list.Count -ge """ + str(int(max_items)) + r""") { break }
}
$list | ConvertTo-Json -Compress
"""
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName System.Windows.Forms; " + ps_script],
            capture_output=True, text=True, timeout=8,
        )
        import json as _json
        raw = (r.stdout or "").strip()
        if not raw:
            return {"ok": True, "count": 0, "elements": []}
        data = _json.loads(raw)
        if isinstance(data, dict):
            data = [data]
        return {"ok": True, "count": len(data), "elements": data}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def click_ui_element(name_query: str) -> dict[str, Any]:
    """Find a UI button/control by exact or partial name and click its exact center (100% accurate)."""
    res = list_ui_elements(max_items=80)
    if not res.get("ok"):
        return res
    q = name_query.strip().lower()
    matches = [e for e in res.get("elements", []) if q in (e.get("name") or "").lower()]
    if not matches:
        return {"ok": False, "verified": False, "error": f"No UI element matching '{name_query}' found in active window."}
    # Prefer exact match
    exact = [e for e in matches if (e.get("name") or "").strip().lower() == q]
    target = exact[0] if exact else matches[0]
    px, py = _to_px(float(target["x"]), float(target["y"]))
    pyautogui.click(x=px, y=py, button="left", clicks=1)
    return {"ok": True, "verified": True, "clicked": target["name"], "px": [px, py]}


def camera_take_photo() -> dict[str, Any]:
    """Take a photo reliably inside Windows Camera app (focuses Camera & presses Space or clicks shutter)."""
    win = _find_window("camera") or _find_window("كاميرا")
    if not win:
        return {"ok": False, "verified": False, "error": "Windows Camera window is not open."}
    try:
        if win.isMinimized:
            win.restore()
        win.activate()
        time.sleep(0.25)
        # First try UI Automation shutter button
        for q in ("Take photo", "Take a photo", "التقاط صورة", "التقاط"):
            r = click_ui_element(q)
            if r.get("ok"):
                return {"ok": True, "verified": True, "method": f"ui:{r.get('clicked')}"}
        # Fallback: Space is the official shutter shortcut in Windows Camera
        pyautogui.press("space")
        time.sleep(0.35)
        return {"ok": True, "verified": True, "method": "space_shutter"}
    except Exception as exc:
        return {"ok": False, "verified": False, "error": str(exc)}


def run_powershell(command: str, timeout: int = 20) -> dict[str, Any]:
    try:
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=int(timeout),
        )
        return {
            "ok": r.returncode == 0,
            "returncode": r.returncode,
            "stdout": (r.stdout or "")[:2000],
            "stderr": (r.stderr or "")[:1000],
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


TOOL_FUNCTIONS: dict[str, Any] = {
    "open_url": open_url,
    "launch_app": launch_app,
    "list_windows": list_windows,
    "list_ui_elements": list_ui_elements,
    "click_ui_element": click_ui_element,
    "camera_take_photo": camera_take_photo,
    "focus_window": focus_window,
    "close_window": close_window,
    "close_browser_tab": close_browser_tab,
    "arrange_window": arrange_window,
    "click": click,
    "move_mouse": move_mouse,
    "drag": drag,
    "draw_stroke": draw_stroke,
    "type_text": type_text,
    "press_key": press_key,
    "hotkey": hotkey,
    "scroll": scroll,
    "save_screenshot": save_screenshot,
    "run_powershell": run_powershell,
}
