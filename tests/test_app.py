"""앱 자동 테스트. 실제 설정 파일, 보드, 키 입력은 건드리지 않는다.

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import copy
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from app import actions, config, device, fwbundle, glyphs, imagestore, keyicon, media  # noqa: E402
from app import main as app_main  # noqa: E402
from app.library import PRESETS  # noqa: E402
from app.theme import apply_theme  # noqa: E402

qapp = QApplication.instance() or QApplication([])
TMP = Path(tempfile.mkdtemp(prefix="macropad-test-"))


def spin(ms: int = 50) -> None:
    end = time.monotonic() + ms / 1000
    while time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.002)


class TempConfig(unittest.TestCase):
    """설정과 이미지 저장소를 임시 폴더로 돌린다."""

    def setUp(self) -> None:
        d = Path(tempfile.mkdtemp(dir=TMP))
        for target, name, value in ((config, "CONFIG_DIR", d), (config, "CONFIG_PATH", d / "config.json"),
                                    (imagestore, "STORE", d / "images")):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.dir = d


class ConfigTest(TempConfig):
    def test_first_run_creates_default(self):
        cfg = config.load()
        self.assertTrue(config.CONFIG_PATH.exists())
        self.assertEqual(cfg["profiles"][0]["name"], "Default")

    def test_old_settings_are_migrated(self):
        config.CONFIG_PATH.write_text(json.dumps({
            "active": 9, "idle": {"seconds": 5, "wake_executes": True},
            "profiles": [{"name": "A", "match": "x", "inputs": {"0": {"label": "L", "long": {}, "action": {"type": "keys", "value": "a"}}}}],
            "macros": [{"id": "m1", "repeat": 0, "steps": [{"type": "hold", "value": {"keys": "w", "ms": 5}}]}, {"name": "id 없음"}],
        }), encoding="utf-8")
        cfg = config.load()
        self.assertEqual(cfg["active"], 0)
        self.assertEqual(cfg["idle"]["seconds"], 60)
        self.assertNotIn("wake_executes", cfg["idle"])
        self.assertEqual(cfg["macros"], [{"id": "m1", "name": "매크로", "label": "Macro", "mode": "toggle", "count": 2,
                                          "interval": 50, "steps": [{"type": "keys", "value": "w"}]}])
        self.assertNotIn("long", cfg["profiles"][0]["inputs"]["0"])

    def test_broken_file_does_not_stop_the_app(self):
        for bad in ("", "{ 깨진", "[]", "null"):
            with self.subTest(bad=bad):
                config.CONFIG_PATH.write_text(bad, encoding="utf-8")
                with self.assertLogs("app.config", "ERROR"):
                    cfg = config.load()
                self.assertEqual(cfg["profiles"][0]["name"], "Default")
                kept = list(config.CONFIG_DIR.glob("config.broken*.json"))
                self.assertTrue(kept, "깨진 설정 원본을 남겨 둬야 한다")

    def test_profile_helpers(self):
        cfg = copy.deepcopy(config.DEFAULT_CONFIG)
        cfg["profiles"].append(config.new_profile(cfg, "B"))
        cfg["profiles"][1]["inputs"]["0"]["label"] = "X"
        self.assertEqual(cfg["profiles"][0]["inputs"]["0"]["label"], "Copy")
        self.assertIsNone(config.resolve_input(cfg, 0, 99))


class ActionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.sent: list[int] = []
        p = mock.patch.object(actions, "_send", lambda ev: self.sent.append(len(ev)))
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(actions, "_esc_down", lambda: False)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(actions, "RELEASE_SUPPORTED", True)
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self) -> None:
        actions.stop_all_macros()
        self.wait_idle()

    def wait_idle(self, timeout: float = 3) -> None:
        end = time.monotonic() + timeout
        while actions._running and time.monotonic() < end:
            time.sleep(0.01)
        self.assertFalse(actions._running, "매크로가 멈추지 않음")

    def test_all_presets_are_valid(self):
        for _, items in PRESETS:
            for name, label, t, v in items:
                with self.subTest(name):
                    self.assertLessEqual(len(label), config.LABEL_MAX_LEN)
                    self.assertTrue(label.isascii())
                    if t == "keys":
                        actions.parse_keys(v)
                    elif t == "media":
                        self.assertIn(v, actions.MEDIA)

    def test_bad_actions_never_raise(self):
        with self.assertLogs("app.actions", "WARNING"):
            for a in (None, {}, {"type": "keys", "value": "ctrl+없음"}, {"type": "keys", "value": ""}, {"type": "media", "value": "?"},
                      {"type": "run", "value": ""}, {"type": "wheel", "value": "x"}, {"type": "macro", "value": "없음"}, {"type": "??"}):
                actions.execute(a)

    def macro(self, **kw) -> None:
        actions.set_macros([dict({"id": "m", "name": "m", "steps": [{"type": "keys", "value": "a"}], "interval": 0}, **kw)])

    def test_macro_once_and_count(self):
        self.macro(mode="once")
        actions.run_macro("m", 0)
        self.wait_idle()
        self.assertEqual(len(self.sent), 1)
        self.macro(mode="count", count=3)
        actions.run_macro("m", 0)
        self.wait_idle()
        self.assertEqual(len(self.sent), 4)

    def test_macro_hold_stops_on_release(self):
        self.macro(mode="hold")
        actions.run_macro("m", 2)
        time.sleep(0.15)
        actions.release_input(2)
        self.wait_idle()
        self.assertGreater(len(self.sent), 1)
        self.assertFalse(actions._held)

    def test_macro_hold_tap_is_not_endless(self):
        self.macro(mode="hold", steps=[{"type": "delay", "value": 5000}])
        for _ in range(30):  # 눌렀다 바로 떼기를 빠르게 반복
            actions.run_macro("m", 1)
            actions.release_input(1)
        self.wait_idle()

    def test_macro_toggle(self):
        self.macro(mode="toggle")
        actions.run_macro("m", 0)
        time.sleep(0.1)
        actions.run_macro("m", 0)
        self.wait_idle()


class GlyphTest(unittest.TestCase):
    def test_every_icon_draws(self):
        for name, _ in glyphs.ICONS:
            img = glyphs.pixmap(name, "#FFFFFF", 48).toImage()
            self.assertTrue(any(img.pixelColor(x, y).alpha() for x in range(48) for y in range(48)), name)

    def test_presets_get_an_icon(self):
        for _, items in PRESETS:
            for name, _, t, v in items:
                icon = glyphs.auto({"type": t, "value": v})
                self.assertEqual(icon is None, t == "none", name)
                self.assertTrue(icon is None or icon in glyphs.INDEX, name)

    def test_setting(self):
        inp = {"action": {"type": "keys", "value": "ctrl+c"}}
        self.assertEqual(glyphs.resolve(inp), "copy")
        self.assertIsNone(glyphs.resolve(inp, enabled=False))
        self.assertIsNone(glyphs.resolve(dict(inp, glyph={"on": False, "name": "mail"})))
        self.assertEqual(glyphs.resolve(dict(inp, glyph={"on": True, "name": "mail"})), "mail")
        self.assertEqual(glyphs.resolve(dict(inp, glyph={"name": "없는 아이콘"})), "copy")

    def test_dark_colors_stay_visible(self):
        for c in ("#000000", "#0000FF", "#200000", "엉뚱한 값", None):
            v = glyphs.visible(c)
            self.assertGreaterEqual(0.299 * v.red() + 0.587 * v.green() + 0.114 * v.blue(), 89)

    def test_firmware_has_the_same_icons(self):
        n = int(re.search(r"GLYPH_COUNT = (\d+)", (ROOT / "firmware/src/assets.h").read_text(encoding="utf-8")).group(1))
        self.assertEqual(n, len(glyphs.ICONS), "tools/gen_tft_assets.py를 다시 실행해야 함")


class FirmwareBundleTest(unittest.TestCase):
    def test_versions(self):
        self.assertEqual(fwbundle.parse_version("0.10.0"), (0, 10, 0))
        with mock.patch.object(fwbundle, "bundled", lambda p: {"version": "0.10.0"}):
            self.assertEqual(fwbundle.update_available("esp32", "0.9.9"), "0.10.0")
            self.assertIsNone(fwbundle.update_available("esp32", "0.10.0"))
            self.assertIsNone(fwbundle.update_available("esp32", "?"))

    def test_bundle_matches_source(self):
        src = re.search(r'#define FW_VERSION "([^"]+)"', (ROOT / "firmware/include/config.h").read_text(encoding="utf-8")).group(1)
        self.assertEqual(fwbundle.bundled("esp32")["version"], src, "tools/bundle_firmware.py를 다시 실행해야 함")
        image = fwbundle.bundled_image("esp32")
        self.assertEqual(image[0], 0xE9)
        self.assertIn(src.encode() + b"\0", image)


class ImageTest(TempConfig):
    def test_gif_fits_the_board(self):
        from PIL import Image
        src = self.dir / "a.gif"
        frames = [Image.effect_noise((500, 300), 80 + i).convert("RGB") for i in range(60)]
        frames[0].save(src, save_all=True, append_images=frames[1:], duration=40)
        data, info = media.convert(src, "fill")
        self.assertLessEqual(len(data), media.MAX_BYTES)
        out = Image.open(io.BytesIO(data))
        self.assertEqual(out.size, (160, 128))
        self.assertEqual(out.n_frames, info["frames"])

    def test_key_image_size(self):
        data = keyicon.icon_bytes(dict(keyicon.DEFAULT_DISPLAY, custom=True), "Copy")
        self.assertEqual(len(data), keyicon.ICON_BYTES)
        h = (ROOT / "firmware/src/icons.h").read_text(encoding="utf-8")
        self.assertIn(f"ICON_W = {keyicon.CELL_W}, ICON_H = {keyicon.CELL_H}", h)

    def test_store_keeps_used_images(self):
        a, b = self.dir / "a.png", self.dir / "b.png"
        a.write_bytes(b"1")
        b.write_bytes(b"2")
        pa, pb = imagestore.import_image(str(a)), imagestore.import_image(str(b))
        cfg = {"profiles": [], "idle": {"media": pa}}
        self.assertEqual(imagestore.cleanup(cfg), 1)
        self.assertTrue(Path(pa).exists())
        self.assertFalse(Path(pb).exists())


class FakeBoard:
    """firmware/src/transfer.cpp처럼 답하는 가짜 시리얼 포트."""

    def __init__(self, fast: bool = True, bad_md5: bool = False) -> None:
        self.out = bytearray()
        self.lines: list[str] = []
        self.files: list[tuple[str, bytes]] = []
        self.buf = b""
        self.want = None  # (prefix, 크기, md5, 받은 데이터)
        self.fast, self.bad_md5, self.dead = fast, bad_md5, False
        self.baudrate = 115200
        self.lock = threading.Lock()
        self.noise_on_ack = b""

    def say(self, s: str) -> None:
        self.out += (s + "\n").encode()

    @property
    def in_waiting(self) -> int:
        return len(self.out)

    def readline(self) -> bytes:
        end = time.monotonic() + 0.05
        while time.monotonic() < end:
            if self.dead:
                raise device.serial.SerialException("뽑힘")
            with self.lock:
                i = self.out.find(b"\n")
                if i >= 0:
                    r = bytes(self.out[:i + 1])
                    del self.out[:i + 1]
                    return r
            time.sleep(0.001)
        return b""

    def write(self, data: bytes) -> None:
        if self.dead:
            raise device.serial.SerialException("뽑힘")
        with self.lock:
            self.buf += data
            while self.buf:
                if self.want:
                    prefix, size, md5, got = self.want
                    if self.baudrate != 115200 and not self.fast:
                        self.buf = b""
                        self.want = None
                        return
                    take = min(size - len(got), 1024, len(self.buf))
                    got += self.buf[:take]
                    self.buf = self.buf[take:]
                    self.out += self.noise_on_ack
                    self.say(f"{prefix} ACK {len(got)}")
                    if len(got) < size:
                        self.want = (prefix, size, md5, got)
                        continue
                    self.want = None
                    ok = hashlib.md5(got).hexdigest() == md5 and not self.bad_md5
                    self.files.append((prefix, bytes(got)))
                    self.say(f"{prefix} OK" if ok else f"{prefix} ERR md5 mismatch")
                    continue
                i = self.buf.find(b"\n")
                if i < 0:
                    return
                line, self.buf = self.buf[:i].decode(), self.buf[i + 1:]
                self.lines.append(line)
                p = line.split()
                if p and p[0] in ("@OTA", "@FILE", "@ICON"):
                    off = 2 if p[0] == "@ICON" else 0
                    self.want = (p[0], int(p[1 + off]), p[2 + off], b"")
                    self.say(f"{p[0]} READY")

    def flush(self) -> None: ...
    def close(self) -> None: ...
    def reset_input_buffer(self) -> None:
        self.out.clear()


class DeviceTest(unittest.TestCase):
    def start(self, board: FakeBoard) -> device.Device:
        d = device.Device("FAKE")
        d._open = lambda port: board
        self.events: list[tuple] = []
        for name in ("ota_done", "file_done", "icon_done", "input_event", "input_released", "hello", "icon_needed", "caps"):
            getattr(d, name).connect(lambda *a, n=name: self.events.append((n, *a)), Qt.DirectConnection)
        d.start()
        self.addCleanup(d.stop)
        self.until(d.is_connected)
        return d

    def until(self, cond, timeout: float = 12) -> None:
        end = time.monotonic() + timeout
        while not cond():
            self.assertLess(time.monotonic(), end, f"시간 초과, 받은 신호: {self.events}")
            spin(5)

    def got(self, name: str) -> list[tuple]:
        return [e for e in self.events if e[0] == name]

    def test_file_icon_and_queued_commands(self):
        b = FakeBoard()
        d = self.start(b)
        data = os.urandom(20_000)
        self.assertTrue(d.request_file(data))
        self.assertFalse(d.request_file(b"x"), "전송 중 중복 요청은 거절")
        self.assertTrue(d.request_icon(1, "a" * 16, b"old"))
        self.assertTrue(d.request_icon(1, "b" * 16, b"new" * 700))
        for i in range(50):
            d.send(f"@LABEL 0 x{i}")  # 전송 데이터에 섞이면 안 된다
        self.until(lambda: self.got("icon_done"))
        self.assertEqual(self.got("file_done")[0][1], True)
        self.assertEqual(b.files, [("@FILE", data), ("@ICON", b"new" * 700)])
        self.until(lambda: sum(x.startswith("@LABEL") for x in b.lines) == 50)
        self.assertEqual([x for x in b.lines if x.startswith("@LABEL")], [f"@LABEL 0 x{i}" for i in range(50)])

    def test_input_and_hello(self):
        b = FakeBoard()
        self.start(b)
        b.out += b"\xff\xfe\x00"  # 포트를 막 열었을 때의 잡음
        for s in ("@HELLO 0.13.0", "@CAPS up", "@EV 3", "@UP 3", "@EV x", "@ICONSET NEED 2 " + "c" * 16, "\x00쓰레기"):
            b.say(s)
        self.until(lambda: self.got("icon_needed"))
        self.assertEqual(self.events, [("hello", "0.13.0"), ("caps", "up"), ("input_event", 3), ("input_released", 3),
                                       ("icon_needed", 2, "c" * 16)])

    def test_slow_fallback(self):
        b = FakeBoard(fast=False)
        d = self.start(b)
        d.request_ota(b"\xe9" * 3000)
        self.until(lambda: self.got("ota_done"), 20)
        self.assertTrue(self.got("ota_done")[0][1])
        self.assertEqual(b.baudrate, 115200)

    def test_bad_checksum_is_reported(self):
        b = FakeBoard(bad_md5=True)
        d = self.start(b)
        d.request_ota(b"\xe9" * 3000)
        self.until(lambda: self.got("ota_done"))
        self.assertFalse(self.got("ota_done")[0][1])

    def test_noise_before_ack(self):
        b = FakeBoard()
        b.noise_on_ack = b"\xff\x80\x01"
        d = self.start(b)
        d.request_file(os.urandom(5000))
        self.until(lambda: self.got("file_done"))
        self.assertTrue(self.got("file_done")[0][1])

    def test_unplug_during_update(self):
        b = FakeBoard()
        d = self.start(b)
        d.request_ota(b"\xe9" * 3_000_000)
        spin(60)
        b.dead = True
        self.until(lambda: self.got("ota_done"))
        self.assertFalse(self.got("ota_done")[0][1])
        self.until(lambda: not d.busy())


class AppTest(TempConfig):
    def setUp(self) -> None:
        super().setUp()
        for target, name, value in ((device.Device, "start", lambda s: None), (app_main.HotkeyThread, "start", lambda s: None),
                                    (app_main.HotkeyThread, "stop", lambda s: None), (device.Device, "is_connected", lambda s: True),
                                    (actions, "execute", lambda a, src=None: self.ran.append((a, src))),
                                    (device.Device, "send", lambda s, line: self.sent.append(line) or True),
                                    (app_main.system, "set_autostart", lambda on: True)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.sent: list[str] = []
        self.ran: list[tuple] = []
        apply_theme(qapp)
        self.app = app_main.App(qapp)
        self.win = self.app.window
        self.cfg = self.app.cfg
        self.addCleanup(self.win.deleteLater)
        self.addCleanup(self.app.tray.hide)

    def saved(self) -> dict:
        return json.loads(config.CONFIG_PATH.read_text(encoding="utf-8"))

    def test_hello_sends_everything(self):
        self.app.on_hello("0.13.0")
        for head in ("@TIME ", "@PROFILE Default", "@PROFPAGE 0 1", "@ACCENT 00C2E0", "@GLYPH 0 0", "@LABEL 0 Copy", "@VOL ",
                     "@VOLUI ", "@CFG idle 300", "@CFG wake 0", "@CFG clock 1 1", "@ICONSET 0 -"):
            self.assertTrue(any(x.startswith(head) for x in self.sent), head)
        self.assertRegex(next(x for x in self.sent if x.startswith("@TIME")), r"^@TIME \d\d:\d\d:\d\d \d{4}-\d\d-\d\d [0-6]$")
        self.assertTrue(all(len(x.encode()) < 127 for x in self.sent), "보드의 한 줄 버퍼는 128바이트")

    def test_profiles(self):
        w = self.win
        for n in ("업무", "B" * 60):
            self.cfg["profiles"].append(config.new_profile(self.cfg, n))
        w.reload_profiles()
        self.sent.clear()
        self.app.on_input(config.EV_PROFILE_NEXT, "usb")
        self.assertIn("@PROFILE Profile 2", self.sent)
        self.app.on_input(config.EV_PROFILE_PREV, "usb")
        self.app.on_input(config.EV_PROFILE_PREV, "usb")
        self.assertEqual(self.cfg["active"], 2)
        self.assertTrue(all(len(x.encode()) < 127 for x in self.sent))
        w._set_profile_color(2, "#FF0000")
        w._move_profile(2, 0)
        self.assertEqual(self.cfg["active"], 0)
        self.assertEqual(self.saved()["profiles"][0]["color"], "#FF0000")
        w.reload_profiles()
        w._delete_profile(0)
        self.assertEqual(len(self.cfg["profiles"]), 2)
        w.toast.btn.click() if hasattr(w.toast, "btn") else None
        spin(20)

    def test_every_input_runs_its_action(self):
        for i in range(config.INPUT_COUNT):
            self.app.on_input(i, "usb")
        self.assertEqual([src for _, src in self.ran], list(range(config.INPUT_COUNT)))
        self.app.on_input(0, "ble")  # USB 연결 중에는 같은 입력이 두 번 실행되지 않게 무시
        self.assertEqual(len(self.ran), config.INPUT_COUNT)
        self.app.on_input(99, "usb")

    def test_input_without_action_is_safe(self):
        self.cfg["profiles"][0]["inputs"]["1"] = {"label": "이름만"}
        self.cfg["profiles"][0]["inputs"].pop("2")
        self.app.on_input(1, "usb")
        self.app.on_input(2, "usb")
        self.win.refresh()
        self.app.push_profile()

    def test_edit_key_autosaves(self):
        w = self.win
        w.grid.select(1)
        w.editor.main.type.setCurrentIndex(w.editor.main.type.findData("keys"))
        w.editor.main.keys.setText("ctrl+s")
        w.editor.label.setText("Save")
        w.editor.disp.glyph_on.setChecked(False)
        w.flush_save()
        inp = self.saved()["profiles"][0]["inputs"]["1"]
        self.assertEqual((inp["label"], inp["action"]["value"], inp["glyph"]["on"]), ("Save", "ctrl+s", False))
        self.assertIn("@GLYPH 1 -1", self.sent)
        w.editor.main.keys.setText("ctrl+")  # 덜 입력한 단축키는 저장하지 않는다
        w.flush_save()
        self.assertEqual(self.saved()["profiles"][0]["inputs"]["1"]["action"]["value"], "ctrl+s")

    def test_library_assign_keeps_icon_switch(self):
        w = self.win
        self.cfg["profiles"][0]["inputs"]["0"]["glyph"] = {"on": False, "name": "mail"}
        w._assign_preset({"label": "Save", "action": {"type": "keys", "value": "ctrl+s"}}, 0)
        self.assertEqual(self.cfg["profiles"][0]["inputs"]["0"]["glyph"], {"on": False, "name": "auto"})

    def test_selecting_keys_changes_nothing(self):
        before = copy.deepcopy(self.cfg)
        for i in list(range(config.INPUT_COUNT)) * 2:
            self.win.grid.select(i)
        self.win.flush_save()
        self.assertEqual(self.cfg, before, "키를 눌러 보기만 했는데 설정이 바뀜")

    def test_idle_page(self):
        p = self.win.idle_page
        p.clock_pos.setCurrentIndex(p.clock_pos.findData("top"))
        p.clock.setChecked(False)
        p.enabled.setChecked(False)
        self.assertIn("@CFG clock 0 0", self.sent)
        self.assertFalse(p.preview.clock)
        self.assertFalse(self.saved()["idle"]["clock"])
        self.assertIn("대기화면으로 바뀌지 않습니다", p.clock_note.text())
        self.assertEqual(self.saved()["idle"]["seconds"], 0)
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Yes):
            p._reset()
        self.assertEqual(self.saved()["idle"], config.DEFAULT_CONFIG["idle"])
        self.assertTrue(p.clock.isChecked() and p.enabled.isChecked())

    def test_settings_switches(self):
        st = self.win.settings
        st.glyphs.setChecked(False)
        self.assertEqual(sum(x.endswith(" -1") for x in self.sent if x.startswith("@GLYPH")), 6)
        st.volume_style.setCurrentIndex(st.volume_style.findData("bars"))
        self.assertIn("@VOLUI 0 1", self.sent)
        self.assertFalse(self.saved()["tft_glyphs"])

    def test_deleted_macro_is_removed_from_keys(self):
        self.cfg["profiles"][0]["inputs"]["0"]["action"] = {"type": "macro", "value": "m1"}
        self.win._macro_deleted("m1")
        self.assertEqual(self.cfg["profiles"][0]["inputs"]["0"]["action"]["type"], "none")

    def test_crash_is_logged(self):
        with self.assertLogs("macropad", "ERROR") as cm:
            try:
                raise RuntimeError("시험")
            except RuntimeError:
                app_main.log_crash(*sys.exc_info())
        self.assertIn("RuntimeError", cm.output[0])

    def test_quit_during_update_asks_first(self):
        with mock.patch.object(device.Device, "busy", lambda s: True), \
                mock.patch.object(app_main.QMessageBox, "question", return_value=QMessageBox.No) as ask, \
                mock.patch.object(qapp, "quit") as q:
            self.app.quit()
            ask.assert_called_once()
            q.assert_not_called()


if __name__ == "__main__":
    unittest.main()
