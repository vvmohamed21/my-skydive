"""Minimal, ultra-sleek transparent floating pill & DPI-exact overlay for My-Skydive v2.3.

- Tiny, semi-transparent draggable pill at top-center (status dot + tiny icon buttons)
- Auto-fading compact caption bubble only when text arrives
- Click-through full-screen annotation layer (circles, boxes, arrows, labels)
- Excluded from capture (WDA_EXCLUDEFROMCAPTURE) & Per-Monitor DPI aware
"""

from __future__ import annotations

import ctypes
import queue
import threading
import tkinter as tk
from typing import Any, Callable

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
WDA_EXCLUDEFROMCAPTURE = 0x00000011

TRANSPARENT_KEY = "#010203"


def _draw_capsule(
    canvas: tk.Canvas,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    fill: str,
    outline: str,
    width: float = 1.5,
) -> None:
    """Draw a true smooth stadium/capsule pill using exact circular end-caps."""
    h = y2 - y1
    r = h / 2.0
    # Outer border capsule (two circles + middle rect)
    canvas.create_oval(x1, y1, x1 + h, y2, fill=outline, outline=outline, width=0)
    canvas.create_oval(x2 - h, y1, x2, y2, fill=outline, outline=outline, width=0)
    canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=outline, outline=outline, width=0)
    # Inner fill capsule inset by border width
    ix1, iy1, ix2, iy2 = x1 + width, y1 + width, x2 - width, y2 - width
    ih = iy2 - iy1
    ir = ih / 2.0
    canvas.create_oval(ix1, iy1, ix1 + ih, iy2, fill=fill, outline=fill, width=0)
    canvas.create_oval(ix2 - ih, iy1, ix2, iy2, fill=fill, outline=fill, width=0)
    canvas.create_rectangle(ix1 + ir, iy1, ix2 - ir, iy2, fill=fill, outline=fill, width=0)


def _round_rect(canvas: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kwargs) -> int:
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, **kwargs)


class SkydiveOverlay:
    def __init__(
        self,
        initial_muted: bool = True,
        on_toggle_mute: Callable[[bool], None] | None = None,
        on_stop: Callable[[], None] | None = None,
    ) -> None:
        self._cmd_q: queue.Queue[tuple[str, dict[str, Any]]] = queue.Queue()
        self._muted = initial_muted
        self._on_toggle_mute = on_toggle_mute
        self._on_stop = on_stop
        self._ready = threading.Event()
        self._screen_w = ctypes.windll.user32.GetSystemMetrics(0) or 1920
        self._screen_h = ctypes.windll.user32.GetSystemMetrics(1) or 1080
        self._thread = threading.Thread(target=self._run_tk, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=4.0)

    def _apply_capture_exclusion(self, hwnd: int) -> None:
        try:
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
        except Exception:
            pass

    def _make_click_through(self, hwnd: int) -> None:
        try:
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(
                hwnd,
                GWL_EXSTYLE,
                style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE,
            )
        except Exception:
            pass

    def _to_px(self, x: float, y: float) -> tuple[int, int]:
        if 0.0 <= x <= 1.0 and 0.0 <= y <= 1.0:
            return int(round(x * self._screen_w)), int(round(y * self._screen_h))
        if 1.0 < x <= 1000.0 and 1.0 < y <= 1000.0 and (self._screen_w > 1050 or self._screen_h > 1050):
            return int(round((x / 1000.0) * self._screen_w)), int(round((y / 1000.0) * self._screen_h))
        return int(round(x)), int(round(y))

    def _run_tk(self) -> None:
        root = tk.Tk()
        root.withdraw()
        self._screen_w = ctypes.windll.user32.GetSystemMetrics(0) or root.winfo_screenwidth()
        self._screen_h = ctypes.windll.user32.GetSystemMetrics(1) or root.winfo_screenheight()

        # 1. Click-through transparent annotation layer
        ann = tk.Toplevel(root)
        ann.overrideredirect(True)
        ann.attributes("-topmost", True)
        ann.configure(bg=TRANSPARENT_KEY)
        ann.attributes("-transparentcolor", TRANSPARENT_KEY)
        ann.geometry(f"{self._screen_w}x{self._screen_h}+0+0")
        canvas = tk.Canvas(
            ann, width=self._screen_w, height=self._screen_h, bg=TRANSPARENT_KEY, highlightthickness=0
        )
        canvas.pack(fill="both", expand=True)
        ann.update_idletasks()
        ann_hwnd = ctypes.windll.user32.GetParent(ann.winfo_id()) or ann.winfo_id()
        self._make_click_through(ann_hwnd)
        self._apply_capture_exclusion(ann_hwnd)

        # 2. Tiny, sleek, semi-transparent floating pill (top-center, draggable)
        hud = tk.Toplevel(root)
        hud.overrideredirect(True)
        hud.attributes("-topmost", True)
        hud.attributes("-alpha", 0.78)
        hud.configure(bg=TRANSPARENT_KEY)
        hud.attributes("-transparentcolor", TRANSPARENT_KEY)

        pill_w, pill_h = 224, 42
        hud_x = (self._screen_w - pill_w) // 2
        hud.geometry(f"{pill_w}x{pill_h}+{hud_x}+10")

        pill_cv = tk.Canvas(hud, width=pill_w, height=pill_h, bg=TRANSPARENT_KEY, highlightthickness=0)
        pill_cv.pack(fill="both", expand=True)
        _draw_capsule(pill_cv, 1, 1, pill_w - 1, pill_h - 1, fill="#0b1220", outline="#38bdf8", width=1.6)

        dot_id = pill_cv.create_oval(16, 15, 28, 27, fill="#22c55e", outline="")
        status_id = pill_cv.create_text(
            36, 21, text="يستمع...", fill="#e2e8f0", font=("Segoe UI", 9, "bold"), anchor="w"
        )

        def make_btn(x: int, text: str, bg: str, fg: str, cmd: Callable[[], None], w: int = 28) -> tk.Button:
            b = tk.Button(
                hud, text=text, command=cmd, bg=bg, fg=fg,
                activebackground="#334155", activeforeground="#ffffff",
                relief="flat", bd=0, font=("Segoe UI", 9, "bold"),
                cursor="hand2", highlightthickness=0,
            )
            pill_cv.create_window(x, 21, window=b, width=w, height=24, anchor="e")
            return b

        mute_btn_ref: list[tk.Button] = []

        def toggle_mute() -> None:
            self._muted = not self._muted
            if mute_btn_ref:
                mute_btn_ref[0].configure(
                    text="🔇" if self._muted else "🔊",
                    bg="#1e293b" if self._muted else "#0284c7",
                )
            if self._on_toggle_mute:
                self._on_toggle_mute(self._muted)

        make_btn(pill_w - 14, "✕", "#7f1d1d", "#fecaca", lambda: self._on_stop() if self._on_stop else None, w=24)
        mb = make_btn(
            pill_w - 42,
            "🔇" if self._muted else "🔊",
            "#1e293b" if self._muted else "#0284c7",
            "#f8fafc",
            toggle_mute,
            w=26,
        )
        mute_btn_ref.append(mb)

        # 3. Auto-fading minimal caption bubble (shows directly below pill ONLY when AI replies)
        cap = tk.Toplevel(root)
        cap.overrideredirect(True)
        cap.attributes("-topmost", True)
        cap.attributes("-alpha", 0.85)
        cap.configure(bg=TRANSPARENT_KEY)
        cap.attributes("-transparentcolor", TRANSPARENT_KEY)
        cap.withdraw()
        cap_w, cap_h = 460, 44
        cap_cv = tk.Canvas(cap, width=cap_w, height=cap_h, bg=TRANSPARENT_KEY, highlightthickness=0)
        cap_cv.pack(fill="both", expand=True)
        _draw_capsule(cap_cv, 1, 1, cap_w - 1, cap_h - 1, fill="#0f172a", outline="#38bdf8", width=1.2)
        cap_text_id = cap_cv.create_text(
            cap_w - 22, cap_h // 2, text="", fill="#f8fafc", font=("Segoe UI", 10), anchor="e", width=cap_w - 44
        )
        cap.update_idletasks()
        cap_hwnd = ctypes.windll.user32.GetParent(cap.winfo_id()) or cap.winfo_id()
        self._make_click_through(cap_hwnd)
        self._apply_capture_exclusion(cap_hwnd)
        cap_hide_after: list[str | None] = [None]

        # Drag pill smoothly
        drag_state = {"x": 0, "y": 0}

        def on_drag_start(e: tk.Event) -> None:
            drag_state["x"] = e.x_root - hud.winfo_x()
            drag_state["y"] = e.y_root - hud.winfo_y()

        def on_drag_move(e: tk.Event) -> None:
            nx = e.x_root - drag_state["x"]
            ny = e.y_root - drag_state["y"]
            hud.geometry(f"+{nx}+{ny}")

        pill_cv.bind("<ButtonPress-1>", on_drag_start)
        pill_cv.bind("<B1-Motion>", on_drag_move)

        hud.update_idletasks()
        hud_hwnd = ctypes.windll.user32.GetParent(hud.winfo_id()) or hud.winfo_id()
        self._apply_capture_exclusion(hud_hwnd)

        def draw_label_badge(x: int, y: int, text: str, color: str, tag: str) -> None:
            tid = canvas.create_text(
                x, y, text=text, fill="#ffffff", font=("Segoe UI", 11, "bold"), anchor="nw", tags=tag
            )
            bbox = canvas.bbox(tid)
            if bbox:
                bg = _round_rect(
                    canvas, bbox[0] - 9, bbox[1] - 4, bbox[2] + 9, bbox[3] + 4, 10,
                    fill=color, outline="#ffffff", width=1.5, tags=tag,
                )
                canvas.tag_lower(bg, tid)

        def schedule_clear(tag: str, ms: int) -> None:
            if ms > 0:
                ann.after(ms, lambda t=tag: canvas.delete(t))

        def show_caption_bubble(text: str) -> None:
            txt = text.strip()[-130:]
            if not txt:
                return
            cap_cv.itemconfigure(cap_text_id, text=txt)
            cx = hud.winfo_x() + (pill_w - cap_w) // 2
            cx = max(12, min(cx, self._screen_w - cap_w - 12))
            cy = hud.winfo_y() + pill_h + 6
            cap.geometry(f"{cap_w}x{cap_h}+{cx}+{cy}")
            cap.deiconify()
            if cap_hide_after[0]:
                try:
                    cap.after_cancel(cap_hide_after[0])
                except Exception:
                    pass
            cap_hide_after[0] = cap.after(6000, cap.withdraw)

        def pump() -> None:
            try:
                while True:
                    cmd, data = self._cmd_q.get_nowait()
                    if cmd == "status":
                        color = data.get("color", "#38bdf8")
                        short = data["text"]
                        # Keep tiny pill compact
                        if "يستمع" in short or "جاهز" in short:
                            short = "يستمع..."
                        elif "مقاطعة" in short:
                            short = "يسمعك..."
                        elif "ينفّذ" in short:
                            short = "ينفّذ..."
                        elif "تم التحقق" in short:
                            short = "تم ✓"
                        elif "لم يتم" in short:
                            short = "خطأ ✗"
                        elif short.startswith("أنت:"):
                            short = "أنت تتكلم"
                        else:
                            short = short[:16]
                        pill_cv.itemconfigure(status_id, text=short, fill="#e2e8f0")
                        pill_cv.itemconfigure(dot_id, fill=color)
                    elif cmd == "caption":
                        show_caption_bubble(data["text"])
                    elif cmd == "clear":
                        canvas.delete("all")
                    elif cmd == "circle":
                        px, py = self._to_px(data["x"], data["y"])
                        r = int(data.get("radius", 42))
                        color = data.get("color", "#ef4444")
                        tag = f"c_{id(data)}"
                        canvas.create_oval(px - r - 3, py - r - 3, px + r + 3, py + r + 3, outline="#ffffff", width=2, tags=tag)
                        canvas.create_oval(px - r, py - r, px + r, py + r, outline=color, width=4, tags=tag)
                        canvas.create_oval(px - 4, py - 4, px + 4, py + 4, fill=color, outline="#ffffff", width=1.5, tags=tag)
                        if data.get("label"):
                            lx = min(px + r + 8, self._screen_w - 220)
                            draw_label_badge(lx, max(12, py - 14), data["label"], color, tag)
                        schedule_clear(tag, int(data.get("duration_ms", 8000)))
                    elif cmd == "box":
                        x1, y1 = self._to_px(data["x1"], data["y1"])
                        x2, y2 = self._to_px(data["x2"], data["y2"])
                        color = data.get("color", "#38bdf8")
                        tag = f"b_{id(data)}"
                        canvas.create_rectangle(x1, y1, x2, y2, outline="#ffffff", width=5, tags=tag)
                        canvas.create_rectangle(x1, y1, x2, y2, outline=color, width=3, tags=tag)
                        if data.get("label"):
                            draw_label_badge(x1, max(10, y1 - 34), data["label"], color, tag)
                        schedule_clear(tag, int(data.get("duration_ms", 8000)))
                    elif cmd == "arrow":
                        x1, y1 = self._to_px(data["x1"], data["y1"])
                        x2, y2 = self._to_px(data["x2"], data["y2"])
                        color = data.get("color", "#f59e0b")
                        tag = f"a_{id(data)}"
                        canvas.create_line(x1, y1, x2, y2, fill="#ffffff", width=7, arrow=tk.LAST, arrowshape=(18, 22, 8), tags=tag)
                        canvas.create_line(x1, y1, x2, y2, fill=color, width=4, arrow=tk.LAST, arrowshape=(16, 20, 7), tags=tag)
                        if data.get("label"):
                            draw_label_badge(x1, max(10, y1 - 32), data["label"], color, tag)
                        schedule_clear(tag, int(data.get("duration_ms", 8000)))
                    elif cmd == "label":
                        px, py = self._to_px(data["x"], data["y"])
                        tag = f"l_{id(data)}"
                        draw_label_badge(px, py, data["text"], data.get("color", "#2563eb"), tag)
                        schedule_clear(tag, int(data.get("duration_ms", 8000)))
                    elif cmd == "close":
                        root.destroy()
                        return
            except queue.Empty:
                pass
            root.after(35, pump)

        self._ready.set()
        pump()
        root.mainloop()

    def set_status(self, text: str, color: str = "#38bdf8") -> None:
        self._cmd_q.put(("status", {"text": text, "color": color}))

    def set_caption(self, text: str) -> None:
        self._cmd_q.put(("caption", {"text": text}))

    def highlight_circle(
        self, x: float, y: float, radius: int = 42, label: str = "", color: str = "#ef4444", duration_ms: int = 8000, replace: bool = True
    ) -> dict[str, Any]:
        if replace:
            self._cmd_q.put(("clear", {}))
        self._cmd_q.put(("circle", {"x": x, "y": y, "radius": radius, "label": label, "color": color, "duration_ms": duration_ms}))
        px, py = self._to_px(x, y)
        return {"ok": True, "drawn": "circle", "px": [px, py], "label": label}

    def highlight_box(
        self, x1: float, y1: float, x2: float, y2: float, label: str = "", color: str = "#38bdf8", duration_ms: int = 8000, replace: bool = True
    ) -> dict[str, Any]:
        if replace:
            self._cmd_q.put(("clear", {}))
        self._cmd_q.put(("box", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "label": label, "color": color, "duration_ms": duration_ms}))
        return {"ok": True, "drawn": "box", "label": label}

    def draw_arrow(
        self, x1: float, y1: float, x2: float, y2: float, label: str = "", color: str = "#f59e0b", duration_ms: int = 8000, replace: bool = True
    ) -> dict[str, Any]:
        if replace:
            self._cmd_q.put(("clear", {}))
        self._cmd_q.put(("arrow", {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "label": label, "color": color, "duration_ms": duration_ms}))
        return {"ok": True, "drawn": "arrow", "label": label}

    def show_label(self, x: float, y: float, text: str, color: str = "#2563eb", duration_ms: int = 8000) -> dict[str, Any]:
        self._cmd_q.put(("label", {"x": x, "y": y, "text": text, "color": color, "duration_ms": duration_ms}))
        return {"ok": True, "drawn": "label", "text": text}

    def clear(self) -> dict[str, Any]:
        self._cmd_q.put(("clear", {}))
        return {"ok": True, "cleared": True}

    def close(self) -> None:
        self._cmd_q.put(("close", {}))
