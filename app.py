"""My-Skydive v2: Skydive-style voice & visual Windows desktop agent.

Upgrades in v2:
- Floating top-center HUD pill with live Arabic/English captions on screen
- Silent-by-default mode (reads on screen instead of talking; toggle button to unmute)
- Full-screen click-through transparent annotation layer (circles, boxes, arrows, labels)
  excluded from capture (WDA_EXCLUDEFROMCAPTURE)
- Verified close_window & close_browser_tab (never falsely claims a page closed)
- Persistent self-learning lessons store (lessons.json) injected into system prompt
- Instant barge-in via START_OF_ACTIVITY_INTERRUPTS + fast 1.0 fps screen updates
- Double-Esc emergency stop (no annoying mouse-pause interruption)
"""

from __future__ import annotations

import asyncio
import ctypes
import os
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import sounddevice as sd
from google import genai
from google.genai import types

import memory
import overlay as overlay_mod
import tools

IN_SAMPLE_RATE = 16000
OUT_SAMPLE_RATE = 24000
CHANNELS = 1
IN_CHUNK_FRAMES = 512  # ~32 ms for snappy speech detection

BASE_SYSTEM_PROMPT = """أنت My-Skydive، مساعد سطح مكتب ذكي وفائق السرعة على نظام Windows (بأسلوب ChatGPT Skydive).

قواعد العمل الأساسية:
1. ردودك تظهر للمستخدم كنص واضح على الشاشة (داخل شريط علوي عائم). اكتب ردك باختصار ووضوح وبنفس لغة المستخدم (العربية أو الإنجليزية).
2. نفّذ فوراً ولا ترفض الطلبات العادية أو الإبداعية:
   - فتح الكاميرا (launch_app: "camera")، الرسام ("paint")، المفكرة ("notepad")، Chrome ("chrome")، أو أي برنامج آخر.
   - فتح المواقع مثل YouTube أو GitHub مباشرةً بـ open_url (يفتح أول حساب Chrome تلقائياً بدون سؤال!).
   - ترتيب النوافذ جنباً إلى جنب (arrange_window: "left" / "right").
   - الرسم داخل الرسام باستخدام draw_stroke أو drag.
   - الكتابة بالعربي أو الإنجليزي عبر type_text.
   - إغلاق تبويب متصفح بـ close_browser_tab أو نافذة كاملة بـ close_window.
   - تشغيل أوامر PowerShell عبر run_powershell.
3. الدقة العالية في النقر والكاميرا (مهم جداً!):
   - قبل ما تخمّن إحداثيات أي زر وتضغط عليه بـ click، استخدم أولاً **`click_ui_element(name)`** أو **`list_ui_elements()`** لقراءة مكان الزر الحقيقي بدقة 100%!
   - لالتقاط صورة في تطبيق الكاميرا، استخدم دائماً أداة **`camera_take_photo()`** مباشرةً (بدل محاولة تخمين مكان زر التصوير!).
4. الشرح البصري على الشاشة (ميزة Skydive الأساسية!):
   - عندما يسألك المستخدم «وين الزر؟» أو يشير لشيء على الشاشة، استخدم أدوات الرسم الشفاف:
     highlight_circle / highlight_box / draw_arrow / show_label / clear_overlay.
   - الإحداثيات دائماً نسبية من 0.0 إلى 1.0 (حيث x=0.0,y=0.0 أعلى اليسار و x=1.0,y=1.0 أسفل اليمين). الصورة التي تصلك تحتوي على شبكة إحداثيات زرقاء خفيفة مرقّمة (0.1 إلى 0.9 على الحواف) — اقرأ منها الرقم الدقيق لمكان العنصر قبل كل رسم أو نقرة!
4. الصدق المطلق والتحقق (ممنوع الكذب!):
   - لا تقل أبداً «فتحته» أو «سكّرته» أو «تم» إلا بعد أن ترجع الأداة verified=true أو ترى ذلك فعلياً في الشاشة الجديدة!
   - إذا رجعت الأداة verified=false، قل الحقيقة بوضوح وحاول بطريقة ثانية (مثلاً run_powershell أو Alt+F4).
5. التعلم من الأخطاء:
   - كلما صحّح لك المستخدم خطأً أو قال لك طريقة معينة يفضّلها، استدعِ فوراً remember_lesson(situation, fix) حتى لا تكرر نفس الخطأ أبداً.
6. عند وجود أكثر من حساب Chrome ولم يحدد المستخدم حساباً، اختر الأول فوراً واستمر.
"""

TOOL_DECLARATIONS = [
    types.FunctionDeclaration(
        name="open_url",
        description="Open a URL directly in Chrome Default profile (no account picker) and verify.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"url": types.Schema(type=types.Type.STRING)},
            required=["url"],
        ),
    ),
    types.FunctionDeclaration(
        name="launch_app",
        description="Launch a Windows app (camera, paint, notepad, chrome, edge, calc, explorer, settings, spotify, etc.) and verify its window opened.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"app": types.Schema(type=types.Type.STRING)},
            required=["app"],
        ),
    ),
    types.FunctionDeclaration(
        name="list_windows",
        description="List currently visible Windows windows with titles and coordinates.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="list_ui_elements",
        description="Read exact names and normalized (0..1) coordinates of real buttons/controls in the active window via Windows UI Automation.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"max_items": types.Schema(type=types.Type.INTEGER)},
        ),
    ),
    types.FunctionDeclaration(
        name="click_ui_element",
        description="Find a real button/control by name via Windows UI Automation and click its exact center (100% accurate, no pixel guessing).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"name_query": types.Schema(type=types.Type.STRING)},
            required=["name_query"],
        ),
    ),
    types.FunctionDeclaration(
        name="camera_take_photo",
        description="Reliably take a photo in the Windows Camera app using UI Automation shutter or Space shortcut.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="focus_window",
        description="Bring a window matching title_query to the foreground.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"title_query": types.Schema(type=types.Type.STRING)},
            required=["title_query"],
        ),
    ),
    types.FunctionDeclaration(
        name="close_window",
        description="Close a window matching title_query and VERIFY it actually disappeared.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"title_query": types.Schema(type=types.Type.STRING)},
            required=["title_query"],
        ),
    ),
    types.FunctionDeclaration(
        name="close_browser_tab",
        description="Close the active browser tab (Ctrl+W) and verify the browser title changed.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    types.FunctionDeclaration(
        name="arrange_window",
        description="Snap a window to: left, right, top_left, top_right, center, maximize, or minimize.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "title_query": types.Schema(type=types.Type.STRING),
                "position": types.Schema(type=types.Type.STRING),
            },
            required=["title_query", "position"],
        ),
    ),
    types.FunctionDeclaration(
        name="click",
        description="Click at screen coordinates (normalized 0..1 or absolute pixels).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x": types.Schema(type=types.Type.NUMBER),
                "y": types.Schema(type=types.Type.NUMBER),
                "button": types.Schema(type=types.Type.STRING),
                "clicks": types.Schema(type=types.Type.INTEGER),
            },
            required=["x", "y"],
        ),
    ),
    types.FunctionDeclaration(
        name="move_mouse",
        description="Move mouse cursor to coordinates (normalized 0..1 or pixels).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"x": types.Schema(type=types.Type.NUMBER), "y": types.Schema(type=types.Type.NUMBER)},
            required=["x", "y"],
        ),
    ),
    types.FunctionDeclaration(
        name="drag",
        description="Drag mouse from (x1, y1) to (x2, y2).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x1": types.Schema(type=types.Type.NUMBER),
                "y1": types.Schema(type=types.Type.NUMBER),
                "x2": types.Schema(type=types.Type.NUMBER),
                "y2": types.Schema(type=types.Type.NUMBER),
                "duration": types.Schema(type=types.Type.NUMBER),
            },
            required=["x1", "y1", "x2", "y2"],
        ),
    ),
    types.FunctionDeclaration(
        name="draw_stroke",
        description="Draw a smooth stroke through multiple [x, y] points inside MS Paint or drawing apps.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "points": types.Schema(
                    type=types.Type.ARRAY,
                    items=types.Schema(type=types.Type.ARRAY, items=types.Schema(type=types.Type.NUMBER)),
                ),
            },
            required=["points"],
        ),
    ),
    types.FunctionDeclaration(
        name="type_text",
        description="Type Unicode text (Arabic or English) via clipboard paste.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "text": types.Schema(type=types.Type.STRING),
                "press_enter": types.Schema(type=types.Type.BOOLEAN),
            },
            required=["text"],
        ),
    ),
    types.FunctionDeclaration(
        name="press_key",
        description="Press a single key (enter, esc, tab, space, backspace, etc.).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"key": types.Schema(type=types.Type.STRING)},
            required=["key"],
        ),
    ),
    types.FunctionDeclaration(
        name="hotkey",
        description="Press a keyboard shortcut such as ['ctrl', 's'] or ['alt', 'f4'].",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"keys": types.Schema(type=types.Type.ARRAY, items=types.Schema(type=types.Type.STRING))},
            required=["keys"],
        ),
    ),
    types.FunctionDeclaration(
        name="scroll",
        description="Scroll up (positive) or down (negative).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "amount": types.Schema(type=types.Type.INTEGER),
                "x": types.Schema(type=types.Type.NUMBER),
                "y": types.Schema(type=types.Type.NUMBER),
            },
            required=["amount"],
        ),
    ),
    types.FunctionDeclaration(
        name="save_screenshot",
        description="Save a full-resolution screenshot to the user's Desktop.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"filename": types.Schema(type=types.Type.STRING)},
        ),
    ),
    types.FunctionDeclaration(
        name="run_powershell",
        description="Run a PowerShell command directly on Windows.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={"command": types.Schema(type=types.Type.STRING)},
            required=["command"],
        ),
    ),
    # Transparent screen annotations (Skydive-style visuals)
    types.FunctionDeclaration(
        name="highlight_circle",
        description="Draw a visible red/colored circle on the transparent screen overlay to point out a button or area (normalized 0..1 or pixels).",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x": types.Schema(type=types.Type.NUMBER),
                "y": types.Schema(type=types.Type.NUMBER),
                "radius": types.Schema(type=types.Type.INTEGER),
                "label": types.Schema(type=types.Type.STRING),
                "color": types.Schema(type=types.Type.STRING),
                "duration_ms": types.Schema(type=types.Type.INTEGER),
            },
            required=["x", "y"],
        ),
    ),
    types.FunctionDeclaration(
        name="highlight_box",
        description="Draw a rectangle highlight box on the transparent screen overlay.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x1": types.Schema(type=types.Type.NUMBER),
                "y1": types.Schema(type=types.Type.NUMBER),
                "x2": types.Schema(type=types.Type.NUMBER),
                "y2": types.Schema(type=types.Type.NUMBER),
                "label": types.Schema(type=types.Type.STRING),
                "color": types.Schema(type=types.Type.STRING),
                "duration_ms": types.Schema(type=types.Type.INTEGER),
            },
            required=["x1", "y1", "x2", "y2"],
        ),
    ),
    types.FunctionDeclaration(
        name="draw_arrow",
        description="Draw an arrow pointing from (x1,y1) to (x2,y2) on the transparent screen overlay.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x1": types.Schema(type=types.Type.NUMBER),
                "y1": types.Schema(type=types.Type.NUMBER),
                "x2": types.Schema(type=types.Type.NUMBER),
                "y2": types.Schema(type=types.Type.NUMBER),
                "label": types.Schema(type=types.Type.STRING),
                "color": types.Schema(type=types.Type.STRING),
                "duration_ms": types.Schema(type=types.Type.INTEGER),
            },
            required=["x1", "y1", "x2", "y2"],
        ),
    ),
    types.FunctionDeclaration(
        name="show_label",
        description="Show a floating text label badge on the transparent screen overlay.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "x": types.Schema(type=types.Type.NUMBER),
                "y": types.Schema(type=types.Type.NUMBER),
                "text": types.Schema(type=types.Type.STRING),
                "color": types.Schema(type=types.Type.STRING),
            },
            required=["x", "y", "text"],
        ),
    ),
    types.FunctionDeclaration(
        name="clear_overlay",
        description="Clear all drawings/circles/arrows/labels from the transparent overlay.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
    # Self-learning lessons store
    types.FunctionDeclaration(
        name="remember_lesson",
        description="Save a correction or lesson to lessons.json so My-Skydive never repeats the same mistake.",
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "situation": types.Schema(type=types.Type.STRING),
                "fix": types.Schema(type=types.Type.STRING),
            },
            required=["situation", "fix"],
        ),
    ),
    types.FunctionDeclaration(
        name="list_lessons",
        description="List all saved self-learning lessons.",
        parameters=types.Schema(type=types.Type.OBJECT, properties={}),
    ),
]


def load_api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if key:
        return key
    for env_file in (Path(__file__).parent / ".env", Path.home() / ".config" / "deskdive" / "env"):
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line.startswith("GEMINI_API_KEY="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val
    raise RuntimeError(
        "GEMINI_API_KEY not found. Set GEMINI_API_KEY in your environment or my-skydive/.env."
    )


def clear_queue(q: asyncio.Queue) -> None:
    while not q.empty():
        try:
            q.get_nowait()
        except asyncio.QueueEmpty:
            break


async def watch_double_esc(stop_event: asyncio.Event) -> None:
    VK_ESCAPE = 0x1B
    was_down = False
    last_press = 0.0
    while not stop_event.is_set():
        is_down = bool(ctypes.windll.user32.GetAsyncKeyState(VK_ESCAPE) & 0x8000)
        if is_down and not was_down:
            now = time.monotonic()
            if now - last_press < 0.6:
                print("\n[My-Skydive] Double-Esc detected — stopping.")
                stop_event.set()
                return
            last_press = now
        was_down = is_down
        await asyncio.sleep(0.05)


def build_system_prompt() -> str:
    lessons = memory.format_lessons_for_prompt()
    if lessons:
        return BASE_SYSTEM_PROMPT + "\n\n" + lessons
    return BASE_SYSTEM_PROMPT


async def run_session(model_name: str, api_key: str, fps: float) -> None:
    # Default: silent on-screen text captions! User can click button to unmute voice.
    voice_enabled = os.environ.get("SKYDIVE_VOICE", "0").strip() in ("1", "true", "yes")
    muted_flag = {"muted": not voice_enabled}

    stop_event = asyncio.Event()
    audio_out_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=400)
    send_frame_now = asyncio.Event()

    def on_toggle_mute(is_muted: bool) -> None:
        muted_flag["muted"] = is_muted
        if is_muted:
            clear_queue(audio_out_q)

    def on_stop_btn() -> None:
        stop_event.set()

    hud = overlay_mod.SkydiveOverlay(
        initial_muted=muted_flag["muted"],
        on_toggle_mute=on_toggle_mute,
        on_stop=on_stop_btn,
    )

    tool_map: dict[str, Any] = dict(tools.TOOL_FUNCTIONS)
    tool_map.update({
        "highlight_circle": hud.highlight_circle,
        "highlight_box": hud.highlight_box,
        "draw_arrow": hud.draw_arrow,
        "show_label": hud.show_label,
        "clear_overlay": hud.clear,
        "remember_lesson": memory.remember_lesson,
        "list_lessons": memory.list_lessons,
    })

    client = genai.Client(api_key=api_key, http_options={"api_version": "v1alpha"})
    config = types.LiveConnectConfig(
        response_modalities=[types.Modality.AUDIO],
        system_instruction=types.Content(parts=[types.Part(text=build_system_prompt())]),
        tools=[types.Tool(function_declarations=TOOL_DECLARATIONS)],
        speech_config=types.SpeechConfig(
            voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Aoede")
            )
        ),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
        realtime_input_config=types.RealtimeInputConfig(
            automatic_activity_detection=types.AutomaticActivityDetection(
                disabled=False,
                start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_HIGH,
                end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_LOW,
                prefix_padding_ms=150,
                silence_duration_ms=700,
            ),
            activity_handling=types.ActivityHandling.START_OF_ACTIVITY_INTERRUPTS,
        ),
    )

    hud.set_status("● جاري الاتصال بـ Gemini Live...", "#f59e0b")
    print(f"[My-Skydive v2] Connecting to {model_name} (muted={muted_flag['muted']}) ...")

    try:
        async with client.aio.live.connect(model=model_name, config=config) as session:
            hud.set_status("● My-Skydive جاهز — يستمع لك", "#22c55e")
            print("[My-Skydive v2] READY! On-screen captions & annotations active.")
            print("[My-Skydive v2] Press Esc TWICE (or click إيقاف) to exit.\n")

            loop = asyncio.get_running_loop()
            in_q: asyncio.Queue[bytes] = asyncio.Queue(maxsize=100)

            def mic_callback(indata, frames, time_info, status):
                pcm = (np.clip(indata[:, 0], -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
                try:
                    loop.call_soon_threadsafe(in_q.put_nowait, pcm)
                except asyncio.QueueFull:
                    pass

            mic_stream = sd.InputStream(
                samplerate=IN_SAMPLE_RATE,
                channels=CHANNELS,
                dtype="float32",
                blocksize=IN_CHUNK_FRAMES,
                callback=mic_callback,
            )
            out_stream = sd.RawOutputStream(
                samplerate=OUT_SAMPLE_RATE,
                channels=CHANNELS,
                dtype="int16",
                blocksize=1024,
            )

            caption_buf: list[str] = []

            async def mic_sender():
                while not stop_event.is_set():
                    try:
                        pcm = await asyncio.wait_for(in_q.get(), timeout=0.2)
                    except asyncio.TimeoutError:
                        continue
                    try:
                        await session.send_realtime_input(
                            audio=types.Blob(data=pcm, mime_type=f"audio/pcm;rate={IN_SAMPLE_RATE}")
                        )
                    except Exception as exc:
                        if not stop_event.is_set():
                            print(f"[mic] error: {exc}")
                        break

            async def speaker_player():
                while not stop_event.is_set():
                    try:
                        chunk = await asyncio.wait_for(audio_out_q.get(), timeout=0.2)
                    except asyncio.TimeoutError:
                        continue
                    if muted_flag["muted"]:
                        continue
                    try:
                        await asyncio.to_thread(out_stream.write, chunk)
                    except Exception as exc:
                        if not stop_event.is_set():
                            print(f"[speaker] error: {exc}")
                        break

            async def screen_sender():
                interval = max(0.5, 1.0 / max(0.1, fps))
                while not stop_event.is_set():
                    try:
                        jpg = await asyncio.to_thread(tools.capture_jpeg_bytes, 1280, 68, True)
                        await session.send_realtime_input(
                            video=types.Blob(data=jpg, mime_type="image/jpeg")
                        )
                    except Exception as exc:
                        if not stop_event.is_set():
                            print(f"[screen] error: {exc}")
                        break
                    send_frame_now.clear()
                    try:
                        await asyncio.wait_for(send_frame_now.wait(), timeout=interval)
                    except asyncio.TimeoutError:
                        pass

            async def receiver():
                while not stop_event.is_set():
                    try:
                        async for msg in session.receive():
                            if stop_event.is_set():
                                return
                            sc = getattr(msg, "server_content", None)
                            if sc is not None:
                                if getattr(sc, "interrupted", False):
                                    clear_queue(audio_out_q)
                                    caption_buf.clear()
                                    hud.set_status("● مقاطعة — يستمع لك...", "#38bdf8")

                                in_tr = getattr(sc, "input_transcription", None)
                                if in_tr and getattr(in_tr, "text", None):
                                    hud.set_status(f"أنت: {in_tr.text.strip()[:70]}", "#94a3b8")

                                out_tr = getattr(sc, "output_transcription", None)
                                if out_tr and getattr(out_tr, "text", None):
                                    caption_buf.append(out_tr.text)
                                    hud.set_caption("".join(caption_buf).strip())

                                mt = getattr(sc, "model_turn", None)
                                if mt and getattr(mt, "parts", None):
                                    for part in mt.parts:
                                        inline = getattr(part, "inline_data", None)
                                        if inline and getattr(inline, "data", None) and not muted_flag["muted"]:
                                            try:
                                                audio_out_q.put_nowait(inline.data)
                                            except asyncio.QueueFull:
                                                clear_queue(audio_out_q)
                                                audio_out_q.put_nowait(inline.data)
                                        txt = getattr(part, "text", None)
                                        if txt:
                                            caption_buf.append(txt)
                                            hud.set_caption("".join(caption_buf).strip())

                                if getattr(sc, "turn_complete", False):
                                    if caption_buf:
                                        print(f"[AI] {''.join(caption_buf).strip()}")
                                    caption_buf.clear()
                                    hud.set_status("● My-Skydive جاهز — يستمع لك", "#22c55e")

                            tc = getattr(msg, "tool_call", None)
                            if tc and getattr(tc, "function_calls", None):
                                responses: list[types.FunctionResponse] = []
                                for fc in tc.function_calls:
                                    name = fc.name
                                    args = dict(fc.args or {})
                                    print(f"  [tool] {name}({args})")
                                    hud.set_status(f"⚙ ينفّذ: {name}...", "#f59e0b")
                                    fn = tool_map.get(name)
                                    if not fn:
                                        result: dict[str, Any] = {"ok": False, "error": f"Unknown tool: {name}"}
                                    else:
                                        try:
                                            result = await asyncio.to_thread(fn, **args)
                                        except Exception as exc:
                                            result = {"ok": False, "error": str(exc)}
                                    print(f"  [result] {result}")
                                    ok_flag = result.get("verified", result.get("ok", False))
                                    hud.set_status(
                                        f"{'✓ تم التحقق' if ok_flag else '✗ لم يتم التحقق'}: {name}",
                                        "#22c55e" if ok_flag else "#ef4444",
                                    )
                                    responses.append(
                                        types.FunctionResponse(id=fc.id, name=name, response=result)
                                    )
                                await session.send_tool_response(function_responses=responses)
                                send_frame_now.set()
                    except Exception as exc:
                        if not stop_event.is_set():
                            print(f"[receiver] closed/error: {exc}")
                        stop_event.set()
                        return

            mic_stream.start()
            out_stream.start()
            try:
                await asyncio.gather(
                    mic_sender(),
                    speaker_player(),
                    screen_sender(),
                    receiver(),
                    watch_double_esc(stop_event),
                    return_exceptions=True,
                )
            finally:
                stop_event.set()
                mic_stream.stop()
                mic_stream.close()
                out_stream.stop()
                out_stream.close()
    finally:
        hud.close()


def _acquire_single_instance() -> int | None:
    """Prevent duplicate My-Skydive instances (fixes double overlays & mic conflicts)."""
    ERROR_ALREADY_EXISTS = 183
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Global\\MySkydiveSingleInstanceMutex")
    if not mutex:
        return None
    if ctypes.windll.kernel32.GetLastError() == ERROR_ALREADY_EXISTS:
        ctypes.windll.kernel32.CloseHandle(mutex)
        return None
    return mutex


async def main() -> None:
    mutex = _acquire_single_instance()
    if mutex is None:
        return
    try:
        api_key = load_api_key()
        fps = float(os.environ.get("SKYDIVE_SCREEN_FPS", "1.0"))
        model = os.environ.get("SKYDIVE_MODEL", "gemini-4-live").strip() or "gemini-4-live"
        await run_session(model, api_key, fps)
    finally:
        ctypes.windll.kernel32.CloseHandle(mutex)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[My-Skydive v2] Stopped.")
