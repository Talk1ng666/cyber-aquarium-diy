# 第三方来源与版权说明

本仓库的 MIT License 适用于由本项目原创的代码、脚本、素材、文档以及 `enclosure/prism_adapter_25.4mm.stl`（25.4mm 棱镜转接框设计）。

以下内容来自第三方作者，权利归原作者所有：

## 基础外壳 5 件套（一体上壳、USB 底板、3 根定位压条）

- **项目地址**：https://github.com/forthedreammia/cyber-aquarium
- **原作者**：GitHub 用户 `forthedreammia`
- **原文件**：`enclosure/compact30-final.3mf`（30mm 棱镜版 5 件套）
- **许可状态说明**：经核实，截至本项目整理时，原仓库**未包含 LICENSE 文件，README 中也未声明开源许可证**。按照版权默认规则，原作者保留全部权利。
- **本仓库的处理方式**：
  - 本公开仓库**不直接复制、分发** `compact30-final.3mf` 或其与转接框合并后的模型文件。
  - 本仓库仅提供指向原仓库的链接，以及本地辅助脚本 `enclosure/tools/build_plate.py`（运行时直接从原作者的 GitHub 地址下载原文件到用户自己的电脑，并在本地与原创转接框合并，供个人 DIY 打印使用）。
  - 如果你打算公开分享自己打印的成品照片或再次分发修改后的外壳模型，建议先联系原作者 `forthedreammia` 获得许可，或在原仓库下查看其最新许可声明。
- **原仓库引用的硬件与接线思路**：ESP32-C3 SuperMini + ST7789 SPI 彩屏经 45° 分光棱镜反射成像的基本硬件形态源自该类开源桌面摆件生态，本项目固件（`main.cpp`）与全部场景绘制代码均为独立编写，不依赖原仓库的固件代码（原仓库固件依赖 Adafruit GFX 库，本项目仅使用 Arduino 核心自带 SPI 驱动）。
