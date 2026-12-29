#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
一键在本地生成「25.4mm 棱镜版一盘 6 件打印文件」：
  1) 从原作者 GitHub 仓库下载原厂 compact30-final.3mf（仅保存在你自己电脑上供个人使用）；
  2) 读取同目录上级 ../prism_adapter_25.4mm.stl（本项目原创 25.4mm 转接框）；
  3) 紧凑排布 6 个零件到同一热床盘（互不重叠、全部 Z=0 贴床，A1 mini 也能打），
     输出 cyber-aquarium-25.4mm-plate.3mf 到 enclosure/ 目录。

只使用 Python 标准库，无需 pip 安装任何依赖。
"""
import io
import os
import struct
import sys
import urllib.request
import zipfile
import xml.etree.ElementTree as ET

UPSTREAM_URL = "https://raw.githubusercontent.com/forthedreammia/cyber-aquarium/HEAD/enclosure/compact30-final.3mf"
HERE = os.path.dirname(os.path.abspath(__file__))
ENC_DIR = os.path.dirname(HERE)
STL_PATH = os.path.join(ENC_DIR, "prism_adapter_25.4mm.stl")
OUT_PATH = os.path.join(ENC_DIR, "cyber-aquarium-25.4mm-plate.3mf")
CACHE_PATH = os.path.join(HERE, "compact30-final.upstream.3mf")

NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
ET.register_namespace("", NS)


def q(tag):
    return f"{{{NS}}}{tag}"


def read_stl(path):
    raw = open(path, "rb").read()
    if len(raw) < 84:
        raise RuntimeError("STL file too small")
    ntri = struct.unpack_from("<I", raw, 80)[0]
    if len(raw) != 84 + 50 * ntri:
        raise RuntimeError(f"Invalid binary STL size: {len(raw)} (expected {84 + 50 * ntri})")
    verts = []
    vmap = {}
    tris = []
    for i in range(ntri):
        off = 84 + i * 50
        vals = struct.unpack_from("<12fH", raw, off)
        ids = []
        for k in range(3):
            p = vals[3 + 3 * k: 6 + 3 * k]
            key = (round(p[0], 4), round(p[1], 4), round(p[2], 4))
            if key not in vmap:
                vmap[key] = len(verts)
                verts.append(key)
            ids.append(vmap[key])
        tris.append(tuple(ids))
    return verts, tris


def download_upstream():
    print("[1/4] 正在从原作者 GitHub 仓库获取原厂外壳模型 ...")
    req = urllib.request.Request(UPSTREAM_URL, headers={"User-Agent": "cyber-aquarium-diy-builder"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    # 校验是合法 zip 且含 3D/3dmodel.model
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if "3D/3dmodel.model" not in z.namelist():
            raise RuntimeError("下载到的文件不是有效的 3MF")
    with open(CACHE_PATH, "wb") as f:
        f.write(data)
    print(f"      已保存到本地缓存: {CACHE_PATH}")
    return data


def main():
    if not os.path.exists(STL_PATH):
        raise RuntimeError(f"找不到转接框文件: {STL_PATH}")

    if os.path.exists(CACHE_PATH):
        print("[1/4] 检测到本地已有原厂模型缓存，直接使用（不重复下载）")
        upstream_bytes = open(CACHE_PATH, "rb").read()
    else:
        upstream_bytes = download_upstream()

    print("[2/4] 读取 25.4mm 转接框 STL ...")
    verts, tris = read_stl(STL_PATH)

    print("[3/4] 合并并紧凑排布 6 个零件 ...")
    with zipfile.ZipFile(io.BytesIO(upstream_bytes)) as z:
        content_types = z.read("[Content_Types].xml")
        rels = z.read("_rels/.rels")
        xml_bytes = z.read("3D/3dmodel.model")

    root = ET.fromstring(xml_bytes)
    resources = root.find(q("resources"))
    build = root.find(q("build"))

    # 与本地验证一致的紧凑摆盘（全部 Z=0 贴床，间距 >=12mm，总占地约 129x117mm）
    placements = {
        "1": (34.0, 41.76, 0.0),      # One-piece upper: 顶面贴床、大开口朝上
        "2": (100.0, 38.5, 0.0),      # USB bottom tray
        "3": (23.7, 107.71, 10.2),    # C3 locating keeper
        "4": (58.6, 104.01, 0.0),     # TFT locating rail 1
        "5": (81.8, 104.01, 0.0),     # TFT locating rail 2
    }
    for item in build.findall(q("item")):
        oid = item.attrib["objectid"]
        if oid not in placements:
            raise RuntimeError(f"原厂 3MF 结构变化，未识别的零件 id={oid}，请联系作者或检查更新")
        tx, ty, tz = placements[oid]
        item.attrib["transform"] = f"1 0 0 0 1 0 0 0 1 {tx} {ty} {tz}"

    max_id = max(int(o.attrib["id"]) for o in resources.findall(q("object")))
    new_id = str(max_id + 1)
    obj = ET.SubElement(resources, q("object"), {"id": new_id, "name": "Prism adapter 25.4mm", "type": "model"})
    mesh = ET.SubElement(obj, q("mesh"))
    v_el = ET.SubElement(mesh, q("vertices"))
    for x, y, zv in verts:
        ET.SubElement(v_el, q("vertex"), {"x": f"{x:.4f}", "y": f"{y:.4f}", "z": f"{zv:.4f}"})
    t_el = ET.SubElement(mesh, q("triangles"))
    for a, b, c in tris:
        ET.SubElement(t_el, q("triangle"), {"v1": str(a), "v2": str(b), "v3": str(c)})

    ET.SubElement(build, q("item"), {
        "objectid": new_id,
        "transform": "1 0 0 0 1 0 0 0 1 118.3 101.26 0",
    })

    new_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(OUT_PATH, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        zout.writestr("[Content_Types].xml", content_types)
        zout.writestr("_rels/.rels", rels)
        zout.writestr("3D/3dmodel.model", new_xml)

    print(f"[4/4] 成功生成一盘 6 件打印文件：\n      {OUT_PATH}")
    print("      用 Bambu Studio 直接打开它即可切片（导入弹窗若询问预设，选“仅导入几何体”）。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\n[出错] {e}", file=sys.stderr)
        print("如果你当前网络无法访问 raw.githubusercontent.com，可以手动从下面地址下载 compact30-final.3mf，", file=sys.stderr)
        print(f"放到这个目录：{HERE}（文件名改为 compact30-final.upstream.3mf），再重新双击运行。", file=sys.stderr)
        sys.exit(1)
