"""UI verification tests for Stonic-matched First Contact Onboarding and 3-Column Cockpit."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtWidgets import QApplication
import pytest


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


class TestCockpitThemeAndCanvases:
    def test_palettes_and_chamfer_geometry(self, qapp: QApplication) -> None:
        from heynova.cockpit_theme import (
            COCKPIT_THEMES,
            AgentTownWidget,
            ChamferButton,
            ChamferFrame,
            CircuitTraceWidget,
            GlobeCanvasWidget,
            OnboardingRingsCanvas,
            ParticleOrbWidget,
            chamfer_polygon,
            get_cockpit_palette,
        )
        from PySide6.QtCore import QRectF

        assert set(COCKPIT_THEMES.keys()) == {"cyan", "emerald", "crimson"}
        pal = get_cockpit_palette("emerald")
        assert pal.id == "emerald"

        poly = chamfer_polygon(QRectF(0, 0, 200, 100), 16.0)
        assert poly.count() == 8

        frame = ChamferFrame(pal)
        frame.resize(240, 120)
        assert frame.grab().width() == 240

        btn = ChamferButton("MEMORY", dot_color="#00E5FF", icon_kind="memory", palette=pal)
        btn.resize(180, 44)
        assert btn.grab().height() == 44

        orb = ParticleOrbWidget(pal)
        orb.resize(180, 180)
        orb.set_audio_level(0.6)
        orb.set_thinking(True)
        assert orb.grab().width() == 180
        orb.stop_anim()

        traces = CircuitTraceWidget()
        traces.resize(70, 200)
        traces.set_active_index(1)
        assert traces.grab().width() == 70
        traces.stop_anim()

        globe = GlobeCanvasWidget(pal)
        globe.resize(220, 180)
        assert globe.grab().width() == 220
        globe.set_mode_3d(False)
        assert globe.grab().width() == 220
        globe.stop_anim()

        town = AgentTownWidget(pal)
        town.resize(460, 240)
        town.set_nova_status("listening")
        assert town.grab().width() == 460
        town.stop_anim()

        rings = OnboardingRingsCanvas(pal)
        rings.resize(400, 400)
        assert rings.grab().width() == 400
        rings.stop_anim()

    def test_first_contact_canvases_and_show_me_overlay(self, qapp: QApplication) -> None:
        from heynova.cockpit_theme import (
            HairstyleCarouselWidget,
            HologramAvatarCanvas,
            PhoneRemoteMockupWidget,
            VoiceNotePillWidget,
            get_cockpit_palette,
        )
        from heynova.show_me_overlay import ShowMeDemoOverlay

        pal = get_cockpit_palette("cyan")

        hero = HologramAvatarCanvas(pal)
        hero.resize(360, 360)
        hero.set_mode("avatar", gender="female", hair="bob")
        hero.set_subtitles("Hello there.", "Ready when you are.")
        assert hero.grab().width() == 360
        hero.stop_anim()

        carousel = HairstyleCarouselWidget(pal)
        carousel.resize(820, 320)
        assert carousel.selected_hair == "bob"
        carousel.step(1)
        assert carousel.selected_hair == "wavy"
        carousel.step(-2)
        assert carousel.selected_hair == "straight"
        assert carousel.grab().height() == 320
        carousel.stop_anim()

        vnote = VoiceNotePillWidget(pal)
        vnote.resize(380, 56)
        vnote.start_play()
        assert vnote.grab().width() == 380
        vnote.stop_play()

        phone = PhoneRemoteMockupWidget(pal, assistant_name="Aria", gender="female", hair="wavy")
        assert phone.grab().width() == 188
        phone.stop_anim()

        finished_flag: list[bool] = []
        demo = ShowMeDemoOverlay(palette=pal, assistant_name="Aria", operator_name="Arnav", gender="female", hair="wavy")
        demo.start(on_finished=lambda: finished_flag.append(True))
        demo.resize(960, 540)
        qapp.processEvents()
        assert demo.grab().width() == 960
        demo.stop()
        assert finished_flag == [True]
        demo.deleteLater()


class TestFirstContactAndCockpitUI:
    def test_first_contact_all_stages_and_save(
        self, qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        from heynova.config import HeyNovaConfig
        from heynova.first_contact_ui import FirstContactDialog
        from heynova.setup_wizard import SetupWizardDialog

        cfg = HeyNovaConfig()
        dlg = SetupWizardDialog(cfg)
        assert isinstance(dlg, FirstContactDialog)

        for idx in range(9):
            dlg._jump_to_stage(idx)
            qapp.processEvents()
            assert dlg.stack.currentIndex() == idx

        dlg._jump_to_stage(3)
        dlg._select_gender("female")
        dlg._on_character_continue()
        dlg._step_carousel(1)
        dlg._confirm_hairstyle()

        dlg._set_cockpit_theme("crimson")
        dlg._assistant_name = "Aria"
        dlg.assist_name_edit.setText("Aria")
        dlg._operator_name = "Arnav"
        dlg._select_age("Mature")
        dlg._select_title("sir")
        dlg._pick_calib_answer(0, "Often")
        dlg._enter_glimpse_screen()
        dlg.agree_toggle.setChecked(True)
        dlg._finish()

        assert cfg.setup_completed is True
        assert cfg.cockpit_theme == "crimson"
        assert cfg.user_title == "sir"
        assert cfg.avatar_gender == "female"
        assert cfg.avatar_hair == "wavy"
        assert cfg.assistant_name == "Aria"
        assert cfg.operator_name == "Arnav"
        assert cfg.assistant_age == "Mature"
        dlg.deleteLater()

    def test_cockpit_window_themes_tabs_and_signals(
        self, qapp: QApplication, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
        from heynova.cockpit_ui import HeyNovaCockpitWindow
        from heynova.config import HeyNovaConfig
        from heynova.storage import LocalStore

        cfg = HeyNovaConfig()
        store = LocalStore(tmp_path / "cockpit_test.db")
        store.add_task("Test task 1")

        win = HeyNovaCockpitWindow(cfg, store)
        submitted: list[str] = []
        win.command_submitted.connect(submitted.append)

        win.set_status("command", "Thinking...", "thinking")
        assert "THINKING" in win.start_ai_btn.text()
        win.set_status("idle", "HeyNova", "idle")
        assert win.start_ai_btn.text() == "START AI"

        win.stream_reply_start()
        win.stream_reply_chunk("Hello ")
        win.stream_reply_chunk("Operator")
        win.stream_reply_finish()
        win.append_tool_step(1, 2, "write_file -> ok")
        win.update_media(True, "Midnight City", "M83", "Waiting in a car", 0.5)
        assert "Midnight City" in win._media_status_lbl.text()

        for tid in ("cyan", "emerald", "crimson"):
            win.set_cockpit_theme(tid)
            qapp.processEvents()
            assert win._theme_id == tid

        for i in range(3):
            win._switch_town_tab(i)
            assert win.town_stack.currentIndex() == i
            win._switch_right_tab(i)

        win.composer_input.setText("open notepad")
        win._submit_composer()
        assert submitted == ["open notepad"]

        cfg.assistant_name = "Aria"
        cfg.cockpit_theme = "emerald"
        win.sync_from_config()
        assert "Aria" in win._title_lbl.text()
        assert "Aria" in win.composer_input.placeholderText()
        assert win._theme_id == "emerald"

        win.shutdown_ui()
        win.close()
        win.deleteLater()
