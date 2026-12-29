/*
 * 赛博棱镜小舞台固件 v3 —— 多场景可切换版（鱼缸 + 地球月球 + 圣诞树 + 小动物 + 粒子烟花）
 * ------------------------------------------------------------------
 * 硬件：ESP32-C3 SuperMini + 1.54 寸 240x240 ST7789 (8针 SPI) + 分光棱镜
 * 依赖：只用 Arduino 核心自带的 SPI 和 src/assets.h（由 tools/make_assets.py 生成）
 *
 * 【按键玩法（开发板上的 BOOT 键，GPIO9）】
 *   短按一下（松开 < 0.5 秒）：切换下一个场景
 *       0 鱼缸水族箱 → 1 地球与月球 → 2 圣诞树 → 3 萌宠乐园 → 4 粒子烟花 → 回到 0
 *   长按一下（按住 ≥ 0.5 秒后松开）：触发当前场景的专属彩蛋
 *       鱼缸：鱼群惊游      地球：地球加速自转 4 秒
 *       圣诞树：彩灯派对 4 秒   萌宠：蝴蝶逗猫 3.5 秒   烟花：立刻连放礼花（含心形）
 *
 * 【内存设计】
 *   - 帧缓冲 fb 固定占 115.2KB SRAM，粒子池 380 个固定占 12.2KB SRAM，其余几乎不占 RAM
 *   - 所有贴图、精灵和星球映射表都放在 Flash（PROGMEM），总素材约 470KB，4MB Flash 绰绰有余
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
#define SW_ROT        1           // 画面方向 0/1/2/3（所有场景统一跟着转）
#define BORDER_PX     6           // 棱镜外圈遮黑宽度(px)：30mm 棱镜默认 6；若用 25.4mm 棱镜配转接框改成 10
#define FPS_TARGET    30

#define BTN_BOOT      9           // ESP32-C3 SuperMini 板载 BOOT 键（按下为低电平）
#define DEFAULT_SCENE 0           // 开机默认场景：0鱼缸 1地球月球 2圣诞树 3萌宠 4烟花
#define AUTO_CYCLE_MS 0           // >0 时每过这么多毫秒自动切下一个场景（如 20000 = 20秒轮播），0=只手动切

// --- 各场景小参数 ---
#define FISH_BRIGHTNESS    100
#define JELLY_BRIGHTNESS    85
#define ENABLE_JELLY         1
#define ENABLE_BUBBLES       1
#define ENABLE_DUST          1
#define SNOW_COUNT          55    // 圣诞树场景同时飘的雪花数
#define SHADOWS_ON           1    // 萌宠乐园脚下的投影，1=开启更有立体感

// ==================== 2. ST7789 底层驱动与绘图原语 ====================
static uint16_t fb[TFT_W * TFT_H];   // 帧缓冲，存大端 RGB565（115.2KB SRAM）

static inline constexpr uint16_t swap16(uint16_t c) { return (uint16_t)((c << 8) | (c >> 8)); }
static inline constexpr uint16_t rgb(uint8_t r, uint8_t g, uint8_t b) {
  return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
}
static inline constexpr uint16_t toBE(uint16_t native565) { return swap16(native565); }

static inline int bufIndex(int x, int y) {
  if ((unsigned)x >= (unsigned)TFT_W || (unsigned)y >= (unsigned)TFT_H) return -1;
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
  return py * TFT_W + px;
}

static inline void putPixel(int x, int y, uint16_t beColor) {
  int idx = bufIndex(x, y);
  if (idx >= 0) fb[idx] = beColor;
}

static inline uint16_t scale565(uint16_t c, uint8_t percent) {
  if (percent >= 100) return c;
  uint32_t r = ((c >> 11) & 0x1F) * percent / 100;
  uint32_t g = ((c >> 5) & 0x3F) * percent / 100;
  uint32_t b = (c & 0x1F) * percent / 100;
  return (uint16_t)((r << 11) | (g << 5) | b);
}

// 加色混合：在已有像素上叠加一层光（烟花发光、彩灯光晕用）
static inline uint16_t add565(uint16_t beA, uint16_t beB, uint8_t alphaPct) {
  uint16_t a = swap16(beA), b = swap16(beB);
  uint32_t r = ((a >> 11) & 31) + (((b >> 11) & 31) * alphaPct) / 100;
  uint32_t g = ((a >> 5) & 63) + (((b >> 5) & 63) * alphaPct) / 100;
  uint32_t bl = (a & 31) + ((b & 31) * alphaPct) / 100;
  if (r > 31) r = 31;
  if (g > 63) g = 63;
  if (bl > 31) bl = 31;
  return toBE((uint16_t)((r << 11) | (g << 5) | bl));
}

static inline void blendAdd(int x, int y, uint16_t beCol, uint8_t alphaPct) {
  int idx = bufIndex(x, y);
  if (idx >= 0) fb[idx] = add565(fb[idx], beCol, alphaPct);
}

// 颜色向白色靠拢（灯泡中心发白、烟花刚炸开的白闪）
static inline uint16_t mixWhiteBE(uint16_t beCol, uint8_t pct) {
  uint16_t c = swap16(beCol);
  uint32_t r = (c >> 11) & 31, g = (c >> 5) & 63, b = c & 31;
  r = r + (31 - r) * pct / 100;
  g = g + (63 - g) * pct / 100;
  b = b + (31 - b) * pct / 100;
  return toBE((uint16_t)((r << 11) | (g << 5) | b));
}

static void fillCircle(int cx, int cy, int r, uint16_t colorBE) {
  for (int dy = -r; dy <= r; dy++)
    for (int dx = -r; dx <= r; dx++)
      if (dx * dx + dy * dy <= r * r + r / 2) putPixel(cx + dx, cy + dy, colorBE);
}

static void fillEllipse(int cx, int cy, int rx, int ry, uint16_t colorBE) {
  for (int dy = -ry; dy <= ry; dy++)
    for (int dx = -rx; dx <= rx; dx++)
      if ((float)(dx * dx) / (rx * rx + 0.01f) + (float)(dy * dy) / (ry * ry + 0.01f) <= 1.05f)
        putPixel(cx + dx, cy + dy, colorBE);
}

static void fillRect(int x, int y, int w, int h, uint16_t colorBE) {
  for (int yy = y; yy < y + h; yy++)
    for (int xx = x; xx < x + w; xx++) putPixel(xx, yy, colorBE);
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

// ==================== 3. 素材与光效绘制工具 ====================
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

// 铺满整屏的背景图（240x240，支持 SW_ROT）
static void drawFullBg(const uint16_t *img) {
  for (int y = 0; y < TFT_H; y++) {
    for (int x = 0; x < TFT_W; x++) {
      uint16_t c = pgm_read_word(&img[y * TFT_W + x]);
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

// 柔光点：在半径 rad 内按衰减把颜色“加”到现有画面上（树叶透出灯光用）
static void addGlowDot(int cx, int cy, int rad, uint16_t colBE, uint8_t strength) {
  for (int dy = -rad; dy <= rad; dy++) {
    for (int dx = -rad; dx <= rad; dx++) {
      int d2 = dx * dx + dy * dy;
      if (d2 > rad * rad) continue;
      uint8_t a = (uint8_t)((strength * (rad * rad - d2)) / (rad * rad + 1));
      blendAdd(cx + dx, cy + dy, colBE, a);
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

// ==================== 4. 通用粒子池（烟花火星、火箭、雪花共用） ====================
#define MAX_PARTICLES 480
enum { PK_SPARK = 0, PK_ROCKET = 1, PK_SNOW = 2 };

struct Particle {
  float x, y, vx, vy, life, maxLife;   // 6*4 = 24B（雪花时 vx 存摆动相位种子）
  uint16_t colBE;                      // 2B
  uint8_t kind, style;                 // 2B -> 共 28B（对齐 28B/32B）
};
static Particle pool[MAX_PARTICLES];
static uint16_t poolCursor = 0;

static void clearParticles() { memset(pool, 0, sizeof(pool)); poolCursor = 0; }

static Particle* spawnP(float x, float y, float vx, float vy, float life, uint16_t colBE, uint8_t kind, uint8_t style = 0) {
  for (int n = 0; n < MAX_PARTICLES; n++) {
    uint16_t i = (poolCursor + n) % MAX_PARTICLES;
    if (pool[i].life <= 0.0f) {
      poolCursor = (uint16_t)((i + 1) % MAX_PARTICLES);
      Particle &p = pool[i];
      p.x = x; p.y = y; p.vx = vx; p.vy = vy;
      p.life = life; p.maxLife = life; p.colBE = colBE;
      p.kind = kind; p.style = style;
      return &p;
    }
  }
  return nullptr;   // 池满了直接丢弃新火星，保证绝不卡死
}

static void updateDrawParticles(float t, float dt) {
  for (int i = 0; i < MAX_PARTICLES; i++) {
    Particle &p = pool[i];
    if (p.life <= 0.0f) continue;
    p.life -= dt;

    if (p.kind == PK_SNOW) {
      p.y += p.vy * dt;
      float nx = p.x + sinf(t * 1.5f + p.vx) * 14.0f * dt;
      p.x = nx;
      if (p.y > 232.0f) { p.life = 0.0f; continue; }
      int px = (int)p.x, py = (int)p.y;
      uint16_t c = p.colBE;
      if (p.vy > 25.0f) { putPixel(px, py, c); putPixel(px + 1, py, c); }
      else putPixel(px, py, c);
      continue;
    }

    if (p.kind == PK_ROCKET) {
      p.vy += 380.0f * dt;      // 火箭受重力减速，约 0.85 秒到顶
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      if (((int)(t * 60)) % 2 == 0) {
        spawnP(p.x, p.y + 2, (float)(random(-6, 7)), (float)random(10, 26), 0.30f,
               toBE(rgb(255, 195, 95)), PK_SPARK);
      }
      int rx = (int)p.x, ry = (int)p.y;
      blendAdd(rx, ry, toBE(rgb(255, 240, 190)), 100);
      blendAdd(rx, ry - 1, toBE(rgb(255, 210, 120)), 50);
      if (p.life <= 0.0f) continue;   // 爆炸后由场景代码回收火箭
      continue;
    }

    // PK_SPARK：普通烟花火星（受重力 + 空气阻尼）
    float ox = p.x, oy = p.y;
    p.vy += 18.0f * dt;
    float damp = 1.0f - 0.85f * dt;
    if (damp < 0.0f) damp = 0.0f;
    p.vx *= damp; p.vy *= damp;
    p.x += p.vx * dt;
    p.y += p.vy * dt;
    if (p.life <= 0.0f) continue;

    float ratio = p.life / p.maxLife;
    int px = (int)p.x, py = (int)p.y;
    if (ratio < 0.20f && (((px + py + ((int)(t * 24))) & 3) == 0)) continue;   // 尾期闪烁

    uint16_t c = p.colBE;
    if (ratio > 0.92f) c = mixWhiteBE(c, 30);
    else {
      float pctF = (ratio > 0.28f) ? 100.0f : (100.0f * ratio / 0.28f);
      c = toBE(scale565(swap16(c), (uint8_t)pctF));
      c = mixWhiteBE(c, 10);
    }
    // 沿本帧路径画拖尾，末端画稍厚实的亮星点（覆盖写，不会加色过曝成白饼）
    uint16_t tail1 = toBE(scale565(swap16(c), 50));
    uint16_t tail2 = toBE(scale565(swap16(c), 80));
    putPixel((int)ox, (int)oy, tail1);
    putPixel((int)(ox + (p.x - ox) * 0.5f), (int)(oy + (p.y - oy) * 0.5f), tail2);
    putPixel(px, py, c);
    putPixel(px + 1, py, tail2);
  }
}

// ==================== 5. 场景 0：赛博鱼缸（保留 v2 效果） ====================
struct Fish {
  const uint16_t *const *frames;
  int w, h;
  float x, baseY, dir, speed, phase, bobAmp;
  uint8_t brightPct;
};
static Fish fishes[] = {
  { SPR_FISH0, SPR_FISH0_W, SPR_FISH0_H,  60, 104,  1, 24, 0.0f, 6, FISH_BRIGHTNESS },
  { SPR_FISH1, SPR_FISH1_W, SPR_FISH1_H, 170, 140, -1, 28, 1.7f, 7, FISH_BRIGHTNESS },
  { SPR_FISH2, SPR_FISH2_W, SPR_FISH2_H, 110, 172,  1, 20, 3.1f, 5, FISH_BRIGHTNESS },
  { SPR_FISH3, SPR_FISH3_W, SPR_FISH3_H,  40,  70, -1, 16, 4.4f, 5, 80 },
};
static const int FISH_COUNT = sizeof(fishes) / sizeof(fishes[0]);
struct Bubble { float x, y, speed; int r; };
static Bubble bubbles[16];
static uint32_t startleUntil = 0;

static void resetAquarium() {
  for (int i = 0; i < 16; i++) {
    bubbles[i].x = 25 + random(0, TFT_W - 50);
    bubbles[i].y = random(10, TFT_H - 20);
    bubbles[i].speed = 10 + random(0, 20);
    bubbles[i].r = (i % 3 == 0) ? 2 : 1;
  }
  startleUntil = 0;
}

static void sceneAquarium(float t, float dt, uint32_t now) {
  bool startled = (int32_t)(startleUntil - now) > 0;
  drawFullBg(SPR_BG);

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

  const int fishFrame = ((int)(t * 7.0f)) % 4;
  for (int i = 0; i < FISH_COUNT; i++) {
    Fish &f = fishes[i];
    f.x += f.dir * f.speed * (startled ? 3.0f : 1.0f) * dt;
    float margin = f.w * 0.5f + 12.0f;
    if (f.dir > 0 && f.x - margin > TFT_W) { f.x = -margin; f.baseY = 42 + random(0, 150); }
    else if (f.dir < 0 && f.x + margin < 0) { f.x = TFT_W + margin; f.baseY = 42 + random(0, 150); }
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

// ==================== 6. 场景 1：地球与月球（3D 球面映射） ====================
static float earthRot = 0.0f;       // 地球自转累计量（对应贴图横坐标偏移像素）
static uint32_t earthBoostUntil = 0;
static const uint8_t SHADE_PCT[7] = {20, 32, 46, 62, 80, 100, 100};

static void drawBody3D(const uint16_t *tex, int texW, const uint16_t *map,
                       int span, int radius, int cx, int cy, int rotU, uint8_t brightPct) {
  for (int iy = 0; iy < span; iy++) {
    int sy = cy - radius + iy;
    for (int ix = 0; ix < span; ix++) {
      uint16_t e = pgm_read_word(&map[iy * span + ix]);
      if (e == 0xFFFF) continue;
      int u = ((int)(e & 0x7F) + rotU) & (texW - 1);
      int v = (e >> 7) & 0x3F;
      uint8_t sh = (e >> 13) & 7;
      if (sh > 6) sh = 6;
      uint16_t c = pgm_read_word(&tex[v * texW + u]);   // 大端 565
      uint32_t pct = ((uint32_t)SHADE_PCT[sh] * brightPct) / 100;
      if (pct < 100) c = toBE(scale565(swap16(c), (uint8_t)pct));
      putPixel(cx - radius + ix, sy, c);
    }
  }
}

static void resetEarth() { earthBoostUntil = 0; }

static void sceneEarthMoon(float t, float dt, uint32_t now) {
  memset(fb, 0, sizeof(fb));   // 深空纯黑底

  // 闪烁星空（位置用固定公式，不额外占 RAM）
  for (int i = 0; i < 110; i++) {
    int sx = (i * 73 + 19) % 220 + 10;
    int sy = (i * 137 + 41) % 220 + 10;
    float tw = sinf(t * 2.5f + i * 1.7f);
    if (tw > -0.2f) {
      uint16_t sc = (tw > 0.7f) ? toBE(rgb(235, 240, 255)) : toBE(rgb(135, 150, 195));
      putPixel(sx, sy, sc);
      if (i % 19 == 0 && tw > 0.85f) {   // 几颗亮星带小十字芒
        putPixel(sx + 1, sy, sc); putPixel(sx - 1, sy, sc);
        putPixel(sx, sy + 1, sc); putPixel(sx, sy - 1, sc);
      }
    }
  }

  // 地球大气层蓝色光晕（实心圆垫底，地球画上去后自然只留外圈光环）
  fillCircle(120, 120, MAP_EARTH_R + 9, toBE(rgb(8, 26, 72)));
  fillCircle(120, 120, MAP_EARTH_R + 5, toBE(rgb(14, 48, 120)));

  bool boost = (int32_t)(earthBoostUntil - now) > 0;
  earthRot += dt * (boost ? 68.0f : 9.0f);
  int erot = ((int)earthRot) & (TEX_EARTH_W - 1);

  // 月球沿椭圆轨道绕行：mz<0 在地球后面（先画），mz>=0 在前面（后画）
  float ang = t * 0.55f;
  int mx = (int)(120 + 96.0f * cosf(ang));
  int my = (int)(120 + 30.0f * sinf(ang));
  bool moonBehind = sinf(ang) < 0.0f;
  uint8_t moonBright = moonBehind ? 65 : 100;
  int mrot = ((int)(t * 4.0f)) & (TEX_MOON_W - 1);

  if (moonBehind) {
    drawBody3D(TEX_MOON, TEX_MOON_W, MAP_MOON, MAP_MOON_SPAN, MAP_MOON_R, mx, my, mrot, moonBright);
    drawBody3D(TEX_EARTH, TEX_EARTH_W, MAP_EARTH, MAP_EARTH_SPAN, MAP_EARTH_R, 120, 120, erot, 100);
  } else {
    drawBody3D(TEX_EARTH, TEX_EARTH_W, MAP_EARTH, MAP_EARTH_SPAN, MAP_EARTH_R, 120, 120, erot, 100);
    drawBody3D(TEX_MOON, TEX_MOON_W, MAP_MOON, MAP_MOON_SPAN, MAP_MOON_R, mx, my, mrot, moonBright);
  }
}

// ==================== 7. 场景 2：圣诞树 + 彩灯 + 下雪 ====================
static uint32_t xmasPartyUntil = 0;

static void resetXmas() {
  xmasPartyUntil = 0;
  // 预先撒满全屏雪花，切进来立刻有下雪氛围
  for (int i = 0; i < SNOW_COUNT; i++) {
    float vy = 14.0f + (float)random(0, 20);
    spawnP((float)random(4, 236), (float)random(2, 226), (float)(i * 2.3f), vy, 999.0f,
           toBE(rgb(215, 230, 248)), PK_SNOW);
  }
}

static void sceneXmas(float t, float dt, uint32_t now) {
  drawFullBg(SPR_XMAS_BG);
  drawSprite(SPR_XMAS_TREE, SPR_XMAS_TREE_W, SPR_XMAS_TREE_H, XMAS_OX, XMAS_OY, false, 100);

  bool party = (int32_t)(xmasPartyUntil - now) > 0;
  static const uint16_t lightCols[5] = {
    (uint16_t)toBE(rgb(255, 60, 60)), (uint16_t)toBE(rgb(255, 200, 50)),
    (uint16_t)toBE(rgb(70, 225, 255)), (uint16_t)toBE(rgb(190, 100, 255)),
    (uint16_t)toBE(rgb(80, 255, 110))
  };
  float speedMul = party ? 4.5f : 1.0f;
  for (int i = 0; i < XMAS_LIGHT_COUNT; i++) {
    int lx = XMAS_OX + pgm_read_byte(&XMAS_LIGHT_POS[i][0]);
    int ly = XMAS_OY + pgm_read_byte(&XMAS_LIGHT_POS[i][1]);
    int ci = ((int)(t * 2.5f * speedMul) + i * 3) % 5;
    if (ci < 0) ci += 5;
    uint16_t c = lightCols[ci];
    uint16_t glowC = c;
    uint8_t tw = (uint8_t)(78 + 22.0f * sinf(t * 4.0f * speedMul + i * 1.3f));
    addGlowDot(lx, ly, 4, glowC, (uint8_t)((uint32_t)tw * 85 / 100));
    putPixel(lx, ly, mixWhiteBE(c, 55));
  }

  // 树顶呼吸伯利恒之星
  int sx = XMAS_OX + 48, sy = XMAS_OY + 9;
  int len = 6 + (int)(2.0f + 2.0f * sinf(t * 3.2f));
  uint16_t starC = toBE(rgb(255, 218, 95));
  for (int k = 1; k <= len; k++) {
    uint8_t a = (uint8_t)(95 - k * 11);
    if (a > 95) a = 95;
    blendAdd(sx + k, sy, starC, a); blendAdd(sx - k, sy, starC, a);
    blendAdd(sx, sy + k, starC, a); blendAdd(sx, sy - k, starC, a);
  }
  const int diag[8][2] = {{-2,-2},{2,-2},{-2,2},{2,2},{-4,-4},{4,-4},{-4,4},{4,4}};
  for (int i = 0; i < 8; i++) blendAdd(sx + diag[i][0], sy + diag[i][1], starC, 55);
  putPixel(sx, sy, toBE(rgb(255, 255, 235)));

  // 补充落地消失的雪花
  if (!party) {
    int snowAlive = 0;
    for (int i = 0; i < MAX_PARTICLES; i++) if (pool[i].life > 0.0f && pool[i].kind == PK_SNOW) snowAlive++;
    if (snowAlive < SNOW_COUNT) {
      spawnP((float)random(4, 236), -3.0f, (float)random(0, 628) * 0.1f,
             (float)(14 + random(0, 20)), 999.0f, toBE(rgb(215, 230, 248)), PK_SNOW);
    }
  } else if (((int)(t * 20)) % 4 == 0) {
    // 派对时顶部飘金色彩纸碎光
    spawnP((float)random(16, 224), -2.0f, (float)random(0, 628) * 0.1f,
           (float)(32 + random(0, 30)), 999.0f, toBE(rgb(255, 210, 90)), PK_SNOW);
  }
  updateDrawParticles(t, dt);
}

// ==================== 8. 场景 3：萌宠乐园（橘猫追蝴蝶 + 小兔子） ====================
static uint32_t petPlayUntil = 0;

static void resetPet() { petPlayUntil = 0; }

static void scenePets(float t, float dt, uint32_t now) {
  drawFullBg(SPR_PET_BG);
  float st = t;   // 全局时间即可
  bool play = (int32_t)(petPlayUntil - now) > 0;

  // 蝴蝶轨迹：平时利萨如曲线飞舞；逗猫彩蛋时绕猫转圈
  const float CYCLE_P = 2.6f;   // 2.6 秒一个扑蝶周期（滞空窗口更宽，肉眼更容易看到起跳）
  float cyc = fmodf(st * (play ? 1.8f : 1.0f), CYCLE_P);
  float catTrackX = 110.0f + 58.0f * sinf(st * 1.1f);

  float bx, by;
  if (play) {
    bx = catTrackX + 44.0f * cosf(st * 7.5f);
    by = 112.0f + 24.0f * sinf(st * 7.5f);
  } else {
    bx = 120.0f + 66.0f * sinf(st * 1.1f);
    by = 84.0f + 20.0f * sinf(st * 2.3f);
    // 猫扑跳后蝴蝶受惊上扬的高斯脉冲（周期边界平滑归零，不跳变）
    float dPulse = (cyc - 2.28f) / 0.22f;
    by -= 28.0f * expf(-dPulse * dPulse);
  }

  // 猫：平滑相位滞后跟随蝴蝶（不出现目标点瞬间跳变）
  static float catX = 110.0f;
  static bool catInit = false;
  if (!catInit) { catX = bx - 16.0f * cosf(st * 1.1f); catInit = true; }

  bool jumping = (cyc >= 1.5f && cyc <= 2.18f);
  float k = jumping ? (cyc - 1.5f) / 0.68f : 0.0f;
  float catY = 170.0f - (jumping ? 90.0f * 4.0f * k * (1.0f - k) : 0.0f);

  float chaseTarget = jumping ? bx : (bx - 18.0f * cosf(st * 1.1f));
  if (chaseTarget < 24.0f) chaseTarget = 24.0f;
  if (chaseTarget > 214.0f) chaseTarget = 214.0f;
  float diff = chaseTarget - catX;
  float maxStep = (jumping ? 135.0f : 92.0f) * dt;
  if (diff > maxStep) diff = maxStep;
  if (diff < -maxStep) diff = -maxStep;
  catX += diff;
  if (catX < 24.0f) catX = 24.0f;
  if (catX > 214.0f) catX = 214.0f;

  // 向右跑时水平翻转，让尾巴甩在身体左后方
  float butterflyDir = cosf(st * 1.1f);
  bool catFlip = (diff > 0.05f) || (fabsf(diff) <= 0.05f && butterflyDir > 0.0f);
  int catFrame = jumping ? (k < 0.5f ? 2 : 3) : ((int)(st * 2.5f) % 2);

#if SHADOWS_ON
  int shW = 13 - (int)((170.0f - catY) * 0.08f);
  if (shW < 4) shW = 4;
  fillEllipse((int)catX, 189, shW, 3, toBE(rgb(36, 98, 60)));
#endif

  // 兔子：有节奏地蹦跳
  float rk = fmodf(st, 1.4f);
  float rh = (rk < 0.45f) ? (22.0f * 4.0f * (rk / 0.45f) * (1.0f - rk / 0.45f)) : 0.0f;
  float rx = 52.0f + 20.0f * sinf(st * 0.7f);
#if SHADOWS_ON
  int rshW = 9 - (int)(rh * 0.18f);
  if (rshW < 4) rshW = 4;
  fillEllipse((int)rx, 207, rshW, 3, toBE(rgb(36, 98, 60)));
#endif
  int bFrame = (rh > 2.0f) ? 1 : 0;
  drawSprite(SPR_BUNNY[bFrame], SPR_BUNNY_W, SPR_BUNNY_H,
             (int)rx - SPR_BUNNY_W / 2, (int)(198.0f - rh) - SPR_BUNNY_H, cosf(st * 0.7f) < 0.0f, 100);

  drawSprite(SPR_CAT[catFrame], SPR_CAT_W, SPR_CAT_H,
             (int)catX - SPR_CAT_W / 2, (int)catY - SPR_CAT_H / 2 - 2, catFlip, 100);

  // 蝴蝶飞在前面，扇翅膀动画快一点（12fps）
  int bfFrame = ((int)(st * 12.0f)) % 2;
  drawSprite(SPR_BFLY[bfFrame], SPR_BFLY_W, SPR_BFLY_H, (int)bx - SPR_BFLY_W / 2, (int)by - SPR_BFLY_H / 2, false, 100);
}

// ==================== 9. 场景 4：城市夜空粒子烟花 ====================
static const uint16_t FW_THEMES[6] = {
  (uint16_t)toBE(rgb(255, 95, 80)), (uint16_t)toBE(rgb(90, 225, 255)),
  (uint16_t)toBE(rgb(255, 205, 70)), (uint16_t)toBE(rgb(200, 110, 255)),
  (uint16_t)toBE(rgb(100, 255, 140)), (uint16_t)toBE(rgb(255, 140, 210))
};
static uint32_t nextFwMs = 0;
static uint8_t fwThemeIdx = 0;

static void explodeFirework(float bx, float by, uint8_t style, uint16_t colBE) {
  if (style == 2) {          // 心形烟花（以几何中心为基准发射，避免重力把心形拉歪）
    for (int i = 0; i < 80; i++) {
      float a = i * 6.2831853f / 80.0f;
      float s = sinf(a);
      float hx = 16.0f * s * s * s;
      float hy = -(13.0f * cosf(a) - 5.0f * cosf(2.0f * a) - 2.0f * cosf(3.0f * a) - cosf(4.0f * a));
      float vx = hx * 5.2f;
      float vy = hy * 5.2f - 12.0f;     // 略向上托，让心形饱满对称
      float life = 1.35f + (float)random(0, 35) * 0.01f;
      spawnP(bx, by - 8.0f, vx, vy, life, colBE, PK_SPARK);
    }
  } else if (style == 1) {   // 内外双环
    for (int i = 0; i < 40; i++) {
      float a = i * 6.2831853f / 40.0f;
      spawnP(bx, by, cosf(a) * 40.0f, sinf(a) * 40.0f, 1.35f, toBE(rgb(255, 230, 150)), PK_SPARK);
    }
    for (int i = 0; i < 64; i++) {
      float a = i * 6.2831853f / 64.0f;
      spawnP(bx, by, cosf(a) * 84.0f, sinf(a) * 84.0f, 1.6f, colBE, PK_SPARK);
    }
  } else {                   // 0 圆球 / 3 大菊（外瓣 + 内层双层速度，饱满不空心）
    float spBase = (style == 0) ? 88.0f : 68.0f;
    for (int i = 0; i < 68; i++) {
      float a = i * 6.2831853f / 68.0f + (float)random(-3, 3) * 0.01f;
      float sp = spBase * (0.80f + (float)random(0, 26) * 0.01f);
      float life = 1.3f + (float)random(0, 60) * 0.01f;
      spawnP(bx, by, cosf(a) * sp, sinf(a) * sp, life, colBE, PK_SPARK);
    }
    for (int i = 0; i < 40; i++) {
      float a = i * 6.2831853f / 40.0f + (float)random(-8, 8) * 0.02f;
      float sp = spBase * (0.15f + (float)random(0, 48) * 0.01f);
      uint16_t innerC = (i % 3 == 0) ? toBE(rgb(255, 215, 110)) : colBE;
      spawnP(bx, by, cosf(a) * sp, sinf(a) * sp, 1.05f + (float)random(0, 50) * 0.01f, innerC, PK_SPARK);
    }
  }
}

static void launchFirework() {
  uint16_t col = FW_THEMES[fwThemeIdx % 6];
  fwThemeIdx++;
  uint8_t style = (uint8_t)random(0, 4);
  float x = (float)random(52, 189);
  float vy = -(305.0f + (float)random(0, 65));
  Particle *p = spawnP(x, 232.0f, (float)random(-10, 11), vy, 3.0f, col, PK_ROCKET, style);
  if (p) p->style = style;
}

// 夜空 + 固定城市天际线（亮窗用确定性哈希生成，不占数组内存）
static void drawCityNight() {
  static const uint8_t bldgH[18] = {42, 58, 34, 66, 48, 38, 62, 45, 70, 36, 54, 40, 64, 32, 52, 44, 60, 38};
  // 背景深蓝黑渐变（16 条色带填满）
  for (int band = 0; band < 16; band++) {
    int y0 = band * 15;
    uint8_t r = (uint8_t)(4 + band / 5);
    uint8_t g = (uint8_t)(6 + band / 4);
    uint8_t b = (uint8_t)(18 + band);
    fillRect(0, y0, TFT_W, 15, toBE(rgb(r, g, b)));
  }
  for (int i = 0; i < 45; i++) {
    int sx = (i * 53 + 11) % 224 + 8, sy = (i * 97 + 7) % 150 + 8;
    putPixel(sx, sy, toBE(rgb(90, 102, 140)));
  }
  // 城市楼群：每栋宽 14，共 18 栋铺满 252 宽
  for (int b = 0; b < 18; b++) {
    int x0 = b * 14 - 4;
    int h = bldgH[b];
    int y0 = 240 - h;
    fillRect(x0, y0, 14, h, toBE(rgb(14, 20, 36)));
    fillRect(x0, y0, 14, 1, toBE(rgb(24, 34, 56)));
    if (h > 52) fillRect(x0 + 2, y0 - 1, 2, 1, toBE(rgb(210, 60, 60)));   // 楼顶红灯
    for (int wy = y0 + 4; wy < 236; wy += 6) {
      for (int wx = x0 + 3; wx < x0 + 12; wx += 5) {
        unsigned hash = (unsigned)(wx * 73 + wy * 151) ^ (unsigned)(wx * wy * 7);
        if ((hash & 7u) < 2u) {
          uint16_t wc = ((hash >> 4) & 3u) == 0 ? toBE(rgb(125, 180, 215)) : toBE(rgb(215, 172, 82));
          fillRect(wx, wy, 2, 2, wc);
        }
      }
    }
  }
}

static void resetFireworks(uint32_t now) {
  fwThemeIdx = 0;
  nextFwMs = now + 260;
  // 切进来立刻在天空绽放两朵，先声夺人
  explodeFirework(82.0f, 86.0f, 0, FW_THEMES[0]);
  explodeFirework(162.0f, 70.0f, 2, FW_THEMES[2]);
  launchFirework();
}

static void sceneFireworks(float t, float dt, uint32_t now) {
  drawCityNight();

  if ((int32_t)(now - nextFwMs) >= 0) {
    nextFwMs = now + (uint32_t)random(330, 520);
    launchFirework();
  }

  // 先更新火箭（检查是否到顶爆炸），再统一更新绘制所有粒子
  for (int i = 0; i < MAX_PARTICLES; i++) {
    Particle &p = pool[i];
    if (p.life > 0.0f && p.kind == PK_ROCKET) {
      if (p.vy + 380.0f * dt >= -25.0f || p.y < 36.0f) {
        explodeFirework(p.x, p.y, p.style, p.colBE);
        p.life = 0.0f;   // 回收火箭
      }
    }
  }
  updateDrawParticles(t, dt);
}

// ==================== 10. 场景调度与主程序 ====================
#define SCENE_COUNT 5
static const char *const SCENE_NAMES[SCENE_COUNT] = {
  "0: Aquarium (fish)",
  "1: Earth & Moon",
  "2: Christmas Tree",
  "3: Pet Playground (cat + bunny)",
  "4: Particle Fireworks"
};
static uint8_t sceneId = DEFAULT_SCENE % SCENE_COUNT;
static uint32_t sceneStartMs = 0;

static void enterScene(uint8_t id, uint32_t now) {
  sceneId = (uint8_t)(id % SCENE_COUNT);
  sceneStartMs = now;
  clearParticles();
  switch (sceneId) {
    case 0: resetAquarium(); break;
    case 1: resetEarth(); break;
    case 2: resetXmas(); break;
    case 3: resetPet(); break;
    case 4: resetFireworks(now); break;
  }
  Serial.print("Switched scene -> ");
  Serial.println(SCENE_NAMES[sceneId]);
}

static void triggerBonus(uint32_t now) {
  Serial.println("Bonus!");
  switch (sceneId) {
    case 0: startleUntil = now + 2000; break;                 // 鱼群惊游 2 秒
    case 1: earthBoostUntil = now + 4000; break;              // 地球加速转 4 秒
    case 2: xmasPartyUntil = now + 4000; break;               // 圣诞树彩灯派对 4 秒
    case 3: petPlayUntil = now + 3500; break;                 // 蝴蝶逗猫 3.5 秒
    case 4:                                                     // 立刻连放 4 枚（含心形）
      nextFwMs = now; launchFirework(); launchFirework();
      spawnP(120.0f, 232.0f, 0.0f, -330.0f, 3.0f, FW_THEMES[2], PK_ROCKET, 2);
      spawnP(75.0f, 232.0f, 8.0f, -318.0f, 3.0f, FW_THEMES[1], PK_ROCKET, 1);
      break;
  }
}

static void handleButton(uint32_t now) {
  static bool stableDown = false;
  static uint32_t lastChangeMs = 0, downMs = 0;
  bool rawDown = (digitalRead(BTN_BOOT) == LOW);
  if (rawDown != stableDown && (now - lastChangeMs) > 25) {   // 25ms 消抖
    lastChangeMs = now;
    if (rawDown) {
      downMs = now;
    } else {
      uint32_t held = now - downMs;
      if (held < 500) enterScene((uint8_t)(sceneId + 1), now);
      else triggerBonus(now);
    }
    stableDown = rawDown;
  }
}

void setup() {
  Serial.begin(115200);
  randomSeed((uint32_t)esp_random());
  tftInit();
  enterScene(sceneId, millis());
  Serial.println("cyber prism v3 ready (short BOOT = next scene, hold BOOT = bonus)");
}

void loop() {
  uint32_t now = millis();
  static uint32_t prevMs = 0;
  float dt = (now - prevMs) / 1000.0f;
  prevMs = now;
  if (dt > 0.05f || dt <= 0.0f) dt = 0.033f;

  handleButton(now);
#if AUTO_CYCLE_MS > 0
  if ((uint32_t)(now - sceneStartMs) > (uint32_t)AUTO_CYCLE_MS) enterScene((uint8_t)(sceneId + 1), now);
#endif

  float t = now / 1000.0f;
  switch (sceneId) {
    case 0: sceneAquarium(t, dt, now); break;
    case 1: sceneEarthMoon(t, dt, now); break;
    case 2: sceneXmas(t, dt, now); break;
    case 3: scenePets(t, dt, now); break;
    case 4: sceneFireworks(t, dt, now); break;
  }

  maskBorder();
  pushFrame();

  uint32_t spent = millis() - now;
  const uint32_t budget = 1000 / FPS_TARGET;
  if (spent < budget) delay(budget - spent);
}
