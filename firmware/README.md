# 赛博棱镜小舞台固件 v3（多场景切换版）

原本的鱼缸保留为场景 0，另外新增了 4 个题材：**地球月球、圣诞树、小动物乐园、粒子烟花**。
硬件不变：ESP32-C3 SuperMini + 1.54 寸 240×240 ST7789（8 针 SPI）+ 分光棱镜，只用 Arduino 核心自带的 `SPI`。

## 5 个场景与按键交互

| 场景号 | 名称 | 画面内容 | 长按 BOOT（≥0.5 秒松开）彩蛋 |
| --- | --- | --- | --- |
| 0 | 赛博鱼缸 | 4 种像素鱼 + 水母 + 气泡 + 光柱水草 | 鱼群惊游 2 秒 |
| 1 | 地球与月球 | 3D 自转地球（大气蓝晕 + 晨昏线明暗）、月球沿椭圆轨道绕行（有前后遮挡）、星空 | 地球加速自转 4 秒 |
| 2 | 圣诞树 | 雪顶像素圣诞树 + 呼吸树顶星 + 树下礼盒 + 树叶透光彩灯 + 下雪粒子 | 彩灯派对 4 秒（快速变色 + 金色纸屑） |
| 3 | 萌宠乐园 | 像素橘猫追蝴蝶（扑跳时蝴蝶受惊飞高）、草地蹦跳小白兔、脚下投影 | 蝴蝶绕猫逗猫 3.5 秒 |
| 4 | 粒子烟花 | 城市夜景窗户亮灯 + 烟花连放（圆球、双环、心形、大菊）带火星拖尾 | 立刻连放礼花（含心形、双环） |

- **短按 BOOT（按下后 <0.5 秒松开）**：切换到下一个场景，循环 `0 → 1 → 2 → 3 → 4 → 0`。
- **自动轮播**：想放在桌上一段时间自动换一个场景，把 `main.cpp` 顶部 `AUTO_CYCLE_MS` 从 `0` 改成 `20000`（20 秒）即可。
- 切场景时串口（波特率 115200）会打印当前场景名称。

## 工程目录

```
cyber-aquarium-firmware/
├── platformio.ini            # PlatformIO 配置
├── src/
│   ├── main.cpp              # 固件 v3 主程序（含全部 5 个场景与粒子池）
│   └── assets.h              # 自动生成的素材与星球映射表（存 Flash，别手改）
├── assets_src/               # 可编辑的 PNG 素材
│   ├── bg.png                # 鱼缸背景
│   ├── fish_*_0..3.png       # 4 种鱼各 4 帧
│   ├── jelly_0..1.png        # 水母 2 帧
│   ├── earth_map.png         # 地球等距柱状贴图（128×64）
│   ├── moon_map.png          # 月球贴图（64×32）
│   ├── xmas_tree.png         # 圣诞树本体（96×140，不含灯，灯在代码里画）
│   ├── xmas_bg.png           # 圣诞雪夜背景（240×240）
│   ├── pet_bg.png            # 草地背景（240×240）
│   ├── cat_0..3.png          # 橘猫 4 帧（32×36）
│   ├── bunny_0..1.png        # 兔子 2 帧（24×26）
│   ├── butterfly_0..1.png    # 蝴蝶 2 帧（12×12）
│   ├── cpp_scenes_tour.gif   # ★ 由 C++ 固件代码实跑渲染的多场景轮转预览
│   └── cpp_scenes_overview.png # ★ C++ 实跑渲染的六格画面总览
├── tools/
│   ├── make_assets.py        # 主素材脚本（两个模式）
│   └── extra_assets.py       # 新场景素材、球面映射表计算与预览（被 make_assets.py 引用）
└── tutorial/
    ├── 分步教程.md           # 0~8 步实操教程
    ├── v1_baseline.cpp       # 几何画图 v1 备份
    └── v2_aquarium.cpp       # 单鱼缸素材版 v2 备份
```

## 接线（与 v2 完全一致，不用重接线）

| ST7789 针脚 | ESP32-C3 SuperMini | 备注 |
| --- | --- | --- |
| VCC | **3V3** | 别接 5V |
| GND | GND | 共地 |
| SCL (SCK) | GPIO4 | |
| SDA (MOSI) | GPIO6 | |
| CS | GPIO7 | |
| DC | GPIO5 | |
| RES (RST) | GPIO10 | |
| BLK | GPIO3 | 背光；如重启就直接接 3V3 |

避开 GPIO8（板载 LED）、GPIO18/19（USB）。BOOT 键在 GPIO9，代码里做短按/长按互动。

## 烧录方式 A：PlatformIO（推荐）

1. VS Code 安装 `PlatformIO IDE` 扩展（首次下载工具链需稳定网络）。
2. 用 VS Code 打开 `cyber-aquarium-firmware` 文件夹，点左下角 ✓ 编译、→ 上传。
3. 若提示 `Failed to connect`：**按住 BOOT → 插 USB → 松开 BOOT** 再上传，传完按一下 RST。

## 烧录方式 B：Arduino IDE

1. Arduino IDE 2.x + esp32 开发板包。
2. 新建草图文件夹，例如 `cyber_aquarium`。
3. 把 `src/main.cpp` **全部内容**粘贴进 `cyber_aquarium.ino`（保留 `#include "assets.h"`）。
4. 把 `src/assets.h` 复制到 `cyber_aquarium/` 与 `.ino` 同一目录（**换 v3 时必须连新的 `assets.h` 一起换**，否则找不到新场景素材数组）。
5. 工具菜单：开发板 `ESP32C3 Dev Module`、Flash Size `4MB (32Mb)`、USB CDC On Boot `Enabled`、Partition Scheme 默认即可（素材约 470 KB，远小于默认程序分区）。

## 改自己的素材 PNG

1. 在 `assets_src/` 改对应的 PNG（例如重画 `cat_0..3.png` 或 `earth_map.png`）。
   - **铁律：精灵里纯黑 `(0,0,0)` 表示透明**。眼睛、轮廓线别用纯黑，用深灰 `(24,26,40)` 或深棕 `(40,24,20)`。
   - `earth_map.png` 请保持 **128×64**（宽必须是 2 的幂，代码用位与回绕），`moon_map.png` 保持 **64×32**（或 2 的幂宽度）。
2. 打开终端（在工程根目录）运行：
   ```bash
   python tools/make_assets.py --from-png
   ```
   **注意**：`make_assets.py` 现在依赖同目录下的 `extra_assets.py`，两个脚本必须一起放在 `tools/` 目录里运行（整个工程文件夹一起拷走最省事）。提示缺模块时先 `python -m pip install numpy pillow`。
3. `--from-png` **只会转换 PNG → `src/assets.h`**，不会覆盖你改过的 PNG；而不带参数直接运行 `python tools/make_assets.py` 会**重新生成示例 PNG 覆盖同名文件**，手改后千万别跑不带参数的版本。

## 参数速查

| 位置 | 参数 | 作用 |
| --- | --- | --- |
| 顶部接线宏 | `TFT_SCK/MOSI/CS/DC/RST/BLK` | 引脚映射，按实接线改 |
| 显示校准 | `SW_ROT` (0~3) | 画面旋转方向（所有场景与背景统一旋转） |
| 显示校准 | `TFT_INVERT` / `TFT_SPI_HZ` / `TFT_Y_OFFSET` | 反色、SPI 频率、纵向偏移 |
| `BORDER_PX` | 棱镜外圈遮黑宽度（**30mm 棱镜默认 6**；25.4mm 棱镜配转接框改 10） |
| 场景 | `DEFAULT_SCENE` | 开机默认进入哪个场景（0~4） |
| 场景 | `AUTO_CYCLE_MS` | 自动轮播间隔毫秒数，0 = 只手动切换 |
| 场景 | `SNOW_COUNT` | 圣诞树同屏雪花数量 |
| 场景 | `SHADOWS_ON` | 萌宠乐园脚下投影开关 |

## 当前验证状态（如实说明）

- 已在本机用 `g++` 将 `main.cpp` + `assets.h` **编译成 Windows 可执行程序**，模拟物理按键（25 ms 消抖、短按 100 ms、长按 700 ms）完整跑通 `0→1→2→3→4→0` 切换与全部长按彩蛋，导出的实画帧确认无元素错位、无过曝异常、粒子池峰值约 415/480 不溢出，编译 `-Wall` 零警告。
- **尚未做 ESP32-C3 的 RISC-V 交叉编译和真机烧录验证**。RAM 占用估算：帧缓冲 115.2 KB + 粒子池约 13.4 KB，在 ESP32-C3 可用 SRAM 内宽裕；Flash 素材约 470 KB，4 MB 版本足够。真机首次点亮若遇白屏/方向不对/颜色反，按上表「显示校准」参数调整。
