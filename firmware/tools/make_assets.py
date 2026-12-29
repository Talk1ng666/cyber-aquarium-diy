"""
赛博鱼缸像素素材生成 + PNG 转固件 C 数组脚本
================================================
两种用法：
  1) python tools/make_assets.py
     用脚本内置程序化画法重新生成示例 PNG 素材(assets_src/) + 固件数组(src/assets.h)
     并输出电脑预览图(assets_src/preview_*.png)。

  2) python tools/make_assets.py --from-png
     不重新画素材，只把你修改后的 assets_src/*.png 重新转成 src/assets.h
     （用画图/Aseprite 改完 PNG 后用这个，几秒完成）。

透明规则：像素 RGB=(0,0,0) 视为透明。画鱼的时候不要用纯黑画眼睛/轮廓，
请用深灰，例如 (20,20,32)，否则那块会直接透出背景。
"""
import os
import sys
import math
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "assets_src")
HEADER = os.path.join(ROOT, "src", "assets.h")
os.makedirs(SRC_DIR, exist_ok=True)

# ---------- 基础工具 ----------
def rgb565(r, g, b):
    return ((int(r) & 0xF8) << 8) | ((int(g) & 0xFC) << 3) | (int(b) >> 3)

def to_565be(arr_rgb):
    """RGB uint8 HxWx3 -> uint16 大端序值(直接写进小端内存的 fb 即为正确字节序)"""
    v = (arr_rgb[..., 0].astype(np.uint32) >> 3) << 11 | \
        (arr_rgb[..., 1].astype(np.uint32) >> 2) << 5 | \
        (arr_rgb[..., 2].astype(np.uint32) >> 3)
    return np.uint16(((v & 0xFF) << 8) | ((v >> 8) & 0xFF))

def tri_mask(W, H, p1, p2, p3):
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    x1, y1 = p1; x2, y2 = p2; x3, y3 = p3
    den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    w1 = ((y2 - y3) * (xs - x3) + (x3 - x2) * (ys - y3)) / den
    w2 = ((y3 - y1) * (xs - x3) + (x1 - x3) * (ys - y3)) / den
    w3 = 1 - w1 - w2
    return (w1 >= -0.01) & (w2 >= -0.01) & (w3 >= -0.01)

def dilate4(m):
    out = m.copy()
    out[1:, :] |= m[:-1, :]
    out[:-1, :] |= m[1:, :]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    return out

# ---------- 鱼类素材 ----------
FISH_SPECS = [
    # 名字        宽 高  体色            肚色            条纹           鳍色          尾色          半长 半高  条纹样式
    ("clown",  36, 26, (255, 115, 25), (255, 175, 85), (235, 235, 225), (235, 85, 15), (245, 100, 25), 9.0, 6.2, "band"),
    ("neon",   36, 26, (40, 195, 245), (160, 240, 255), (70, 90, 235), (30, 140, 225), (45, 170, 250), 9.5, 5.6, "stripe"),
    ("gold",   36, 26, (255, 200, 35), (255, 235, 140), (255, 140, 25), (255, 140, 30), (255, 175, 35), 9.0, 6.8, "band2"),
    ("violet", 36, 26, (195, 95, 255), (235, 175, 255), (120, 50, 210), (155, 65, 235), (180, 85, 250), 8.5, 5.8, "stripe"),
]

def make_fish_frames(spec):
    name, W, H, body, belly, stripe, fin, tail, rx, ry, style = spec
    cx, cy = 21.0, 13.0
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    body_m = ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0
    tail_root_x = cx - rx + 1.5
    tail_m = tri_mask(W, H, (tail_root_x, cy), (tail_root_x - 8, cy - 7.5), (tail_root_x - 8, cy + 7.5))
    dorsal = tri_mask(W, H, (cx - 5, cy - ry * 0.7), (cx + 4, cy - ry * 0.8), (cx - 1, cy - ry - 3.8))
    ventral = tri_mask(W, H, (cx - 3, cy + ry * 0.75), (cx + 3, cy + ry * 0.8), (cx - 1, cy + ry + 2.6))
    fin_m = (dorsal | ventral) & ~body_m

    base = np.zeros((H, W, 3), np.uint8)
    mask = body_m | tail_m | fin_m
    col = base
    col[tail_m] = tail
    col[fin_m] = fin
    col[body_m] = body
    col[body_m & (ys > cy + ry * 0.32)] = belly

    if style == "band":
        bands = (np.abs(xs - (cx - 4)) <= 1.2) | (np.abs(xs - (cx + 2)) <= 1.2) | (np.abs(xs - (cx - 8.2)) <= 1.0)
        col[body_m & bands] = stripe
    elif style == "band2":
        bands = (np.abs(xs - (cx - 4.5)) <= 1.1) | (np.abs(xs - (cx + 1.5)) <= 1.1)
        col[body_m & bands] = stripe
    elif style == "stripe":
        diag = ((xs + ys * 0.5) % 7) < 2.2
        col[body_m & diag] = stripe

    # 眼睛（深灰瞳孔，不用纯黑）
    ex, ey = int(cx + rx - 3), int(cy - 2)
    col[ey:ey + 2, ex:ex + 2] = (235, 242, 250)
    col[ey, ex + 1] = (24, 26, 40)
    col[ey + 1, ex + 1] = (24, 26, 40)

    outline = np.array((16, 20, 34), np.uint8)
    frames = []
    for f in range(4):
        phase = f * (2 * math.pi / 4.0)
        m2 = np.zeros_like(mask)
        c2 = np.zeros_like(col)
        # 先搬非尾像素，再搬尾像素（按列整体上下移动，形成摆尾）
        for x in range(W):
            for y in range(H):
                if not mask[y, x]:
                    continue
                ny = y
                if tail_m[y, x] and x <= tail_root_x:
                    factor = max(0.0, min(1.0, (tail_root_x - x) / 7.0))
                    ny = y + int(round(math.sin(phase - x * 0.42) * 3.4 * factor))
                if 0 <= ny < H:
                    m2[ny, x] = True
                    c2[ny, x] = col[y, x]
        border = dilate4(m2) & ~m2
        c2[border] = outline
        frames.append(c2)
    return frames

# ---------- 水母素材（2 帧） ----------
def make_jelly_frames():
    W, H = 48, 56
    cx, cy = 24.0, 20.0
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    frames = []
    for f, (rx, ry, ph) in enumerate([(17.0, 13.0, 0.0), (18.5, 10.5, 1.6)]):
        col = np.zeros((H, W, 3), np.uint8)
        mask = np.zeros((H, W), bool)
        skirt = ys < (cy + 1.5 + 1.8 * np.sin(xs * 0.62 + ph))
        dome = (((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0) & (ys <= cy + 1.5) & skirt
        t = np.clip((ys - (cy - ry)) / (2 * ry), 0, 1)
        top_c = np.array((255, 120, 210)); bot_c = np.array((165, 70, 235))
        gcol = (top_c[None, None, :] * (1 - t[..., None]) + bot_c[None, None, :] * t[..., None]).astype(np.uint8)
        col[dome] = gcol[dome]
        mask |= dome
        # 伞盖高光
        hl = dome & (((xs - (cx - 6)) ** 2 / 9.0 + (ys - (cy - 5)) ** 2 / 4.0) < 1)
        col[hl] = (255, 205, 245)
        # 触须
        for i, x0 in enumerate([-11, -5.5, 0, 5.5, 11]):
            for yy in range(int(cy + 2), int(cy + 27) - i * 2):
                sway = math.sin((yy - cy) * 0.28 + ph + i * 0.9) * 2.6 * ((yy - cy) / 26.0)
                xx = int(round(cx + x0 + sway))
                if 0 <= xx < W and 0 <= yy < H:
                    col[yy, xx] = (230, 140, 250) if i % 2 == 0 else (200, 110, 240)
                    mask[yy, xx] = True
                    if i == 2:
                        col[yy, min(W - 1, xx + 1)] = (210, 120, 240)
                        mask[yy, min(W - 1, xx + 1)] = True
        # 圆形柔和光晕（低于阈值直接透明，避免方框）
        pts = np.argwhere(mask)
        out = np.zeros((H, W, 3), np.float32)
        yy, xx = np.mgrid[0:H, 0:W]
        # 分块算最近距离，省内存
        dist = np.full((H, W), 1e9)
        for k in range(0, len(pts), 256):
            p = pts[k:k + 256]
            d = np.min((xx[..., None] - p[None, None, :, 1]) ** 2 +
                       (yy[..., None] - p[None, None, :, 0]) ** 2, axis=-1)
            dist = np.minimum(dist, d)
        dist = np.sqrt(dist)
        glow = np.clip(1.0 - dist / 9.0, 0, 1) ** 2 * 0.85
        gc = np.zeros((H, W, 3), np.float32)
        gc[..., 0] = 95 * glow
        gc[..., 1] = 30 * glow
        gc[..., 2] = 140 * glow
        final = np.where(mask[..., None], col, np.round(gc)).astype(np.uint8)
        # 太暗的光晕直接归 0（透明），避免方块状底色
        lum = final[..., 0] + final[..., 1] + final[..., 2]
        final[(lum < 22) & (~mask)] = (0, 0, 0)
        frames.append(final)
    return frames

# ---------- 背景素材（240x240，压暗，衬托悬浮） ----------
def make_bg():
    W = H = 240
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    # 极暗的深海纵向渐变
    t = ys / 239.0
    r = 0 + 2 * t
    g = 7 + 15 * t
    b = 16 + 24 * t
    col = np.stack([r, g, b], -1).astype(np.float32)
    # 顶部斜射光柱（几束很淡的青蓝光）
    for x0, slope, width, strength in [(52, 0.18, 26, 1.0), (118, -0.12, 34, 0.8), (182, 0.22, 22, 0.9)]:
        cx_line = x0 + slope * ys
        d = np.abs(xs - cx_line) / (width * 0.5)
        beam = np.clip(1 - d, 0, 1) ** 2 * (1.0 - ys / 280.0) * strength
        col[..., 1] += beam * 20
        col[..., 2] += beam * 28
    # 水面微光（最顶部几行）
    waterline = (ys < 4) & (np.sin(xs * 0.25) > 0.3)
    col[waterline] += (10, 42, 55)

    # 远景礁石剪影（两组椭圆山丘）
    rocks = (((xs - 42) / 52.0) ** 2 + ((ys - 232) / 34.0) ** 2 <= 1.0) | \
            (((xs - 196) / 58.0) ** 2 + ((ys - 236) / 38.0) ** 2 <= 1.0)
    col[rocks] = (7, 26, 40)
    # 近处沙地与礁岩（更暗更饱和一点）
    sand_top = 216 + 6 * np.sin(xs * 0.045) + 3 * np.sin(xs * 0.11)
    sand = ys > sand_top
    col[sand] = (16, 34, 46)
    pebbles = sand & ((xs * 7 + ys * 13) % 19 == 0)
    col[pebbles] = (28, 52, 64)

    # 水草剪影
    for i, x0 in enumerate([18, 28, 38, 56, 172, 188, 204, 218]):
        h = 28 + (i * 13) % 38
        w_top = int(216 + 6 * math.sin(x0 * 0.045) + 3 * math.sin(x0 * 0.11))
        for yy in range(int(w_top) - h, int(w_top) + 4):
            sway = math.sin(yy * 0.11 + i) * 3.2 * ((w_top - yy) / h)
            xx = int(round(x0 + sway))
            if 0 <= xx < W and 0 <= yy < H:
                col[yy, xx] = (0, 62 + (yy % 5), 50)
                if 0 <= xx + 1 < W:
                    col[yy, xx + 1] = (0, 46, 38)

    # 四周轻微软暗角（进一步压住边缘光）
    vign = np.clip(np.maximum(np.abs(xs - 120), np.abs(ys - 120)) / 120.0 - 0.78, 0, 1) * 3
    col *= (1 - vign[..., None])
    return np.clip(col, 0, 255).astype(np.uint8)

# ---------- 文件读写与 C 头文件生成 ----------
SPECS_FOR_HEADER = []

def save_sprite_png(name, arr):
    Image.fromarray(arr, "RGB").save(os.path.join(SRC_DIR, name + ".png"))

def load_sprite_rgb(path):
    """读 PNG 转 RGB；透明区域统一置为纯黑(0,0,0)，避免画出带颜色的透明底"""
    im = Image.open(path)
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        a = np.array(rgba)
        rgb = a[..., :3].copy()
        rgb[a[..., 3] < 128] = (0, 0, 0)
        return rgb.astype(np.uint8)
    return np.array(im.convert("RGB"))

def write_header_from_pngs(bg_name="bg", fish_specs=FISH_SPECS):
    lines = [
        "// 自动生成的素材数组，请勿手改（改图请用 tools/make_assets.py --from-png）",
        "// 格式：RGB565 大端 uint16；0x0000 = 纯黑透明；存于 Flash(PROGMEM)，不占用 SRAM",
        "#pragma once",
        "#include <Arduino.h>",
        "",
    ]
    def emit_array(c_name, arr):
        h, w = arr.shape[:2]
        be = to_565be(arr).ravel()
        lines.append(f"static const uint16_t PROGMEM {c_name}[{w * h}] = {{")
        for i in range(0, len(be), 16):
            lines.append("  " + ",".join(f"0x{int(v):04x}" for v in be[i:i + 16]) + ",")
        lines.append("};")
        return w, h

    bg = load_sprite_rgb(os.path.join(SRC_DIR, bg_name + ".png"))
    w, h = emit_array("SPR_BG", bg)
    if (w, h) != (240, 240):
        raise SystemExit(f"bg.png 必须是 240x240，当前是 {w}x{h}")
    lines += [f"#define SPR_BG_W {w}", f"#define SPR_BG_H {h}", ""]

    for idx, spec in enumerate(fish_specs):
        name = spec[0]
        cols = []
        sizes = set()
        for f in range(4):
            arr = load_sprite_rgb(os.path.join(SRC_DIR, f"fish_{name}_{f}.png"))
            sizes.add(arr.shape[:2])
            cname = f"SPR_FISH{idx}_{f}"
            w, h = emit_array(cname, arr)
            cols.append(cname)
        if len(sizes) != 1:
            raise SystemExit(f"fish_{name}_0..3.png 四帧尺寸必须一致，当前是 {sizes}")
        lines.append(f"static const uint16_t* const SPR_FISH{idx}[4] = {{" + ", ".join(cols) + "};")
        lines += [f"#define SPR_FISH{idx}_W {w}", f"#define SPR_FISH{idx}_H {h}", f"#define SPR_FISH{idx}_FRAMES 4", ""]

    jcols = []
    jsizes = set()
    for f in range(2):
        arr = load_sprite_rgb(os.path.join(SRC_DIR, f"jelly_{f}.png"))
        jsizes.add(arr.shape[:2])
        cname = f"SPR_JELLY_{f}"
        w, h = emit_array(cname, arr)
        jcols.append(cname)
    if len(jsizes) != 1:
        raise SystemExit(f"jelly_0.png 和 jelly_1.png 尺寸必须一致，当前是 {jsizes}")
    lines.append("static const uint16_t* const SPR_JELLY[2] = {" + ", ".join(jcols) + "};")
    lines += [f"#define SPR_JELLY_W {w}", f"#define SPR_JELLY_H {h}", "#define SPR_FISH_COUNT 4", ""]

    import extra_assets
    extra_assets.append_to_header(lines, emit_array, load_sprite_rgb, SRC_DIR)

    with open(HEADER, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines))
    print("wrote", HEADER, f"({os.path.getsize(HEADER) // 1024} KB text)")

# ---------- 电脑端模拟渲染预览 ----------
def compose_frame(t, border_px=10):
    """用与固件近似的规则，在电脑端合成一帧(逻辑方向)"""
    bg = load_sprite_rgb(os.path.join(SRC_DIR, "bg.png"))
    canvas = bg.astype(np.int32)

    def blit(spr, ox, oy, flip=False, dim=1.0):
        h, w = spr.shape[:2]
        for y in range(h):
            yy = oy + y
            if yy < 0 or yy >= 240:
                continue
            for x in range(w):
                xx = ox + (w - 1 - x if flip else x)
                if xx < 0 or xx >= 240:
                    continue
                c = spr[y, x]
                if c[0] == 0 and c[1] == 0 and c[2] == 0:
                    continue
                # 简易加法混合：让光晕有发光感（普通精灵也适用，因底色暗）
                if (spr[y, x] < 40).all():
                    canvas[yy, xx] = (canvas[yy, xx] * 0.4 + c * dim * 0.6).astype(np.int32)
                else:
                    canvas[yy, xx] = np.minimum(255, np.maximum(canvas[yy, xx] * 0.25 + c * dim, c * dim)).astype(np.int32)

    # 水母在后方偏上缓慢漂浮
    jf = 0 if int(t * 2) % 2 == 0 else 1
    jx = int(178 + 14 * math.sin(2 * math.pi * t / 6.0))
    jy = int(38 + 8 * math.sin(2 * math.pi * t / 3.0))
    blit(np.array(Image.open(os.path.join(SRC_DIR, f"jelly_{jf}.png")).convert("RGB")), jx, jy, flip=False, dim=0.9)

    # 气泡
    for i in range(14):
        speed = 16 + (i * 7) % 22
        y = int((200 + i * 19 - speed * t) % 215)
        x = int(30 + (i * 37) % 180 + 4 * math.sin(t * 2 + i))
        r = 1 if i % 3 else 2
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if r * r - 1 <= dx * dx + dy * dy <= r * r + 1:
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < 240 and 0 <= yy < 240:
                        canvas[yy, xx] = np.minimum(255, canvas[yy, xx] + (55, 125, 145))

    # 四条鱼：正弦往返游动，周期 6s 使 GIF 无缝循环
    T = 6.0
    params = [
        # 素材idx 中心x 振幅 基准y 相位  缩放dim
        (0, 96, 56, 92, 0.0, 1.0),
        (1, 120, 64, 132, 1.7, 0.95),
        (2, 84, 46, 164, 3.4, 1.0),
        (3, 130, 70, 70, 4.6, 0.85),
    ]
    for idx, cx, amp, by, ph, dim in params:
        pos = cx + amp * math.sin(2 * math.pi * t / T + ph)
        vel = math.cos(2 * math.pi * t / T + ph)   # >0 向右
        flip = vel < 0
        spr_name = FISH_SPECS[idx][0]
        fidx = int(t * 7) % 4
        spr = np.array(Image.open(os.path.join(SRC_DIR, f"fish_{spr_name}_{fidx}.png")).convert("RGB"))
        bob = int(5 * math.sin(2 * math.pi * t / 1.5 + ph))
        ox = int(pos - 18)
        oy = int(by + bob - 13)
        # dim 压暗远处的鱼
        spr2 = np.clip(spr * dim, 0, 255).astype(np.uint8)
        spr2[(spr == 0).all(axis=2)] = 0
        blit(spr2, ox, oy, flip=flip, dim=1.0)

    # 浮游微粒
    for i in range(36):
        xx = (i * 53) % 236
        yy = int((i * 29 + t * 6) % 224)
        if math.sin(t * 3 + i * 1.7) > 0.6:
            canvas[yy, xx] = np.minimum(255, canvas[yy, xx] + (24, 56, 64))

    canvas = np.clip(canvas, 0, 255).astype(np.uint8)
    # 棱镜外圈强制涂黑
    canvas[:border_px, :] = 0
    canvas[-border_px:, :] = 0
    canvas[:, :border_px] = 0
    canvas[:, -border_px:] = 0
    # 预览直接展示正立的逻辑画面；实机屏幕上的方向由固件 SW_ROT 负责旋转
    return Image.fromarray(canvas, "RGB")

def make_previews():
    # 1) 单帧大图（逻辑方向，便于直观欣赏）
    im = compose_frame(0.4)
    im.resize((720, 720), Image.NEAREST).save(os.path.join(SRC_DIR, "preview_frame.png"))

    # 2) 2x2 连续帧序列
    tiles = []
    for t in [0.0, 1.5, 3.0, 4.5]:
        tiles.append(compose_frame(t).resize((360, 360), Image.NEAREST))
    grid = Image.new("RGB", (740, 740), (18, 20, 26))
    for i, im in enumerate(tiles):
        grid.paste(im, (10 + (i % 2) * 370, 10 + (i // 2) * 370))
    grid.save(os.path.join(SRC_DIR, "preview_sequence.png"))

    # 3) 无缝循环 GIF（6 秒 36 帧）
    frames = [compose_frame(i * 6.0 / 36.0).resize((400, 400), Image.NEAREST) for i in range(36)]
    frames[0].save(os.path.join(SRC_DIR, "preview_animation.gif"), save_all=True,
                   append_images=frames[1:], duration=167, loop=0)
    print("previews written to", SRC_DIR)

if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import extra_assets
    if "--from-png" in sys.argv:
        write_header_from_pngs()
    else:
        Image.fromarray(make_bg(), "RGB").save(os.path.join(SRC_DIR, "bg.png"))
        for spec in FISH_SPECS:
            name = spec[0]
            for f, fr in enumerate(make_fish_frames(spec)):
                save_sprite_png(f"fish_{name}_{f}", fr)
        for f, fr in enumerate(make_jelly_frames()):
            save_sprite_png(f"jelly_{f}", fr)
        extra_assets.generate_extra_assets(SRC_DIR)
        write_header_from_pngs()
        make_previews()
        extra_assets.make_scene_previews(SRC_DIR, SRC_DIR, compose_frame)