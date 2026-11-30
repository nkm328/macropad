// TFT 진단용 펌웨어 (pio run -e tfttest). Adafruit ST7735 라이브러리로 화면만 테스트한다.
// 화면이 나오면 배선은 정상이고 TFT_eSPI 설정 문제, 여전히 흰 화면이면 배선/모듈 문제.
#include <Adafruit_GFX.h>
#include <Adafruit_ST7735.h>
#include <SPI.h>

constexpr int PIN_CS = 5, PIN_DC = 16, PIN_RST = 17, PIN_MOSI = 23, PIN_SCLK = 18;

Adafruit_ST7735 tft(PIN_CS, PIN_DC, PIN_MOSI, PIN_SCLK, PIN_RST);  // 소프트웨어 SPI (가장 단순한 경로)

void setup() {
  Serial.begin(115200);
  Serial.println("TFT test boot");
  tft.initR(INITR_BLACKTAB);
  Serial.println("initR done");
  tft.setRotation(1);
}

void loop() {
  const uint16_t colors[] = {ST77XX_RED, ST77XX_GREEN, ST77XX_BLUE, ST77XX_BLACK};
  const char *names[] = {"RED", "GREEN", "BLUE", "BLACK"};
  for (int i = 0; i < 4; i++) {
    tft.fillScreen(colors[i]);
    tft.setCursor(10, 10);
    tft.setTextColor(ST77XX_WHITE);
    tft.setTextSize(2);
    tft.print(names[i]);
    Serial.printf("fill %s\n", names[i]);
    delay(1500);
  }
}
