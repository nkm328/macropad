#pragma once
#include "keymap.h"

// BLE 미연결 시 USB 시리얼로 동작을 보낸다. PC의 pc/serial_bridge.py가 받아 키 입력으로 바꾼다.
//
// 프로토콜 (한 줄에 하나, '@'로 시작하지 않는 줄은 디버그 로그):
//   @KEY ctrl+shift+c     수식키 + 키 (키 이름: a~z, 0~9, f1~f24, enter, esc, tab, ...)
//   @MEDIA vol_up         미디어 키 (next, prev, stop, play_pause, mute, vol_up, vol_down)
//   @TEXT 문자열           텍스트 입력
void serialSendAction(const Action &a);
