#Requires AutoHotkey v2.0
#SingleInstance Force
; Macropad PC 쪽 키 매핑 (AutoHotkey v2)
; 매크로 패드는 F13~F21을 보낸다. 아래 동작을 고치고 저장하면 스크립트가 자동으로 다시 로드된다.
;
;   KEY1 = F13   KEY2 = F14   KEY3 = F15
;   KEY4 = F16   KEY5 = F17   KEY6 = F18
;   엔코더 시계 방향 = F19, 반시계 방향 = F20, 누르기 = F21
;
; 줄 끝의 "@label 이름"은 매크로 패드 화면에 표시되는 키 이름이다 (serial_bridge.py가 전송).
;   영문/숫자/기호만, 7자 이내 (화면 글꼴에 한글 없음)
;
; 키 표기: ^ = Ctrl, + = Shift, ! = Alt, # = Win
; 문서: https://www.autohotkey.com/docs/v2/

F13::Send "^c"                 ; 복사          @label Copy
F14::Send "^v"                 ; 붙여넣기      @label Paste
F15::Send "^z"                 ; 실행 취소     @label Undo
F16::Send "{Media_Prev}"       ; 이전 곡       @label Prev
F17::Send "{Media_Play_Pause}" ; 재생/일시정지 @label Play
F18::Send "{Media_Next}"       ; 다음 곡       @label Next

F19::Send "{Volume_Up}"        ; 볼륨 업       @label Vol+
F20::Send "{Volume_Down}"      ; 볼륨 다운     @label Vol-
F21::Send "{Volume_Mute}"      ; 음소거        @label Mute

; 예시
; F13::Run "notepad.exe"                       ; 프로그램 실행  @label Note
; F14::Run "https://github.com"                ; 웹페이지 열기  @label GitHub
; F15::Send "안녕하세요{Enter}"                 ; 텍스트 입력
; #HotIf WinActive("ahk_exe Code.exe")         ; 특정 프로그램에서만 다르게 동작
; F13::Send "^+p"
; #HotIf

; 저장하면 자동 리로드
SetTimer CheckReload, 1000
CheckReload() {
    static last := FileGetTime(A_ScriptFullPath)
    now := FileGetTime(A_ScriptFullPath)
    if (now != last)
        Reload
}
