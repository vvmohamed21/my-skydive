"""Persistent self-learning lessons store for My-Skydive.

Stores user corrections and verified fixes in lessons.json so the agent
improves over time and stops repeating the same mistakes.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

LESSONS_PATH = Path(__file__).parent / "lessons.json"

DEFAULT_LESSONS: list[dict[str, str]] = [
    {
        "situation": "Opening Chrome when multiple accounts/profiles exist",
        "fix": "Use open_url or launch_app('chrome') which launches with --profile-directory=Default automatically. Never pause to ask which profile.",
    },
    {
        "situation": "Closing a web page tab or window",
        "fix": "Use close_browser_tab for a single tab or close_window(title_query) for a whole window. Only claim it is closed if verified=true.",
    },
    {
        "situation": "User asks where a button or option is on screen",
        "fix": "Use highlight_circle, draw_arrow, or show_label on the transparent overlay so the user sees it visually right on their screen.",
    },
]


def _load_raw() -> list[dict[str, str]]:
    if not LESSONS_PATH.exists():
        _save_raw(DEFAULT_LESSONS)
        return list(DEFAULT_LESSONS)
    try:
        data = json.loads(LESSONS_PATH.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return list(DEFAULT_LESSONS)


def _save_raw(items: list[dict[str, str]]) -> None:
    LESSONS_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def list_lessons() -> dict[str, Any]:
    items = _load_raw()
    return {"ok": True, "count": len(items), "lessons": items}


def remember_lesson(situation: str, fix: str) -> dict[str, Any]:
    sit = situation.strip()
    fx = fix.strip()
    if not sit or not fx:
        return {"ok": False, "error": "Both situation and fix are required."}
    items = _load_raw()
    # Update existing matching situation to avoid duplicates
    for item in items:
        if item.get("situation", "").strip().lower() == sit.lower():
            item["fix"] = fx
            item["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
            _save_raw(items)
            return {"ok": True, "updated": True, "total_lessons": len(items)}
    items.append({
        "situation": sit,
        "fix": fx,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    })
    _save_raw(items)
    return {"ok": True, "added": True, "total_lessons": len(items)}


def format_lessons_for_prompt() -> str:
    items = _load_raw()
    if not items:
        return ""
    lines = ["دروس وتصحيحات سابقة تعلّمتها (التزم بها دائماً):"]
    for i, item in enumerate(items, 1):
        lines.append(f"{i}. إذا: {item.get('situation','')} → افعل: {item.get('fix','')}")
    return "\n".join(lines)
