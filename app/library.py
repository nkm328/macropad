"""동작 라이브러리: 자주 쓰는 동작 목록. 키로 끌어다 놓거나 더블클릭해 할당한다."""

from __future__ import annotations

import json

from PySide6.QtCore import QMimeData, QSize, Qt, Signal
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QDrag, QFont, QFontMetrics, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from . import games

MIME = "application/x-macropad-action"

# (분류, [(목록 이름, 화면 이름(영문 7자 이내), 종류, 값)])
PRESETS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    ("편집", [
        ("복사", "Copy", "keys", "ctrl+c"),
        ("붙여넣기", "Paste", "keys", "ctrl+v"),
        ("잘라내기", "Cut", "keys", "ctrl+x"),
        ("실행 취소", "Undo", "keys", "ctrl+z"),
        ("다시 실행", "Redo", "keys", "ctrl+y"),
        ("모두 선택", "All", "keys", "ctrl+a"),
        ("저장", "Save", "keys", "ctrl+s"),
        ("찾기", "Find", "keys", "ctrl+f"),
        ("바꾸기", "Replace", "keys", "ctrl+h"),
        ("새로 만들기", "New", "keys", "ctrl+n"),
        ("열기", "Open", "keys", "ctrl+o"),
        ("다른 이름으로 저장", "SaveAs", "keys", "ctrl+shift+s"),
        ("서식 없이 붙여넣기", "PastePl", "keys", "ctrl+shift+v"),
        ("굵게", "Bold", "keys", "ctrl+b"),
        ("기울임", "Italic", "keys", "ctrl+i"),
        ("밑줄", "Under", "keys", "ctrl+u"),
        ("인쇄", "Print", "keys", "ctrl+p"),
    ]),
    ("미디어", [
        ("재생 / 일시정지", "Play", "media", "play_pause"),
        ("다음 곡", "Next", "media", "next"),
        ("이전 곡", "Prev", "media", "prev"),
        ("정지", "Stop", "media", "stop"),
        ("볼륨 업", "Vol+", "media", "vol_up"),
        ("볼륨 다운", "Vol-", "media", "vol_down"),
        ("음소거", "Mute", "media", "mute"),
    ]),
    ("시스템", [
        ("작업 관리자", "TaskMgr", "keys", "ctrl+shift+esc"),
        ("화면 잠금", "Lock", "keys", "win+l"),
        ("바탕 화면 보기", "Desktop", "keys", "win+d"),
        ("화면 캡처 (영역)", "Snip", "keys", "win+shift+s"),
        ("파일 탐색기", "Files", "keys", "win+e"),
        ("Windows 설정", "Setting", "keys", "win+i"),
        ("작업 보기", "TaskVw", "keys", "win+tab"),
        ("실행 창", "Run", "keys", "win+r"),
        ("클립보드 기록", "Clips", "keys", "win+v"),
        ("이모지", "Emoji", "keys", "win+period"),
        ("Windows 검색", "Search", "keys", "win+s"),
        ("알림 센터", "Notify", "keys", "win+n"),
        ("빠른 설정", "QuickSt", "keys", "win+a"),
        ("음성 입력 (받아쓰기)", "Dictate", "keys", "win+h"),
        ("마이크 음소거 (통화 앱)", "MicMute", "keys", "win+alt+k"),
        ("디스플레이 전환", "Display", "keys", "win+p"),
        ("화면 캡처 저장", "ScrShot", "keys", "win+printscreen"),
        ("돋보기", "Magnify", "keys", "win+plus"),
        ("게임 바", "GameBar", "keys", "win+g"),
        ("게임 바 녹화 시작/중지", "Record", "keys", "win+alt+r"),
        ("게임 바 최근 장면 저장", "Clip", "keys", "win+alt+g"),
    ]),
    ("창 · 데스크톱", [
        ("창 닫기", "Close", "keys", "alt+f4"),
        ("창 전환", "Switch", "keys", "alt+tab"),
        ("최대화", "Max", "keys", "win+up"),
        ("최소화", "Min", "keys", "win+down"),
        ("왼쪽에 맞추기", "SnapL", "keys", "win+left"),
        ("오른쪽에 맞추기", "SnapR", "keys", "win+right"),
        ("다음 데스크톱", "DeskR", "keys", "ctrl+win+right"),
        ("이전 데스크톱", "DeskL", "keys", "ctrl+win+left"),
        ("새 데스크톱", "NewDesk", "keys", "ctrl+win+d"),
    ]),
    ("브라우저", [
        ("새 탭", "NewTab", "keys", "ctrl+t"),
        ("탭 닫기", "CloseTb", "keys", "ctrl+w"),
        ("닫은 탭 다시 열기", "Reopen", "keys", "ctrl+shift+t"),
        ("다음 탭", "TabR", "keys", "ctrl+tab"),
        ("이전 탭", "TabL", "keys", "ctrl+shift+tab"),
        ("새로 고침", "Reload", "keys", "f5"),
        ("뒤로", "Back", "keys", "alt+left"),
        ("앞으로", "Fwd", "keys", "alt+right"),
        ("확대", "Zoom+", "keys", "ctrl+plus"),
        ("축소", "Zoom-", "keys", "ctrl+minus"),
        ("주소창", "URL", "keys", "ctrl+l"),
        ("시크릿 / InPrivate 창", "Private", "keys", "ctrl+shift+n"),
        ("즐겨찾기 추가", "Bookmrk", "keys", "ctrl+d"),
        ("다운로드", "Downld", "keys", "ctrl+j"),
        ("방문 기록", "History", "keys", "ctrl+h"),
        ("원래 크기", "Zoom0", "keys", "ctrl+0"),
        ("전체 화면", "Full", "keys", "f11"),
        ("개발자 도구", "DevTool", "keys", "f12"),
    ]),
    ("회의", [
        ("Teams 마이크", "TMic", "keys", "ctrl+shift+m"),
        ("Teams 카메라", "TCam", "keys", "ctrl+shift+o"),
        ("Zoom 마이크", "ZMic", "keys", "alt+a"),
        ("Zoom 카메라", "ZCam", "keys", "alt+v"),
        ("Zoom 화면 공유", "ZShare", "keys", "alt+s"),
        ("Teams 손 들기", "THand", "keys", "ctrl+shift+k"),
        ("Google Meet 마이크", "MMic", "keys", "ctrl+d"),
        ("Google Meet 카메라", "MCam", "keys", "ctrl+e"),
        ("Discord 마이크", "DMic", "keys", "ctrl+shift+m"),
        ("Discord 헤드셋", "DDeafen", "keys", "ctrl+shift+d"),
    ]),
    ("VS Code", [
        ("명령 팔레트", "Command", "keys", "ctrl+shift+p"),
        ("파일 빠르게 열기", "GoFile", "keys", "ctrl+p"),
        ("줄 주석", "Comment", "keys", "ctrl+slash"),
        ("터미널 열기/닫기", "Term", "keys", "ctrl+backquote"),
        ("사이드바 열기/닫기", "Sidebar", "keys", "ctrl+b"),
        ("정의로 이동", "GoDef", "keys", "f12"),
        ("디버그 시작", "Debug", "keys", "f5"),
        ("문서 서식", "Format", "keys", "shift+alt+f"),
    ]),
    ("프로그램 실행", [
        ("메모장", "Notepad", "run", "notepad.exe"),
        ("계산기", "Calc", "run", "calc.exe"),
        ("파일 탐색기", "Explore", "run", "explorer.exe"),
        ("터미널", "Term", "run", "wt.exe"),
        ("명령 프롬프트", "CMD", "run", "cmd.exe"),
        ("웹 브라우저 (Google)", "Web", "run", "https://www.google.com"),
        ("YouTube", "YouTube", "run", "https://www.youtube.com"),
        ("그림판", "Paint", "run", "mspaint.exe"),
        ("캡처 도구", "Snip", "run", "ms-screenclip:"),
        ("Windows 설정", "Setting", "run", "ms-settings:"),
        ("소리 설정", "Sound", "run", "ms-settings:sound"),
        ("Steam", "Steam", "run", "steam://open/main"),
        ("Spotify", "Spotify", "run", "spotify:"),
    ]),
    ("기타", [
        ("동작 없음 (비우기)", "", "none", ""),
    ]),
]


def preset_input(label: str, type_: str, value: str) -> dict:
    return {"label": label, "action": {"type": type_, "value": value}}


def _chevron(down: bool) -> QIcon:
    """분류 머리글의 접기/펴기 화살표."""
    k = 4
    pm = QPixmap(12 * k, 12 * k)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor("#9CA3AF"), 1.6 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    pts = [(3, 4.5), (6, 7.5), (9, 4.5)] if down else [(4.5, 3), (7.5, 6), (4.5, 9)]
    p.drawPolyline(QPolygonF([QPointF(x * k, y * k) for x, y in pts]))
    p.end()
    pm.setDevicePixelRatio(k)
    return QIcon(pm)


def _short_detail(t: str, v: str) -> str:
    """목록 오른쪽 열에 보여 줄 짧은 요약."""
    if t == "keys":
        return v
    if t == "media":
        return "미디어"
    if t == "run":
        if v.startswith("steam://"):
            return "Steam"
        if v.startswith("com.epicgames"):
            return "Epic"
        if "://" in v:
            return "웹"
        return v.split(":")[0] if v.endswith(":") or v.startswith("ms-") else v.split("\\")[-1]
    return ""


def _drag_chip(text: str) -> QPixmap:
    f = QFont("Segoe UI")
    f.setFamilies(["Segoe UI", "Malgun Gothic"])
    f.setPixelSize(12)
    f.setWeight(QFont.DemiBold)
    w = QFontMetrics(f).horizontalAdvance(text) + 28
    pm = QPixmap(w * 2, 28 * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(0, 194, 224, 200), 1))
    p.setBrush(QColor("#16191F"))
    p.drawRoundedRect(0.5, 0.5, w - 1, 27, 8, 8)
    p.setBrush(QColor("#22D3EE"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(12, 14), 3, 3)
    p.setFont(f)
    p.setPen(QColor("#F2F4F7"))
    p.drawText(22, 0, w - 22, 28, Qt.AlignVCenter, text)
    p.end()
    return pm


class _Tree(QTreeWidget):
    """항목을 끌면 동작 JSON을 MIME으로 실어 보낸다."""

    def startDrag(self, actions) -> None:
        item = self.currentItem()
        data = item.data(0, Qt.UserRole) if item else None
        if not data:
            return
        mime = QMimeData()
        mime.setData(MIME, json.dumps(data).encode("utf-8"))
        mime.setText(item.text(0))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(_drag_chip(item.text(0)))  # 드래그 고스트: 칩 모양
        drag.exec(Qt.CopyAction)


class LibraryPanel(QFrame):
    assign_requested = Signal(dict)  # {"label", "action"} -> 현재 선택한 키에 할당

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("libraryPanel")
        self.setFixedWidth(272)

        eyebrow = QLabel("ACTIONS")
        eyebrow.setProperty("role", "eyebrow")
        title = QLabel("동작 라이브러리")
        title.setProperty("role", "card-title")
        self.search = QLineEdit()
        self.search.setPlaceholderText("검색 (예: 복사, 볼륨, win+l)")
        self.search.setClearButtonEnabled(True)
        self.search.setFocusPolicy(Qt.ClickFocus)  # 창을 열 때 검색창이 먼저 포커스를 받지 않게
        self.search.textChanged.connect(self._filter)

        self.tree = _Tree()
        self.tree.setObjectName("libraryTree")
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(False)
        self.tree.setIndentation(8)
        self.tree.setColumnCount(2)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.header().resizeSection(1, 88)  # 이름이 우선 보이게 단축키 열은 고정 폭
        self.tree.setTextElideMode(Qt.ElideRight)
        self.tree.setViewportMargins(0, 0, 4, 0)
        self.tree.setDragEnabled(True)
        self.tree.setDragDropMode(QAbstractItemView.DragOnly)
        self.tree.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tree.setExpandsOnDoubleClick(False)
        self.tree.itemDoubleClicked.connect(self._double_clicked)
        self.tree.itemClicked.connect(self._clicked)
        self.tree.currentItemChanged.connect(lambda *_: self._update_btn())
        self.tree.setIconSize(QSize(12, 12))
        self._mono = QFont("Cascadia Mono")
        self._mono.setFamilies(["Cascadia Mono", "Consolas", "Malgun Gothic"])
        self._mono.setPixelSize(11)
        self._icons = {True: _chevron(True), False: _chevron(False)}
        self.tree.itemExpanded.connect(lambda it: it.setIcon(0, self._icons[True]))
        self.tree.itemCollapsed.connect(lambda it: it.setIcon(0, self._icons[False]))
        found = games.installed_games()
        cats = list(PRESETS)
        cats.insert(len(cats) - 1, ("설치된 게임", [(t, lb, "run", u) for t, lb, u in found]))
        # 맨 위: 사용자가 만든 매크로 (set_macros로 채움)
        self.macro_head = QTreeWidgetItem(["매크로", "0"])
        self._style_head(self.macro_head)
        self.tree.addTopLevelItem(self.macro_head)
        for cat, items in cats:
            head = QTreeWidgetItem([cat, str(len(items))])
            head.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            head.setForeground(1, QColor("#666D7A"))
            head.setIcon(0, self._icons[False])
            head.setFlags(Qt.ItemIsEnabled)
            head.setData(0, Qt.UserRole + 1, "category")
            f = head.font(0)
            f.setPixelSize(11)
            f.setBold(True)
            head.setFont(0, f)
            head.setForeground(0, QColor("#666D7A"))
            head.setSizeHint(0, QSize(0, 30))
            self.tree.addTopLevelItem(head)
            for name, label, t, v in items:
                detail = {"keys": v, "media": "미디어 키", "run": v, "none": ""}.get(t, v)
                it = QTreeWidgetItem(head, [name, _short_detail(t, v)])
                it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
                it.setForeground(1, QColor("#666D7A"))
                it.setFont(1, self._mono)
                it.setToolTip(0, f"{name}  ·  {detail}  ·  화면 이름 {label or '-'}" if detail else name)
                it.setData(0, Qt.UserRole, preset_input(label, t, v))
                it.setData(0, Qt.UserRole + 2, f"{name} {label} {v}".lower())
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
        # 처음엔 모두 접어 분류 전체가 한눈에 보이게

        self.assign_btn = QPushButton("선택한 키에 할당")
        self.assign_btn.setProperty("variant", "secondary")
        self.assign_btn.setCursor(Qt.PointingHandCursor)
        self.assign_btn.clicked.connect(self._assign_current)
        hint = QLabel("키로 끌어다 놓거나 더블클릭하면 할당됩니다.")
        hint.setProperty("role", "muted")
        hint.setWordWrap(True)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 22, 10, 16)  # 오른쪽을 좁혀 스크롤바가 패널 가장자리로
        lay.setSpacing(10)
        lay.addWidget(eyebrow)
        lay.addSpacing(-8)
        lay.addWidget(title)
        lay.addWidget(self.search)
        lay.addWidget(self.tree, 1)
        lay.addWidget(hint)
        row = QHBoxLayout()
        row.addWidget(self.assign_btn, 1)
        lay.addLayout(row)
        self._update_btn()

    def _style_head(self, head: QTreeWidgetItem) -> None:
        head.setIcon(0, self._icons[False])
        head.setFlags(Qt.ItemIsEnabled)
        head.setData(0, Qt.UserRole + 1, "category")
        f = head.font(0)
        f.setPixelSize(11)
        f.setBold(True)
        head.setFont(0, f)
        head.setForeground(0, QColor("#666D7A"))
        head.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
        head.setForeground(1, QColor("#666D7A"))
        head.setSizeHint(0, QSize(0, 30))

    def set_macros(self, macros: list[dict]) -> None:
        """매크로 분류를 다시 채운다 (펼침 상태 유지)."""
        head = self.macro_head
        head.takeChildren()
        for m in macros:
            it = QTreeWidgetItem(head, [m["name"], f"{len(m['steps'])}단계"])
            it.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter)
            it.setForeground(1, QColor("#666D7A"))
            it.setFont(1, self._mono)
            it.setToolTip(0, f"{m['name']}  ·  {len(m['steps'])}단계  ·  화면 이름 {m.get('label') or '-'}")
            it.setData(0, Qt.UserRole, preset_input(m.get("label", ""), "macro", m["id"]))
            it.setData(0, Qt.UserRole + 2, f"매크로 {m['name']} {m.get('label', '')}".lower())
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled)
        if not macros:
            hint = QTreeWidgetItem(head, ["상단 [매크로] 탭에서 만들 수 있습니다"])
            hint.setFlags(Qt.ItemIsEnabled)
            hint.setForeground(0, QColor("#666D7A"))
            hint.setData(0, Qt.UserRole + 2, "매크로")
        head.setText(1, str(len(macros)))
        self._filter(self.search.text())

    def set_target(self, name: str) -> None:
        self.assign_btn.setText(f"{name}에 할당")

    def _update_btn(self) -> None:
        it = self.tree.currentItem()
        self.assign_btn.setEnabled(bool(it and it.data(0, Qt.UserRole)))

    def _clicked(self, item: QTreeWidgetItem) -> None:
        if item.data(0, Qt.UserRole + 1) == "category":  # 분류 머리글 클릭 = 접기/펴기
            item.setExpanded(not item.isExpanded())

    def _double_clicked(self, item: QTreeWidgetItem) -> None:
        data = item.data(0, Qt.UserRole)
        if data:
            self.assign_requested.emit(data)

    def _assign_current(self) -> None:
        it = self.tree.currentItem()
        if it and it.data(0, Qt.UserRole):
            self.assign_requested.emit(it.data(0, Qt.UserRole))

    def _filter(self, text: str) -> None:
        q = text.strip().lower()
        for i in range(self.tree.topLevelItemCount()):
            head = self.tree.topLevelItem(i)
            shown = 0
            for j in range(head.childCount()):
                ch = head.child(j)
                hit = not q or q in ch.data(0, Qt.UserRole + 2)
                ch.setHidden(not hit)
                shown += hit
            head.setHidden(shown == 0)
            if q:
                head.setExpanded(True)
