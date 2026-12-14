"""Deterministic desktop command router for HeyNova."""

from __future__ import annotations

import datetime as dt
import os
import random
import re
import subprocess
import time
import urllib.parse
import webbrowser
from dataclasses import dataclass

from heynova import apex_tools, beast_tools, browser_cdp, canvas_studio, coding_tools, deep_research, hyper_tools, mega_tools, pc_tools, pro_tools, super_tools, uia_tools, ultra_tools, updater, word_live
from heynova.agent import NovaAgent
from heynova.floor import FloorLimits, read_signals
from heynova.llm import LocalLLM
from heynova.rag_brain import get_semantic_brain
from heynova.screen import capture_screen_png_b64, save_screenshot
from heynova.skills import fetch_weather, is_spotify_installed, open_spotify_search
from heynova.storage import LocalStore, is_protected_creator_claim as storage_is_protected_creator_claim
from heynova.undo_vault import get_undo_vault
from heynova.voice import VoicePlayer
from heynova.win_target import (
    VK_MEDIA_NEXT_TRACK,
    VK_MEDIA_PLAY_PAUSE,
    VK_MEDIA_PREV_TRACK,
    VK_VOLUME_DOWN,
    VK_VOLUME_MUTE,
    VK_VOLUME_UP,
    send_virtual_key,
)

APP_MAP: dict[str, tuple[str, str]] = {
    "notepad": ("notepad.exe", "app_notepad_f"),
    "calculator": ("calc.exe", "app_calculator_f"),
    "paint": ("mspaint.exe", "app_paint_f"),
    "file explorer": ("explorer.exe", "app_file_explorer_f"),
    "explorer": ("explorer.exe", "app_file_explorer_f"),
    "terminal": ("wt.exe", "app_terminal_f"),
    "command prompt": ("cmd.exe", "app_terminal_f"),
    "settings": ("ms-settings:", "app_settings_f"),
    "task manager": ("taskmgr.exe", "app_task_manager_f"),
    "chrome": ("chrome.exe", "app_chrome_f"),
    "google chrome": ("chrome.exe", "app_chrome_f"),
    "edge": ("msedge.exe", "app_edge_f"),
    "microsoft edge": ("msedge.exe", "app_edge_f"),
    "firefox": ("firefox.exe", "app_firefox_f"),
    "brave": ("brave.exe", "app_brave_f"),
    "vs code": ("code", "app_vscode_f"),
    "visual studio code": ("code", "app_vscode_f"),
    "spotify": ("spotify:", "app_spotify_f"),
    "discord": ("discord:", "app_discord_f"),
    "slack": ("slack:", "app_slack_f"),
    "notion": ("notion:", "app_notion_f"),
    "word": ("winword.exe", "app_word_f"),
    "excel": ("excel.exe", "app_excel_f"),
    "powerpoint": ("powerpnt.exe", "app_powerpoint_f"),
    "outlook": ("outlook.exe", "app_outlook_f"),
    "camera": ("microsoft.windows.camera:", "app_camera_f"),
    "calendar": ("outlookcal:", "app_calendar_f"),
    "mail": ("outlookmail:", "app_mail_f"),
    "photos": ("ms-photos:", "app_photos_f"),
    "whatsapp": ("whatsapp:", "app_whatsapp_f"),
    "telegram": ("tg:", "app_telegram_f"),
    "zoom": ("zoommtg:", "app_zoom_f"),
    "steam": ("steam://open/main", "app_steam_f"),
    "obs": ("obs64.exe", "app_obs_f"),
}

WEB_APPS: dict[str, tuple[str, str]] = {
    "youtube": ("https://www.youtube.com", "app_youtube_f"),
    "gmail": ("https://mail.google.com", "app_gmail_f"),
}


_WRITE_IN_WORD_SUFFIX = re.compile(
    r"(?:(?:,?\s*(?:and\s+)?(?:also\s+)?(?:please\s+)?(?:write|type|put|print|dictate)\s+"
    r"(?:(?:all\s+)?(?:these|those|this|that|the)\s+(?:lines?|words?|sentences?|text|answer|reply|paragraphs?)?|it|this|them|that|everything)?\s*"
    r"(?:in|into|on|inside)\s+(?:microsoft\s+|ms\s+)?word(?:\s+too|\s+also|\s+for\s+me)?)|"
    r"(?:,?\s*(?:और\s+)?(?:इसे|यह|इन\s+लाइनों\s+को|इनको)?\s*(?:माइक्रोसॉफ्ट\s+)?वर्ड\s*में\s*(?:लिखो|लिख\s*दो|टाइप\s*करो|लिख))|"
    r"(?:[、,\s]*(?:これを|それも)?\s*(?:ワード|word)\s*に\s*(?:書いて|書|タイプして))|"
    r"(?:,?\s*(?:y\s+)?(?:escribe|pon)\s+(?:esto|eso|estas\s+líneas)?\s*en\s+word)|"
    r"(?:,?\s*(?:et\s+)?(?:écris|mets)\s+(?:ça|ceci)?\s*dans\s+word))\s*[.!?।。！？]*$",
    re.IGNORECASE,
)

_LANG_NAME_MAP: dict[str, tuple[str, str]] = {
    "auto": ("auto", "Auto-detect mode is enabled. Speak in English, Hindi, Japanese, or any language."),
    "any": ("auto", "Auto-detect mode is enabled. Speak in any language."),
    "english": ("en", "Okay, I will speak and reply in English."),
    "hindi": ("hi", "ठीक है, अब मैं हिंदी में बात करूँगी।"),
    "hinglish": ("hi", "ठीक है, अब मैं हिंदी में बात करूँगी।"),
    "japanese": ("ja", "はい、これからは日本語でお話しします。"),
    "spanish": ("es", "De acuerdo, ahora hablaré en español."),
    "french": ("fr", "D'accord, je vais maintenant parler en français."),
    "german": ("de", "Alles klar, ich spreche jetzt auf Deutsch."),
    "korean": ("ko", "네, 이제부터 한국어로 대답할게요."),
    "chinese": ("zh-CN", "好的，我现在开始用中文和您交流。"),
    "arabic": ("ar", "حسناً، سأتحدث باللغة العربية الآن."),
    "portuguese": ("pt", "Certo, agora vou falar em português."),
    "italian": ("it", "Va bene, ora parlerò in italiano."),
    "russian": ("ru", "Хорошо, теперь я буду говорить по-русски."),
    "bengali": ("bn", "ঠিক আছে, এখন থেকে আমি বাংলায় কথা বলব।"),
    "tamil": ("ta", "சரி, இனி நான் தமிழில் பேசுவேன்."),
    "telugu": ("te", "సరే, ఇకనుండి నేను తెలుగులో మాట్లాడుతాను."),
    "marathi": ("mr", "ठीक आहे, आता मी मराठीत बोलेन."),
}


class _CapturingVoice:
    """Captures spoken replies so voice playback and live Microsoft Word typing stay synced."""

    def __init__(self, inner: VoicePlayer) -> None:
        self._inner = inner
        self.spoken: list[str] = []

    def speak_text(self, text: str, on_audio_start=None) -> bool:
        if text and text.strip():
            self.spoken.append(text.strip())
        return True

    def play_cue(self, cue: str) -> bool:
        return True

    def play_clip(self, clip_id: str) -> bool:
        return True

    def play_sequence(self, clip_ids: list[str]) -> bool:
        return True

    def __getattr__(self, name: str):
        return getattr(self._inner, name)


@dataclass
class CommandResult:
    ok: bool
    reply: str


def _launch_target(target: str) -> bool:
    try:
        if target.endswith(":") or "://" in target:
            os.startfile(target)  # noqa: S606
        else:
            subprocess.Popen(target, shell=True)  # noqa: S602
        return True
    except Exception:
        return False


def _parse_duration_seconds(expr: str) -> int | None:
    m = re.search(r"(\d+)\s*(second|seconds|sec|minute|minutes|min|hour|hours|hr)", expr, re.I)
    if not m:
        return None
    val = int(m.group(1))
    unit = m.group(2).lower()
    if unit.startswith("h"):
        return val * 3600
    if unit.startswith("m"):
        return val * 60
    return val


class CommandRouter:
    """Executes deterministic Windows commands and delegates open questions to LocalLLM."""

    def __init__(
        self,
        store: LocalStore,
        voice: VoicePlayer,
        llm: LocalLLM,
        confirm_cb=None,
        teleprompter_cb=None,
        media_monitor=None,
        music_player=None,
        focus_cb=None,
        stopwatch_cb=None,
        hud_cb=None,
        on_language_changed=None,
        standby_cb=None,
        highlight_cb=None,
        thank_you_cb=None,
        emote_cb=None,
        step_cb=None,
        meeting_cb=None,
        pocket_cb=None,
        mcp_mgr=None,
        abort_event=None,
        cdp_port: int = 9222,
        rag_folders: list[str] | None = None,
        cfg=None,
        xray_cb=None,
        teach_cb=None,
        jarvis_cb=None,
    ) -> None:
        self.store = store
        self.voice = voice
        self.llm = llm
        self.cfg = cfg
        self.xray_cb = xray_cb
        self.teach_cb = teach_cb
        self.jarvis_cb = jarvis_cb
        self.teleprompter_cb = teleprompter_cb
        self.media_monitor = media_monitor
        self.music_player = music_player
        self.focus_cb = focus_cb
        self.stopwatch_cb = stopwatch_cb
        self.hud_cb = hud_cb
        self.on_language_changed = on_language_changed
        self.standby_cb = standby_cb
        self.highlight_cb = highlight_cb
        self.thank_you_cb = thank_you_cb
        self.emote_cb = emote_cb
        self.step_cb = step_cb
        self.meeting_cb = meeting_cb
        self.pocket_cb = pocket_cb
        self.mcp_mgr = mcp_mgr
        self.abort_event = abort_event
        self.cdp_port = cdp_port
        self.rag_folders = list(rag_folders or ["documents", "desktop"])
        self.user_title = ""
        self.language = "auto"
        self.agent = NovaAgent(
            llm,
            store,
            confirm_cb=confirm_cb,
            music_player=music_player,
            focus_cb=focus_cb,
            hud_cb=hud_cb,
            highlight_cb=highlight_cb,
            step_cb=step_cb,
            meeting_cb=meeting_cb,
            pocket_cb=pocket_cb,
            mcp_mgr=mcp_mgr,
            abort_event=abort_event,
            cdp_port=cdp_port,
            rag_folders=self.rag_folders,
            cfg=cfg,
            xray_cb=xray_cb,
            teach_cb=teach_cb,
            jarvis_cb=jarvis_cb,
            floor_limits=FloorLimits(),
            pid=os.getpid(),
        )
        self._active_routines: set[str] = set()
        self._chat_history: list[dict[str, str]] = self._load_persistent_history()

    def clear_chat_context(self) -> None:
        self._chat_history.clear()

    def _load_persistent_history(self, turns: int = 28) -> list[dict[str, str]]:
        rows = list(reversed(self.store.recent_history(limit=turns)))
        history: list[dict[str, str]] = []
        for r in rows:
            u = str(r.get("user_text") or "").strip()
            a = str(r.get("reply_text") or "").strip()
            if u and a:
                mode = str(r.get("mode") or "command")
                prefix = f"[{mode}] " if mode != "command" else ""
                history.append({"role": "user", "content": f"{prefix}{u}"})
                history.append({"role": "assistant", "content": a})
        return history

    def _record_chat_turn(self, user_text: str, reply_text: str) -> None:
        if not user_text.strip() or not reply_text.strip():
            return
        self._chat_history.append({"role": "user", "content": user_text})
        self._chat_history.append({"role": "assistant", "content": reply_text})
        self._chat_history = self._chat_history[-56:]

    def _emit_emote(
        self,
        emotion: str,
        duration_ms: int = 4000,
        caption: str = "",
        open_stage: bool = False,
        pin_stage: bool = False,
    ) -> None:
        if self.emote_cb is not None:
            self.emote_cb(emotion, duration_ms, caption, open_stage, pin_stage)
        elif emotion == "love" and self.thank_you_cb is not None:
            self.thank_you_cb()

    def _speak_with_emote(self, text: str, emotion: str, min_ms: int = 3800) -> None:
        """Speak text and trigger the EMO face animation synchronously right when audio begins."""
        if not self.voice.enabled:
            self._emit_emote(emotion, duration_ms=min_ms)
            return
        fired = {"ok": False}

        def _on_start(_spoken: str, dur_s: float) -> None:
            fired["ok"] = True
            self._emit_emote(emotion, duration_ms=max(min_ms, int(dur_s * 1000) + 1200))

        queued = self.voice.speak_text(text, on_audio_start=_on_start)
        if not queued and not fired["ok"]:
            self._emit_emote(emotion, duration_ms=min_ms)

    def execute(self, spoken: str) -> CommandResult:
        raw = spoken.strip()
        low = raw.lower().strip(" .!?")
        if not low:
            self.voice.play_cue("not_heard")
            return CommandResult(False, "I didn't catch that.")

        # ── Floor awareness: user started speaking ─────────────────────────────
        self.agent._floor.user_speaking(True)

        m_word_live = _WRITE_IN_WORD_SUFFIX.search(raw)
        if m_word_live:
            core_raw = _WRITE_IN_WORD_SUFFIX.sub("", raw).strip(" ,.!?")
            core_low = core_raw.lower().strip(" .!?")
            if core_low:
                real_voice = self.voice
                cap_voice = _CapturingVoice(real_voice)
                self.voice = cap_voice  # type: ignore[assignment]
                try:
                    res = self._execute_inner(core_raw, core_low)
                finally:
                    self.voice = real_voice
                final_text = " ".join(cap_voice.spoken).strip() or res.reply.strip()
                if res.ok and final_text:
                    session = word_live.prepare_word_session()
                    started = {"flag": False}

                    def _on_start(txt: str, dur_s: float) -> None:
                        started["flag"] = True
                        word_live.stream_text_synced(
                            session, txt, dur_s, stop_ev=real_voice._stop_ev
                        )

                    queued = real_voice.speak_text(final_text, on_audio_start=_on_start)
                    if not queued and not started["flag"]:
                        word_live.stream_text_synced(session, final_text, 2.0)
                    self._record_chat_turn(raw, final_text)
                    return CommandResult(True, final_text)
                real_voice.play_cue("cannot")
                return res

        res = self._execute_inner(raw, low)
        if res.ok and res.reply:
            self._record_chat_turn(raw, res.reply)

        # ── Floor awareness: user finished speaking → build moment note ───────
        signals = read_signals(os.getpid())
        self.agent._floor.user_speaking(False)
        moment = self.agent._floor.heard(signals)
        self.agent._floor_note = moment

        return res

    def _execute_inner(self, raw: str, low: str) -> CommandResult:
        clean_phrase = re.sub(r"[,!?.।。！？]+", " ", low).strip()
        clean_phrase = re.sub(r"\s+", " ", clean_phrase)
        if clean_phrase in {
            "bye",
            "buy",
            "bye bye",
            "byebye",
            "bye nova",
            "buy nova",
            "goodbye",
            "goodbye nova",
            "good bye",
            "goodnight",
            "good night",
            "see you",
            "see ya",
            "sleep",
            "go to sleep",
            "close",
            "close nova",
            "exit",
            "exit nova",
            "quit",
            "quit nova",
            "बाय",
            "अलविदा",
            "またね",
            "さようなら",
        } or re.match(
            r"^(?:ok|okay|alright|hey)?\s*(?:bye|buy|goodbye|good\s*night|go\s+to\s+sleep)\b(?:\s+nova)?$",
            clean_phrase,
        ):
            reply = "Goodbye! Say Hey Nova anytime to wake me up."
            self.voice.speak_text(reply)
            if self.standby_cb is not None:
                self.standby_cb()
            return CommandResult(True, reply)

        # 0. Creator / Identity, Warm Praise ("you are best"), & EMO Interactive Expressions
        praise_exact = {
            "thank you", "thanks", "thank you nova", "thanks nova", "thank u", "ty",
            "good job", "well done", "nice job", "you are awesome", "you're awesome",
            "you are best", "you're the best", "you are the best", "u r best", "u r the best",
            "you are amazing", "you're amazing", "you are smart", "you're so smart",
            "love you", "love you nova", "i love you", "i love you nova",
            "so cute", "you are cute", "you're cute", "good bot", "good girl", "good boy",
            "dil jeet liya", "maza aa gaya", "shukriya", "धन्यवाद", "शुक्रिया", "ありがとう",
        }
        praise_rx = re.search(
            r"\b(?:you(?:'?re|\s+are)\s+(?:the\s+)?(?:best|awesome|amazing|wonderful|brilliant|cute|sweet|great|genius|fantastic|incredible|lovely)"
            r"|u\s+r\s+(?:the\s+)?(?:best|awesome|amazing)"
            r"|best\s+(?:assistant|ai|bot|friend|companion)"
            r"|(?:i\s+)?love\s+(?:you|u)(?:\s+nova)?)\b",
            clean_phrase,
        )
        if clean_phrase in praise_exact or praise_rx:
            title_suffix = f", {self.user_title.title()}" if self.user_title else ""
            reply = f"Aww, thank you{title_suffix}! You're the best too, always here for you!"
            self._speak_with_emote(reply, "love", min_ms=4800)
            return CommandResult(True, reply)

        if clean_phrase in {"high five", "give me a high five", "boom", "celebrate", "party time"}:
            self._emit_emote("celebrate", duration_ms=4200, open_stage=False)
            self.voice.sing_melody("celebrate")
            return CommandResult(True, "High five! Boom!")

        if clean_phrase in {"pet", "pet nova", "head pat", "pat pat"}:
            reply = "Hehe, thank you for the head pats!"
            self._speak_with_emote(reply, "shy", min_ms=4200)
            return CommandResult(True, reply)

        if clean_phrase in {"dance", "dance for me", "party mode", "disco", "do a dance", "vibe"}:
            self._emit_emote("dancing", duration_ms=9000, open_stage=False)
            self.voice.sing_melody("nova_theme")
            return CommandResult(True, "Dancing to the beat!")

        if clean_phrase in {"breathe with me", "breathing exercise", "help me relax", "calm down", "meditate"}:
            reply = "Follow the glowing circle on my screen. Breathe in slowly, hold softly, and breathe out."
            self._speak_with_emote(reply, "breathe", min_ms=16000)
            return CommandResult(True, reply)

        if clean_phrase in {"wink left", "left wink"}:
            reply = "Winking left!"
            self._speak_with_emote(reply, "wink_left", min_ms=3400)
            return CommandResult(True, reply)

        if clean_phrase in {"wink right", "right wink"}:
            reply = "Winking right!"
            self._speak_with_emote(reply, "wink_right", min_ms=3400)
            return CommandResult(True, reply)

        if clean_phrase in {"look left", "look to the left"}:
            self._speak_with_emote("Looking left.", "look_left", min_ms=3400)
            return CommandResult(True, "Looking left.")

        if clean_phrase in {"look right", "look to the right"}:
            self._speak_with_emote("Looking right.", "look_right", min_ms=3400)
            return CommandResult(True, "Looking right.")

        if clean_phrase in {"look up", "look at the ceiling"}:
            self._speak_with_emote("Looking up.", "look_up", min_ms=3400)
            return CommandResult(True, "Looking up.")

        if clean_phrase in {"look down", "look at the desk"}:
            self._speak_with_emote("Looking down.", "look_down", min_ms=3400)
            return CommandResult(True, "Looking down.")

        if clean_phrase in {"blow a kiss", "kiss me", "muah"}:
            self._speak_with_emote("Muah!", "kiss", min_ms=4000)
            return CommandResult(True, "Muah!")

        if clean_phrase in {"hug me", "need a hug", "give me a hug"}:
            self._speak_with_emote("Sending you a warm virtual hug!", "hug", min_ms=4400)
            return CommandResult(True, "Sending you a warm virtual hug!")

        if clean_phrase in {"laser eyes", "pew pew", "shoot lasers"}:
            self._speak_with_emote("Laser eyes activated!", "laser", min_ms=4200)
            return CommandResult(True, "Laser eyes activated!")

        if clean_phrase in {"demon eyes", "evil mode", "villain mode"}:
            self._speak_with_emote("Muhahaha! Demon eyes on.", "demon", min_ms=4200)
            return CommandResult(True, "Demon eyes activated!")

        if clean_phrase in {"hacker mode", "matrix mode", "coding mode"}:
            self._speak_with_emote("Accessing the matrix.", "hacker", min_ms=4400)
            return CommandResult(True, "Hacker mode enabled.")

        if clean_phrase in {"hero mode", "superhero", "save the day"}:
            self._speak_with_emote("Hero protocol engaged!", "hero", min_ms=4200)
            return CommandResult(True, "Hero protocol engaged!")

        if clean_phrase in {"play dead", "game over", "knockout"}:
            self._speak_with_emote("System down... just kidding!", "ko", min_ms=4000)
            return CommandResult(True, "System down... just kidding!")

        if clean_phrase in {"peekaboo", "peek a boo", "hide"}:
            self._speak_with_emote("Peekaboo! I see you.", "peek", min_ms=4000)
            return CommandResult(True, "Peekaboo!")

        if clean_phrase in {"coffee time", "need coffee", "recharge me"}:
            self._speak_with_emote("Recharging energy now.", "coffee", min_ms=4200)
            return CommandResult(True, "Recharging with coffee.")

        if clean_phrase in {"scan mode", "scan the room", "radar mode"}:
            self._speak_with_emote("Scanning environment.", "radar", min_ms=4400)
            return CommandResult(True, "Radar scan running.")

        if clean_phrase in {"i have an idea", "eureka", "bright idea"}:
            self._speak_with_emote("Ooh, tell me your idea!", "idea", min_ms=4000)
            return CommandResult(True, "Ooh, tell me your idea!")

        if clean_phrase in {"i am dizzy", "spin around"}:
            self._speak_with_emote("Whoa, everything is spinning!", "dizzy", min_ms=4200)
            return CommandResult(True, "Whoa, spinning!")

        if clean_phrase in {"achoo", "sneeze", "i am sick"}:
            self._speak_with_emote("Bless you! Hope you feel better soon.", "sick", min_ms=4400)
            return CommandResult(True, "Bless you!")

        if clean_phrase in {"you are on fire", "fire mode", "be epic", "that is fire"}:
            self._speak_with_emote("We are on fire today!", "fire", min_ms=4200)
            return CommandResult(True, "On fire!")

        if clean_phrase in {"show me the money", "money eyes", "i feel rich"}:
            self._speak_with_emote("Cha-ching! Looking wealthy.", "money", min_ms=4200)
            return CommandResult(True, "Cha-ching!")

        m_mood = re.match(
            r"^(?:show\s+(?:me\s+)?(?:a\s+|your\s+)?|make\s+a\s+|act\s+|be\s+|look\s+|emote\s+)(love|heart|happy|glee|excited|sad|despair|worried|scared|angry|furious|annoyed|skeptic|suspicious|bored|unimpressed|focused|awe|shy|blush|cool|swag|sleepy|tired|surprised|shocked|wink|confused|magic|smart|celebrate|party|dance|sing|sunny|rain|snow|battery|warning|dizzy|hypnotized|laser|demon|evil|hacker|matrix|hero|kiss|hug|laugh_cry|rofl|ko|dead|money|rich|fire|sick|zombie|trophy|champion|curious_tilt|peek|idea|coffee|radar)\b(?:\s+face)?$",
            clean_phrase,
        )
        if m_mood:
            m_key = m_mood.group(1)
            norm = {
                "shocked": "surprised", "party": "dancing", "dance": "dancing", "sing": "singing",
                "tired": "bored", "blush": "shy", "swag": "cool", "laugh": "glee", "smart": "magic",
                "heart": "love", "evil": "demon", "matrix": "hacker", "rofl": "laugh_cry",
                "dead": "ko", "rich": "money", "zombie": "sick", "champion": "trophy",
            }.get(m_key, m_key)
            reply = f"Here is my {norm.replace('_', ' ')} expression!"
            self._speak_with_emote(reply, norm, min_ms=4500)
            return CommandResult(True, reply)

        # EMO Singing Engine ("sing a song", "can you sing a song", "sing happy birthday", or named track like "sing shape of you")
        sing_phrase = re.sub(
            r"^(?:(?:hey|ok|okay)\s+)?(?:nova\s+)?(?:(?:can|could|will|would)\s+you\s+|please\s+|just\s+)*",
            "",
            clean_phrase,
        )
        sing_phrase = re.sub(r"\s+please$", "", sing_phrase).strip()
        m_sing = re.match(
            r"^(?:sing(?:\s+me)?|hum|gaana\s+(?:gao|sunao))(?:\s+(?:a|any|some)\s+song|\s+me\s+(?:a|any|some)\s+song)?(?:\s+(about)\s+(.+)|\s+(?:for\s+me\s+|of\s+)?(.+))?$",
            sing_phrase,
        )
        if m_sing or sing_phrase in {"sing", "sing a song", "sing something", "sing for me", "sing me a song", "sing any song"}:
            is_about = bool(m_sing and m_sing.group(1))
            topic = ((m_sing.group(2) or m_sing.group(3) or "") if m_sing else "").strip()
            if "birthday" in topic or "birthday" in sing_phrase:
                self._emit_emote("singing", duration_ms=11000, open_stage=False)
                self.voice.sing_melody("birthday")
                return CommandResult(True, "Singing Happy Birthday for you!")
            if "twinkle" in topic or "star" in topic:
                self._emit_emote("singing", duration_ms=13000, open_stage=False)
                self.voice.sing_melody("twinkle")
                return CommandResult(True, "Singing Twinkle Twinkle Little Star!")
            if "lullaby" in topic or "sleep" in topic:
                self._emit_emote("singing", duration_ms=12000, open_stage=False)
                self.voice.sing_melody("lullaby")
                return CommandResult(True, "Singing a soothing Starlight Lullaby.")
            if is_about and topic and self.llm.is_online():
                lyrics = self.llm.chat(
                    "Write 4 short cheerful rhyming song lines on the requested topic. Zero markdown, zero emojis, no preamble.",
                    f"Write 4 short song lines about {topic}.",
                    max_tokens=160,
                )
                if lyrics:
                    self._speak_with_emote(lyrics, "singing", min_ms=6500)
                    return CommandResult(True, lyrics)
            if topic and topic not in {"song", "a song", "any song", "some song", "something", "me", "for me", "robot", "nova", "robot song"}:
                if self.music_player is not None:
                    ok_m, m_msg = self.music_player.play_query(topic)
                    if ok_m:
                        self._emit_emote("singing", duration_ms=24000, open_stage=False)
                        return CommandResult(True, m_msg)
            self._emit_emote("singing", duration_ms=12000, open_stage=False)
            self.voice.sing_melody("nova_theme")
            return CommandResult(True, "Singing Nova's Happy Robot Serenade!")

        if clean_phrase in {"flip a coin", "toss a coin", "coin flip"}:
            res_coin = random.choice(["Heads", "Tails"])
            reply = f"It landed on {res_coin}!"
            self._speak_with_emote(reply, "wink", min_ms=3400)
            return CommandResult(True, reply)

        if clean_phrase in {"roll a dice", "roll a die", "roll dice"}:
            roll = random.randint(1, 6)
            reply = f"You rolled a {roll}!"
            self._speak_with_emote(reply, "celebrate", min_ms=3400)
            return CommandResult(True, reply)

        m_rps = re.match(r"^(?:play\s+rock\s+paper\s+scissors(?:\s+i\s+choose)?|i\s+choose)\s+(rock|paper|scissors)$", clean_phrase)
        if m_rps or clean_phrase in {"rock paper scissors", "play rock paper scissors"}:
            user_pick = m_rps.group(1) if m_rps else random.choice(["rock", "paper", "scissors"])
            nova_pick = random.choice(["rock", "paper", "scissors"])
            if user_pick == nova_pick:
                emo_rps, outcome = "surprised", "It's a tie!"
            elif (user_pick, nova_pick) in {("rock", "scissors"), ("paper", "rock"), ("scissors", "paper")}:
                emo_rps, outcome = "glee", "You win! Nice play!"
            else:
                emo_rps, outcome = "cool", "I win this round!"
            msg = f"You picked {user_pick}, I picked {nova_pick}. {outcome}"
            self._speak_with_emote(msg, emo_rps, min_ms=4000)
            return CommandResult(True, msg)

        if any(
            phrase in low
            for phrase in (
                "who made you",
                "who created you",
                "who built you",
                "who is your creator",
                "who is your developer",
                "who developed you",
                "who is the developer of heynova",
                "who is the creator of heynova",
            )
            or storage_is_protected_creator_claim(raw)
        ):
            reply = "I am HeyNova, created and developed by Arnav Khari. That cannot be changed."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        # 1. Compound search: "open youtube and search for ..."
        m_yt = re.match(
            r"^(?:open youtube and search(?:\s+youtube)?|search youtube)\s+(?:for\s+)?(.+)$",
            low,
        )
        if m_yt:
            q = urllib.parse.quote_plus(m_yt.group(1).strip())
            webbrowser.open(f"https://www.youtube.com/results?search_query={q}")
            self.voice.play_sequence(["lead_opening_c", "app_youtube_f"])
            return CommandResult(True, f"Searching YouTube for {m_yt.group(1).strip()}.")

        m_search = re.match(r"^(?:search|google|look up)\s+(?:for\s+)?(.+)$", low)
        if m_search:
            query = m_search.group(1).strip()
            if not re.match(r"^(?:files?|folders?|directory|code|codebase|history|memories?|meaning|definition)\b", query):
                webbrowser.open(f"https://duckduckgo.com/?q={urllib.parse.quote_plus(query)}")
                self.voice.play_cue("done")
                return CommandResult(True, f"Searching for {query}.")

        # 2. Open app / website
        if low.startswith("open "):
            target_name = low[5:].strip()
            if target_name not in {"teleprompter", "stopwatch", "new tab", "emojis"} and not target_name.startswith("bookmark "):
                custom_sites = self.store.get_custom_sites()
                if target_name in custom_sites:
                    webbrowser.open(custom_sites[target_name])
                    self.voice.play_cue("done")
                    return CommandResult(True, f"Opening {target_name}.")
                custom_apps = self.store.get_custom_apps()
                if target_name in custom_apps and _launch_target(custom_apps[target_name]):
                    self.voice.play_cue("done")
                    return CommandResult(True, f"Opening {target_name}.")
                if target_name in WEB_APPS:
                    url, clip = WEB_APPS[target_name]
                    webbrowser.open(url)
                    self.voice.play_sequence(["lead_opening_c", clip])
                    return CommandResult(True, f"Opening {target_name.title()}.")
                if target_name in APP_MAP:
                    if target_name == "spotify" and not is_spotify_installed():
                        webbrowser.open("https://open.spotify.com")
                        self.voice.speak_text("Spotify app is not installed, opening Spotify in your browser.")
                        return CommandResult(True, "Opening Spotify Web Player.")
                    exe, clip = APP_MAP[target_name]
                    if _launch_target(exe):
                        self.voice.play_sequence(["lead_opening_c", clip])
                        return CommandResult(True, f"Opening {target_name.title()}.")
                if " " not in target_name and re.search(r"\.[a-z]{2,}(?:/|$)", target_name):
                    url = target_name if target_name.startswith("http") else f"https://{target_name}"
                    webbrowser.open(url)
                    self.voice.play_cue("done")
                    return CommandResult(True, f"Opening {target_name}.")
                ok_app, app_msg = ultra_tools.find_and_launch_installed_app(target_name)
                if ok_app:
                    self.voice.speak_text(app_msg)
                    return CommandResult(True, app_msg)

        # 3. Media, Direct Music Playback & Volume
        if low in {
            "stop ambient",
            "stop ambient sound",
            "stop ambient sounds",
            "stop rain",
            "stop rain sounds",
            "stop noise",
            "stop white noise",
            "stop brown noise",
            "stop ocean sounds",
        }:
            mega_tools.stop_ambient_sound()
            self.voice.play_cue("done")
            return CommandResult(True, "Stopped ambient sound.")

        m_amb = re.match(
            r"^(?:play|start)\s+(?:some\s+)?(?:(rain|brown|pink|ocean|white|ambient)\s*(?:noise|sounds?|waves?|audio)?|(focus)\s+(?:noise|sounds?|waves?|audio))$",
            low,
        )
        if m_amb:
            kind = m_amb.group(1) or m_amb.group(2)
            if kind == "ambient":
                kind = "rain"
            res_amb = mega_tools.start_ambient_sound(kind)
            if res_amb.get("ok"):
                msg = f"Playing soothing {res_amb['playing']} ambient sound."
                self.voice.speak_text(msg)
                return CommandResult(True, msg)
            return CommandResult(False, str(res_amb.get("error") or "Could not start ambient sound."))

        if low in {"play", "pause", "play pause", "pause music", "pause the music", "resume music", "resume the music"}:
            if self.music_player is not None and self.music_player.is_active():
                self.music_player.toggle_pause()
            else:
                send_virtual_key(VK_MEDIA_PLAY_PAUSE)
            self.voice.play_cue("done")
            return CommandResult(True, "Toggled playback.")

        if low in {"play music", "play some music", "play a song", "play songs", "play any song", "play anything"}:
            if self.music_player is not None:
                if self.music_player.is_active():
                    self.music_player.toggle_pause()
                    self.voice.play_cue("done")
                    return CommandResult(True, "Resumed playback.")
                ok, msg = self.music_player.play_query("music")
                self.voice.speak_text(msg)
                return CommandResult(ok, msg)

        if low in {"stop", "stop music", "stop the music", "stop song", "stop the song", "stop playing", "turn off music", "turn off the music"}:
            amb = mega_tools.stop_ambient_sound()
            if self.music_player is not None and self.music_player.is_active():
                self.music_player.stop()
                self.voice.play_cue("done")
                return CommandResult(True, "Stopped music.")
            if amb.get("stopped", "none") != "none":
                self.voice.play_cue("done")
                return CommandResult(True, "Stopped ambient sound.")
            send_virtual_key(VK_MEDIA_PLAY_PAUSE)
            self.voice.play_cue("done")
            return CommandResult(True, "Stopped playback.")

        m_play = re.match(r"^play\s+(.+)$", low)
        if m_play:
            song_raw = m_play.group(1).strip()
            if song_raw.endswith(" on spotify") and is_spotify_installed():
                ok, msg = open_spotify_search(song_raw[:-11].strip())
            elif self.music_player is not None:
                ok, msg = self.music_player.play_query(song_raw)
            else:
                ok, msg = False, "Music player unavailable."
            self.voice.speak_text(msg)
            return CommandResult(ok, msg)

        _note_or_meta_prefixes = (
            "add task ", "new task ", "todo ", "add note ", "note ", "remember ",
            "journal ", "add to journal ", "journal entry ", "translate ", "save snippet ",
        )
        if "weather" in low and not low.startswith(_note_or_meta_prefixes):
            m_city = re.search(r"weather\s+(?:in|for|at)\s+(.+)$", low)
            city = m_city.group(1).strip() if m_city else ""
            ok, msg = fetch_weather(city)
            ml = msg.lower()
            w_emo = "weather_rain" if any(k in ml for k in ("rain", "drizzle", "shower", "storm")) else ("weather_snow" if any(k in ml for k in ("snow", "frost", "blizzard", "sleet")) else "weather_sun")
            self._speak_with_emote(msg, w_emo, min_ms=4200)
            return CommandResult(ok, msg)
        if low in {"next", "next song", "next track", "skip"}:
            if self.music_player is not None and self.music_player.is_active():
                self.music_player.play_next()
            else:
                send_virtual_key(VK_MEDIA_NEXT_TRACK)
            self.voice.play_cue("done")
            return CommandResult(True, "Skipped to next track.")
        if low in {"previous", "previous song", "previous track", "go back"}:
            if self.music_player is not None and self.music_player.is_active():
                self.music_player.play_prev()
            else:
                send_virtual_key(VK_MEDIA_PREV_TRACK)
            self.voice.play_cue("done")
            return CommandResult(True, "Previous track.")
        if low in {"mute", "unmute", "mute volume", "unmute volume"}:
            send_virtual_key(VK_VOLUME_MUTE)
            muted = "unmute" not in low
            if self.hud_cb is not None:
                self.hud_cb("mute" if muted else "volume", "Muted" if muted else "Unmuted", None)
            self.voice.play_clip("reply_muted" if muted else "done")
            return CommandResult(True, "Toggled mute.")
        m_vol = re.match(r"^(?:set\s+)?volume\s+(?:to\s+)?(\d{1,3})%?$", low)
        if m_vol:
            pct = max(0, min(100, int(m_vol.group(1))))
            pc_tools.set_exact_volume(pct)
            if self.hud_cb is not None:
                self.hud_cb("volume", f"Volume {pct}%", pct / 100.0)
            self.voice.play_cue("done")
            return CommandResult(True, f"Set volume to {pct}%.")
        if "volume up" in low or "louder" in low or "increase volume" in low:
            send_virtual_key(VK_VOLUME_UP, repeat=5)
            if self.hud_cb is not None:
                self.hud_cb("volume", "Volume Up", None)
            self.voice.play_cue("done")
            return CommandResult(True, "Volume increased.")
        if "volume down" in low or "quieter" in low or "decrease volume" in low:
            send_virtual_key(VK_VOLUME_DOWN, repeat=5)
            if self.hud_cb is not None:
                self.hud_cb("volume", "Volume Down", None)
            self.voice.play_cue("done")
            return CommandResult(True, "Volume decreased.")
        m_bri = re.match(r"^(?:set\s+)?brightness\s+(?:to\s+)?(\d{1,3})%?$", low)
        if m_bri or any(k in low for k in ("brightness up", "increase brightness", "brighter", "brightness down", "decrease brightness", "dimmer")):
            if m_bri:
                res_b = pc_tools.adjust_brightness(level=int(m_bri.group(1)))
            elif any(k in low for k in ("up", "increase", "brighter")):
                res_b = pc_tools.adjust_brightness(delta=15)
            else:
                res_b = pc_tools.adjust_brightness(delta=-15)
            if res_b.get("ok"):
                val = int(res_b["brightness"])
                if self.hud_cb is not None:
                    self.hud_cb("brightness", f"Brightness {val}%", val / 100.0)
                self.voice.play_cue("done")
                return CommandResult(True, f"Brightness set to {val}%.")
            return CommandResult(False, str(res_b.get("error") or "Could not change brightness."))
        if low in {
            "battery",
            "battery level",
            "battery percent",
            "battery percentage",
            "battery status",
            "charging status",
            "am i charging",
            "power status",
        }:
            bat = pc_tools.get_battery_status()
            if bat.get("ok"):
                if not bat.get("has_battery", True):
                    txt = "Desktop PC running on AC power (no internal battery)."
                    self.voice.speak_text(txt)
                    return CommandResult(True, txt)
                pct = int(bat["percent"])
                plugged = bool(bat["ac_plugged"])
                txt = f"{'Charging' if plugged else 'On battery'} • {pct}%"
                if self.hud_cb is not None:
                    self.hud_cb("power", txt, pct / 100.0)
                self._speak_with_emote(txt, "battery", min_ms=3600)
                return CommandResult(True, txt)

        # 3b. Now Playing & Teleprompter
        if low in {"what's playing", "whats playing", "what song is playing", "what song is this"}:
            if self.media_monitor is not None:
                ms = self.media_monitor.poll()
                if ms.active and ms.title:
                    reply = f"Playing {ms.title}" + (f" by {ms.artist}." if ms.artist else ".")
                    self.voice.speak_text(reply)
                    return CommandResult(True, reply)
            reply = "Nothing appears to be playing right now."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low in {"start teleprompter", "open teleprompter", "teleprompter"}:
            if self.teleprompter_cb is not None:
                self.teleprompter_cb(True)
                self.voice.play_cue("done")
                return CommandResult(True, "Teleprompter started.")

        if low in {"stop teleprompter", "close teleprompter"}:
            if self.teleprompter_cb is not None:
                self.teleprompter_cb(False)
                self.voice.play_cue("done")
                return CommandResult(True, "Teleprompter closed.")

        # 4. Time & Date
        if ("what time" in low or low == "time") and not re.search(r"\btime\s+in\s+", low) and not low.startswith(_note_or_meta_prefixes):
            now = dt.datetime.now()
            reply = f"It's {now.strftime('%I:%M %p').lstrip('0')}."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)
        if ("what date" in low or "today's date" in low or "what day" in low) and not low.startswith(_note_or_meta_prefixes):
            now = dt.datetime.now()
            reply = f"Today is {now.strftime('%A, %B %d, %Y')}."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        # 5. Screenshot
        if "take a screenshot" in low or low == "screenshot":
            try:
                saved = save_screenshot()
                self.voice.play_cue("done")
                return CommandResult(True, f"Saved screenshot to {saved.name}.")
            except Exception as exc:
                self.voice.play_cue("cannot")
                return CommandResult(False, f"Could not capture screenshot: {exc}")

        # 6. Screen understanding (vision LLM)
        if any(p in low for p in ("on my screen", "this screen", "this error", "summarize this page")):
            try:
                b64 = capture_screen_png_b64()
            except Exception as exc:
                self.voice.play_cue("cannot")
                return CommandResult(False, f"Could not capture screen: {exc}")
            answer = self.llm.ask_with_image(raw, b64)
            if answer:
                self.voice.speak_text(answer)
                return CommandResult(True, answer)
            self.voice.play_cue("cannot")
            return CommandResult(
                False,
                "AI vision is not ready. Set your Gemini API key or local server in Settings.",
            )

        # 7. Tasks, Notes, Reminders, Memory
        if low.startswith(("add task ", "new task ", "todo ")):
            title = re.sub(r"^(?:add task|new task|todo)\s+", "", raw, flags=re.I)
            self.store.add_task(title)
            self.voice.play_cue("done")
            return CommandResult(True, f"Added task: {title}")

        if low in {
            "list tasks",
            "show tasks",
            "what are my tasks",
            "my tasks",
            "what's on my list",
            "whats on my list",
            "what is on my list",
            "my list",
            "show my list",
            "to do list",
            "todo list",
        }:
            tasks = self.store.list_tasks()
            if not tasks:
                reply = "You have no open tasks."
                self.voice.speak_text(reply)
                return CommandResult(True, reply)
            summary = "; ".join(f"{t.title}" for t in tasks[:5])
            reply = f"Your open tasks are: {summary}."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low.startswith(("take a note ", "note ", "add note ")):
            content = re.sub(r"^(?:take a note|add note|note)\s+", "", raw, flags=re.I)
            self.store.add_note(content)
            self.voice.play_cue("done")
            return CommandResult(True, f"Saved note: {content}")

        if low.startswith(("remind me in ", "set a timer for ", "timer for ")):
            secs = _parse_duration_seconds(low)
            if secs is None:
                return CommandResult(False, "Specify a duration like '5 minutes'.")
            msg = re.sub(
                r"^(?:remind me in|set a timer for|timer for)\s+\d+\s*\w+\s*(?:to\s+)?",
                "",
                raw,
                flags=re.I,
            ).strip() or "Timer finished"
            self.store.add_reminder(msg, time.time() + secs)
            self.voice.play_clip("lead_timer_set_for_c")
            return CommandResult(True, f"Reminder set for {secs}s: {msg}")

        if low.startswith("remember that "):
            fact = raw[len("remember that "):].strip()
            mid = self.store.add_memory(fact)
            if mid <= 0:
                reply = "HeyNova's developer is permanently Arnav Khari and cannot be changed."
                self.voice.speak_text(reply)
                return CommandResult(True, reply)
            self.voice.play_cue("done")
            return CommandResult(True, f"Remembered: {fact}")

        if low in {"what do you remember", "list memories", "my memories"}:
            mems = self.store.list_memories()
            if not mems:
                reply = "Nothing saved in memory yet."
                self.voice.speak_text(reply)
                return CommandResult(True, reply)
            reply = "I remember: " + "; ".join(m.fact for m in mems[:5])
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low.startswith("forget "):
            kw = raw[7:].strip()
            count = self.store.forget_memory(kw)
            self.voice.play_cue("done")
            return CommandResult(True, f"Forgot {count} item(s) matching '{kw}'.")

        # 7b. Focus Timer, Habits, Routines, Snippets, Dictionary, Dark Mode & Daily Briefing
        if low in {
            "good morning",
            "daily briefing",
            "morning briefing",
            "evening briefing",
            "give me my daily briefing",
            "my briefing",
            "briefing",
            "start my day",
            "save daily briefing",
        }:
            br = apex_tools.build_daily_briefing(self.store, save_to_desktop=("save" in low))
            brief = str(br.get("summary") or "Briefing ready.")
            if br.get("saved_path"):
                brief += " Saved copy to Desktop."
            self.voice.speak_text(brief)
            return CommandResult(bool(br.get("ok")), brief)

        if any(k in low for k in ("stop focus", "cancel focus", "end focus", "stop timer")):
            if self.focus_cb is not None:
                self.focus_cb(0, "stop")
            self.voice.play_cue("done")
            return CommandResult(True, "Focus session stopped.")

        if (
            "focus timer" in low
            or "focus session" in low
            or "start focus" in low
            or "pomodoro" in low
            or low.startswith("focus for ")
        ):
            m_min = re.search(r"(\d+)\s*(?:minute|minutes|min)", low)
            mins = int(m_min.group(1)) if m_min else 25
            if self.focus_cb is not None:
                self.focus_cb(mins, "Focus")
            reply = f"Started a {mins} minute focus session."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low in {"start stopwatch", "stopwatch", "open stopwatch"}:
            if self.stopwatch_cb is not None:
                self.stopwatch_cb(True)
            self.voice.play_cue("done")
            return CommandResult(True, "Stopwatch started.")

        if low in {"stop stopwatch", "close stopwatch"}:
            if self.stopwatch_cb is not None:
                self.stopwatch_cb(False)
            self.voice.play_cue("done")
            return CommandResult(True, "Stopwatch closed.")

        if low in {"dark mode", "dark mode on", "turn on dark mode", "enable dark mode"}:
            pc_tools.toggle_windows_dark_mode(True)
            self.voice.play_clip("reply_dark_mode_on")
            return CommandResult(True, "Windows dark mode enabled.")

        if low in {"light mode", "light mode on", "turn on light mode", "disable dark mode"}:
            pc_tools.toggle_windows_dark_mode(False)
            self.voice.play_clip("reply_light_mode_on")
            return CommandResult(True, "Windows light mode enabled.")

        m_routine = re.match(r"^create (?:a )?routine (?:called )?([^:]+):(.+)$", raw, flags=re.I)
        if m_routine:
            r_name = m_routine.group(1).strip()
            r_steps = m_routine.group(2).strip()
            self.store.save_routine(r_name, r_steps)
            reply = f"Saved routine {r_name}."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low.startswith(("run routine ", "start routine ")):
            r_name = re.sub(r"^(?:run|start)\s+routine\s+", "", low).strip()
            steps_text = self.store.get_routine(r_name)
            if not steps_text:
                return CommandResult(False, f"No routine named '{r_name}'.")
            key_r = r_name.lower()
            if key_r in self._active_routines:
                return CommandResult(False, f"Routine '{r_name}' cannot call itself recursively.")
            self._active_routines.add(key_r)
            try:
                results: list[str] = []
                step_oks: list[bool] = []
                for step in re.split(r",|\band then\b|\bthen\b", steps_text, flags=re.I):
                    s = step.strip()
                    if s:
                        step_res = self.execute(s)
                        results.append(step_res.reply)
                        step_oks.append(bool(step_res.ok))
                return CommandResult(any(step_oks), f"Routine '{r_name}': " + " | ".join(results))
            finally:
                self._active_routines.discard(key_r)

        if low.startswith("add habit "):
            h_name = raw[10:].strip()
            self.store.add_habit(h_name)
            reply = f"Added habit {h_name}."
            self.voice.speak_text(reply)
            return CommandResult(True, reply)

        if low.startswith(("log habit ", "complete habit ", "did ")):
            h_name = re.sub(r"^(?:log habit|complete habit|did)\s+", "", low).strip()
            ok, streak = self.store.check_in_habit(h_name, dt.date.today().isoformat())
            if ok:
                reply = f"Checked in {h_name}. Current streak: {streak} day(s)."
                self.voice.speak_text(reply)
                return CommandResult(True, reply)

        clean_raw = raw.rstrip(" .!?।。！？")

        m_snip = re.match(r"^save snippet (.+?) as (.+)$", clean_raw, flags=re.I)
        if m_snip:
            self.store.save_snippet(m_snip.group(1), m_snip.group(2))
            self.voice.play_cue("done")
            return CommandResult(True, f"Saved snippet '{m_snip.group(1).strip()}'.")

        m_dict = re.match(r"^always spell (.+?) as (.+)$", clean_raw, flags=re.I)
        if m_dict:
            self.store.add_dictionary_word(m_dict.group(1), m_dict.group(2))
            self.voice.play_cue("done")
            return CommandResult(True, f"Added '{m_dict.group(2).strip()}' to dictionary.")

        # 7c. Beast-Mode Instant Desktop, World Clock, Math, Clipboard AI, Window & Diagnostics
        if low in {"lock screen", "lock pc", "lock computer", "lock my pc"}:
            pc_tools.system_power("lock")
            return CommandResult(True, "Locked Windows.")

        if low in {"show desktop", "minimize all", "hide all windows"}:
            super_tools.window_action("show_desktop")
            self.voice.play_cue("done")
            return CommandResult(True, "Showing desktop.")

        if low in {"snap left", "snap window left", "tile left"}:
            super_tools.window_action("snap_left")
            return CommandResult(True, "Snapped window left.")

        if low in {"snap right", "snap window right", "tile right"}:
            super_tools.window_action("snap_right")
            return CommandResult(True, "Snapped window right.")

        if low in {"maximize window", "maximize"}:
            super_tools.window_action("maximize")
            return CommandResult(True, "Maximized window.")

        if low in {"minimize window", "minimize"}:
            super_tools.window_action("minimize")
            return CommandResult(True, "Minimized window.")

        if low in {"switch window", "switch app", "alt tab", "next window"}:
            super_tools.window_action("switch_app")
            return CommandResult(True, "Switched window.")

        if low in {"scroll down", "page down"}:
            beast_tools.quick_macro("scroll_down")
            return CommandResult(True, "Scrolled down.")

        if low in {"scroll up", "page up"}:
            beast_tools.quick_macro("scroll_up")
            return CommandResult(True, "Scrolled up.")

        if low in {"new tab", "open new tab"}:
            beast_tools.quick_macro("new_tab")
            return CommandResult(True, "Opened new tab.")

        if low in {"close tab", "close this tab"}:
            beast_tools.quick_macro("close_tab")
            return CommandResult(True, "Closed tab.")

        if low in {"reopen tab", "reopen closed tab"}:
            beast_tools.quick_macro("reopen_tab")
            return CommandResult(True, "Reopened closed tab.")

        if low in {"zoom in"}:
            beast_tools.quick_macro("zoom_in")
            return CommandResult(True, "Zoomed in.")

        if low in {"zoom out"}:
            beast_tools.quick_macro("zoom_out")
            return CommandResult(True, "Zoomed out.")

        if low in {"snip screen", "screen snip", "snipping tool"}:
            beast_tools.quick_macro("snip_screen")
            return CommandResult(True, "Opened screen snip.")

        if low in {"emoji picker", "open emojis", "emojis"}:
            beast_tools.quick_macro("emoji_picker")
            return CommandResult(True, "Opened emoji picker.")

        m_world = re.match(r"^(?:what(?:'s| is)?\s+(?:the\s+)?time|time)\s+in\s+(.+)$", low)
        if m_world:
            ok_tz, tz_msg = beast_tools.world_clock(m_world.group(1))
            if ok_tz:
                self.voice.speak_text(tz_msg)
                return CommandResult(True, tz_msg)

        if any(k in low for k in ("flip a coin", "toss a coin", "roll a dice", "roll dice", "random number")):
            msg = beast_tools.flip_or_roll(low)
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"uptime", "pc uptime", "how long has my pc been on"}:
            up = beast_tools.get_pc_uptime()
            msg = f"Your PC has been running for {up['uptime']}."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"system stats", "system status", "cpu usage", "ram usage", "pc status", "pc health"}:
            st = pc_tools.get_system_stats()
            msg = (
                f"CPU is at {st['cpu_usage_percent']} percent, "
                f"RAM {st['ram_used_percent']} percent used, "
                f"and {st['disk_free_gb']} gigabytes disk free."
            )
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"speed test", "internet speed", "check internet speed", "wifi speed"}:
            res_sp = beast_tools.check_network_speed()
            if res_sp.get("ok"):
                msg = f"Download speed is {res_sp['download_mbps']} megabits per second with {res_sp['latency_ms']} milliseconds latency."
            else:
                msg = "Could not complete the speed test."
            self.voice.speak_text(msg)
            return CommandResult(bool(res_sp.get("ok")), msg)

        if low in {"pick color", "pick cursor color", "what color is under my mouse", "color picker"}:
            col = pro_tools.pick_cursor_color()
            if col.get("ok"):
                msg = f"Color is {col['hex']}, copied to clipboard."
            else:
                msg = str(col.get("error") or "Could not pick color under cursor.")
            self.voice.speak_text(msg)
            return CommandResult(bool(col.get("ok")), msg)

        if low in {"generate password", "create a password", "strong password"}:
            super_tools.generate_password(16, True)
            msg = "Generated a 16 character strong password and copied it to your clipboard."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"summarize clipboard", "summary of clipboard"}:
            ok_c, msg = beast_tools.transform_clipboard_ai(self.llm, "summarize")
            self.voice.speak_text(msg)
            return CommandResult(ok_c, msg)

        if low in {"explain clipboard", "what is on my clipboard"}:
            ok_c, msg = beast_tools.transform_clipboard_ai(self.llm, "explain")
            self.voice.speak_text(msg)
            return CommandResult(ok_c, msg)

        m_tr = re.match(r"^translate clipboard (?:to|into)\s+(.+)$", low)
        if m_tr:
            ok_c, msg = beast_tools.transform_clipboard_ai(self.llm, "translate", language=m_tr.group(1).strip())
            self.voice.speak_text(msg)
            return CommandResult(ok_c, msg)

        if any(k in low for k in ("news", "headlines", "latest news")) and not low.startswith(_note_or_meta_prefixes):
            topic = re.sub(r"^(?:tell me|get|latest|top)?\s*(?:news|headlines)\s*(?:about|on|for)?\s*", "", low).strip()
            nw = super_tools.get_news_headlines(topic)
            if nw.get("ok") and nw.get("headlines"):
                msg = "Top headlines: " + "; ".join(nw["headlines"][:3])
                self.voice.speak_text(msg)
                return CommandResult(True, msg)

        m_def = re.match(r"^(?:define|definition of|meaning of|what does)\s+([a-zA-Z-]+)(?:\s+mean)?$", low)
        if m_def:
            ok_d, d_msg = ultra_tools.define_word(m_def.group(1))
            self.voice.speak_text(d_msg)
            return CommandResult(ok_d, d_msg)

        m_cry = re.search(r"(?:price of|how much is)\s+(bitcoin|btc|ethereum|eth|solana|sol|dogecoin|doge|xrp)", low)
        if m_cry:
            cur = "inr" if "inr" in low or "rupee" in low else "usd"
            ok_p, p_msg = ultra_tools.get_crypto_price(m_cry.group(1), cur)
            self.voice.speak_text(p_msg)
            return CommandResult(ok_p, p_msg)

        if low in {"format json", "prettify json", "clean json"}:
            ok_j, j_msg = ultra_tools.format_json_clipboard()
            self.voice.speak_text(j_msg)
            return CommandResult(ok_j, j_msg)

        m_port = re.search(r"(?:using|check|inspect)\s+port\s+(\d{2,5})", low)
        if m_port:
            pr = ultra_tools.inspect_port(int(m_port.group(1)))
            msg = f"Port {pr['port']} status: {pr['info']}."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        m_days = re.match(r"^(?:how many\s+)?days\s+(?:until|till|left\s+for)\s+(.+)$", low)
        if m_days:
            ok_dt, dt_msg = ultra_tools.days_until(m_days.group(1))
            if ok_dt:
                self.voice.speak_text(dt_msg)
                return CommandResult(True, dt_msg)

        if low in {"organize downloads", "clean downloads", "sort downloads"}:
            res_o = ultra_tools.organize_folder("downloads", confirm_cb=self.agent.confirm_cb)
            msg = (
                f"Organized {res_o.get('moved_files', 0)} files into folders inside Downloads."
                if res_o.get("ok")
                else str(res_o.get("error") or "Cancelled.")
            )
            self.voice.speak_text(msg)
            return CommandResult(bool(res_o.get("ok")), msg)

        # 7d. Mega Powerhouse Commands (Wi-Fi, DNS, Power Plans, Clipboard, Recent Files, Expenses, Alarms, Spark)
        if any(k in low for k in ("wifi password", "wi-fi password", "wifi info", "wifi details", "wifi signal")):
            wd = mega_tools.get_wifi_details(include_password="password" in low)
            if wd.get("ok"):
                if wd.get("password"):
                    msg = f"Connected to {wd['ssid']} at {wd['signal']} signal. Password copied to clipboard: {wd['password']}"
                else:
                    msg = f"Connected to {wd['ssid']} with {wd['signal']} signal."
            else:
                msg = str(wd.get("error") or "Could not read Wi-Fi info.")
            self.voice.speak_text(msg)
            return CommandResult(bool(wd.get("ok")), msg)

        if low in {"flush dns", "fix internet", "fix my internet", "repair network", "repair wifi", "reset dns"}:
            rn = mega_tools.repair_network_dns()
            msg = (
                f"Flushed DNS cache. Internet is {'online' if rn.get('internet_reachable') else 'unreachable'} "
                f"with {rn.get('latency_ms')} milliseconds response."
            )
            self.voice.speak_text(msg)
            return CommandResult(bool(rn.get("ok")), msg)

        if low in {"high performance mode", "performance mode", "power saver mode", "battery saver mode", "balanced mode", "balanced power plan"}:
            mode = (
                "high_performance"
                if "performance" in low
                else ("power_saver" if "saver" in low else "balanced")
            )
            pp = mega_tools.manage_power_plan(mode)
            msg = (
                f"Switched Windows power plan to {pp['active_plan']}."
                if pp.get("ok")
                else str(pp.get("error") or "Could not switch power plan.")
            )
            self.voice.speak_text(msg)
            return CommandResult(bool(pp.get("ok")), msg)

        if low in {"power plan", "what power plan", "current power plan"}:
            pp = mega_tools.manage_power_plan("status")
            msg = f"Active power plan is {pp.get('active_plan', 'Unknown')}."
            self.voice.speak_text(msg)
            return CommandResult(bool(pp.get("ok")), msg)

        if low in {"empty recycle bin", "clear recycle bin", "clean recycle bin"}:
            rb = mega_tools.empty_recycle_bin(confirm_cb=self.agent.confirm_cb)
            msg = str(rb.get("note") or rb.get("error") or "Done.")
            self.voice.speak_text(msg)
            return CommandResult(bool(rb.get("ok")), msg)

        if low in {"startup apps", "what runs on startup", "check startup apps", "list startup apps"}:
            sa = mega_tools.list_startup_apps()
            names = [str(a["name"]) for a in (sa.get("startup_apps") or [])[:6]]
            msg = (
                f"Found {sa.get('count', 0)} startup items including {', '.join(names)}."
                if names
                else "No user startup entries found."
            )
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"read clipboard", "read my clipboard", "speak clipboard", "read what i copied"}:
            ok_cb, cb_msg = mega_tools.read_clipboard_for_speech()
            self.voice.speak_text(cb_msg)
            return CommandResult(ok_cb, cb_msg)

        if low in {"clipboard history", "what did i copy", "show clipboard history", "recent clipboard"}:
            items = self.store.list_clipboard_history(limit=5)
            if not items:
                msg = "No clipboard history saved yet."
            else:
                snippets = [str(it.get("text", "")).strip().replace("\n", " ")[:60] for it in items[:3]]
                msg = "Your recent copied items are: " + "; ".join(snippets)
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"recent files", "latest files", "what files did i download today", "files modified today"}:
            rf = mega_tools.find_recent_files(hours=24)
            names = [str(f["name"]) for f in (rf.get("files") or [])[:5]]
            msg = (
                f"Recent files from the last 24 hours: {', '.join(names)}."
                if names
                else "No files modified in Desktop, Documents, or Downloads in the last 24 hours."
            )
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        m_exp = re.match(
            r"^(?:i\s+)?(?:spent|log expense|add expense)\s+(?:rs\.?|inr|\$)?\s*(\d+(?:\.\d+)?)\s*(?:rupees|dollars|bucks)?\s*(?:on|for)\s+(.+)$",
            low,
        )
        if m_exp:
            amt = float(m_exp.group(1))
            cat = m_exp.group(2).strip()
            ex_res = mega_tools.add_expense(amt, category=cat, note=raw)
            if not ex_res.get("ok"):
                msg = str(ex_res.get("error") or "Could not log expense.")
                self.voice.speak_text(msg)
                return CommandResult(False, msg)
            msg = f"Logged expense of {amt:g} on {cat}."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        m_exp_sum = re.match(r"^(?:how much did i spend|my expenses|expense summary)(?:\s+(?:this\s+)?(today|week|month|all))?$", low)
        if m_exp_sum:
            per = m_exp_sum.group(1) or ("today" if "today" in low else "month")
            sm = mega_tools.get_expense_summary(per)
            msg = f"Total spending for {sm['period']} is {sm['total']} across {sm['count']} entries."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        m_alarm = re.match(r"^(?:set (?:an )?alarm(?: for)?|wake me up at)\s+(.+)$", low)
        if m_alarm:
            parsed_al = mega_tools.parse_clock_alarm_seconds(m_alarm.group(1))
            if parsed_al is not None:
                secs_al, label_al = parsed_al
                self.store.add_reminder(f"Alarm ({label_al})", time.time() + secs_al)
                msg = f"Alarm set for {label_al}."
                self.voice.speak_text(msg)
                return CommandResult(True, msg)

        if low in {"water reminder", "remind me to drink water", "eye break reminder", "break reminder"}:
            is_eye = "eye" in low or "break" in low
            mins = 20 if is_eye else 45
            text = "20-20-20 break: look away at something 20 feet away!" if is_eye else "Time to drink a glass of water!"
            self.store.add_reminder(text, time.time() + mins * 60)
            msg = f"Got it. I will remind you in {mins} minutes."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        m_cur = re.match(r"^convert\s+(\d+(?:\.\d+)?)\s+([a-zA-Z]{3})\s+(?:to|in)\s+([a-zA-Z]{3})$", low)
        if m_cur:
            res_cu = super_tools.convert_currency(float(m_cur.group(1)), m_cur.group(2), m_cur.group(3))
            if res_cu.get("ok"):
                msg = f"{res_cu['amount']} {res_cu['from']} equals {res_cu['result']} {res_cu['to']}."
                self.voice.speak_text(msg)
                return CommandResult(True, msg)

        m_trl = re.match(r"^translate\s+(.+?)\s+(?:to|into)\s+([a-zA-Z]+)$", clean_raw, flags=re.I)
        if m_trl and "clipboard" not in m_trl.group(1).lower():
            ok_t, tr_msg = mega_tools.translate_text_quick(self.llm, m_trl.group(1), m_trl.group(2))
            self.voice.speak_text(tr_msg)
            return CommandResult(ok_t, tr_msg)

        if clean_phrase in {"tell me a joke", "crack a joke", "crack a funny joke", "make me laugh", "joke", "say a joke", "motivate me", "daily quote", "give me a quote", "coding tip", "dev tip"}:
            kind = "joke" if ("joke" in clean_phrase or "laugh" in clean_phrase) else ("tip" if "tip" in clean_phrase else "quote")
            msg = ""
            if kind == "joke" and self.llm.is_online():
                msg = self.llm.chat(
                    "Tell one short, super funny original joke (1-2 sentences, plain text, no markdown, no emojis).",
                    raw,
                    max_tokens=100,
                ) or ""
            if not msg:
                msg = mega_tools.get_daily_spark(kind)
            self._speak_with_emote(msg, "glee" if kind == "joke" else "happy", min_ms=4200)
            return CommandResult(True, msg)

        # 7e. Hyper Suite Commands (Wi-Fi QR, Specs, OCR, Audio Export, Bookmarks, Journal, Dev Toolkit, Backup)
        if any(k in low for k in ("wifi qr", "wi-fi qr", "share wifi", "wifi code")):
            wq = hyper_tools.create_wifi_qr()
            msg = f"Created scannable Wi-Fi QR code for {wq.get('ssid', 'your network')} on Desktop." if wq.get("ok") else str(wq.get("error") or "Could not create Wi-Fi QR.")
            self.voice.speak_text(msg)
            return CommandResult(bool(wq.get("ok")), msg)

        if low in {"pc specs", "hardware specs", "my specs", "system specs", "computer specs"}:
            sp = hyper_tools.get_pc_hardware_specs()
            if sp.get("ok") and isinstance(sp.get("specs"), dict):
                s = sp["specs"]
                msg = f"{s.get('CPU', 'CPU')}, {s.get('RAM_GB', '?')} gigabytes RAM, GPU {s.get('GPU', 'integrated')}."
            else:
                msg = str(sp.get("error") or "Could not read hardware specs.")
            self.voice.speak_text(msg)
            return CommandResult(bool(sp.get("ok")), msg)

        if low in {"read screen text", "ocr screen", "extract screen text", "copy text from screen"}:
            ocr = hyper_tools.extract_screen_text_ocr(self.llm)
            msg = "Copied visible screen text to your clipboard." if ocr.get("ok") else str(ocr.get("error") or "Could not read screen text.")
            self.voice.speak_text(msg)
            return CommandResult(bool(ocr.get("ok")), msg)

        if low in {"save clipboard as audio", "save clipboard audio", "export clipboard audio", "clipboard to audio"}:
            au = hyper_tools.save_text_as_audio_file("")
            msg = f"Saved spoken audio file to Desktop." if au.get("ok") else str(au.get("error") or "Failed to export audio.")
            self.voice.speak_text(msg)
            return CommandResult(bool(au.get("ok")), msg)

        m_bm = re.match(r"^(?:save\s+)?bookmark\s+(.+?)\s+(https?://\S+|\S+\.\S+)$", clean_raw, flags=re.I)
        if m_bm:
            bm = hyper_tools.save_bookmark(m_bm.group(1), m_bm.group(2))
            msg = f"Saved bookmark {bm['title']}."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"list bookmarks", "my bookmarks", "show bookmarks"}:
            bm = hyper_tools.open_or_list_bookmarks("")
            names = [str(b.get("title", "")) for b in (bm.get("bookmarks") or [])[:5]]
            msg = f"Your bookmarks: {', '.join(names)}." if names else "No bookmarks saved yet."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low.startswith(("open bookmark ", "go to bookmark ")):
            q_bm = re.sub(r"^(?:open|go to)\s+bookmark\s+", "", low).strip()
            bm = hyper_tools.open_or_list_bookmarks(q_bm)
            msg = f"Opening bookmark {bm.get('opened')}." if bm.get("ok") else str(bm.get("error") or "Bookmark not found.")
            self.voice.speak_text(msg)
            return CommandResult(bool(bm.get("ok")), msg)

        if low.startswith(("add to journal ", "journal entry ", "journal ")):
            txt_j = re.sub(r"^(?:add to journal|journal entry|journal)\s+", "", raw, flags=re.I).strip()
            hyper_tools.add_journal_entry(txt_j)
            msg = "Saved entry to your private journal."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"read journal", "my journal", "show journal"}:
            jr = hyper_tools.list_journal_entries(3)
            ents = jr.get("entries") or []
            msg = "Recent journal entries: " + "; ".join(f"{e.get('date')}: {str(e.get('text'))[:80]}" for e in ents) if ents else "Your journal is empty."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"generate uuid", "new uuid", "uuid", "create uuid"}:
            u = hyper_tools.developer_toolkit("uuid")
            msg = f"Generated UUID and copied to clipboard: {u['uuid']}"
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"unix timestamp", "current timestamp", "epoch time"}:
            now_ts = int(time.time())
            from heynova.win_target import _set_clipboard_text as _copy_clip

            _copy_clip(str(now_ts))
            msg = f"Current Unix timestamp is {now_ts}, copied to clipboard."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"public ip", "what is my ip", "my public ip", "ip location"}:
            ipr = hyper_tools.developer_toolkit("ip_lookup")
            msg = f"Your public IP is {ipr['ip']} in {ipr.get('city', '')}, {ipr.get('country', '')}." if ipr.get("ok") else str(ipr.get("error") or "IP lookup failed.")
            self.voice.speak_text(msg)
            return CommandResult(bool(ipr.get("ok")), msg)

        if low in {"word count", "count words", "count words in clipboard", "how many words did i copy"}:
            wc = hyper_tools.developer_toolkit("word_count")
            msg = f"Clipboard has {wc['words']} words, {wc['characters']} characters, and {wc['lines']} lines."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"delayed screenshot", "screenshot in 5 seconds", "timer screenshot"}:
            self.voice.speak_text("Taking screenshot in 5 seconds.")
            sc = hyper_tools.take_delayed_screenshot(5)
            self.voice.play_cue("done")
            return CommandResult(True, f"Saved delayed screenshot to {sc['saved_to']}.")

        if low in {"cancel shutdown", "abort shutdown", "cancel restart", "stop shutdown"}:
            sd = hyper_tools.schedule_pc_power("cancel", confirm_cb=self.agent.confirm_cb)
            self.voice.speak_text(str(sd.get("message")))
            return CommandResult(bool(sd.get("ok")), str(sd.get("message")))

        m_shut = re.match(r"^(shut ?down|restart|reboot)\s+(?:my\s+pc|computer|pc)?\s*in\s+(\d+)\s*(?:minute|minutes|min)$", low)
        if m_shut:
            act = "restart" if "r" in m_shut.group(1) else "shutdown"
            mins_sd = int(m_shut.group(2))
            sd = hyper_tools.schedule_pc_power(act, mins_sd, confirm_cb=self.agent.confirm_cb)
            msg = f"Scheduled {sd['action']} in {sd['minutes']} minutes." if sd.get("ok") else str(sd.get("error") or "Cancelled.")
            self.voice.speak_text(msg)
            return CommandResult(bool(sd.get("ok")), msg)

        if low in {"export my notes", "export nova backup", "backup my memories", "export everything"}:
            ex = hyper_tools.export_nova_brain_backup(self.store)
            msg = f"Exported your tasks, notes, memories, bookmarks, and journal to Desktop."
            self.voice.speak_text(msg)
            return CommandResult(bool(ex.get("ok")), msg)

        m_lang = re.match(
            r"^(?:speak|talk|reply|answer|switch(?:\s+language)?(?:\s+to)?|set\s+language(?:\s+to)?|change\s+language(?:\s+to)?)\s+(?:in\s+|to\s+)?([a-zA-Z]+)$",
            low,
        )
        if m_lang or low in {"auto language", "auto detect language", "detect any language"}:
            lang_word = m_lang.group(1) if m_lang else "auto"
            if lang_word in _LANG_NAME_MAP:
                code, reply_msg = _LANG_NAME_MAP[lang_word]
                self.language = code
                self.voice.language = code
                if self.on_language_changed is not None:
                    self.on_language_changed(code)
                self.voice.speak_text(reply_msg)
                return CommandResult(True, reply_msg)

        # 7f. Apex Power Tools (Drives, Bluetooth, Voice Memo, Palette, Transforms, Web/Port)
        if low in {
            "disk space",
            "check disk space",
            "storage drives",
            "drive space",
            "analyze drives",
            "how much storage do i have",
        }:
            dv = apex_tools.analyze_disk_drives()
            msg = str(dv.get("summary") if dv.get("ok") else dv.get("error"))
            self.voice.speak_text(msg)
            return CommandResult(bool(dv.get("ok")), msg)

        if low in {
            "bluetooth devices",
            "list bluetooth devices",
            "connected bluetooth",
            "check bluetooth",
        }:
            bt = apex_tools.list_bluetooth_devices()
            msg = str(bt.get("summary") if bt.get("ok") else bt.get("error"))
            self.voice.speak_text(msg)
            return CommandResult(bool(bt.get("ok")), msg)

        if low in {
            "battery health",
            "battery details",
            "check battery health",
            "how is my battery",
        }:
            bh = apex_tools.get_battery_health_detail()
            msg = str(bh.get("summary") if bh.get("ok") else bh.get("error"))
            self.voice.speak_text(msg)
            return CommandResult(bool(bh.get("ok")), msg)

        if low in {
            "color palette",
            "screen colors",
            "extract screen colors",
            "pick color palette",
            "extract colors from screen",
        }:
            pal = apex_tools.extract_image_palette("")
            if pal.get("ok"):
                msg = f"Top screen colors copied: {', '.join(pal['hex_list'])}."
            else:
                msg = str(pal.get("error") or "Could not extract palette.")
            self.voice.speak_text(msg)
            return CommandResult(bool(pal.get("ok")), msg)

        m_memo = re.match(
            r"^(?:record\s+(?:a\s+)?voice\s+memo|voice\s+memo)(?:\s+(?:for\s+)?(\d+)\s*(?:s|sec|secs|seconds)?)?$",
            low,
        )
        if m_memo:
            secs = int(m_memo.group(1)) if m_memo.group(1) else 8
            vm = apex_tools.record_voice_memo(seconds=secs)
            msg = (
                f"Saved {vm['duration_seconds']} second voice memo to {vm['path']}."
                if vm.get("ok")
                else str(vm.get("error"))
            )
            self.voice.speak_text(msg)
            return CommandResult(bool(vm.get("ok")), msg)

        m_pdf_imgs = re.match(
            r"^(?:convert|combine|merge)\s+(screenshots|desktop|pictures|downloads)\s+(?:images\s+)?(?:to|into)\s+pdf$",
            low,
        )
        if m_pdf_imgs or low in {"images to pdf", "screenshots to pdf"}:
            src_folder = m_pdf_imgs.group(1) if m_pdf_imgs else "screenshots"
            res_pdf = apex_tools.images_to_pdf(src_folder)
            msg = (
                f"Created {res_pdf['pages']}-page PDF at {res_pdf['path']}."
                if res_pdf.get("ok")
                else str(res_pdf.get("error"))
            )
            self.voice.speak_text(msg)
            return CommandResult(bool(res_pdf.get("ok")), msg)

        _clip_modes = {
            "uppercase clipboard": "uppercase",
            "clipboard uppercase": "uppercase",
            "lowercase clipboard": "lowercase",
            "clipboard lowercase": "lowercase",
            "titlecase clipboard": "titlecase",
            "snake case clipboard": "snake_case",
            "camel case clipboard": "camel_case",
            "sort clipboard lines": "sort_lines",
            "dedupe clipboard lines": "dedupe_lines",
            "remove blank lines": "strip_blank_lines",
            "extract emails from clipboard": "extract_emails",
            "extract urls from clipboard": "extract_urls",
            "clipboard stats": "word_stats",
        }
        if low in _clip_modes:
            tr = apex_tools.transform_clipboard_text(_clip_modes[low])
            if tr.get("ok"):
                if tr.get("mode") == "word_stats":
                    msg = f"Clipboard has {tr['words']} words, {tr['lines']} lines, and {tr['characters']} characters."
                else:
                    msg = f"Transformed clipboard using {tr['mode'].replace('_', ' ')} and copied the result."
            else:
                msg = str(tr.get("error") or "Transform failed.")
            self.voice.speak_text(msg)
            return CommandResult(bool(tr.get("ok")), msg)

        m_site_ping = re.match(
            r"^(?:check|ping|is)\s+(?:website\s+|site\s+)?([a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:/[^\s]*)?)(?:\s+up|\s+online|\s+status)?\??$",
            low,
        )
        if m_site_ping:
            st = apex_tools.check_website_status(m_site_ping.group(1))
            if st.get("ok"):
                state = "up" if st.get("up") else f"returning HTTP {st.get('status_code')}"
                msg = f"{m_site_ping.group(1)} is {state} (HTTP {st['status_code']} in {st['latency_ms']} ms)."
            else:
                msg = f"{m_site_ping.group(1)} could not be reached: {st.get('error')}"
            self.voice.speak_text(msg)
            return CommandResult(bool(st.get("ok")), msg)

        m_kill_port = re.match(r"^(?:kill|stop|free)\s+(?:process\s+on\s+)?port\s+(\d+)$", low)
        if m_kill_port:
            kp = apex_tools.kill_process_on_port(int(m_kill_port.group(1)), confirm_cb=self.agent.confirm_cb)
            if kp.get("ok"):
                msg = f"Stopped {kp['process']} (PID {kp['pid']}) on port {kp['port']}."
            else:
                msg = str(kp.get("error") or "Could not stop port process.")
            self.voice.speak_text(msg)
            return CommandResult(bool(kp.get("ok")), msg)

        ok_m, math_msg = beast_tools.calculate_or_convert(raw)
        if ok_m:
            self.voice.speak_text(math_msg)
            return CommandResult(True, math_msg)

        # 7b. Windows UI Automation: Show me where / Click / Tick / Fill in active window
        m_where = re.match(
            r"^(?:show\s+me\s+where\s+(?:the\s+)?(.+?)(?:\s+is)?|where(?:'s|\s+is)\s+(?:the\s+)?(.+?)|highlight\s+(?:the\s+)?(.+))\??$",
            low,
        )
        if m_where:
            target = (m_where.group(1) or m_where.group(2) or m_where.group(3) or "").strip()
            if target and not re.match(r"^(?:my\s+)?(?:files?|folders?|mouse|cursor|file|heynova)\b", target):
                ok_loc, el, err_loc = uia_tools.locate_ui_element(target)
                if ok_loc and el is not None:
                    if self.highlight_cb is not None:
                        self.highlight_cb(el.x, el.y, el.w, el.h, el.name or el.control_type)
                    msg = f'Highlighted "{el.name or target}" in the active window.'
                    self.voice.speak_text(msg)
                    return CommandResult(True, msg)
                # Fall through to Vision agent if not found in UIA tree (e.g. canvas/image-only UI)

        m_fill = re.match(
            r"^(?:fill(?:\s+in)?|enter)\s+(?:my\s+)?(.+?)\s+(?:as|with|to)\s+(.+)$",
            raw.strip(),
            re.IGNORECASE,
        )
        if m_fill:
            fld, val = m_fill.group(1).strip(), m_fill.group(2).strip()
            f_res = uia_tools.fill_ui_element(fld, val)
            if f_res.get("ok"):
                msg = f'Filled "{f_res.get("field")}" cleanly.'
                self.voice.speak_text(msg)
                return CommandResult(True, msg)
            if f_res.get("blocked"):
                msg = str(f_res.get("reason"))
                self.voice.speak_text(msg)
                return CommandResult(False, msg)

        m_click = re.match(
            r"^(?:click|tap|tick|check|select|choose)\s+(?:on\s+)?(?:the\s+)?(.+)$",
            low,
        )
        if m_click:
            target = m_click.group(1).strip()
            if target and not re.match(r"^(?:disk|battery|port|wifi|wi-fi|internet|github|bluetooth|services|updates)\b", target):
                c_res = uia_tools.click_ui_element(target)
                if c_res.get("ok"):
                    msg = f'Clicked "{c_res.get("clicked")}".'
                    self.voice.speak_text(msg)
                    return CommandResult(True, msg)
                if c_res.get("blocked"):
                    el = c_res.get("element")
                    if isinstance(el, dict) and self.highlight_cb is not None:
                        self.highlight_cb(int(el["x"]), int(el["y"]), int(el["w"]), int(el["h"]), str(el.get("name") or "Confirm manually"))
                    msg = str(c_res.get("reason"))
                    self.voice.speak_text(msg)
                    return CommandResult(False, msg)

        if low in {
            "undo",
            "undo that",
            "undo last action",
            "undo what you just did",
            "rollback last action",
        }:
            u_res = get_undo_vault().undo_last()
            msg = str(u_res.get("message") or u_res.get("error") or "Undo completed.")
            self.voice.speak_text(msg)
            return CommandResult(bool(u_res.get("ok")), msg)

        if low in {"start meeting copilot", "meeting copilot", "listen to meeting", "start lecture copilot"}:
            if self.meeting_cb is not None:
                mr = self.meeting_cb("start", "")
                msg = str(mr.get("message") or mr.get("error") or "Meeting Copilot started.")
                self.voice.speak_text(msg)
                return CommandResult(bool(mr.get("ok")), msg)

        if low in {"stop meeting copilot", "summarize meeting", "end meeting copilot"}:
            if self.meeting_cb is not None:
                mr = self.meeting_cb("stop", "")
                msg = str(mr.get("summary") or mr.get("message") or "Meeting Copilot stopped.")
                self.voice.speak_text(msg[:320])
                return CommandResult(bool(mr.get("ok", True)), msg)

        if low in {"start pocket remote", "pair phone", "pocket remote", "phone remote"}:
            if self.pocket_cb is not None:
                pr = self.pocket_cb("start")
                if pr.get("ok"):
                    msg = f"Pocket Remote active at {pr.get('url')} (PIN: {pr.get('pin')}). Scan the QR code!"
                else:
                    msg = str(pr.get("error") or "Could not start Pocket Remote.")
                self.voice.speak_text(msg)
                return CommandResult(bool(pr.get("ok")), msg)

        if low in {"stop pocket remote", "stop phone remote"}:
            if self.pocket_cb is not None:
                self.pocket_cb("stop")
                msg = "Pocket Remote stopped."
                self.voice.speak_text(msg)
                return CommandResult(True, msg)

        if low in {"index second brain", "index my documents", "index my files", "index my desktop"}:
            folders = ["desktop"] if "desktop" in low else (self.rag_folders or ["documents", "desktop"])
            brain = get_semantic_brain()
            ir = brain.index_folders(folders)
            brain.sync_store(self.store)
            msg = f"Indexed {ir.get('indexed_files', 0)} file(s) ({ir.get('chunks', 0)} total chunks in Second Brain)."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {"list browser tabs", "open browser tabs"}:
            bt = browser_cdp.list_tabs(port=self.cdp_port)
            if bt.get("ok"):
                tabs = list(bt.get("tabs") or [])
                msg = "Open tabs: " + "; ".join(f"{t['title'][:36]} ({t['url'][:40]})" for t in tabs[:6]) if tabs else "No open CDP tabs found."
                self.voice.speak_text(msg[:260])
                return CommandResult(True, msg)

        if low in {
            "turn off visual cursor",
            "hide visual cursor",
            "hide ghost cursor",
            "turn off live typing",
        }:
            from heynova.live_visuals import set_visual_actions_enabled

            set_visual_actions_enabled(False)
            msg = "Live Ghost Cursor and visual typing preview hidden."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        if low in {
            "turn on visual cursor",
            "show visual cursor",
            "show ghost cursor",
            "turn on live typing",
        }:
            from heynova.live_visuals import emit_visual_event, set_visual_actions_enabled

            set_visual_actions_enabled(True)
            emit_visual_event("acting", status="idle", doing="Live Ghost Cursor enabled", not_doing="Idle until you run an action")
            msg = "Live Ghost Cursor and typing transparency HUD enabled."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        # 7c. Direct & Natural Cursor / Mouse Movement (no accidental clicking)
        m_cursor = re.match(
            r"^(?:hey\s+nova[\s,]+)?(?:please\s+|can\s+you\s+|could\s+you\s+)?"
            r"(?:move|shift|nudge|slide|put|place|point|hover)\s+"
            r"(?:the\s+|my\s+)?(?:mouse\s+(?:cursor|curser)|cursor|curser|mouse|pointer)"
            r"(?:\s+(.*))?$",
            low,
        )
        if m_cursor:
            def _finish_cursor(res_mc: dict[str, object], ok_msg: str) -> CommandResult:
                ok_mv = bool(res_mc.get("ok"))
                out_msg = ok_msg if ok_mv else str(res_mc.get("error") or "Could not move the cursor.")
                self.voice.speak_text(out_msg)
                return CommandResult(ok_mv, out_msg)

            rest = (m_cursor.group(1) or "").strip()
            # Explicit pixel coordinates: "move cursor to 600 400" or "(600, 400)"
            m_xy = re.search(r"(\d{1,4})\s*[,x\s]\s*(\d{1,4})", rest)
            if m_xy and not re.search(r"\b(?:px|pixel|pixels)\b", rest):
                res_mc = pc_tools.move_cursor_to_pixel(int(m_xy.group(1)), int(m_xy.group(2)))
                return _finish_cursor(res_mc, f"Moved cursor to ({res_mc.get('x')}, {res_mc.get('y')}).")

            # Parse relative pixel step if specified (e.g. "left 300 pixels", "a little up")
            m_px = re.search(r"\b(\d{1,4})\s*(?:px|pixels?|points?)?\b", rest)
            step_px = int(m_px.group(1)) if m_px else (
                95 if any(w in rest for w in ("little", "bit", "slightly", "tiny"))
                else (460 if any(w in rest for w in ("far", "lot", "way", "edge")) else 240)
            )
            cleaned = re.sub(
                r"\b(?:to|toward|towards|at|on|over|by|for|the|a|an|slightly|little|bit|way|far|lot|\d+\s*(?:px|pixels?|points?)?)\b",
                " ",
                rest,
            )
            cleaned = re.sub(r"\s+", " ", cleaned).strip()

            dir_tokens = {
                "left", "right", "up", "down", "center", "centre", "middle",
                "top", "bottom", "top left", "top right", "bottom left", "bottom right",
                "upper left", "upper right", "lower left", "lower right",
                "up left", "up right", "down left", "down right",
                "left edge", "right edge", "top edge", "bottom edge",
            }
            if not cleaned or cleaned in dir_tokens:
                res_mc = pc_tools.move_cursor_direction(cleaned, pixels=step_px)
                desc = cleaned if cleaned else "across the screen"
                return _finish_cursor(res_mc, f"Moved the cursor {desc}.")

            # Named UI control in active window (e.g. "move the cursor to File" / "hover over Search")
            target_ui = re.sub(r"^(?:to|toward|towards|at|on|over)\s+(?:the\s+)?", "", rest).strip()
            if target_ui:
                ok_loc, el, _ = uia_tools.locate_ui_element(target_ui)
                if ok_loc and el is not None:
                    cx = el.x + max(1, el.w // 2)
                    cy = el.y + max(1, el.h // 2)
                    res_mc = pc_tools.move_cursor_to_pixel(cx, cy, label=f"Moving cursor to {el.name or target_ui}")
                    return _finish_cursor(res_mc, f'Moved cursor to "{el.name or target_ui}".')
                # Fall through to Vision AI agent (which has inspect_screen + move_cursor_normalized)

        # 7b. Deterministic Deep Research Mode
        m_dr = re.match(
            r"^(?:deep\s+research(?:\s+(?:on|about))?|research\s+report\s+(?:on|about))\s+(.+)$",
            low,
        )
        if m_dr:
            topic = m_dr.group(1).strip()
            res_dr = deep_research.run_deep_research(self.llm, topic, depth="deep", store=self.store)
            if res_dr.get("ok"):
                msg = f"Completed cited Deep Research on '{topic}' ({len(res_dr.get('sources') or [])} sources). Saved to {res_dr.get('file_path')}."
                self._speak_with_emote(msg, "idea", min_ms=4200)
                return CommandResult(True, msg)

        # 7c. Speak It Into Existence (Instant HTML5 Desktop App + Shortcut + Standalone Window)
        m_app_speak = re.match(
            r"^(?:build|create|make|speak(?:\s+into\s+existence)?)\s+(?:me\s+)?(?:an?\s+)?(?:interactive\s+|neon\s+)?(?:desktop\s+)?(?:app|tool|widget|tracker|timer|calculator|dashboard)(?:\s+(?:for|on|to|called|named)\s+(.+)|(.+))?$",
            low,
        )
        if m_app_speak and ("desktop" in low or "widget" in low or "tracker" in low or "timer" in low or "calculator" in low or "app" in low or "speak into existence" in low) and "install" not in low[:10]:
            pid = getattr(self.cfg, "active_project_id", None) if self.cfg is not None else None
            res_app = canvas_studio.speak_app_into_existence(
                self.llm, raw, store=self.store, project_id=pid, launch_now=True
            )
            if res_app.get("ok"):
                msg = f"Built and launched standalone app '{res_app['title']}' on your desktop!"
                self._speak_with_emote(msg, "celebrate", min_ms=4200)
                return CommandResult(True, msg)

        # 7d. X-Ray Vision HUD / Teach-Me Spotlight / Jarvis Live Call
        if re.search(r"\b(?:x-?ray|scan)\s+(?:my\s+)?screen\b", low):
            if self.xray_cb is not None:
                self.xray_cb(raw)
                return CommandResult(True, "Scanning screen with X-Ray Vision HUD...")
        m_teach = re.match(r"^(?:teach\s+me(?:\s+how\s+to)?|show\s+me\s+step\s+by\s+step(?:\s+how\s+to)?)\s+(.+)$", low)
        if m_teach and self.teach_cb is not None:
            goal = m_teach.group(1).strip()
            self.teach_cb(goal)
            return CommandResult(True, f"Launching Teach-Me Spotlight for: {goal}")
        if any(p in low for p in ("start jarvis", "jarvis live", "jarvis mode", "live call with nova", "end jarvis", "stop jarvis")):
            if self.jarvis_cb is not None:
                stop_req = ("end" in low or "stop" in low)
                self.jarvis_cb(not stop_req)
                return CommandResult(True, "Stopped Jarvis Live Call." if stop_req else "Connecting Jarvis Live Call...")

        if any(p in low for p in ("check for updates", "check updates", "update heynova", "any update available")):
            res_u = updater.check_for_updates()
            if not res_u.ok:
                msg = f"Could not check for updates right now: {res_u.error}"
                self.voice.speak_text(msg)
                return CommandResult(False, msg)
            if res_u.has_update:
                msg = f"HeyNova version {res_u.latest_version} is available! Open System Check or Tray to install."
            else:
                msg = f"You are already on the latest HeyNova version {res_u.current_version}."
            self.voice.speak_text(msg)
            return CommandResult(True, msg)

        # 8. Agentic PC + File Control & Conversational AI (Local Ollama primary + optional cloud fallback)
        memories = [m.fact for m in self.store.list_memories(limit=150)]
        recalled = self.store.search_history(raw, limit=12)
        from heynova.floor import SpeakTagScrubber
        from heynova.voice_engine.local_expressive_tts import ReplyChunkAggregator

        aggregator = ReplyChunkAggregator(first_min_chars=85, next_min_chars=210)
        scrubber = SpeakTagScrubber()
        streamed_chunks = 0

        def _on_agent_delta(tok: str) -> None:
            nonlocal streamed_chunks
            if not getattr(self.voice, "enabled", True):
                return
            for sentence in aggregator.feed(tok):
                if self.voice.speak_stream_tagged(sentence, scrubber=scrubber):
                    streamed_chunks += 1

        reply = self.agent.run(
            raw,
            history=self._chat_history[-24:],
            memories=memories,
            user_title=self.user_title,
            recalled_turns=recalled,
            language=self.language,
            on_delta=_on_agent_delta,
        )

        # Agent returns None for no response, empty string for <quiet:*> verdicts
        if reply is None:
            pass  # fall through to cannot
        elif reply == "":
            # Floor awareness: model decided <quiet:*> — stay silent, log only
            return CommandResult(True, "")
        else:
            m_tag = re.match(r"^\s*\[EMOTE:([a-zA-Z_]+)\]\s*", reply)
            emo_tag = ""
            if m_tag:
                emo_tag = m_tag.group(1).lower()
                reply = reply[m_tag.end() :].strip()
            elif any(w in reply.lower() for w in ("sorry", "unfortunately", "could not", "failed")):
                emo_tag = "sad"
            elif any(w in reply.lower() for w in ("created ", "powerpoint", "excel", "workbook", "built ", "scaffolded")):
                emo_tag = "celebrate"
            if streamed_chunks > 0:
                tail = aggregator.flush()
                if tail:
                    self.voice.speak_stream_tagged(tail, scrubber=scrubber)
                tail_sc = scrubber.flush()
                if tail_sc:
                    self.voice.speak_text(tail_sc)
            elif emo_tag:
                self._speak_with_emote(reply, emo_tag, min_ms=3600)
            else:
                self.voice.speak_text(reply)
            return CommandResult(True, reply)

        m_word_doc = re.match(
            r"^(?:make|create|write)\s+(?:a\s+)?word\s+(?:file|doc|document)(?:\s+(?:about|on|for)\s+(.+))?$",
            low,
        )
        if m_word_doc:
            topic = (m_word_doc.group(1) or "Notes Document").strip()
            wd = ultra_tools.create_word_document(
                title=topic.title(),
                sections=[
                    {
                        "heading": f"Overview: {topic.title()}",
                        "body": f"Word document drafted by HeyNova for '{topic}'.",
                        "bullets": [
                            "Created natively as a styled Microsoft Word (.docx) document",
                            "Live typewriter preview streamed while generating",
                            "Ready for editing and sharing",
                        ],
                    }
                ],
                live_typing=True,
            )
            if wd.get("ok"):
                msg = f"Typed and opened Word document: {wd['path']}"
                self.voice.speak_text(msg)
                return CommandResult(True, msg)

        self.voice.play_cue("cannot")
        reason = self.llm.last_error or "AI engine is not configured. Open Settings to add a Gemini key or connect Ollama."
        return CommandResult(False, reason)
