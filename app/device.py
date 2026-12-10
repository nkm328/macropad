"""매크로 패드 USB 시리얼 연결 (자동 탐색, 재연결, 명령 송수신)."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections import deque

import serial
from PySide6.QtCore import QThread, Signal
from serial.tools import list_ports

log = logging.getLogger(__name__)

BAUD = 115200
KNOWN_VIDS = {0x10C4: "CP210x", 0x1A86: "CH340", 0x0403: "FTDI",
              0x2E8A: "RP2040"}  # RP2040 PCB (USB 직결, firmware_rp2040/)


def find_port() -> str | None:
    for p in list_ports.comports():
        if p.vid in KNOWN_VIDS:
            return p.device
    return None


class Device(QThread):
    """백그라운드에서 시리얼 포트를 열고 줄 단위로 읽는다. UI와는 시그널로 통신."""

    connected = Signal(str)       # 포트 이름
    disconnected = Signal()
    hello = Signal(str)           # 펌웨어 버전 (보드 부팅 완료)
    input_event = Signal(int)     # @EV <번호>
    input_released = Signal(int)  # @UP <번호> (키 뗌, 펌웨어 0.8.1+)
    caps = Signal(str)            # @CAPS <기능...>
    log_line = Signal(str)        # 펌웨어 디버그 로그
    ota_progress = Signal(int, int)   # 보낸 바이트, 전체 바이트 (펌웨어 업데이트)
    ota_done = Signal(bool, str)      # 성공 여부, 메시지
    file_progress = Signal(int, int)  # 대기화면 이미지 업로드
    file_done = Signal(bool, str)
    idle_state = Signal(bool)         # @IDLE 1 / 0
    icon_needed = Signal(int, str)    # @ICONSET NEED <키> <해시> (보드 캐시에 없는 아이콘)
    icon_done = Signal(int, bool, str)  # 키, 성공 여부, 메시지

    CHUNK = 1024  # 펌웨어 transfer.h의 TRANSFER_CHUNK와 같아야 함
    FAST_BAUD = 921600  # 전송 중에만 쓰는 고속 (펌웨어 0.6.0+, 미지원이면 자동으로 기본 속도)

    def __init__(self, port: str = "auto") -> None:
        super().__init__()
        self._port_setting = port
        self._serial: serial.Serial | None = None
        self._write_lock = threading.Lock()
        self._stop = threading.Event()
        self._jobs: deque[tuple[str, bytes, tuple]] = deque()  # (종류, 데이터, 부가정보) ota/file/icon
        self._jobs_lock = threading.Lock()  # UI 스레드(요청)와 수신 스레드(실행)가 함께 쓴다
        self._active_kind: str | None = None  # 지금 전송 중인 작업 종류
        self._in_transfer = False  # 전송 중에는 일반 명령을 보류 (바이너리 데이터에 섞이지 않게)
        self._pending: list[str] = []
        self.port: str | None = None

    # ---- 청크 전송 (UI 스레드에서 요청, 수신 스레드에서 실행) ----
    def request_ota(self, image: bytes) -> bool:
        return self._request("ota", image)

    def request_file(self, data: bytes) -> bool:
        return self._request("file", data)

    def request_icon(self, key: int, hash_: str, data: bytes) -> bool:
        """키 칸 아이콘 전송 예약 (같은 키의 대기 중인 아이콘은 새 것으로 교체)."""
        if not self.is_connected():
            return False
        with self._jobs_lock:
            for j in [j for j in self._jobs if j[0] == "icon" and j[2][0] == key]:
                self._jobs.remove(j)
            self._jobs.append(("icon", data, (key, hash_)))
        return True

    def cancel_icons(self) -> None:
        """대기 중인 아이콘 전송을 모두 취소 (프로필이 바뀌어 더 이상 필요 없을 때)."""
        with self._jobs_lock:
            for j in [j for j in self._jobs if j[0] == "icon"]:
                self._jobs.remove(j)

    def busy(self) -> bool:
        with self._jobs_lock:
            return self._active_kind in ("ota", "file") or any(j[0] in ("ota", "file") for j in self._jobs)

    def _request(self, kind: str, data: bytes) -> bool:
        if not self.is_connected() or self.busy():
            return False
        with self._jobs_lock:
            self._jobs.append((kind, data, ()))
        return True

    def _drain(self, s: serial.Serial) -> None:
        """이미 도착한 줄(@ICONSET NEED, @EV 등)을 버리지 않고 처리한다."""
        while s.in_waiting:
            raw = s.readline()
            if not raw:
                break
            self._handle(raw.decode("utf-8", errors="replace").strip())

    def _wait_line(self, s: serial.Serial, prefixes: tuple[str, ...], timeout: float) -> str | None:
        """prefixes 중 하나로 시작하는 줄이 올 때까지 기다린다. 다른 줄은 로그로만 남긴다."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            raw = s.readline()
            if not raw:
                continue
            line = raw.decode("utf-8", errors="replace").strip()
            if line.startswith(prefixes):
                return line
            for p in prefixes:
                idx = line.find(p)
                if idx > 0:  # 속도 전환 노이즈 뒤에 정상 응답이 이어 붙은 경우 복구
                    return line[idx:]
            if line.startswith(("@EV ", "@UP ", "@IDLE ", "@ICONSET ")):
                self._handle(line)  # 전송 중에 눌린 키도 놓치지 않는다
            elif line:
                log.debug("보드(전송 중): %s", line)
        return None

    PREFIX = {"ota": "@OTA", "file": "@FILE", "icon": "@ICON"}

    def _emit_done(self, kind: str, extra: tuple, ok: bool, msg: str) -> None:
        if kind == "icon":
            self.icon_done.emit(extra[0], ok, msg)
        else:
            (self.ota_done if kind == "ota" else self.file_done).emit(ok, msg)

    def _do_transfer(self, s: serial.Serial, kind: str, data: bytes, extra: tuple = ()) -> None:
        """고속(FAST_BAUD)으로 먼저 시도하고, 고속 전환 직후 응답이 없으면 기본 속도로 다시 보낸다."""
        prefix = self.PREFIX[kind]
        result, msg = self._transfer_once(s, kind, data, self.FAST_BAUD, extra)
        if result == "fast_fail":
            log.info("%s 고속 전송 응답 없음 -> %dbps로 다시 시도", prefix, BAUD)
            time.sleep(6)  # 보드가 시간 초과(5초)로 기본 속도로 돌아올 때까지 대기
            s.reset_input_buffer()
            result, msg = self._transfer_once(s, kind, data, 0, extra)
        self._emit_done(kind, extra, result == "ok", msg)

    def _transfer_once(self, s: serial.Serial, kind: str, data: bytes, baud: int,
                       extra: tuple = ()) -> tuple[str, str]:
        prefix = self.PREFIX[kind]
        progress = {"ota": self.ota_progress, "file": self.file_progress}.get(kind)
        total = len(data)
        md5 = hashlib.md5(data).hexdigest()
        t0 = time.monotonic()
        quiet = kind == "icon"  # 아이콘은 작고 자주 보내므로 로그를 줄인다
        (log.debug if quiet else log.info)("%s 전송 시작: %d 바이트, %dbps", prefix, total, baud or BAUD)
        self._drain(s)
        head = f"{prefix} {extra[0]} {extra[1]}" if kind == "icon" else prefix
        with self._write_lock:
            s.write(f"{head} {total} {md5}{f' {baud}' if baud else ''}\n".encode())
        line = self._wait_line(s, (f"{prefix} READY", f"{prefix} ERR"), 10)
        if line != f"{prefix} READY":
            return "fail", line or "보드 응답 없음 (펌웨어가 이 기능을 지원하지 않을 수 있음)"
        baud_switched = False
        try:
            if baud:
                s.flush()
                s.baudrate = baud
            sent = 0
            while sent < total:
                chunk = data[sent:sent + self.CHUNK]
                with self._write_lock:
                    s.write(chunk)
                sent += len(chunk)
                line = self._wait_line(s, (f"{prefix} ACK", f"{prefix} ERR"), 10 if sent > self.CHUNK or not baud else 2)
                if line != f"{prefix} ACK {sent}":
                    if baud and sent == min(self.CHUNK, total) and line is None:
                        return "fast_fail", ""  # 보드가 고속을 지원하지 않는 펌웨어
                    return "fail", line or "전송 중 응답 없음"
                if sent >= total and baud:
                    s.baudrate = BAUD  # 마지막 ACK 직후 즉시 기본 속도로 복귀 (UI 시그널 전)
                    baud_switched = True
                if progress:
                    progress.emit(sent, total)
        finally:
            if baud and not baud_switched:
                s.baudrate = BAUD  # 중단/오류 시에도 기본 속도로 복구
        line = self._wait_line(s, (f"{prefix} OK", f"{prefix} ERR"), 15)
        if line != f"{prefix} OK":
            return "fail", line or "검증 응답 없음"
        dt = max(time.monotonic() - t0, 1e-3)
        (log.debug if quiet else log.info)("%s 전송 완료 (%.1f초, %.1fKB/s)", prefix, dt, total / 1024 / dt)
        what = {"ota": "업데이트 완료. 보드가 재부팅됩니다.", "file": "대기화면 이미지를 저장했습니다.",
                "icon": "키 아이콘을 저장했습니다."}[kind]
        return "ok", f"{what} ({dt:.0f}초)"

    # ---- 송신 (UI 스레드에서 호출 가능) ----
    def send(self, line: str) -> bool:
        with self._write_lock:
            s = self._serial
            if not s:
                return False
            if self._in_transfer:  # 전송이 끝나면 순서대로 보낸다
                self._pending.append(line)
                return True
            try:
                s.write((line + "\n").encode("utf-8"))
                return True
            except serial.SerialException as e:
                log.warning("전송 실패: %s", e)
                return False

    def is_connected(self) -> bool:
        return self._serial is not None

    def stop(self) -> None:
        self._stop.set()
        self.wait(3000)

    # ---- 수신 루프 ----
    def _open(self, port: str) -> serial.Serial:
        s = serial.Serial()
        s.port, s.baudrate, s.timeout = port, BAUD, 0.5
        # DevKitC는 DTR/RTS로 리셋/부트 모드에 들어가므로 열 때 둘 다 내려 둔다
        s.dtr = False
        s.rts = False
        s.open()
        return s

    def run(self) -> None:
        waiting_logged = False
        while not self._stop.is_set():
            port = find_port() if self._port_setting == "auto" else self._port_setting
            if not port:
                if not waiting_logged:
                    log.info("매크로 패드 포트를 찾는 중...")
                    waiting_logged = True
                time.sleep(2)
                continue
            try:
                s = self._open(port)
            except serial.SerialException as e:
                if not waiting_logged:
                    log.info("포트 열기 실패 (%s): %s", port, e)
                    waiting_logged = True
                time.sleep(2)
                continue

            waiting_logged = False
            with self._write_lock:
                self._serial = s
            self.port = port
            log.info("연결됨: %s", port)
            self.connected.emit(port)
            try:
                while not self._stop.is_set():
                    with self._jobs_lock:
                        job = self._jobs.popleft() if self._jobs else None
                        if job:
                            self._active_kind = job[0]
                    if job:
                        kind, data, extra = job
                        with self._write_lock:
                            self._in_transfer = True
                        try:
                            self._do_transfer(s, kind, data, extra)
                        except serial.SerialException:
                            self._emit_done(kind, extra, False, "전송 중 연결이 끊겼습니다.")
                            raise
                        finally:
                            with self._jobs_lock:
                                self._active_kind = None
                            with self._write_lock:
                                self._in_transfer = False
                                pending, self._pending = self._pending, []
                                for ln in pending:  # 전송 중 보류한 명령
                                    s.write((ln + "\n").encode("utf-8"))
                        continue
                    raw = s.readline()
                    if raw:
                        self._handle(raw.decode("utf-8", errors="replace").strip())
            except serial.SerialException as e:
                log.info("연결 끊김 (%s): %s", port, e)
            finally:
                with self._write_lock:
                    self._serial = None
                    self._in_transfer = False
                    self._pending.clear()
                with self._jobs_lock:
                    self._jobs.clear()
                    self._active_kind = None
                try:
                    s.close()
                except serial.SerialException:
                    pass
                self.port = None
                self.disconnected.emit()
            time.sleep(1)

    def _handle(self, line: str) -> None:
        # 포트를 막 열었을 때 생긴 잡음이 첫 줄 앞에 붙을 수 있다: "\ufffd\ufffd@HELLO 0.13.0"
        at = line.find("@")
        if at > 0 and not any(c.isascii() and c.isprintable() for c in line[:at]):
            line = line[at:]
        if not line:
            return
        if line.startswith("@EV "):
            try:
                self.input_event.emit(int(line[4:]))
            except ValueError:
                log.warning("잘못된 이벤트: %s", line)
        elif line.startswith("@UP "):
            try:
                self.input_released.emit(int(line[4:]))
            except ValueError:
                pass
        elif line.startswith("@CAPS"):
            self.caps.emit(line[5:].strip())
        elif line.startswith("@IDLE "):
            self.idle_state.emit(line[6:].strip() == "1")
        elif line.startswith("@ICONSET NEED "):
            parts = line.split()
            if len(parts) == 4 and parts[2].isdigit():
                self.icon_needed.emit(int(parts[2]), parts[3])
        elif line.startswith("@ICONSET OK"):
            log.debug("보드: %s", line)
        elif line.startswith("@HELLO"):
            self.hello.emit(line[6:].strip())
        else:
            self.log_line.emit(line)
