/*
 * 赛博鱼缸固件 v2 —— 素材驱动的分层水族箱
 * ------------------------------------------------------------------
 * 硬件：ESP32-C3 SuperMini + 1.54 寸 240x240 ST7789 (8针 SPI) + 25.4mm 分光棱镜
 * 依赖：只有 Arduino 核心自带的 SPI 和 src/assets.h（由 tools/make_assets.py 生成）
 *
 * 每一帧的绘制顺序（后画的盖在前面的上面）：
 *   1. 静态背景图 SPR_BG   —— 深海渐变 + 光柱 + 礁石 + 水草（存在 Flash）
 *   2. 水母 SPR_JELLY      —— 远景发光生物，缓慢漂浮
 *   3. 气泡                —— 程序画的小圆圈
 *   4. 像素鱼 SPR_FISH0..3 —— 4 帧游动动画，朝左游自动水平翻转
 *   5. 浮游微粒            —— 闪烁的微光点，增加“水里有东西”的感觉
 *   6. 遮黑边 maskBorder   —— 棱镜外圈强制涂黑，防止漏光
 *
 * 互动：按一下开发板上的 BOOT 键(GPIO9) → 鱼群受惊加速乱窜 1.5 秒。
 * 改画面：调下面【场景参数】区即可；想换美术就改 PNG 再跑 make_assets.py --from-png。
 */

#include <Arduino.h>
#include <SPI.h>
#include <math.h>
#include <string.h>
#include "assets.h"

// ==================== 1. 用户参数区 ====================
// --- 屏幕接线（按你实际杜邦线连接修改）---
#define TFT_SCK    4
#define TFT_MOSI   6
#define TFT_CS     7
#define TFT_DC     5
#define TFT_RST    10
#define TFT_BLK    3

#define TFT_W 240
#define TFT_H 240

#define TFT_SPI_HZ    40000000UL  // 花屏/闪屏降到 27000000
#define TFT_INVERT    1           // 颜色像底片改 0
#define TFT_Y_OFFSET  0           // 画面纵向错位/残影试 80
#define SW_ROT        1           // 画面方向 0/1/2/3（软件旋转，背景也会跟着转）
#define BORDER_PX     10          // 棱镜外圈遮黑宽度(px)，0 = 不遮
#define FPS_TARGET    30

#define BTN_BOOT      9           // ESP32-C3 SuperMini 板载 BOOT 键（按下为低电平）

// --- 场景参数（想改画面丰富度，优先玩这里）---
#define FISH_BRIGHTNESS   100     // 预留参数：整体鱼亮度调节说明见 README（当前各鱼用自身 brightPct）
#define JELLY_BRIGHTNESS   85     // 水母亮度(%)，作为远景稍微压暗更有纵深
#define ENABLE_JELLY        1     // 0 = 不画水母
#define ENABLE_BUBBLES      1     // 0 = 不画气泡
#define ENABLE_DUST         1     // 0 = 不画浮游微粒
#define ENABLE_LIGHT_DIM    0     // 1 = 打开「外圈渐暗」特效（更像只有一束光）

// ==================== 2. ST7789 底层驱动 ====================
static uint16_t fb[TFT_W * TFT_H];   // 帧缓冲，存大端 RGB565（115.2KB SRAM）

static inline uint16_t swap16(uint16_t c) { return (uint16_t)((c << 8) | (c >> 8)); }
static inline constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}
static inline uint16_t toBE(uint16_t native565) { return swap16(native565); }

// 逻辑坐标 -> 物理坐标写入（SW_ROT 在这里统一处理，其他函数只管逻辑坐标）
static inline void putPixel(int x, int y, uint16_t beColor) {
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
  fb[py * TFT_W + px] = beColor;
}

// 画一个实心小圆（画气泡用）
static void fillCircle(int cx, int cy, int r, uint16_t colorBE) {
  for (int dy = -r; dy <= r; dy++)
    for (int dx = -r; dx <= r; dx++)
      if (dx * dx + dy * dy <= r * r + r / 2) putPixel(cx + dx, cy + dy, colorBE);
}

static void writeCmd(uint8_t cmd) {
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, LOW);
  SPI.transfer(cmd);
  digitalWrite(TFT_CS, HIGH);
}
static void writeData(const uint8_t *data, uint32_t len) {
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, HIGH);
  while (len) {
    uint32_t n = len > 4096 ? 4096 : len;
    SPI.writeBytes(data, n);
    data += n; len -= n;
  }
  digitalWrite(TFT_CS, HIGH);
}
static void writeData8(uint8_t d) { writeData(&d, 1); }

static void tftInit() {
  pinMode(TFT_CS, OUTPUT);  digitalWrite(TFT_CS, HIGH);
  pinMode(TFT_DC, OUTPUT);  digitalWrite(TFT_DC, HIGH);
  pinMode(TFT_RST, OUTPUT); digitalWrite(TFT_RST, HIGH);
  pinMode(TFT_BLK, OUTPUT); digitalWrite(TFT_BLK, LOW);
  pinMode(BTN_BOOT, INPUT_PULLUP);

  SPI.begin(TFT_SCK, -1, TFT_MOSI, -1);
  SPI.beginTransaction(SPISettings(TFT_SPI_HZ, MSBFIRST, SPI_MODE0));

  digitalWrite(TFT_RST, HIGH); delay(20);
  digitalWrite(TFT_RST, LOW);  delay(20);
  digitalWrite(TFT_RST, HIGH); delay(150);

  writeCmd(0x01); delay(150);
  writeCmd(0x11); delay(120);
  writeCmd(0x36); writeData8(0x00);
  writeCmd(0x3A); writeData8(0x55);
  writeCmd(0xB2); { uint8_t d[] = {0x0C, 0x0C, 0x00, 0x33, 0x33}; writeData(d, 5); }
  writeCmd(0xB7); writeData8(0x35);
  writeCmd(0xBB); writeData8(0x19);
  writeCmd(0xC0); writeData8(0x2C);
  writeCmd(0xC2); writeData8(0x01);
  writeCmd(0xC3); writeData8(0x12);
  writeCmd(0xC4); writeData8(0x20);
  writeCmd(0xC6); writeData8(0x0F);
  writeCmd(0xD0); { uint8_t d[] = {0xA4, 0xA1}; writeData(d, 2); }
  writeCmd(0xE0); { uint8_t d[] = {0xD0,0x04,0x0D,0x11,0x13,0x2B,0x3F,0x54,0x4C,0x18,0x0D,0x0B,0x1F,0x23}; writeData(d, 14); }
  writeCmd(0xE1); { uint8_t d[] = {0xD0,0x04,0x0C,0x11,0x13,0x2C,0x3F,0x44,0x51,0x2F,0x1F,0x1F,0x20,0x23}; writeData(d, 14); }
#if TFT_INVERT
  writeCmd(0x21);
#else
  writeCmd(0x20);
#endif
  writeCmd(0x13); delay(10);
  writeCmd(0x29); delay(20);

  uint16_t y0 = TFT_Y_OFFSET, y1 = TFT_Y_OFFSET + TFT_H - 1;
  writeCmd(0x2A);
  uint8_t ca[] = {0, 0, (uint8_t)((TFT_W - 1) >> 8), (uint8_t)(TFT_W - 1)};
  writeData(ca, 4);
  writeCmd(0x2B);
  uint8_t ra[] = {(uint8_t)(y0 >> 8), (uint8_t)y0, (uint8_t)(y1 >> 8), (uint8_t)y1};
  writeData(ra, 4);

  digitalWrite(TFT_BLK, HIGH);
}

static void pushFrame() {
  writeCmd(0x2C);
  digitalWrite(TFT_CS, LOW);
  digitalWrite(TFT_DC, HIGH);
  const uint8_t *p = (const uint8_t *)fb;
  uint32_t left = sizeof(fb);
  while (left) {
    uint32_t n = left > 8192 ? 8192 : left;
    SPI.writeBytes(p, n);
    p += n; left -= n;
  }
  digitalWrite(TFT_CS, HIGH);
}

// ==================== 3. 素材绘制函数 ====================

// 把 16 位 RGB565（非大端）按比例调暗/调亮，percent=100 不变，上限钳到满亮度
static inline uint16_t scale565(uint16_t c, uint8_t percent) {
  if (percent == 100) return c;
  uint32_t r = ((c >> 11) & 0x1F) * percent / 100; if (r > 31) r = 31;
  uint32_t g = ((c >> 5) & 0x3F) * percent / 100;  if (g > 63) g = 63;
  uint32_t b = (c & 0x1F) * percent / 100;         if (b > 31) b = 31;
  return (uint16_t)((r << 11) | (g << 5) | b);
}

// 精灵绘制：纯黑(0x0000)透明、支持左右翻转、超出屏幕自动裁剪
static void drawSprite(const uint16_t *spr, int w, int h, int ox, int oy,
                       bool flip, uint8_t brightPct = 100) {
  for (int sy = 0; sy < h; sy++) {
    int y = oy + sy;
    if ((unsigned)y >= (unsigned)TFT_H) continue;
    for (int sx = 0; sx < w; sx++) {
      uint16_t c = pgm_read_word(&spr[sy * w + sx]);   // 大端格式
      if (c == 0x0000) continue;                        // 纯黑 = 透明
      int x = flip ? (ox + (w - 1 - sx)) : (ox + sx);
      if (brightPct != 100) c = toBE(scale565(swap16(c), brightPct));
      putPixel(x, y, c);
    }
  }
}

static void drawBackground() {
  // 直接把 Flash 里的 240x240 背景映射到帧缓冲
  for (int y = 0; y < TFT_H; y++) {
    for (int x = 0; x < TFT_W; x++) {
      uint16_t c = pgm_read_word(&SPR_BG[y * TFT_W + x]);
#if SW_ROT == 0
      fb[y * TFT_W + x] = c;
#elif SW_ROT == 1
      fb[x * TFT_W + (TFT_H - 1 - y)] = c;
#elif SW_ROT == 2
      fb[(TFT_H - 1 - y) * TFT_W + (TFT_W - 1 - x)] = c;
#else
      fb[(TFT_W - 1 - x) * TFT_W + y] = c;
#endif
    }
  }
}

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

// ==================== 4. 场景对象（鱼群 / 水母 / 气泡 / 微粒） ====================
struct Fish {
  const uint16_t *const *frames;
  int w, h;
  float x, baseY, dir, speed, phase, bobAmp;
  uint8_t brightPct;
};

static Fish fishes[] = {
  // 小丑鱼 —— 主角，颜色最亮
  { SPR_FISH0, SPR_FISH0_W, SPR_FISH0_H,  60, 104,  1, 24, 0.0f, 6, FISH_BRIGHTNESS },
  // 霓虹蓝鱼 —— 稍快一点
  { SPR_FISH1, SPR_FISH1_W, SPR_FISH1_H, 170, 140, -1, 28, 1.7f, 7, FISH_BRIGHTNESS },
  // 黄金鱼 —— 游在中下层
  { SPR_FISH2, SPR_FISH2_W, SPR_FISH2_H, 110, 172,  1, 20, 3.1f, 5, FISH_BRIGHTNESS },
  // 紫鱼 —— 远景小鱼感（亮度略低）
  { SPR_FISH3, SPR_FISH3_W, SPR_FISH3_H,  40,  70, -1, 16, 4.4f, 5, 80 },
};
static const int FISH_COUNT = sizeof(fishes) / sizeof(fishes[0]);

struct Bubble { float x, y, speed; int r; };
static Bubble bubbles[16];

static void initBubbles() {
  for (int i = 0; i < 16; i++) {
    bubbles[i].x = 25 + random(0, TFT_W - 50);
    bubbles[i].y = random(10, TFT_H - 20);
    bubbles[i].speed = 10 + random(0, 20);
    bubbles[i].r = (i % 3 == 0) ? 2 : 1;
  }
}

static uint32_t startleUntil = 0;   // 受惊结束时间戳

static void updateAndDrawScene(float t, float dt) {
  bool startled = (int32_t)(startleUntil - millis()) > 0;

#if ENABLE_JELLY
  int jf = (int)(t * 1.6f) % 2;
  int jx = (int)(170 + 14 * sinf(t * 0.7f));
  int jy = (int)(26 + 9 * sinf(t * 1.3f));
  drawSprite(SPR_JELLY[jf], SPR_JELLY_W, SPR_JELLY_H, jx, jy, false, JELLY_BRIGHTNESS);
#endif

#if ENABLE_BUBBLES
  for (int i = 0; i < 16; i++) {
    Bubble &b = bubbles[i];
    b.y -= b.speed * (startled ? 2.2f : 1.0f) * dt;
    if (b.y < -4) {
      b.y = TFT_H - 20 - random(0, 10);
      b.x = 25 + random(0, TFT_W - 50);
    }
    int bx = (int)(b.x + sinf(t * 2.2f + i) * 3.0f);
    fillCircle(bx, (int)b.y, b.r, toBE(rgb(110, 215, 235)));
  }
#endif

  const int fishFrame = ((int)(t * 7.0f)) % 4;   // 动画帧率约 7fps，更像手绘
  for (int i = 0; i < FISH_COUNT; i++) {
    Fish &f = fishes[i];
    float spd = f.speed * (startled ? 3.0f : 1.0f);
    f.x += f.dir * spd * dt;

    float margin = f.w * 0.5f + 12.0f;
    if (f.dir > 0 && f.x - margin > TFT_W) {         // 游出右边 → 左边回来
      f.x = -margin;
      f.baseY = 42 + random(0, 150);
    } else if (f.dir < 0 && f.x + margin < 0) {      // 游出左边 → 右边回来
      f.x = TFT_W + margin;
      f.baseY = 42 + random(0, 150);
    }

    int ox = (int)(f.x - f.w * 0.5f);
    int oy = (int)(f.baseY + sinf(t * 1.8f + f.phase) * f.bobAmp - f.h * 0.5f);
    drawSprite(f.frames[fishFrame], f.w, f.h, ox, oy, f.dir < 0, f.brightPct);
  }

#if ENABLE_DUST
  uint16_t dustCol = toBE(rgb(28, 66, 76));
  for (int i = 0; i < 36; i++) {
    int dx = (i * 53) % 236 + 2;
    int dy = (int)(i * 29 + t * 7) % 224 + 8;
    if (sinf(t * 3.0f + i * 1.7f) > 0.55f) putPixel(dx, dy, dustCol);
  }
#endif
}

#if ENABLE_LIGHT_DIM
// 把屏幕四周再压暗一圈，让中心画面更聚焦（在帧缓冲物理坐标上做）
static void vignette() {
  for (int y = 0; y < TFT_H; y++) {
    for (int x = 0; x < TFT_W; x++) {
      int dx = x < TFT_W - 1 - x ? x : TFT_W - 1 - x;
      int dy = y < TFT_H - 1 - y ? y : TFT_H - 1 - y;
      int edge = dx < dy ? dx : dy;
      if (edge < 40) {
        uint8_t pct = 35 + edge * 65 / 40;
        fb[y * TFT_W + x] = toBE(scale565(swap16(fb[y * TFT_W + x]), pct));
      }
    }
  }
}
#endif

// ==================== 5. 主程序 ====================
void setup() {
  Serial.begin(115200);
  randomSeed((uint32_t)esp_random());
  tftInit();
  initBubbles();
  Serial.println("cyber aquarium v2 ready");
}

void loop() {
  uint32_t now = millis();
  static uint32_t prevMs = 0;
  float dt = (now - prevMs) / 1000.0f;
  prevMs = now;
  if (dt > 0.05f || dt <= 0) dt = 0.033f;

  // BOOT 键按下（低电平）→ 惊鱼 1.5 秒
  if (digitalRead(BTN_BOOT) == LOW) startleUntil = now + 1500;

  drawBackground();
  updateAndDrawScene(now / 1000.0f, dt);
#if ENABLE_LIGHT_DIM
  vignette();
#endif
  maskBorder();
  pushFrame();

  uint32_t spent = millis() - now;
  const uint32_t budget = 1000 / FPS_TARGET;
  if (spent < budget) delay(budget - spent);
}