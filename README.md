# 赛博鱼缸 DIY · 棱镜全息桌面摆件（ESP32-C3 + 30mm 分光棱镜）

用 **ESP32-C3 SuperMini + 1.54 寸 240×240 ST7789 屏 + 30mm 立方分光棱镜 + 3D 打印外壳**做的赛博鱼缸/棱镜悬浮桌面摆件。包含**从零编写的五场景固件**（不依赖 Adafruit GFX 库，仅使用 Arduino 自带 `SPI` 驱动 ST7789）、可复用像素素材生成脚本、分步教程与拓竹 3D 打印实操指南。

> **本仓库默认主推方案：30mm 分光棱镜（原厂 5 件套直打，无需转接框）**。
> 如果你手上已经是 **25.4mm 棱镜**，也有现成的 3D 打印转接框兼容方案，见下文「备选方案」。

## ✨ 效果预览（五场景均由本工程固件实际渲染生成）

| 场景 0：赛博鱼缸 | 场景 1：地球月球 | 场景 2：圣诞树 |
| --- | --- | --- |
| ![场景 0 鱼缸](firmware/assets_src/preview_s0_aquarium.gif) | ![场景 1 地球月球](firmware/assets_src/preview_s1_earth.gif) | ![场景 2 圣诞树](firmware/assets_src/preview_s2_xmas.gif) |
| **场景 3：萌宠乐园** | **场景 4：粒子烟花** | **五场景总览** |
| ![场景 3 萌宠](firmware/assets_src/preview_s3_pets.gif) | ![场景 4 烟花](firmware/assets_src/preview_s4_fireworks.gif) | ![总览](firmware/assets_src/cpp_scenes_overview.png) |

> 注：以上动图为本机模拟器运行同一 C++ 固件代码录制的 240×240 逐帧画面（非真机拍摄；叠加棱镜后的悬浮效果取决于光学摆放）。

## 🧰 硬件清单（30mm 主推）

| 部件 | 规格 / 关键词 | 参考价 | 备注 |
| --- | --- | --- | --- |
| 开发板 + 屏幕 | ESP32-C3 SuperMini + 1.54 寸 TFT（ST7789、240×240、8 针 SPI）套件 | ~35.9 元 | 常见「赛博鱼缸 DIY 套件 ESP32-C3 SuperMini 直连基础版」 |
| 分光棱镜（主选） | **立方体分光棱镜 30mm（30×30×30mm）**，半透半反、分光比 5:5 / 50:50 | ~13~25 元 | 搜「**分光棱镜 30mm 赛博鱼缸**」；别买成三棱镜或 25.4mm（25.4mm = 1 英寸） |
| 杜邦线 | 母对母杜邦线（8 根以上） | 已有 | 屏幕 8 针连接开发板 |
| 固定螺丝 | **M2×8 自攻螺丝 6 颗 + M2×5 自攻螺丝 2 颗** | ~几元 | 建议各多备 3~5 颗，配 PH0 精密十字螺丝刀 |
| 外壳与棱镜 | 原厂 5 件套 3D 打印外壳 + **30mm 棱镜** | 实验室打印 | 只用 **5 个零件**，棱镜直接放在顶面内托台上 |
| 背光可选二极管 | 稳压二极管/普通二极管（串在背光电路里，可选） | 可省 | 默认按 GPIO3 直接驱动背光即可 |
| 3D 打印材料 | **黑色 PLA**（减少内壁反光，悬浮画面更干净） | 实验室 | A1 mini（180 热床）/ A1 / P1S / X1C 均能一盘放下原厂 5 件 |

> 若你选原厂预编译鱼缸固件（仅单鱼缸主题，可用 `esptool` 刷 `0x0`），原厂固件默认背光接 3.3V 常亮；若用**本仓库自写五场景固件**，背光 BLK 接 **GPIO3**（在 `main.cpp` 顶部 `TFT_BLK` 可改）。两套背光接法别混着用。

## 🔌 接线表（屏幕 8 针 ↔ ESP32-C3 SuperMini）

| 屏幕排针丝印 | 接到 ESP32-C3 GPIO | 说明 |
| --- | --- | --- |
| `GND` | `GND` | 共地 |
| `VCC` | `3V3` | 3.3V 供电 |
| `SCL` | `GPIO4` | SPI 时钟 |
| `SDA` | `GPIO6` | SPI 数据（MOSI） |
| `RST` | `GPIO10` | 屏幕复位 |
| `DC` | `GPIO5` | 数据/命令选择 |
| `CS` | `GPIO7` | 片选 |
| `BLK` | `GPIO3` | 背光控制（本固件默认由 GPIO3 点亮） |

## 🔧 自写固件（30mm 参数已配好）

- **入口源码**：[`firmware/src/main.cpp`](./firmware/src/main.cpp)（纯 Arduino 框架 + `SPI.h` 自写 ST7789 驱动，单文件约 33KB + 素材头 `assets.h`）。
- **已默认配好 30mm 棱镜**：`#define BORDER_PX 6`（遮一圈细边去漏光，有效画面约 26.2mm，完整落入 30mm 棱镜底面 30mm 范围内；若临时换 25.4mm 棱镜配转接框，改成 `10`）。
- **五个内置场景**（短按板载 **BOOT** 键 `<500ms` 循环切换，长按 `≥500ms` 触发彩蛋）：
  0. **赛博鱼缸**：像素鱼群游动、水母、气泡与浮尘（长按惊鱼逃散）；
  1. **地球月球**：自转地球 + 公转月球与星空（长按加速自转）；
  2. **圣诞树**：彩灯闪烁、飘雪、礼物（长按派对金纸屑）；
  3. **萌宠乐园**：小猫追蝴蝶、小兔子跳跃（长按逗猫爱心）；
  4. **粒子烟花**：城市夜景烟花绽放（长按心形双环烟花）。
- **自动轮播**：把 `main.cpp` 顶部 `#define AUTO_CYCLE_MS 0` 改成 `20000`，即可每 20 秒自动切下一个场景，不用去捅按键。
- **画面方向**：若装上外壳发现画面方向不对，改顶部 `#define SW_ROT`（0~3 四档）重新烧录。
- **未做硬件交叉编译说明**：代码中的五场景渲染、按键消抖与状态切换均已在本地 C++ 模拟器中实跑验证（上方的预览动图即实跑输出），并按 ESP32-C3 Arduino 接口编写；尚未在真实 ESP32-C3 板上烧录测试，首次烧录请按分步教程第 0~1 步先裸板跑通。

### 烧录与素材

- 详细 0~8 步新手教程、Arduino IDE / PlatformIO 配置、常见白屏/花屏排错：见 [`firmware/README.md`](./firmware/README.md) 与 [`firmware/tutorial/分步教程.md`](./firmware/tutorial/分步教程.md)。
- 工程根目录 `firmware/platformio.ini` 可直接用 VS Code + PlatformIO 打开 `firmware/` 目录编译烧录。

## 🖨️ 外壳 3D 打印（30mm 原厂五件套直打）

原厂外壳 `compact30-final.3mf` 来自 GitHub 项目 `forthedreammia/cyber-aquarium`（原仓库未附开源许可证，**请自行去原仓库下载供个人打印，本仓库不转载原厂 3MF**）。

**下载原厂 5 件套模型**：打开 `https://github.com/forthedreammia/cyber-aquarium` → `enclosure` → `compact30-final.3mf` → 右上角 **Download raw file**（直链：`https://raw.githubusercontent.com/forthedreammia/cyber-aquarium/HEAD/enclosure/compact30-final.3mf`）。

**为什么 30mm 方案最省事**：
- 原厂 3MF 里 **5 个零件已经排成一盘**（约 142×124mm，A1 mini 180 热床和 256 热床都能直接放下一盘）；
- **不用打转接框、不用跑脚本、不用挪位置**：拖进 Bambu Studio（如弹窗选“仅导入几何体”）→ 保持原厂姿态（上壳顶面贴床、大开口朝上，**不要翻面**）→ 黑色 PLA、0.2mm Standard、墙 3、免支撑 → 切片打印；
- 打完装完 5 个零件，**把 30mm 棱镜直接放到上壳顶面方孔里**（会落进 3.2mm 深的内托台，透光孔 27.6mm，棱镜 30mm 刚好架住）即完成。

👉 **完整图文步骤（Bambu Studio 每一步点哪、局域网直发 vs TF 小卡、取件弯折脱模、螺丝拧哪几颗）**：
- 网页版：[`enclosure/拓竹打印实操指南.md`](./enclosure/拓竹打印实操指南.md)
- 外壳尺寸与来源说明：[`enclosure/README.md`](./enclosure/README.md)

## 📦 备选方案：手头已经是 25.4mm 棱镜怎么办？

如果你的 25.4mm 棱镜已经到货、懒得退换，照样能用：
1. 除了原厂 5 件套外，**额外打印本仓库原创的转接框 STL**：[`enclosure/adapter_25_4mm_option/prism_adapter_25.4mm.stl`](./enclosure/adapter_25_4mm_option/prism_adapter_25.4mm.stl)（直接拖进 Bambu Studio 同盘空位一起切片，37mm 法兰贴床、免支撑，约 2.6g 料十几分钟）。
2. 装的时候把转接框细筒朝下插进上壳顶面 31mm 方孔，再把 25.4mm 棱镜放进框里。
3. 把 `main.cpp` 的 `BORDER_PX` 从 `6` 改回 `10` 重新烧录。

详细说明与装配剖面图见 [`enclosure/adapter_25_4mm_option/README.md`](./enclosure/adapter_25_4mm_option/README.md)。

## 📁 仓库目录结构

```text
cyber-aquarium-diy/
├── README.md                  # 本文件（项目总览、清单、接线、30mm 方案入口）
├── LICENSE                    # 本仓库原创代码/文档/素材的 MIT 许可证
├── THIRD_PARTY_NOTICES.md     # 第三方外壳来源、无 LICENSE 声明与本仓库处理方式
└── firmware/                  # 五场景自写固件（PlatformIO / Arduino 可用）
│   ├── platformio.ini
│   ├── README.md              # 固件编译、烧录、排错详细说明
│   ├── src/                   # main.cpp（含 30mm 默认 BORDER_PX=6）+ assets.h
│   ├── tools/                 # 像素素材生成脚本 make_assets.py / extra_assets.py
│   ├── tutorial/              # 分步教程（第0~8步）与阶段基线代码
│   └── assets_src/            # 原始像素 PNG 与预览 GIF/总览图
└── enclosure/                 # 3D 打印指南（不含原厂 3MF 原件）
    ├── README.md              # 外壳实测尺寸参数与来源说明
    ├── 拓竹打印实操指南.md      # 30mm 棱镜版拓竹切片/打印/装配图文步骤
    ├── compact30_plate.png     # 原厂 5 件渲染总览图
    ├── render_3mf.py          # 3MF 预览渲染脚本（numpy + Pillow）
    └── adapter_25_4mm_option/ # 备选：25.4mm 棱镜转接框 STL、示意图与说明
```

## 📜 版权与第三方说明

本仓库固件与全部五场景渲染代码均为独立编写（不基于第三方固件源码修改）。30mm 五件套基础外壳来自 `forthedreammia/cyber-aquarium`（原仓库无 LICENSE，本仓库不转载其模型原件，只给下载链接）；25.4mm 转接框为本项目独立建模的原创几何。详细声明见 [`THIRD_PARTY_NOTICES.md`](./THIRD_PARTY_NOTICES.md)。
