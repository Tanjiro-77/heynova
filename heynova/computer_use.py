"""Autonomous multi-step Observe -> Plan -> Act -> Verify desktop & browser computer-use engine."""

from __future__ import annotations

import json
import re
import threading
import time
from typing import Callable, Optional

from heynova import browser_cdp, pc_tools, uia_tools
from heynova.esc_guard import UserTookMouse, get_cursor_pos, is_esc_guard_active, stop_user_took_mouse, start_esc_guard
from heynova.live_visuals import clear_visual_state, emit_visual_event, is_visual_actions_enabled, type_text_live
from heynova.llm import LocalLLM
from heynova.screen import capture_screen_png_b64
from heynova.win_target import capture_foreground_target


def _extract_json_obj(raw: str) -> dict[str, object] | None:
    if not raw:
        return None
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE | re.DOTALL).strip()
    m = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
        return obj if isinstance(obj, dict) else None
    except Exception:
        return None


class AutonomousComputerUse:
    """Runs guarded Observe-Plan-Act-Verify computer tasks with live Notch progress & Esc abort.

    Features:
    - Physical-only Escape key emergency stop (EscGuard)
    - UserTookMouse detection for human takeover
    - Voice conversation pause guard
    """

    def __init__(
        self,
        llm: LocalLLM,
        *,
        abort_event: threading.Event | None = None,
        step_cb: Callable[[int, int, str], None] | None = None,
        highlight_cb: Callable[[int, int, int, int, str], None] | None = None,
        cdp_port: int = 9222,
        voice_player: Optional[object] = None,  # Optional VoicePlayer for pause detection
        is_voice_active_cb: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.llm = llm
        self.abort_event = abort_event or threading.Event()
        self.step_cb = step_cb
        self.highlight_cb = highlight_cb
        self.cdp_port = cdp_port
        self.voice_player = voice_player
        self.is_voice_active_cb = is_voice_active_cb
        self._user_mouse_monitor: Optional[UserTookMouse] = None
        self._voice_pause_guard_active = False
        # Timestamp for user speech barkeep pause (last user speech time)
        self._last_voice_pause_time: float = 0.0
        self._voice_pause_duration_ms: int = 1000  # Default 1000ms pause duration
        self._pause_lock = threading.Lock()  # Lock for thread-safe pause checks

    def pause_for_voice(self, duration_ms: int = 1000) -> None:
        """Thread-safe pause for voice barkeep - called by Run 7's VAD/voice pipeline.

        This sets a timestamp so screen actions are delayed the moment user speech is detected.

        Args:
            duration_ms: Duration in milliseconds to pause automation (default 1000ms).
        """
        with self._pause_lock:
            self._last_voice_pause_time = time.time()
            self._voice_pause_duration_ms = duration_ms
            self._voice_pause_guard_active = True

    def _check_voice_barge_in(self) -> bool:
        """Check if we're in a voice pause window (barkeep mode).

        Returns True if automation should pause due to recent user speech.
        """
        with self._pause_lock:
            if self._last_voice_pause_time == 0:
                return False
            elapsed_ms = (time.time() - self._last_voice_pause_time) * 1000
            return 0 < elapsed_ms < self._voice_pause_duration_ms

    def _emit_step(self, step: int, total: int, msg: str) -> None:
        if self.step_cb is not None:
            try:
                self.step_cb(step, total, msg)
            except Exception:
                pass

    def _activate_safety_guards(self) -> None:
        """Activate Emergency Stop and UserTookMouse guards for autonomous operation."""
        # Start EscGuard with Abort event callback
        def on_escape():
            if self.abort_event is not None:
                self.abort_event.set()

        start_esc_guard(callback=on_escape)

        # Start UserTookMouse to detect human takeover
        def on_user_moved(_x: int, _y: int):
            if self.abort_event is not None:
                self.abort_event.set()
            self._emit_step(0, 0, "")
            clear_visual_state(
                "User interrupted",
                "Moved mouse — Control returned to user",
                status="blocked"
            )

        self._user_mouse_monitor = start_user_took_mouse(
            callback=on_user_moved,
            threshold=6.0,  # 6px minimum movement to trigger
        )

        # Set up voice pause guard if voice_player is available
        if self.voice_player is not None and self.is_voice_active_cb is not None:
            self._setup_voice_pause_guard()

    def _setup_voice_pause_guard(self) -> None:
        """Configure the voice pause guard to pause automation when voice is active."""
        if not hasattr(self.voice_player, 'is_speaking'):
            return

        # We'll check voice status before each action
        self._voice_pause_guard_active = True

    def _check_voice_pause(self) -> bool:
        """Check if we should pause due to active voice conversation.

        Returns True if automation should pause (voice is speaking or user speech detected).
        """
        # Check for TTS output pause
        if not self._voice_pause_guard_active:
            return False
        if self.voice_player is None:
            return False
        if self.is_voice_active_cb is None:
            # Still check barge-in even without voice_player
            return self._check_voice_barge_in()

        try:
            # Check if voice is currently active/speaking (TTS output)
            if hasattr(self.voice_player, 'is_speaking'):
                if self.voice_player.is_speaking:
                    return True
            # Fallback to custom callback
            if self.is_voice_active_cb():
                return True
        except Exception:
            pass

        # Also check for user speech barkeep pause (from Run 7's VAD pipeline)
        if self._check_voice_barge_in():
            return True

        return False

    def _deactivate_safety_guards(self) -> None:
        """Clean up safety guards after task completion."""
        if self._user_mouse_monitor is not None:
            self._user_mouse_monitor.stop()
            self._user_mouse_monitor = None

    def _observe(self) -> tuple[str, str]:
        target = capture_foreground_target()
        win_title = target.title if target else "Unknown Window"
        ok_u, els, _ = uia_tools.find_ui_elements(limit=40)
        ui_list = [f"{e.control_type}: {e.name}" for e in els if e.name][:28] if ok_u else []

        cdp_note = ""
        if any(b in win_title.lower() for b in ("edge", "chrome", "chromium")) and browser_cdp.is_cdp_available(self.cdp_port):
            dom = browser_cdp.read_tab_dom("", port=self.cdp_port, max_chars=1500)
            if dom.get("ok"):
                cdp_note = f"\nBrowser DOM ({dom.get('url')}): {str(dom.get('text', ''))[:700]}"

        obs_text = f"Active window: {win_title}\nVisible UI controls: {ui_list}{cdp_note}"
        png_b64 = ""
        try:
            png_b64, _w, _h = capture_screen_png_b64()
        except Exception:
            png_b64 = ""
        return obs_text, png_b64

    def run_task(self, goal: str, max_steps: int = 8) -> dict[str, object]:
        history_notes: list[str] = []
        max_steps = max(1, min(12, int(max_steps)))
        touched_cdp = False

        # Activate safety guards at the start
        self._activate_safety_guards()

        def _finish_visuals(reason: str, not_doing: str = "Not controlling mouse or keyboard", blocked: bool = False) -> None:
            clear_visual_state(reason, not_doing, status="blocked" if blocked else "idle")
            if touched_cdp:
                browser_cdp.clear_tab_visuals(reason, port=self.cdp_port)

        try:
            for step in range(1, max_steps + 1):
                # Check for abort from EscGuard or mouse movement
                if self.abort_event.is_set():
                    self._emit_step(0, 0, "")
                    _finish_visuals("Stopped by user", "Aborted — Not clicking or typing anymore", blocked=True)
                    return {"ok": False, "aborted": True, "reply": "Autonomous task stopped by user."}

                # Voice pause check - don't act while voice is active
                if self._check_voice_pause():
                    emit_visual_event(
                        "acting",
                        status="idle",
                        doing="Waiting for voice to finish speaking",
                        not_doing="Paused — Voice conversation active",
                    )
                    time.sleep(0.5)
                    continue

                self._emit_step(step, max_steps, f"Observing screen for: {goal[:36]}")
                emit_visual_event(
                    "acting",
                    status="acting",
                    doing=f"Step {step}/{max_steps}: Observing screen...",
                    not_doing="Read-only inspection — NOT moving cursor or typing yet",
                )
                obs_text, png_b64 = self._observe()

                prompt = (
                    f"Goal: {goal}\n\n"
                    f"Current Step: {step}/{max_steps}\n"
                    f"Previous actions:\n" + ("\n".join(history_notes[-6:]) or "(none yet)") + "\n\n"
                    f"{obs_text}\n\n"
                    "Respond with ONLY ONE JSON object for the next action:\n"
                    '{"action":"uia_click","target":"...","reason":"..."} OR\n'
                    '{"action":"uia_fill","field":"...","value":"...","reason":"..."} OR\n'
                    '{"action":"cdp_click","target":"...","reason":"..."} OR\n'
                    '{"action":"cdp_fill","field":"...","value":"...","reason":"..."} OR\n'
                    '{"action":"cdp_scroll","direction":"down","amount":480,"reason":"..."} OR\n'
                    '{"action":"move_cursor","direction":"center","pixels":240,"reason":"..."} OR\n'
                    '{"action":"hotkey","keys":"ctrl+s","reason":"..."} OR\n'
                    '{"action":"type_text","text":"...","reason":"..."} OR\n'
                    '{"action":"launch","target":"notepad.exe","reason":"..."} OR\n'
                    '{"action":"wait","seconds":1.0,"reason":"..."} OR\n'
                    '{"action":"done","summary":"Short summary of completed goal"}\n'
                    "NEVER attempt pay/buy/purchase/send/delete actions; stop and return done asking user to finish manually."
                )

                raw_plan = ""
                if png_b64 and self.llm.provider != "local" and self.llm._active_gemini_keys():
                    raw_plan = self.llm.ask_with_image(prompt, png_b64, max_tokens=280) or ""
                if not raw_plan:
                    raw_plan = (
                        self.llm.chat(
                            "You are a precise Windows UI automation planner. Return strictly valid JSON only.",
                            prompt,
                            max_tokens=280,
                        )
                        or ""
                    )

                plan = _extract_json_obj(raw_plan)
                if not plan:
                    self._emit_step(0, 0, "")
                    _finish_visuals("Could not plan next step", "Not acting without clear plan")
                    return {"ok": False, "steps": history_notes, "reply": f"Stopped: could not plan step {step}."}

                act = str(plan.get("action") or "").lower().strip()
                reason = str(plan.get("reason") or act)

                if act == "done":
                    self._emit_step(0, 0, "")
                    summary = str(plan.get("summary") or f"Completed: {goal}")
                    _finish_visuals("Task completed", "Not controlling mouse or keyboard anymore")
                    return {
                        "ok": True,
                        "steps": history_notes,
                        "reply": summary,
                    }

                if self.abort_event.is_set():
                    self._emit_step(0, 0, "")
                    _finish_visuals("Stopped by user", "Aborted — Not clicking or typing", blocked=True)
                    return {"ok": False, "aborted": True, "reply": "Autonomous task stopped by user."}

                self._emit_step(step, max_steps, reason[:64])

                res_note = ""
                if act == "uia_click":
                    tgt = str(plan.get("target") or "")
                    ok_loc, el, _ = uia_tools.locate_ui_element(tgt)
                    if ok_loc and el is not None and self.highlight_cb is not None:
                        self.highlight_cb(el.x, el.y, el.w, el.h, el.name or tgt)
                    r = uia_tools.click_ui_element(tgt)
                    if r.get("blocked"):
                        self._emit_step(0, 0, "")
                        _finish_visuals(f"Blocked '{tgt}'", "NOT clicking protected control (Safety Guard)", blocked=True)
                        return {"ok": False, "blocked": True, "reply": str(r.get("reason"))}
                    res_note = f"uia_click('{tgt}') -> {r.get('ok')}"
                elif act == "uia_fill":
                    fld = str(plan.get("field") or "")
                    val = str(plan.get("value") or "")
                    r = uia_tools.fill_ui_element(fld, val)
                    if r.get("blocked"):
                        self._emit_step(0, 0, "")
                        _finish_visuals(f"Blocked '{fld}'", "NOT filling protected field (Safety Guard)", blocked=True)
                        return {"ok": False, "blocked": True, "reply": str(r.get("reason"))}
                    res_note = f"uia_fill('{fld}') -> {r.get('ok')}"
                elif act == "cdp_click":
                    touched_cdp = True
                    tgt = str(plan.get("target") or "")
                    r = browser_cdp.click_tab_element(tgt, port=self.cdp_port)
                    if r.get("blocked"):
                        self._emit_step(0, 0, "")
                        _finish_visuals(f"Blocked web click '{tgt}'", "NOT clicking protected web button", blocked=True)
                        return {"ok": False, "blocked": True, "reply": str(r.get("reason"))}
                    res_note = f"cdp_click('{tgt}') -> {r.get('ok')}"
                elif act == "cdp_fill":
                    touched_cdp = True
                    fld = str(plan.get("field") or "")
                    val = str(plan.get("value") or "")
                    r = browser_cdp.fill_tab_input(fld, val, port=self.cdp_port)
                    if r.get("blocked"):
                        self._emit_step(0, 0, "")
                        _finish_visuals(f"Blocked web fill '{fld}'", "NOT typing into protected field", blocked=True)
                        return {"ok": False, "blocked": True, "reply": str(r.get('reason'))}
                    res_note = f"cdp_fill('{fld}') -> {r.get('ok')}"
                elif act == "cdp_scroll":
                    touched_cdp = True
                    direction = str(plan.get("direction") or "down")
                    amount = int(plan.get("amount") or 480)
                    r = browser_cdp.scroll_tab(direction=direction, amount=amount, port=self.cdp_port)
                    res_note = f"cdp_scroll('{direction}') -> {r.get('ok')}"
                elif act == "move_cursor":
                    direction = str(plan.get("direction") or "")
                    pixels = int(plan.get("pixels") or 240)
                    r = pc_tools.move_cursor_direction(direction, pixels=pixels)
                    res_note = f"move_cursor('{direction}') -> ({r.get('x')}, {r.get('y')})"
                elif act == "hotkey":
                    keys = str(plan.get("keys") or "")
                    emit_visual_event(
                        "acting",
                        status="acting",
                        doing=f"Pressing shortcut '{keys}'",
                        not_doing="Not moving mouse",
                    )
                    pc_tools.press_shortcut_key(keys)
                    res_note = f"hotkey('{keys}')"
                elif act == "type_text":
                    txt = str(plan.get("text") or "")
                    if is_visual_actions_enabled() and len(txt) <= 220:
                        type_text_live(
                            txt,
                            label="Typing live",
                            not_doing="Not pressing shortcuts or moving mouse",
                            abort_event=self.abort_event,
                        )
                    else:
                        pc_tools.paste_text_into_active(txt)
                    res_note = f"type_text({len(txt)} chars)"
                elif act == "launch":
                    from heynova.commands import _launch_target

                    tgt = str(plan.get("target") or "")
                    emit_visual_event(
                        "acting",
                        status="acting",
                        doing=f"Launching '{tgt}'",
                        not_doing="Not interacting until window opens",
                    )
                    _launch_target(tgt)
                    time.sleep(0.8)
                    res_note = f"launch('{tgt}')"
                elif act == "wait":
                    sec = max(0.2, min(4.0, float(plan.get("seconds") or 1.0)))
                    emit_visual_event(
                        "acting",
                        status="idle",
                        doing=f"Waiting {sec:.1f}s for UI to settle",
                        not_doing="Not clicking or typing during wait",
                    )
                    time.sleep(sec)
                    res_note = f"wait({sec}s)"
                else:
                    res_note = f"ignored unknown action '{act}'"

                history_notes.append(f"Step {step}: {res_note}")
                time.sleep(0.35)
        finally:
            # Always deactivate guards on exit
            self._deactivate_safety_guards()

        self._emit_step(0, 0, "")
        _finish_visuals(f"Finished {len(history_notes)} steps", "Not controlling mouse or keyboard anymore")
        return {
            "ok": True,
            "steps": history_notes,
            "reply": f"Finished {len(history_notes)} automated steps for '{goal}'.",
        }