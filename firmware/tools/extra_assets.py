"""
额外场景素材：地球/月球贴图与球面映射表、圣诞树、小动物、两张新背景、新场景预览
由 make_assets.py 调用。
"""
import os
import math
import numpy as np
from PIL import Image, ImageDraw

R_EARTH = 62
R_MOON = 18
EARTH_MAP_W, EARTH_MAP_H = 128, 64
MOON_MAP_W, MOON_MAP_H = 64, 32

SHADE_MAX_IDX = 6  # 0..6 档亮度，最大组合值 0xDFFF，留 0xFFFF 作圆外哨兵
SHADE_PCT = [20, 32, 46, 62, 80, 100, 100]

XMAS_TREE_W, XMAS_TREE_H = 96, 140
XMAS_OX, XMAS_OY = 72, 50


def to_565(arr_rgb):
    v = (arr_rgb[..., 0].astype(np.uint32) >> 3) << 11 | \
        (arr_rgb[..., 1].astype(np.uint32) >> 2) << 5 | \
        (arr_rgb[..., 2].astype(np.uint32) >> 3)
    return np.uint16(((v & 0xFF) << 8) | ((v >> 8) & 0xFF))


def tri_mask(W, H, p1, p2, p3):
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    x1, y1 = p1; x2, y2 = p2; x3, y3 = p3
    den = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
    if abs(den) < 1e-6:
        return np.zeros((H, W), bool)
    w1 = ((y2 - y3) * (xs - x3) + (x3 - x2) * (ys - y3)) / den
    w2 = ((y3 - y1) * (xs - x3) + (x1 - x3) * (ys - y3)) / den
    w3 = 1 - w1 - w2
    return (w1 >= -0.01) & (w2 >= -0.01) & (w3 >= -0.01)


def ellipse_mask(W, H, cx, cy, rx, ry):
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    return ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0


def shift_y(arr, dy):
    out = np.zeros_like(arr)
    if dy == 0:
        return arr.copy()
    n = arr.shape[0]
    if dy > 0:
        out[dy:] = arr[:n - dy]
    else:
        out[:n + dy] = arr[-dy:]
    return out


def dilate4(m):
    out = m.copy()
    out[1:, :] |= m[:-1, :]
    out[:-1, :] |= m[1:, :]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    return out


# ================= 地球 / 月球 =================
def poly_latlon_mask(lons_lats):
    W, H = EARTH_MAP_W, EARTH_MAP_H
    pts = np.array([((lon + 180.0) / 360.0 * W, (90.0 - lat) / 180.0 * H) for lon, lat in lons_lats], np.float64)
    xs, ys = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
    inside = np.zeros((H, W), bool)
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        cond = ((y1 > ys) != (y2 > ys))
        with np.errstate(divide="ignore", invalid="ignore"):
            xin = (x2 - x1) * (ys - y1) / (y2 - y1) + x1
        inside ^= cond & (xs < xin)
    return inside


def make_earth_map():
    H, W = EARTH_MAP_H, EARTH_MAP_W
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    lat = 90.0 - (ys + 0.5) / H * 180.0
    polys = [
        [(-168, 66), (-155, 71), (-135, 70), (-120, 73), (-100, 72), (-85, 70), (-70, 62), (-55, 52),
         (-65, 45), (-75, 36), (-80, 26), (-83, 25), (-90, 29), (-97, 26), (-96, 20), (-88, 18),
         (-83, 10), (-79, 8), (-86, 11), (-93, 15), (-105, 20), (-112, 25), (-114, 30), (-120, 34),
         (-124, 42), (-125, 48), (-132, 55), (-145, 60), (-160, 60), (-168, 66)],
        [(-79, 9), (-72, 12), (-60, 8), (-50, 0), (-35, -6), (-39, -15), (-40, -23), (-48, -28),
         (-56, -38), (-62, -40), (-66, -48), (-68, -54), (-73, -52), (-74, -40), (-71, -30),
         (-70, -18), (-76, -14), (-80, -5), (-79, 9)],
        [(-52, 60), (-43, 60), (-22, 70), (-20, 78), (-35, 83), (-60, 80), (-68, 76), (-58, 68), (-52, 60)],
        [(-17, 15), (-17, 22), (-10, 30), (-6, 36), (10, 37), (11, 33), (20, 32), (32, 31), (35, 28),
         (43, 12), (51, 12), (48, 4), (41, -2), (40, -12), (35, -24), (28, -33), (20, -35), (15, -27),
         (12, -16), (13, -10), (9, -1), (9, 4), (2, 6), (-8, 5), (-17, 15)],
        [(44, -25), (50, -15), (49, -12), (45, -18), (44, -25)],
        [(-9, 37), (-9, 43), (-2, 44), (-2, 48), (5, 53), (8, 57), (10, 60), (5, 62), (12, 66), (22, 70),
         (30, 71), (45, 68), (60, 70), (75, 73), (90, 75), (108, 77), (128, 73), (145, 72), (165, 70),
         (178, 66), (170, 60), (160, 56), (155, 50), (142, 46), (135, 43), (130, 42), (129, 35), (122, 38),
         (122, 30), (120, 24), (110, 20), (108, 12), (104, 2), (100, 6), (98, 15), (94, 18), (90, 22),
         (85, 19), (80, 8), (76, 8), (72, 20), (66, 25), (58, 24), (50, 29), (56, 26), (52, 17), (44, 13),
         (35, 28), (32, 31), (36, 36), (28, 41), (23, 38), (18, 40), (14, 42), (12, 44), (5, 43), (3, 40),
         (0, 39), (-5, 36), (-9, 37)],
        [(-6, 50), (-5, 58), (-2, 58), (1, 52), (-6, 50)],
        [(130, 32), (135, 34), (141, 40), (144, 44), (142, 45), (138, 38), (130, 32)],
        [(96, 5), (104, 1), (105, -4), (100, -5), (96, 5)],
        [(109, 2), (117, 6), (119, -3), (110, -4), (109, 2)],
        [(106, -6), (114, -7), (114, -9), (106, -8), (106, -6)],
        [(131, -1), (141, -3), (147, -7), (141, -9), (132, -4), (131, -1)],
        [(114, -22), (113, -26), (115, -34), (123, -34), (129, -32), (135, -35), (140, -38), (147, -38),
         (150, -37), (153, -28), (146, -19), (142, -11), (136, -12), (130, -12), (125, -14), (122, -18), (114, -22)],
        [(145, -41), (148, -43), (147, -44), (145, -43)],
        [(173, -35), (177, -38), (175, -41), (171, -44), (167, -46), (168, -44), (173, -40)],
    ]
    land = np.zeros((H, W), bool)
    for p in polys:
        land |= poly_latlon_mask(p)
    land |= (lat < -74)

    rng = np.random.default_rng(7)
    noise = rng.integers(-8, 9, (H, W))
    col = np.zeros((H, W, 3), np.int32)
    sea_t = np.abs(lat) / 90.0
    col[..., 0] = 10 + 18 * sea_t
    col[..., 1] = 62 + 40 * sea_t
    col[..., 2] = 155 + 30 * (1 - sea_t)
    col += noise[..., None] // 2
    shallow = dilate4(land) & ~land
    col[shallow] = np.array([28, 112, 190])

    col[land] = np.array([38, 128, 54])
    abs_lat = np.abs(lat)
    col[land & (abs_lat > 52)] = np.array([54, 105, 74])
    lon = (xs + 0.5) / W * 360.0 - 180.0
    desert = land & (
        ((lon > -15) & (lon < 58) & (lat > 14) & (lat < 33)) |
        ((lon > 40) & (lon < 62) & (lat > 18) & (lat < 30)) |
        ((lon > 62) & (lon < 92) & (lat > 33) & (lat < 45)) |
        ((lon > 116) & (lon < 142) & (lat < -18) & (lat > -32)) |
        ((lon > -118) & (lon < -105) & (lat > 24) & (lat < 38))
    )
    col[desert] = np.array([198, 170, 102])
    ice = land & ((lat > 66) | (lat < -68))
    col[ice] = np.array([222, 234, 240])
    col[land] += noise[land, None]
    return np.clip(col, 0, 255).astype(np.uint8)


def make_moon_map():
    H, W = MOON_MAP_H, MOON_MAP_W
    rng = np.random.default_rng(42)
    col = np.zeros((H, W, 3), np.int32)
    base = 172 + rng.integers(-14, 15, (H, W))
    col[..., 0] = base; col[..., 1] = base + 1; col[..., 2] = base + 6
    for cx, cy, r in [(20, 12, 9), (32, 15, 8), (25, 21, 7), (40, 11, 6), (14, 20, 6), (47, 19, 5)]:
        m = ellipse_mask(W, H, cx, cy, r, r * 0.85)
        col[m] = (112, 116, 128)
    for cx, cy, r in [(22, 25, 2), (35, 23, 2), (46, 26, 2), (18, 8, 2)]:
        m = ellipse_mask(W, H, cx, cy, r, r)
        col[m] = (205, 208, 215)
        col[dilate4(m) & ~m] = (90, 94, 105)
    return np.clip(col, 0, 255).astype(np.uint8)


def make_projection_table(R, tex_w, tex_h, tilt_deg=20.0):
    span = 2 * R + 1
    tilt = math.radians(tilt_deg)
    lx, ly, lz = -0.5, 0.52, 0.69
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln
    out = np.full((span, span), 0xFFFF, np.uint16)
    for iy in range(span):
        dy = iy - R
        for ix in range(span):
            dx = ix - R
            nx = dx / (R + 0.5)
            ny = -dy / (R + 0.5)
            r2 = nx * nx + ny * ny
            if r2 > 1.0:
                continue
            nz = math.sqrt(1.0 - r2)
            sin_lat = max(-1.0, min(1.0, nx * math.sin(tilt) + ny * math.cos(tilt)))
            lat = math.asin(sin_lat)
            lon = math.atan2(nz, nx * math.cos(tilt) - ny * math.sin(tilt))
            u0 = int(round((lon / (2 * math.pi) + 0.5) * tex_w)) % tex_w
            v = int(max(0, min(tex_h - 1, round((90.0 - math.degrees(lat)) / 180.0 * (tex_h - 1)))))
            dot = nx * lx + ny * ly + nz * lz
            sidx = int(max(0.0, min(1.0, (dot + 0.18) / 1.1)) * SHADE_MAX_IDX + 0.5)
            out[iy, ix] = np.uint16((sidx << 13) | (v << 7) | u0)
    return out


# ================= 圣诞树 =================
def make_xmas_layers():
    return [(i, 8 + i * 20, 8 + i * 20 + 28, 15 + i * 7.5) for i in range(4, -1, -1)]


def compute_xmas_lights():
    lights = []
    for i in range(5):
        top = 8 + i * 20
        bot = top + 28
        hb = 15 + i * 7.5
        rows = [(top + 15, [-0.45, 0.0, 0.45])] if i < 2 else [(top + 12, [-0.55, -0.15, 0.25]), (bot - 6, [0.6])]
        for yy, xs_frac in rows:
            rel = (yy - top) / (bot - top)
            half = (2.0 + (hb - 2.0) * (rel ** 0.88)) * 0.82
            for f in xs_frac:
                lights.append((int(round(48 + f * half)), int(round(yy))))
    return lights


XMAS_LIGHTS = compute_xmas_lights()


def make_xmas_tree():
    W, H = XMAS_TREE_W, XMAS_TREE_H
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    col = np.zeros((H, W, 3), np.uint8)
    mask = np.zeros((H, W), bool)
    cx = 48.0

    trunk = (xs >= cx - 5) & (xs <= cx + 5) & (ys >= 114) & (ys <= 128)
    col[trunk] = (98, 56, 32)
    col[trunk & (xs < cx)] = (128, 76, 44)
    mask |= trunk

    rng = np.random.default_rng(21)
    noise2 = rng.random((H, W))
    for i, top, bot, hb in make_xmas_layers():
        rel = np.clip((ys - top) / (bot - top), 0, 1)
        half = 2.0 + (hb - 2.0) * (rel ** 0.88)
        teeth = 2.6 * np.abs(np.sin((xs - cx) * 0.55 + i * 1.3))
        in_layer = (ys >= top) & (ys <= (bot - teeth)) & (np.abs(xs - cx) <= half)
        shade = np.clip(0.8 - (xs - cx) / (hb * 3.2) + 0.12 * np.sin(xs * 0.7 + ys * 0.3), 0.45, 1.12)
        base = np.array([14, 96, 50], np.float32)
        c = np.clip(base[None, None, :] * shade[..., None], 0, 255).astype(np.uint8)
        c[in_layer & (ys > (bot - teeth - 2.5))] = (6, 46, 26)
        col[in_layer] = c[in_layer]
        snow = in_layer & (noise2 > 0.935) & (ys < bot - 5) & (ys > top + 3)
        col[snow] = (215, 232, 248)
        hi = in_layer & (noise2 < 0.06) & (xs < cx) & (ys < bot - 4)
        col[hi] = (36, 148, 74)
        mask |= in_layer

    def gift(x0, y0, x1, y1, box_c, rib_c):
        nonlocal col, mask
        m = (xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)
        col[m] = box_c
        col[m & ((np.abs(xs - (x0 + x1) // 2) <= 1) | (np.abs(ys - y0) <= 1))] = rib_c
        col[m & (ys <= y0 + 1)] = rib_c
        mask |= m

    gift(14, 123, 31, 135, (205, 42, 56), (250, 205, 80))
    gift(65, 121, 82, 135, (46, 112, 215), (250, 215, 110))
    gift(38, 126, 58, 136, (156, 64, 195), (250, 205, 90))

    col[dilate4(mask) & ~mask] = (5, 18, 14)
    return col


def make_xmas_bg():
    W = H = 240
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    t = ys / 239.0
    col = np.stack([7 + 14 * t, 9 + 15 * t, 28 + 30 * t], -1).astype(np.float32)
    d = np.hypot(xs - 46, ys - 40)
    col[d < 24] = (24, 28, 52)
    col[d < 20] = (42, 44, 70)
    col[d < 14] = (228, 222, 184)
    col[(d < 14) & ((xs - 42) ** 2 + (ys - 37) ** 2 < 8)] = (212, 206, 168)
    rng = np.random.default_rng(5)
    for _ in range(70):
        x, y = int(rng.integers(12, 228)), int(rng.integers(12, 135))
        if d[y, x] > 22:
            col[y, x] = (150, 165, 205)
    for layer, (base_y, hmin, hmax, c) in enumerate([(178, 26, 50, (10, 32, 50)), (190, 20, 38, (16, 46, 68))]):
        col_layer = np.zeros((H, W), bool)
        for tx in range(-10 + layer * 13, 250, 22):
            h = int(rng.integers(hmin, hmax))
            half_b = h * 0.36
            m = (ys <= base_y) & (ys >= base_y - h) & (np.abs(xs - tx) <= half_b * (ys - (base_y - h)) / max(1, h))
            col_layer |= m
        col[col_layer] = c
    snow_y = 184 + 5 * np.sin(xs * 0.035) + 3 * np.sin(xs * 0.09 + 1)
    col[ys > snow_y] = (62, 84, 120)
    col[ys > snow_y + 14] = (50, 70, 104)
    return np.clip(col, 0, 255).astype(np.uint8)


# ================= 小动物素材 =================
def make_cat_frames():
    W, H = 32, 36
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    body_m = ellipse_mask(W, H, 16, 27, 9.0, 8.5)
    belly = ellipse_mask(W, H, 16, 29, 5.2, 5.0)
    ear_l = tri_mask(W, H, (4, 12), (6.5, 2), (14, 9))
    ear_r = tri_mask(W, H, (18, 9), (25.5, 2), (28, 12))
    ear_l_in = tri_mask(W, H, (6, 11), (7.2, 4.5), (11.8, 9))
    ear_r_in = tri_mask(W, H, (20.2, 9), (24.8, 4.5), (26, 11))
    head_m = ellipse_mask(W, H, 16, 15, 11.5, 9.2)

    frames = []
    tail_cfg = [(6.5, 29.5), (7.5, 25.5), (5.5, 23.5), (4.0, 27.0)]
    for f in range(4):
        jumping = (f == 2)
        dy = -3 if jumping else 0
        body_col = np.array((246, 146, 48), np.uint8)
        dark_stripe = np.array((206, 96, 26), np.uint8)
        white_c = np.array((255, 242, 222), np.uint8)
        pink = np.array((246, 136, 152), np.uint8)
        outline = np.array((40, 24, 20), np.uint8)
        eye_c = np.array((32, 30, 44), np.uint8)

        m = np.zeros((H, W), bool)
        c = np.zeros((H, W, 3), np.uint8)

        def put(mask_arr, color):
            nonlocal m, c
            mm = shift_y(mask_arr, dy)
            m |= mm
            c[mm] = color

        # 尾巴先画
        dx_e, ty_e = tail_cfg[f]
        p0 = np.array([23.0, 31.0]); p1 = np.array([32.0, 35.0]); p2 = np.array([23.0 + dx_e, ty_e])
        for k in range(31):
            u = k / 30.0
            pt = (1 - u) ** 2 * p0 + 2 * (1 - u) * u * p1 + u * u * p2
            tmask = ellipse_mask(W, H, pt[0], pt[1], 1.9, 1.9)
            put(tmask, dark_stripe if u > 0.78 else body_col)

        put(ear_l, body_col); put(ear_r, body_col)
        put(body_m, body_col)
        put(head_m, body_col)
        put(belly, white_c)

        stripes = head_m & (((np.abs(xs - 16) <= 1) & (ys >= 5) & (ys <= 10)) |
                            ((xs == 11) & (ys >= 6) & (ys <= 9)) |
                            ((xs == 21) & (ys >= 6) & (ys <= 9)) |
                            ((xs >= 5) & (xs <= 7) & ((ys == 15) | (ys == 18))) |
                            ((xs >= 25) & (xs <= 27) & ((ys == 15) | (ys == 18))))
        cheek_mask = head_m & (((xs < 11) & (xs >= 5)) | ((xs > 21) & (xs <= 27))) & (ys >= 14) & (ys <= 19)
        stripes &= ~cheek_mask
        c[shift_y(stripes, dy)] = dark_stripe
        for em in (ear_l_in, ear_r_in):
            c[shift_y(em, dy) & m] = pink

        c[dilate4(m) & ~m] = outline

        def px_set(x, y, color):
            yy, xx = y + dy, x
            if 0 <= yy < H and 0 <= xx < W:
                c[yy, xx] = color

        for ex in (10, 19):
            for yy in range(14, 18):
                for xx in range(ex, ex + 3):
                    px_set(xx, yy, eye_c)
            px_set(ex, 14, (255, 255, 255))
            px_set(ex + 1, 14, (255, 255, 255))
        for bx in (6, 7, 23, 24):
            px_set(bx, 19, (250, 168, 140)); px_set(bx, 20, (250, 168, 140))
        px_set(15, 19, pink); px_set(16, 19, pink)
        px_set(14, 20, outline); px_set(15, 21, outline); px_set(16, 20, outline)
        px_set(17, 21, outline); px_set(18, 20, outline)
        for wx in (2, 3, 4, 27, 28, 29):
            px_set(wx, 17, outline)
        for wx in (2, 3, 28, 29):
            px_set(wx, 20, outline)

        if jumping:
            for x0 in (9, 20):
                for yy in range(26, 32):
                    for xx in range(x0, x0 + 3):
                        if 0 <= yy < H and m[yy, xx]:
                            c[yy, xx] = white_c if yy >= 30 else body_col
        else:
            for x0 in (9, 19):
                for yy in range(32, 35):
                    for xx in range(x0, x0 + 4):
                        if xx < W: c[yy, xx] = white_c if yy >= 33 else body_col
            for xx in (11, 21):
                px_set(xx, 33, outline)
        frames.append(c)
    return frames


def make_bunny_frames():
    W, H = 24, 26
    frames = []
    for f in range(2):
        dy = -3 if f == 1 else 0
        m = np.zeros((H, W), bool)
        c = np.zeros((H, W, 3), np.uint8)
        fur = np.array((244, 244, 252), np.uint8)
        shade_c = np.array((208, 210, 230), np.uint8)
        pink = np.array((248, 152, 178), np.uint8)
        outline = np.array((62, 56, 74), np.uint8)

        def put(mask_arr, color):
            nonlocal m, c
            mm = shift_y(mask_arr, dy)
            m |= mm
            c[mm] = color

        put(ellipse_mask(W, H, 5.5, 20, 2.2, 2.2), fur)  # 尾巴球
        put(ellipse_mask(W, H, 8.5, 6.5, 2.6, 6.0), fur)
        put(ellipse_mask(W, H, 15.5, 6.5, 2.6, 6.0), fur)
        put(ellipse_mask(W, H, 8.5, 7.0, 1.2, 4.0), pink)
        put(ellipse_mask(W, H, 15.5, 7.0, 1.2, 4.0), pink)
        put(ellipse_mask(W, H, 12, 19, 6.8, 5.2), fur)
        put(ellipse_mask(W, H, 12, 13.5, 7.2, 6.2), fur)

        # 阴影与描边
        xs, ys = np.meshgrid(np.arange(W), np.arange(H))
        body_sh = shift_y(ellipse_mask(W, H, 12, 19, 6.8, 5.2) & (ys > 20), dy)
        c[body_sh & m] = shade_c
        c[dilate4(m) & ~m] = outline
        for ex in (9, 14):
            yy = 13 + dy
            if 0 <= yy < H - 1:
                c[yy:yy + 2, ex] = (40, 36, 50)
                c[13 + dy, ex + 1] = (255, 255, 255)
        if 0 <= 15 + dy < H:
            c[15 + dy, 11:13] = pink
        # 腮红
        if 0 <= 15 + dy < H:
            c[15 + dy, 6] = (252, 180, 196); c[15 + dy, 18] = (252, 180, 196)
        frames.append(c)
    return frames


def make_butterfly_frames():
    W, H = 12, 12
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    frames = []
    for f in range(2):
        spread = 3.2 if f == 0 else 1.9
        rx = 2.4 if f == 0 else 1.3
        w_all = ellipse_mask(W, H, 6 - spread, 4.0, rx, 2.8) | \
                ellipse_mask(W, H, 6 + spread, 4.0, rx, 2.8) | \
                ellipse_mask(W, H, 6 - spread * 0.85, 8.0, rx * 0.82, 2.0) | \
                ellipse_mask(W, H, 6 + spread * 0.85, 8.0, rx * 0.82, 2.0)
        body = (np.abs(xs - 6) <= 0.6) & (ys >= 2) & (ys <= 9)
        c = np.zeros((H, W, 3), np.uint8)
        c[w_all] = (255, 205, 55)
        spots = w_all & (np.abs(xs - 6) > spread - 0.6) & (np.abs(ys - 4) < 1.5)
        c[spots] = (255, 125, 30)
        c[body] = (48, 30, 26)
        frames.append(c)
    return frames


def make_pet_bg():
    W = H = 240
    xs, ys = np.meshgrid(np.arange(W), np.arange(H))
    t = np.clip(ys / 150.0, 0, 1)
    col = np.stack([34 + 34 * t, 88 + 48 * t, 112 + 36 * t], -1).astype(np.float32)
    col[ys > (128 + 10 * np.sin(xs * 0.028))] = (38, 102, 76)
    col[ys > (146 + 8 * np.sin(xs * 0.04 + 1.5))] = (48, 118, 78)
    grass = ys > (166 + 6 * np.sin(xs * 0.03))
    gt = np.clip((ys - 166) / 70.0, 0, 1)
    col[..., 0] = np.where(grass, 56 - 10 * gt, col[..., 0])
    col[..., 1] = np.where(grass, 130 - 8 * gt, col[..., 1])
    col[..., 2] = np.where(grass, 78 - 8 * gt, col[..., 2])
    rng = np.random.default_rng(9)
    for _ in range(500):
        x, y = int(rng.integers(8, 232)), int(rng.integers(168, 232))
        col[y, x] = (42, 108, 64)
    for _ in range(28):
        x, y = int(rng.integers(12, 228)), int(rng.integers(176, 228))
        c = [(250, 245, 230), (255, 205, 80), (250, 160, 195)][int(rng.integers(0, 3))]
        col[y, x] = (245, 160, 40)
        col[y - 1, x] = c; col[y + 1, x] = c; col[y, x - 1] = c; col[y, x + 1] = c
    return np.clip(col, 0, 255).astype(np.uint8)


# ================= 写出到 assets.h =================
def emit_raw_u16(lines, name, flat_u16):
    lines.append(f"static const uint16_t PROGMEM {name}[{len(flat_u16)}] = {{")
    for i in range(0, len(flat_u16), 16):
        lines.append("  " + ",".join(f"0x{int(v):04x}" for v in flat_u16[i:i + 16]) + ",")
    lines.append("};")


def generate_extra_assets(src_dir):
    Image.fromarray(make_earth_map(), "RGB").save(os.path.join(src_dir, "earth_map.png"))
    Image.fromarray(make_moon_map(), "RGB").save(os.path.join(src_dir, "moon_map.png"))
    Image.fromarray(make_xmas_tree(), "RGB").save(os.path.join(src_dir, "xmas_tree.png"))
    Image.fromarray(make_xmas_bg(), "RGB").save(os.path.join(src_dir, "xmas_bg.png"))
    Image.fromarray(make_pet_bg(), "RGB").save(os.path.join(src_dir, "pet_bg.png"))
    for f, c in enumerate(make_cat_frames()):
        Image.fromarray(c, "RGB").save(os.path.join(src_dir, f"cat_{f}.png"))
    for f, c in enumerate(make_bunny_frames()):
        Image.fromarray(c, "RGB").save(os.path.join(src_dir, f"bunny_{f}.png"))
    for f, c in enumerate(make_butterfly_frames()):
        Image.fromarray(c, "RGB").save(os.path.join(src_dir, f"butterfly_{f}.png"))
    print("extra PNG assets written")


def append_to_header(lines, emit_array, load_sprite_rgb, src_dir):
    lines.append("// ---------- 多场景扩展素材 ----------")
    w, h = emit_array("TEX_EARTH", load_sprite_rgb(os.path.join(src_dir, "earth_map.png")))
    emit_raw_u16(lines, "MAP_EARTH", make_projection_table(R_EARTH, w, h, 20.0).ravel())
    lines += [f"#define MAP_EARTH_SPAN {2 * R_EARTH + 1}", f"#define MAP_EARTH_R {R_EARTH}",
              f"#define TEX_EARTH_W {w}", f"#define TEX_EARTH_H {h}", ""]

    w, h = emit_array("TEX_MOON", load_sprite_rgb(os.path.join(src_dir, "moon_map.png")))
    emit_raw_u16(lines, "MAP_MOON", make_projection_table(R_MOON, w, h, 8.0).ravel())
    lines += [f"#define MAP_MOON_SPAN {2 * R_MOON + 1}", f"#define MAP_MOON_R {R_MOON}",
              f"#define TEX_MOON_W {w}", f"#define TEX_MOON_H {h}", ""]

    w, h = emit_array("SPR_XMAS_TREE", load_sprite_rgb(os.path.join(src_dir, "xmas_tree.png")))
    lines += [f"#define SPR_XMAS_TREE_W {w}", f"#define SPR_XMAS_TREE_H {h}"]
    lp = ["{%d,%d}" % (x, y) for x, y in XMAS_LIGHTS]
    lines.append("static const uint8_t PROGMEM XMAS_LIGHT_POS[][2] = {" + ",".join(lp) + "};")
    lines += [f"#define XMAS_LIGHT_COUNT {len(XMAS_LIGHTS)}", f"#define XMAS_OX {XMAS_OX}", f"#define XMAS_OY {XMAS_OY}", ""]

    emit_array("SPR_XMAS_BG", load_sprite_rgb(os.path.join(src_dir, "xmas_bg.png")))
    emit_array("SPR_PET_BG", load_sprite_rgb(os.path.join(src_dir, "pet_bg.png")))

    ccols = []
    for f in range(4):
        w, h = emit_array(f"SPR_CAT_{f}", load_sprite_rgb(os.path.join(src_dir, f"cat_{f}.png")))
        ccols.append(f"SPR_CAT_{f}")
    lines.append("static const uint16_t* const SPR_CAT[4] = {" + ",".join(ccols) + "};")
    lines += [f"#define SPR_CAT_W {w}", f"#define SPR_CAT_H {h}", ""]

    bcols = []
    for f in range(2):
        w, h = emit_array(f"SPR_BUNNY_{f}", load_sprite_rgb(os.path.join(src_dir, f"bunny_{f}.png")))
        bcols.append(f"SPR_BUNNY_{f}")
    lines.append("static const uint16_t* const SPR_BUNNY[2] = {" + ",".join(bcols) + "};")
    lines += [f"#define SPR_BUNNY_W {w}", f"#define SPR_BUNNY_H {h}", ""]

    fcols = []
    for f in range(2):
        w, h = emit_array(f"SPR_BFLY_{f}", load_sprite_rgb(os.path.join(src_dir, f"butterfly_{f}.png")))
        fcols.append(f"SPR_BFLY_{f}")
    lines.append("static const uint16_t* const SPR_BFLY[2] = {" + ",".join(fcols) + "};")
    lines += [f"#define SPR_BFLY_W {w}", f"#define SPR_BFLY_H {h}", ""]


# ================= 电脑端预览 =================
def _draw_3d_body(canvas, tex, table, cx, cy, R, rot_u, bright_pct=100):
    span = 2 * R + 1
    th, tw = tex.shape[:2]
    # 预计算 7 档明暗缩放的查表图，加速
    luts = [(tex.astype(np.float32) * (SHADE_PCT[k] / 100.0 * bright_pct / 100.0)).clip(0, 255).astype(np.uint8)
            for k in range(7)]
    for iy in range(span):
        yy = cy - R + iy
        if yy < 0 or yy >= 240:
            continue
        row = table[iy]
        for ix in range(span):
            e = int(row[ix])
            if e == 0xFFFF:
                continue
            xx = cx - R + ix
            if xx < 0 or xx >= 240:
                continue
            u = (int(e & 0x7F) + rot_u) % tw
            v = (e >> 7) & 0x3F
            sh = (e >> 13) & 7
            canvas[yy, xx] = luts[sh][v % th, u]


def make_scene_previews(src_dir, out_dir, fish_frame_fn):
    rng = np.random.default_rng(3)
    stars = [(int(rng.integers(10, 230)), int(rng.integers(10, 230)), int(rng.integers(0, 100))) for _ in range(110)]
    etex = np.array(Image.open(os.path.join(src_dir, "earth_map.png")).convert("RGB"))
    mtex = np.array(Image.open(os.path.join(src_dir, "moon_map.png")).convert("RGB"))
    etab = make_projection_table(R_EARTH, EARTH_MAP_W, EARTH_MAP_H, 20.0)
    mtab = make_projection_table(R_MOON, MOON_MAP_W, MOON_MAP_H, 8.0)

    def earth_frame(t):
        a = np.zeros((240, 240, 3), np.uint8)
        a[:, :] = (3, 5, 14)
        for sx, sy, ph in stars:
            if math.sin(t * 2 + ph) > -0.2:
                b = 120 + int(90 * (0.5 + 0.5 * math.sin(t * 3 + ph)))
                a[sy, sx] = (b, b, min(255, b + 20))
        yy, xx = np.mgrid[0:240, 0:240]
        d = np.hypot(xx - 120, yy - 120)
        a[d < R_EARTH + 9] = (8, 26, 72)
        a[d < R_EARTH + 5] = (12, 48, 120)
        ang = t * 0.55
        mx = int(120 + 96 * math.cos(ang)); my = int(120 + 30 * math.sin(ang))
        mz = math.sin(ang)
        erot = int(t * 9); mrot = int(t * 4)
        if mz < 0:
            _draw_3d_body(a, mtex, mtab, mx, my, R_MOON, mrot, 65)
            _draw_3d_body(a, etex, etab, 120, 120, R_EARTH, erot, 100)
        else:
            _draw_3d_body(a, etex, etab, 120, 120, R_EARTH, erot, 100)
            _draw_3d_body(a, mtex, mtab, mx, my, R_MOON, mrot, 100)
        a[:10, :] = 0; a[-10:, :] = 0; a[:, :10] = 0; a[:, -10:] = 0
        return Image.fromarray(a, "RGB")

    def blit_rgb(bg, spr, ox, oy, flip=False):
        for y in range(spr.shape[0]):
            yy = oy + y
            if yy < 0 or yy >= 240:
                continue
            for x in range(spr.shape[1]):
                c = spr[y, (spr.shape[1] - 1 - x) if flip else x]
                if (c == 0).all():
                    continue
                xx = ox + x
                if 0 <= xx < 240:
                    bg[yy, xx] = c

    def xmas_frame(t):
        bg = np.array(Image.open(os.path.join(src_dir, "xmas_bg.png")).convert("RGB"))
        tree = np.array(Image.open(os.path.join(src_dir, "xmas_tree.png")).convert("RGB"))
        blit_rgb(bg, tree, XMAS_OX, XMAS_OY)
        cols = [(255, 70, 70), (255, 205, 60), (80, 230, 255), (190, 110, 255), (90, 255, 120)]
        for i, (lx, ly) in enumerate(XMAS_LIGHTS):
            cc = cols[(int(t * 2.5) + i) % len(cols)]
            xx, yy = XMAS_OX + lx, XMAS_OY + ly
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    if dx * dx + dy * dy <= 8:
                        tx, ty = xx + dx, yy + dy
                        if 0 <= tx < 240 and 0 <= ty < 240:
                            bg[ty, tx] = (np.array(cc) * 0.32).astype(np.uint8)
            bg[yy, xx] = tuple(min(255, v + 90) for v in cc)
            bg[yy, xx + 1] = cc
        sx, sy = XMAS_OX + 48, XMAS_OY + 9
        br = 0.65 + 0.35 * math.sin(t * 3.2)
        for k in range(1, 8):
            v = tuple(int(min(255, c * br)) for c in (255, 215, 80))
            if sy - k >= 0: bg[sy - k, sx] = v
            if sy + k < 240: bg[sy + k, sx] = v
            if sx - k >= 0: bg[sy, sx - k] = v
            if sx + k < 240: bg[sy, sx + k] = v
        for dx, dy in [(-2, -2), (2, -2), (-2, 2), (2, 2), (-4, -4), (4, -4), (-4, 4), (4, 4)]:
            bg[sy + dy, sx + dx] = (255, 220, 110)
        bg[sy, sx] = (255, 255, 230)
        for i in range(65):
            spd = 14 + (i * 7) % 20
            yy = int((i * 29 + spd * t) % 226)
            xx = int((i * 53 + 10 * math.sin(t * 1.3 + i)) % 236)
            bg[yy, xx] = (220, 232, 250)
        bg[:10, :] = 0; bg[-10:, :] = 0; bg[:, :10] = 0; bg[:, -10:] = 0
        return Image.fromarray(bg, "RGB")

    cats = [np.array(Image.open(os.path.join(src_dir, f"cat_{f}.png")).convert("RGB")) for f in range(4)]
    bunnies = [np.array(Image.open(os.path.join(src_dir, f"bunny_{f}.png")).convert("RGB")) for f in range(2)]
    bflies = [np.array(Image.open(os.path.join(src_dir, f"butterfly_{f}.png")).convert("RGB")) for f in range(2)]

    def pet_frame(t):
        bg = np.array(Image.open(os.path.join(src_dir, "pet_bg.png")).convert("RGB"))
        cyc = math.fmod(t, 3.2)
        jumping = 2.0 <= cyc <= 2.6
        bx = 120 + 66 * math.sin(t * 1.1)
        by = 86 + 22 * math.sin(t * 2.3)
        if cyc > 2.6:
            by -= 32 * math.exp(-(cyc - 2.6) * 3.0)
        cat_base_x = 110 + 58 * math.sin(t * 1.1)
        cat_y = 168
        cf = int(t * 2) % 2
        if jumping:
            k = (cyc - 2.0) / 0.6
            cat_y -= int(56 * 4 * k * (1 - k))
            cf = 2 if k < 0.5 else 3
        flip = math.cos(t * 1.1) < 0
        blit_rgb(bg, cats[cf], int(cat_base_x - 16), int(cat_y - 18), flip)
        rk = math.fmod(t, 1.4)
        rh = int(24 * 4 * (rk / 0.45) * (1 - rk / 0.45)) if rk < 0.45 else 0
        rx = int(46 + 20 * math.sin(t * 0.7))
        blit_rgb(bg, bunnies[1 if rh > 2 else 0], rx - 12, 196 - rh - 13)
        blit_rgb(bg, bflies[int(t * 12) % 2], int(bx) - 6, int(by) - 6)
        bg[:10, :] = 0; bg[-10:, :] = 0; bg[:, :10] = 0; bg[:, -10:] = 0
        return Image.fromarray(bg, "RGB")

    def make_city_sky():
        r2 = np.random.default_rng(88)
        bg = np.zeros((240, 240, 3), np.uint8)
        for y in range(240):
            bg[y, :] = (4 + y // 32, 6 + y // 26, 16 + y // 9)
        for sx, sy, ph in stars[:60]:
            bg[sy, sx] = (105, 115, 155)
        x = 0
        while x < 240:
            w = int(r2.integers(14, 28)); h = int(r2.integers(28, 70))
            we = min(240, x + w)
            bg[240 - h:240, x:we] = (13, 19, 34)
            bg[240 - h, x:we] = (20, 28, 48)
            if h > 50:
                bg[240 - h - 1, x + 2] = (200, 60, 60)
            for wy in range(240 - h + 4, 236, 6):
                for wx in range(x + 3, max(x + 3, we - 3), 5):
                    if r2.random() < 0.32 and 0 <= wx < 240:
                        bg[wy:wy + 2, wx] = (215, 172, 82)
            x += w
        return bg

    class PS:
        __slots__ = ("x", "y", "vx", "vy", "life", "max_l", "c", "kind")
        def __init__(s, x, y, vx, vy, life, c, kind=0):
            s.x, s.y, s.vx, s.vy, s.life, s.max_l, s.c, s.kind = x, y, vx, vy, life, life, c, kind

    def simulate_fireworks(step=0.15, n_frames=16):
        parts = []
        themes = [(255, 95, 80), (90, 225, 255), (255, 205, 70), (200, 110, 255), (100, 255, 140), (255, 140, 210)]
        rr = np.random.default_rng(19)
        next_launch = 0.0
        theme_i = 0
        dt_s = 1.0 / 60.0
        warmup_steps = int(2.2 / dt_s)
        gap_steps = max(1, int(round(step / dt_s)))
        total_steps = warmup_steps + gap_steps * n_frames
        snaps = {}
        snap_idx = 0

        def spawn(x, y, vx, vy, life, c, kind=0):
            parts.append(PS(x, y, vx, vy, life, c, kind))

        def explode(bx, by, theme):
            style = int(rr.integers(0, 4))
            if style == 2:  # 心形
                for i in range(76):
                    a = i * 2 * math.pi / 76
                    hx = 16 * (math.sin(a) ** 3)
                    hy = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
                    sp = 5.0 + float(rr.uniform(-0.35, 0.35))
                    spawn(bx, by, hx * sp, hy * sp, float(rr.uniform(1.6, 2.2)), theme)
            elif style == 1:  # 双环
                for i in range(36):
                    a = i * 2 * math.pi / 36
                    spawn(bx, by, math.cos(a) * 42, math.sin(a) * 42, 1.9, (255, 230, 150))
                for i in range(60):
                    a = i * 2 * math.pi / 60
                    spawn(bx, by, math.cos(a) * 88, math.sin(a) * 88, 2.2, theme)
            else:  # 圆球 / 大菊
                sp_base = 88 if style == 0 else 68
                for i in range(84):
                    a = i * 2 * math.pi / 84 + float(rr.uniform(-0.03, 0.03))
                    sp = sp_base * float(rr.uniform(0.85, 1.08))
                    spawn(bx, by, math.cos(a) * sp, math.sin(a) * sp, float(rr.uniform(1.6, 2.5)), theme)

        for s_i in range(total_steps):
            t = s_i * dt_s
            if t >= next_launch:
                next_launch = t + float(rr.uniform(0.38, 0.62))
                spawn(float(rr.uniform(52, 188)), 232, float(rr.uniform(-10, 10)), -(305.0 + float(rr.uniform(0, 65))), 3.0,
                      themes[theme_i % len(themes)], 1)
                theme_i += 1
            alive = []
            for p in parts:
                if p.kind == 1:  # 火箭 g=380
                    p.vy += 380 * dt_s
                    p.x += p.vx * dt_s; p.y += p.vy * dt_s
                    p.life -= dt_s
                    if int(s_i) % 2 == 0:
                        spawn(p.x, p.y + 2, float(rr.uniform(-6, 6)), float(rr.uniform(10, 25)), 0.32, (255, 195, 95), 2)
                    if p.vy >= -25 or p.y < 36:
                        explode(p.x, p.y, p.c)
                        continue
                else:
                    p.vy += 32 * dt_s
                    damp = max(0.0, 1 - 1.25 * dt_s)
                    p.vx *= damp; p.vy *= damp
                    p.x += p.vx * dt_s; p.y += p.vy * dt_s
                    p.life -= dt_s
                if p.life > 0 and 8 < p.x < 232 and p.y < 236:
                    alive.append(p)
            parts = alive
            if s_i >= warmup_steps and (s_i - warmup_steps) % gap_steps == 0 and snap_idx < n_frames:
                bg = make_city_sky()
                for p in parts:
                    px = int(p.x); py = int(p.y)
                    if not (11 <= px < 229 and 11 <= py < 229):
                        continue
                    ratio = max(0.0, min(1.0, p.life / p.max_l))
                    if p.kind == 1:
                        col = (255, 235, 175)
                    elif p.kind == 2:
                        mul = ratio * 0.85
                        col = (int(255 * mul), int(190 * mul), int(95 * mul))
                    else:
                        if ratio < 0.28 and ((px + py + snap_idx) % 3 == 0):
                            continue  # 尾期闪烁
                        mul = min(1.0, (40.0 + 75.0 * ratio) / 100.0)
                        if ratio > 0.9:
                            col = (255, 245, 225)
                        else:
                            col = (int(min(255, p.c[0] * mul + 15)), int(min(255, p.c[1] * mul + 15)), int(min(255, p.c[2] * mul + 15)))
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = px + dx, py + dy
                        if 10 <= nx < 230 and 10 <= ny < 230:
                            cur = bg[ny, nx].astype(int)
                            add = (int(col[0] * 0.25), int(col[1] * 0.25), int(col[2] * 0.25))
                            bg[ny, nx] = tuple(min(255, cur[k] + add[k]) for k in range(3))
                    cur = bg[py, px].astype(int)
                    bg[py, px] = tuple(min(255, cur[k] + col[k]) for k in range(3))
                snaps[snap_idx] = bg.copy()
                snap_idx += 1

        return [Image.fromarray(snaps[i], "RGB") for i in range(n_frames)]

    fw_snaps = simulate_fireworks(step=0.15, n_frames=16)
    fish_prev = fish_frame_fn(0.4).convert("RGB")
    grid = Image.new("RGB", (1130, 820), (16, 18, 26))
    dr = ImageDraw.Draw(grid)
    titles = [
        "1. Aquarium (fish)",
        "2. Earth & Moon",
        "3. Christmas Tree",
        "4. Pet Playground (cat+rabbit)",
        "5. Particle Fireworks",
        "BOOT short=Next  /  hold=Bonus",
    ]
    imgs = [fish_prev, earth_frame(1.2), xmas_frame(0.8), pet_frame(0.6), fw_snaps[10], fw_snaps[14]]
    titles[5] = "Fireworks (another moment)"
    for i in range(6):
        x0 = 15 + (i % 3) * 370
        y0 = 12 + (i // 3) * 405
        dr.text((x0 + 4, y0 + 4), titles[i], fill=(225, 232, 245))
        grid.paste(imgs[i].resize((350, 350), Image.NEAREST), (x0, y0 + 26))
    grid.save(os.path.join(out_dir, "scenes_overview.png"))

    gif_frames = []
    for tv in [0.2, 0.7, 1.2, 1.7, 2.2, 2.7, 3.2, 3.7]:
        gif_frames.append(fish_frame_fn(tv).convert("RGB"))
    for tv in [0.0, 0.35, 0.7, 1.05, 1.4, 1.75, 2.1, 2.45]:
        gif_frames.append(earth_frame(tv))
    for tv in [0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75]:
        gif_frames.append(xmas_frame(tv))
    for tv in [1.7, 1.95, 2.1, 2.2, 2.3, 2.4, 2.7, 3.0]:
        gif_frames.append(pet_frame(tv))
    for k in range(16):
        gif_frames.append(fw_snaps[k])
    scaled = [im.resize((360, 360), Image.NEAREST) for im in gif_frames]
    scaled[0].save(os.path.join(out_dir, "scenes_tour.gif"), save_all=True,
                   append_images=scaled[1:], duration=160, loop=0)
    print("scene previews written")