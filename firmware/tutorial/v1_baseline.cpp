/*
 * 赛博鱼缸 DIY 最小固件（自己写固件路线）
 * ------------------------------------------------------------------
 * 硬件：ESP32-C3 SuperMini + 1.54 寸 240x240 ST7789 (8 针 SPI) + 25.4mm 分光棱镜
 * 思路：整屏帧缓冲（240x240x2 = 115200 B 放在内部 SRAM）→ 每帧先在内存里画好
 *       → 一次性推给 ST7789。纯黑背景 + 棱镜外圈强制涂黑是悬浮感的关键。
 * 依赖：仅 Arduino 核心自带的 SPI，无第三方库。
 *
 * 编译：PlatformIO（pio run）或 Arduino IDE（开发板选 ESP32C3 Dev Module，
 *       USB CDC On Boot = Enabled，Flash Size = 4MB）。
 */

#include <Arduino.h>
#include <SPI.h>
#include <math.h>
#include <string.h>

// ============================ 用户可调参数 ============================
// --- 屏幕接线（按外壳/实际杜邦线连接修改）---
#define TFT_SCK    4
#define TFT_MOSI   6
#define TFT_CS     7
#define TFT_DC     5
#define TFT_RST    10
#define TFT_BLK    3      // 背光，高电平点亮；不接 GPIO 可直接接 3V3

#define TFT_W 240
#define TFT_H 240

#define TFT_SPI_HZ    40000000UL  // 花屏/闪屏降到 27000000 或 20000000
#define TFT_INVERT    1           // 颜色像底片（发白/反色）就改 0
#define TFT_Y_OFFSET  0           // 画面上下错位、边缘残影可试 80
#define SW_ROT        1           // 软件旋转 0/1/2/3，按屏幕+棱镜实际摆向改
#define BORDER_PX     10          // 棱镜外圈强制黑边(px)，0 = 不遮
#define FPS_TARGET    30

// ============================ 基础工具 ============================
static inline constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}
static inline uint16_t swap16(uint16_t c) {
  return (uint16_t)((c << 8) | (c >> 8));
}

// 整屏帧缓冲：存的是字节序已交换好的 RGB565（大端），推屏时直接连续发送
static uint16_t fb[TFT_W * TFT_H];

// 逻辑坐标 (x,y) -> 物理像素写入（帧缓冲里永远是物理朝向）
static inline void plot(int x, int y, uint16_t color) {
  if ((unsigned)x >= (unsigned)TFT_W || (unsigned)y >= (unsigned)TFT_H) return;
  int px, py;
#if SW_ROT == 0
  px = x; py = y;
#elif SW_ROT == 1
  px = TFT_H - 1 - y; py = x;
#elif SW_ROT == 2
  px = TFT_W - 1 - x; py = TFT_H - 1 - y;
#else
  px = y; py = TFT_W - 1 - x;
#endif
  fb[py * TFT_W + px] = swap16(color);
}

static void fillCircle(int cx, int cy, int r, uint16_t c) {
  if (r <= 0) return;
  for (int dy = -r; dy <= r; dy++) {
    int dx = (int)sqrtf((float)(r * r - dy * dy));
    for (int x = -dx; x <= dx; x++) plot(cx + x, cy + dy, c);
  }
}

static void fillTriangle(int x0, int y0, int x1, int y1, int x2, int y2, uint16_t c) {
  int minx = min(x0, min(x1, x2)), maxx = max(x0, max(x1, x2));
  int miny = min(y0, min(y1, y2)), maxy = max(y0, max(y1, y2));
  int area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
  if (area == 0) return;
  for (int y = miny; y <= maxy; y++) {
    for (int x = minx; x <= maxx; x++) {
      int w0 = (x1 - x0) * (y - y0) - (x - x0) * (y1 - y0);
      int w1 = (x2 - x1) * (y - y1) - (x - x1) * (y2 - y1);
      int w2 = (x0 - x2) * (y - y2) - (x - x2) * (y0 - y2);
      bool in = (area > 0) ? (w0 >= 0 && w1 >= 0 && w2 >= 0)
                           : (w0 <= 0 && w1 <= 0 && w2 <= 0);
      if (in) plot(x, y, c);
    }
  }
}

// ============================ ST7789 驱动 ============================
static void writeCmd(uint8_t cmd) {
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, LOW);   // DC=0: 命令
  SPI.transfer(cmd);
  digitalWrite(TFT_CS, HIGH);
}

static void writeData(const uint8_t *data, uint32_t len) {
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, HIGH);  // DC=1: 数据
  while (len) {
    uint32_t n = len > 4096 ? 4096 : len;
    SPI.writeBytes(data, n);
    data += n;
    len -= n;
  }
  digitalWrite(TFT_CS, HIGH);
}

static void writeData8(uint8_t d) { writeData(&d, 1); }

static void tftInit() {
  pinMode(TFT_CS, OUTPUT);  digitalWrite(TFT_CS, HIGH);
  pinMode(TFT_DC, OUTPUT);  digitalWrite(TFT_DC, HIGH);
  pinMode(TFT_RST, OUTPUT); digitalWrite(TFT_RST, HIGH);
  pinMode(TFT_BLK, OUTPUT); digitalWrite(TFT_BLK, LOW);

  SPI.begin(TFT_SCK, -1, TFT_MOSI, -1);
  SPI.beginTransaction(SPISettings(TFT_SPI_HZ, MSBFIRST, SPI_MODE0));

  // 硬件复位
  digitalWrite(TFT_RST, HIGH); delay(20);
  digitalWrite(TFT_RST, LOW);  delay(20);
  digitalWrite(TFT_RST, HIGH); delay(150);

  writeCmd(0x01); delay(150);   // SWRESET
  writeCmd(0x11); delay(120);   // SLPOUT
  writeCmd(0x36); writeData8(0x00);  // MADCTL: 不旋转，旋转交给 SW_ROT
  writeCmd(0x3A); writeData8(0x55);  // COLMOD: RGB565

  writeCmd(0xB2); { uint8_t d[] = {0x0C, 0x0C, 0x00, 0x33, 0x33}; writeData(d, 5); }
  writeCmd(0xB7); writeData8(0x35);
  writeCmd(0xBB); writeData8(0x19);
  writeCmd(0xC0); writeData8(0x2C);
  writeCmd(0xC2); writeData8(0x01);
  writeCmd(0xC3); writeData8(0x12);
  writeCmd(0xC4); writeData8(0x20);
  writeCmd(0xC6); writeData8(0x0F);
  writeCmd(0xD0); { uint8_t d[] = {0xA4, 0xA1}; writeData(d, 2); }
  writeCmd(0xE0); { uint8_t d[] = {0xD0, 0x04, 0x0D, 0x11, 0x13, 0x2B,
                                   0x3F, 0x54, 0x4C, 0x18, 0x0D, 0x0B, 0x1F, 0x23};
                    writeData(d, 14); }
  writeCmd(0xE1); { uint8_t d[] = {0xD0, 0x04, 0x0C, 0x11, 0x13, 0x2C,
                                   0x3F, 0x44, 0x51, 0x2F, 0x1F, 0x1F, 0x20, 0x23};
                    writeData(d, 14); }
#if TFT_INVERT
  writeCmd(0x21);               // INVON
#else
  writeCmd(0x20);               // INVOFF
#endif
  writeCmd(0x13); delay(10);    // NORON
  writeCmd(0x29); delay(20);    // DISPON

  // 全屏写入窗口（一次设好，每帧只发 RAMWR + 数据）
  uint16_t y0 = TFT_Y_OFFSET, y1 = TFT_Y_OFFSET + TFT_H - 1;
  writeCmd(0x2A);
  uint8_t ca[] = {0, 0, (uint8_t)((TFT_W - 1) >> 8), (uint8_t)(TFT_W - 1)};
  writeData(ca, 4);
  writeCmd(0x2B);
  uint8_t ra[] = {(uint8_t)(y0 >> 8), (uint8_t)y0, (uint8_t)(y1 >> 8), (uint8_t)y1};
  writeData(ra, 4);

  digitalWrite(TFT_BLK, HIGH);  // 背光打开
}

static void pushFrame() {
  writeCmd(0x2C);               // RAMWR
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, HIGH);
  const uint8_t *p = (const uint8_t *)fb;
  uint32_t left = sizeof(fb);
  while (left) {
    uint32_t n = left > 8192 ? 8192 : left;
    SPI.writeBytes(p, n);
    p += n;
    left -= n;
  }
  digitalWrite(TFT_CS, HIGH);
}

// ============================ 画面内容 ============================
struct Fish {
  float x, baseY;
  float dir;          // +1 向右，-1 向左
  float speed;        // px/s
  float size;         // 1.0 ≈ 体长 24px
  float phase;
  float bobAmp;
  uint16_t body, belly, fin, tail;
};

static Fish fishes[] = {
  //           x   baseY  dir speed size  phase bob  body              belly             fin               tail
  {  60, 120,  1, 18, 1.15f, 0.0f, 8, rgb(255,120, 40), rgb(255,215,160), rgb(255, 90, 20), rgb(255,140, 60) },
  { 150,  80, -1, 14, 0.85f, 1.7f, 6, rgb( 60,170,255), rgb(185,230,255), rgb( 40,120,240), rgb( 80,190,255) },
  { 200, 150, -1, 22, 1.00f, 3.1f, 7, rgb(255,220, 60), rgb(255,245,185), rgb(255,170, 40), rgb(255,200, 80) },
  { 110, 100,  1, 12, 0.70f, 4.4f, 5, rgb(200,120,255), rgb(235,205,255), rgb(160, 80,240), rgb(215,140,255) },
};
static const int FISH_COUNT = sizeof(fishes) / sizeof(fishes[0]);

static void drawFish(const Fish &f, float t) {
  const float s = f.size;
  const float L = 12.0f * s, H = 6.0f * s;
  const float cx = f.x;
  const float cy = f.baseY + sinf(t * 1.8f + f.phase) * f.bobAmp;
  const float wag = sinf(t * 9.0f + f.phase) * H * 0.55f;

  // 尾巴（先画，位于身体后面）
  int rootX = (int)(cx - f.dir * L * 0.85f);
  int rootTopY = (int)(cy - H * 0.45f);
  int rootBotY = (int)(cy + H * 0.45f);
  int tipX = (int)(cx - f.dir * L * 1.75f);
  int tipY = (int)(cy + wag);
  fillTriangle(rootX, rootTopY, rootX, rootBotY, tipX, tipY, f.tail);

  // 背鳍
  int fx0 = (int)(cx - f.dir * L * 0.25f);
  int fx1 = (int)(cx + f.dir * L * 0.30f);
  fillTriangle(fx0, (int)(cy - H * 0.85f), fx1, (int)(cy - H * 0.85f),
               (int)(cx - f.dir * L * 0.02f), (int)(cy - H * 1.75f), f.fin);

  // 身体椭圆（上背 + 浅色肚皮）
  for (int dy = -(int)H; dy <= (int)H; dy++) {
    float k = 1.0f - (float)(dy * dy) / (H * H);
    if (k <= 0) continue;
    int half = (int)(L * sqrtf(k));
    for (int dx = -half; dx <= half; dx++) {
      uint16_t col = (dy > (int)(H * 0.25f)) ? f.belly : f.body;
      plot((int)(cx + f.dir * dx), (int)(cy + dy), col);
    }
  }

  // 眼睛
  float eyeX = cx + f.dir * L * 0.55f;
  float eyeY = cy - H * 0.22f;
  int eyeR = max(1, (int)(1.4f * s));
  fillCircle((int)eyeX, (int)eyeY, eyeR, rgb(245, 250, 255));
  fillCircle((int)(eyeX + f.dir * 0.6f * s), (int)eyeY, max(1, eyeR - 1), rgb(10, 10, 20));
}

struct Bubble { float x, y, r, speed, phase; };
static Bubble bubbles[10];

static void initBubbles() {
  for (int i = 0; i < 10; i++) {
    bubbles[i].x = 24 + random(0, TFT_W - 48);
    bubbles[i].y = random(20, TFT_H - 20);
    bubbles[i].r = 1 + random(0, 3);
    bubbles[i].speed = 6 + random(0, 14);
    bubbles[i].phase = random(0, 628) / 100.0f;
  }
}

static void drawBubbles(float t, float dt) {
  for (int i = 0; i < 10; i++) {
    Bubble &b = bubbles[i];
    b.y -= b.speed * dt;
    if (b.y < -6) {
      b.y = TFT_H - 16 - random(0, 10);
      b.x = 24 + random(0, TFT_W - 48);
    }
    int bx = (int)(b.x + sinf(t * 2.2f + b.phase) * 3.0f);
    int by = (int)b.y;
    int r = (int)b.r;
    int steps = max(12, r * 8);
    for (int k = 0; k < steps; k++) {
      float a = k * 2.0f * PI / steps;
      plot(bx + (int)(cosf(a) * r), by + (int)(sinf(a) * r), rgb(110, 200, 230));
    }
    plot(bx - max(1, r / 3), by - max(1, r / 2), rgb(215, 245, 255));
  }
}

// 底部两侧的水草（颜色压暗，避免抢鱼的对比度）
static void drawSeaweed(float t) {
  static const int xs[] = { 46, 60, 76, 166, 181 };
  static const int hs[] = { 34, 52, 28, 44, 58 };
  for (int i = 0; i < 5; i++) {
    for (int k = 0; k < hs[i]; k++) {
      int y = TFT_H - 11 - k;
      float sway = sinf(t * 1.3f + k * 0.12f + i) * (k * 0.10f);
      int x = xs[i] + (int)sway;
      uint16_t c = (i & 1) ? rgb(0, 70, 55) : rgb(0, 92, 70);
      plot(x, y, c);
      plot(x + 1, y, c);
    }
  }
}

// 棱镜只能盖住屏幕中间的 25.4mm，外圈 10px 的光不经过棱镜会直接漏进眼睛
static void maskBorder() {
#if BORDER_PX > 0
  for (int y = 0; y < TFT_H; y++) {
    if (y < BORDER_PX || y >= TFT_H - BORDER_PX) {
      memset(&fb[y * TFT_W], 0, TFT_W * sizeof(uint16_t));
    } else {
      memset(&fb[y * TFT_W], 0, BORDER_PX * sizeof(uint16_t));
      memset(&fb[y * TFT_W + (TFT_W - BORDER_PX)], 0, BORDER_PX * sizeof(uint16_t));
    }
  }
#endif
}

// ============================ 主程序 ============================
void setup() {
  Serial.begin(115200);
  randomSeed(micros());
  tftInit();
  initBubbles();
  Serial.println("cyber aquarium ready");
}

void loop() {
  const uint32_t frameStart = millis();
  static uint32_t prevMs = 0;
  float dt = (frameStart - prevMs) / 1000.0f;
  prevMs = frameStart;
  if (dt > 0.05f) dt = 0.05f;          // 首帧 / 卡顿保护
  const float t = frameStart / 1000.0f;

  memset(fb, 0, sizeof(fb));           // 纯黑海底
  drawSeaweed(t);
  drawBubbles(t, dt);

  for (int i = 0; i < FISH_COUNT; i++) {
    Fish &f = fishes[i];
    f.x += f.dir * f.speed * dt;
    const float m = 34.0f * f.size;
    if (f.dir > 0 && f.x - m > TFT_W) {      // 游出右边 → 从左边回来
      f.x = -m;
      f.baseY = 55 + random(0, 105);
    }
    if (f.dir < 0 && f.x + m < 0) {          // 游出左边 → 从右边回来
      f.x = TFT_W + m;
      f.baseY = 55 + random(0, 105);
    }
    drawFish(f, t);
  }

  maskBorder();
  pushFrame();

  uint32_t spent = millis() - frameStart;
  const uint32_t budget = 1000 / FPS_TARGET;
  if (spent < budget) delay(budget - spent);
}