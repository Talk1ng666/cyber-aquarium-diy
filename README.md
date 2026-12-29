# 赛博鱼缸 · 棱镜全息小舞台（ESP32-C3 五场景 DIY）

基于 **ESP32-C3 SuperMini + 1.54 寸 240×240 ST7789 彩屏 + 25.4mm 分光棱镜** 制作的桌面棱镜全息小摆件。通过 45° 半反半透棱镜把屏幕画面反射成“悬浮在玻璃块里”的虚像。

本项目包含：
- **独立编写的五场景固件 v3**（只用 Arduino 核心自带 `SPI` 驱动屏幕，不依赖 Adafruit GFX 等第三方图形库，单文件好改）
- **25.4mm 分光棱镜专用 3D 打印转接框**（解决市面上 30mm 棱镜外壳塞不下 25.4mm 棱镜的问题）
- **拓竹（Bambu Lab）3D 打印实操指南**与一键生成一盘 6 件打印文件的脚本
- **完整的素材生成脚本、可编辑 PNG 素材库与 0~8 步图文教程**

> 说明：下方 GIF 均为将 `main.cpp` 在电脑上实跑渲染导出的真实画面（非手绘模拟）；棱镜悬浮光学图为原理合成示意（非实物实拍）。固件尚未做 ESP32-C3 真机交叉编译与实机烧录验证，首次点亮若遇白屏/方向或颜色偏差，可按参数表里的 `TFT_INVERT`、`SW_ROT` 调整。

---

## 效果预览

| 场景 0：赛博鱼缸（短按切换 / 长按惊鱼） | 场景 1：地球与月球（长按加速自转） |
| :---: | :---: |
| ![赛博鱼缸](docs/images/preview_s0_aquarium.gif) | ![地球与月球](docs/images/preview_s1_earth.gif) |

| 场景 2：圣诞树（长按彩灯派对） | 场景 3：萌宠乐园（长按逗猫） |
| :---: | :---: |
| ![圣诞树](docs/images/preview_s2_xmas.gif) | ![萌宠乐园](docs/images/preview_s3_pets.gif) |

| 场景 4：粒子烟花（长按心形双环礼花） | 棱镜悬浮光学原理（合成示意，非实拍） |
| :---: | :---: |
| ![粒子烟花](docs/images/preview_s4_fireworks.gif) | ![棱镜光学示意](docs/images/prism_effect_mockup.png) |

---

## 硬件清单与参考预算

| 部件 | 规格 | 参考价格 | 备注 |
| --- | --- | --- | --- |
| 主控开发板 | ESP32-C3 SuperMini（4MB Flash，直插基础套件） | ¥35.9（套件含屏） | 套件一般含 1.54 寸屏，注意选 **8 针 SPI ST7789** |
| 屏幕 | 1.54 寸 240×240 TFT，驱动 IC **ST7789**，8 针 SPI 接口 | 含在上方套件内 | 常见 PCB 约 32×43.7mm（若买 50mm 外壳需核对孔距） |
| 分光棱镜 | **25.4mm** 立方分光棱镜（半透半反 45° 斜面） | ¥16.8 | 四面磨边透明光学玻璃块 |
| 连接线 | 母对母杜邦线 × 8 | 已有 / 几元 | 一对一连接屏幕与开发板 |
| 外壳螺丝 | M2×8 自攻螺丝 ×6、M2×5 自攻螺丝 ×2 | 几元（多备几颗） | 配 PH0/PH1 小十字螺丝刀 |
| 供电 | Type-C 数据线 | 手机线即可 | 烧录与供电共用 |

> 核心电子件 + 棱镜约 **53 元**，外壳用实验室或家用 3D 打印机打 PLA（约 50g 料）即可。

## 接线（8 针对 8 线）

| ST7789 屏幕针脚 | ESP32-C3 SuperMini | 说明 |
| --- | --- | --- |
| VCC | **3V3** | 不要接 5V |
| GND | GND | 共地 |
| SCL / SCK | **GPIO4** | SPI 时钟 |
| SDA / DIN (MOSI) | **GPIO6** | SPI 数据 |
| CS | **GPIO7** | 片选 |
| DC | **GPIO5** | 数据/命令选择 |
| RES / RST | **GPIO10** | 复位 |
| BLK / BL | **GPIO3** | 背光（若个别屏接 GPIO3 重启可改接 3V3） |

- **BOOT 按键**：接在板载 **GPIO9**，固件用它做交互。
- **避坑引脚**：GPIO8（板载 LED）、GPIO18/GPIO19（USB D-/D+）不要拿来接屏幕信号。
- **接线前拔掉 USB 断电接线**，接好检查无误再上电。

---

## 快速上手

### 1. 烧录固件（`firmware/` 目录）

**方式 A：PlatformIO（推荐）**
1. VS Code 安装 `PlatformIO IDE` 扩展。
2. 用 VS Code 打开本仓库的 `firmware` 文件夹，点左下角 ✓ 编译、→ 上传（`platformio.ini` 已配置 `esp32c3` / `arduino`）。
3. 若提示 `Failed to connect`：**按住 BOOT 键不放 → 插 USB → 松开 BOOT**，再点上传；传完按一下 RST 复位。

**方式 B：Arduino IDE 2.x**
1. 新建草图文件夹（如 `cyber_aquarium`）。
2. 把 `firmware/src/main.cpp` 全部内容粘贴进 `cyber_aquarium.ino`（保留 `#include "assets.h"`）。
3. 把 `firmware/src/assets.h` 复制到 `.ino` 同目录（**两个文件必须一起换**）。
4. 开发板设置：开发板 `ESP32C3 Dev Module`、Flash Size `4MB (32Mb)`、**USB CDC On Boot `Enabled`**、Partition Scheme 默认即可（素材约 470KB）。

### 2. 按键交互与常用参数

- **短按 BOOT（按下 <0.5 秒松开）**：切换下一个场景 `0 鱼缸 → 1 地球月球 → 2 圣诞树 → 3 萌宠乐园 → 4 粒子烟花 → 0`。
- **长按 BOOT（按住 ≥0.5 秒松开）**：触发当前场景的专属彩蛋（惊鱼、加速自转、圣诞派对金纸屑、逗猫、心形双环烟花）。

在 `firmware/src/main.cpp` 顶部可直接改的宏：

| 参数 | 默认值 | 作用 |
| --- | --- | --- |
| `BORDER_PX` | `10` | 屏幕四周边框遮黑像素数（25.4mm 棱镜配 23mm 透光孔用 10 正好） |
| `SW_ROT` | `1` | 画面旋转方向（0~3），装壳后画面歪了就调它 |
| `TFT_INVERT` | `1` | 颜色反色开关（画面颜色反了改成 0 或 1 切换） |
| `DEFAULT_SCENE` | `0` | 开机默认进入的场景（0~4） |
| `AUTO_CYCLE_MS` | `0` | 自动轮播间隔（毫秒），设为 `20000` 即每 20 秒自动换场景，当桌面摆件免按键 |
| `SNOW_COUNT` | 见源码 | 圣诞树同屏雪花数量 |

### 3. 3D 打印外壳与装配

详细图文步骤请直接看：👉 **[`enclosure/拓竹打印实操指南.md`](enclosure/拓竹打印实操指南.md)**

![一盘 6 件摆盘预览](enclosure/plate_25.4mm_preview.png)

**简述流程：**
1. **为什么需要转接框**：市面上这款原厂外壳顶面方孔为 **31.0×31.0mm**、内沉台托孔为 **27.6×27.6mm**，按 30mm 棱镜设计。你的 **25.4mm 棱镜直接放会掉下去**。本仓库的 `enclosure/prism_adapter_25.4mm.stl` 是专为它做的“凸”字套筒：外筒 30.6mm 插进方孔落在内托台上，内孔 25.8mm 套住棱镜居中，底部 23mm 透光孔经 45° 斜坡免支撑成型。
2. **拿到一盘 6 件打印模型**：
   - 进入 `enclosure/` 目录，**双击 `一键生成一盘打印文件.bat`**（或运行 `python tools/build_plate.py`）。脚本会自动从原设计作者 GitHub 仓库下载原厂 5 件套到本地，与本项目的转接框合并，生成 `cyber-aquarium-25.4mm-plate.3mf`（6 件已紧凑排成一盘、全部贴床，A1 mini 也能打）。
   - 或者只单独打印 `prism_adapter_25.4mm.stl`（约 2.6g 料、十几分钟）。
3. **拓竹切片要点**：Bambu Studio 选对真实机型（A1 mini / A1 / P1S / X1C 等）→ 导入 3MF（若问预设选“仅导入几何体”）→ **不要翻转上壳方向**（保持顶面贴热床、大开口朝上）→ **黑色/深色 PLA**（悬浮效果更干净）→ 层高 0.2mm、墙数 3、填充 15%、**不开支撑** → 切片后局域网直发或导出 `.gcode.3mf`（改纯英文名放 MicroSD 卡根目录）拷到机器打印。
4. **取件与装配**：等热床降温后抽出柔性热床板**弯折脱模**（别用金属铲硬撬）→ 先裸板烧录点亮测试 → 屏幕从上壳内侧放入、两根 TFT 压条各 1 颗 M2×5 → C3 放底板（**BOOT 键对底部小孔、Type-C 对 U 形槽、杜邦线朝上**）→ T 形压条用 **2 颗 M2×8** 固定 → 理好线从底面四角拧 **4 颗 M2×8** 合壳 → 棱镜放进顶面转接框内，绕侧面找到虚像最亮的角度。

> **保养提示**：棱镜靠重力放在转接框内即可，**千万不要用 502 胶水接触棱镜**（挥发白雾会熏花光学表面，造成不可逆白斑）。

---

## 改自己的像素素材 / 添加第 6 个场景

- **改 PNG 素材**：编辑 `firmware/assets_src/` 里的 PNG，然后在 `firmware/` 目录运行：
  ```bash
  python -m pip install numpy pillow
  python tools/make_assets.py --from-png
  ```
  - **铁律**：精灵图中**纯黑 `(0,0,0)` 表示透明**，轮廓线请用深灰 `(24,26,40)` 代替纯黑。
  - `--from-png` 只转换你改的 PNG 不覆盖图片；不带参数运行 `make_assets.py` 会重画示例覆盖同名 PNG（手改后慎用）。
  - `tools/make_assets.py` 依赖同目录的 `tools/extra_assets.py`，两个脚本放一起运行。
- **添加新场景（含流星雨完整示例）**：见 **[`firmware/tutorial/分步教程.md`](firmware/tutorial/分步教程.md)** 第 8 步。

## 仓库目录结构

```
cyber-aquarium-diy/
├── README.md                       # 项目总览（本文件）
├── LICENSE                         # MIT License（原创代码/脚本/文档/转接框）
├── THIRD_PARTY_NOTICES.md          # 第三方外壳来源与版权说明
├── docs/images/                    # 实跑预览 GIF 与光学示意图
├── firmware/                       # 固件工程（PlatformIO 直接打开此文件夹）
│   ├── platformio.ini
│   ├── src/main.cpp                # v3 五场景主程序
│   ├── src/assets.h                # 素材数组（Flash 存储，由脚本生成）
│   ├── assets_src/                 # 可编辑 PNG 素材（鱼、水母、猫、兔、地球贴图等）
│   ├── tools/                      # make_assets.py + extra_assets.py 素材生成脚本
│   └── tutorial/                   # 分步教程.md + v1/v2 演进备份源码
└── enclosure/                      # 3D 打印相关
    ├── prism_adapter_25.4mm.stl    # ★ 原创 25.4mm 棱镜转接框（可直接打印）
    ├── 一键生成一盘打印文件.bat     # ★ 双击自动下载原厂件并合成一盘 6 件 3MF
    ├── tools/build_plate.py        # 合并脚本（纯标准库）
    ├── 拓竹打印实操指南.md         # ★ 拓竹 Bambu Studio 打印到装配全流程图文
    ├── README.md                   # 外壳实测几何与转接框参数
    └── *.png / render_3mf.py       # 摆盘与结构渲染图、3MF 渲染脚本
```

## 许可证与鸣谢

- **原创部分**：本仓库的自写固件代码、Python 素材/合并脚本、文档、像素素材与 `prism_adapter_25.4mm.stl` 转接框设计均以 **[MIT License](LICENSE)** 开源，欢迎自由使用、修改和二次创作（保留版权声明即可）。
- **第三方外壳鸣谢**：基础外壳 5 件套（一体上壳、底板、3 根压条）的造型来自 GitHub 作者 **[`forthedreammia/cyber-aquarium`](https://github.com/forthedreammia/cyber-aquarium)** 的公开分享。经核实原仓库未附开源许可证，故本仓库不直接转载其模型原件，而是提供本地一键下载合并脚本供个人 DIY 使用，所有相关权利归原作者。详见 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。
