"""Render 3MF previews with numpy + Pillow using a z-buffer rasterizer."""
import sys, zipfile, xml.etree.ElementTree as ET
import numpy as np
from PIL import Image, ImageDraw, ImageFont

NS = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
PATH = sys.argv[1]
OUT = sys.argv[2]

z = zipfile.ZipFile(PATH)
root = ET.fromstring(z.read("3D/3dmodel.model"))
objects = {}
for obj in root.findall(".//m:object", NS):
    oid = int(obj.attrib["id"])
    name = obj.attrib.get("name", f"obj{oid}")
    mesh = obj.find("m:mesh", NS)
    if mesh is None:
        continue
    verts = [(float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"]))
             for v in mesh.find("m:vertices", NS)]
    tris = [(int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"]))
            for t in mesh.find("m:triangles", NS)]
    objects[oid] = {"name": name, "v": np.array(verts, np.float32), "t": np.array(tris, np.int32)}

items = []
for it in root.findall(".//m:build/m:item", NS):
    oid = int(it.attrib["objectid"])
    m = np.array([float(x) for x in it.attrib.get("transform", "1 0 0 0 1 0 0 0 1 0 0 0").split()], np.float32)
    R = m[:9].reshape(3, 3)
    T = m[9:12]
    v = objects[oid]["v"] @ R.T + T
    items.append({"name": objects[oid]["name"], "v": v, "t": objects[oid]["t"]})

for p in items:
    v = p["v"]
    size = v.max(0) - v.min(0)
    print(f'{p["name"]}: bbox {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm')

COLORS = {
    "One-piece upper": (212, 224, 240),
    "USB bottom tray": (255, 190, 110),
    "C3 locating keeper": (120, 214, 150),
    "TFT locating rail 1": (246, 150, 185),
    "TFT locating rail 2": (150, 185, 255),
}

def load_font(sz):
    for fp in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\segoeui.ttf"):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:
            pass
    return ImageFont.load_default()

def render(parts, size=(1400, 1000), az=35, el=28, bg=(24, 27, 34), colors=None,
           labels=False, zoom=1.0, title=None):
    W, H = size
    az, el = np.deg2rad(az), np.deg2rad(el)
    d = np.array([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)])
    f = -d
    right = np.cross(f, np.array([0, 0, 1.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, f)
    allv = np.concatenate([p["v"] for p in parts])
    sx_all = allv @ right
    sy_all = allv @ up
    cx, cy = (sx_all.min() + sx_all.max()) / 2, (sy_all.min() + sy_all.max()) / 2
    span = max(sx_all.max() - sx_all.min(), (sy_all.max() - sy_all.min()) * W / H)
    scale = W * 0.86 / span * zoom
    zbuf = np.full((H, W), -1e9, np.float32)
    cbuf = np.zeros((H, W, 3), np.uint8)
    cbuf[:, :] = bg
    light = d * 0.72 + np.array([0, 0.25, 0.35])
    light /= np.linalg.norm(light)
    for p in parts:
        v = p["v"]
        col = np.array((colors or {}).get(p["name"], (200, 200, 200)), np.float32)
        tri = v[p["t"]]
        n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        ln = np.linalg.norm(n, axis=1)
        ln[ln == 0] = 1
        n = n / ln[:, None]
        shade = 0.30 + 0.70 * np.abs(n @ light)
        sx = (tri[:, :, :] @ right - cx) * scale + W / 2
        sy = H - ((tri[:, :, :] @ up - cy) * scale + H / 2)
        sd = tri[:, :, :] @ d
        for i in range(len(tri)):
            x0, x1, x2 = sx[i]
            y0, y1, y2 = sy[i]
            minx = max(int(np.floor(min(x0, x1, x2))), 0)
            maxx = min(int(np.ceil(max(x0, x1, x2))), W - 1)
            miny = max(int(np.floor(min(y0, y1, y2))), 0)
            maxy = min(int(np.ceil(max(y0, y1, y2))), H - 1)
            if minx > maxx or miny > maxy:
                continue
            den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(den) < 1e-9:
                continue
            xs = np.arange(minx, maxx + 1)
            ys = np.arange(miny, maxy + 1)
            X, Y = np.meshgrid(xs, ys)
            w0 = ((y1 - y2) * (X - x2) + (x2 - x1) * (Y - y2)) / den
            w1 = ((y2 - y0) * (X - x2) + (x0 - x2) * (Y - y2)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
            if not inside.any():
                continue
            dep = w0 * sd[i, 0] + w1 * sd[i, 1] + w2 * sd[i, 2]
            zsub = zbuf[miny:maxy + 1, minx:maxx + 1]
            upd = inside & (dep > zsub)
            if not upd.any():
                continue
            zsub[upd] = dep[upd]
            csub = cbuf[miny:maxy + 1, minx:maxx + 1]
            csub[upd] = np.clip(col * shade[i], 0, 255).astype(np.uint8)
    img = Image.fromarray(cbuf, "RGB")
    dr = ImageDraw.Draw(img)
    if title:
        font = load_font(28)
        dr.rectangle([0, 0, W, 48], fill=(16, 18, 22))
        dr.text((16, 8), title, font=font, fill=(235, 240, 248))
    if labels:
        font = load_font(22)
        y = H - 36
        x = 16
        for p in parts:
            c = (colors or {}).get(p["name"], (200, 200, 200))
            dr.rectangle([x, y + 4, x + 18, y + 22], fill=c)
            dr.text((x + 26, y), p["name"], font=font, fill=(225, 230, 240))
            x += 26 + dr.textlength(p["name"], font=font) + 26
    return img

plate = render(items, size=(1500, 1000), az=38, el=32, colors=COLORS, labels=True,
               title="forthedreammia/cyber-aquarium  compact30-final.3mf  (5 parts)")
plate.save(OUT + r"\compact30_plate.png")

upper = [p for p in items if p["name"] == "One-piece upper"]
views = [("Isometric", 38, 30), ("Back", 218, 30), ("Top", 0, 89.5), ("Side", 90, 6)]
tiles = []
for name, az, el in views:
    im = render(upper, size=(760, 620), az=az, el=el, colors=COLORS, title=name, zoom=1.12)
    tiles.append(im)
grid = Image.new("RGB", (1520, 1240), (24, 27, 34))
for i, im in enumerate(tiles):
    grid.paste(im, ((i % 2) * 760, (i // 2) * 620))
grid.save(OUT + r"\compact30_upper_views.png")

tray = [p for p in items if p["name"] == "USB bottom tray"]
render(tray, size=(900, 760), az=38, el=34, colors=COLORS, title="USB bottom tray", zoom=1.15).save(OUT + r"\compact30_tray.png")
print("saved")