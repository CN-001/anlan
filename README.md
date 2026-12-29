# 安澜 · 水利工程一体化计算平台

**安澜（Anlan）** 是面向中国水利工程学习、科研与试算的一体化平台。当前版本 **M2.22**：**Python 3.13 + PySide6（Qt）** 负责界面与编排，**C++20** 承担数值求解，NumPy / HDF5 / GeoPackage / SQLite 负责数据层。

## 主要能力

- **Qt 桌面工作台**：工程、地图、断面建模、成果分析、数据表、交付检查六个工作页；地图缩放平移、断面点选、曲线与表格联动，窄窗口自动收拢功能组。
- **地形与天然河网**：读取投影 DEM（GeoTIFF）与 Shapefile / GeoJSON 河线，批量提取断面并按主槽、左右滩自动分区；支持 PROJ 坐标转换与视口取图。
- **一维河网水动力学**：隐式河网非恒定流（`dynamic1d`），支持分区糙率、堤后蓄水/交换与侧向入流；稳态初始化（`river222`）按拓扑自出口逆序联立各支流，并提供堰闸、孔口、涵洞等研究接口。
- **独立对标**：对混合流（Mixed Flow）、EX1 等算例做独立复算，与 HEC-RAS 原版输出逐断面、逐时刻比对，并拒绝会带来精度退化的候选算法。
- **数据互操作**：HEC-DSS 6/7 读写、HEC-HMS / HEC-RAS 工程读取、HDF5、SQLite、GeoPackage 与 ArcGIS 成果输出。
- **工程版本管理**：本地工作空间（`projects/`）以源文件指纹与对象 ID 记录修订，发布前做一致性校验。

## 目录

| 路径 | 内容 |
|---|---|
| `studio.py` | 桌面工作台入口 |
| `app/` | Qt 界面：地图、图表、断面编辑器、历史与交付检查 |
| `application/` | 应用层：会话、河网、地形、断面、成果与工作区 |
| `adapters/` | HEC-DSS / HEC-HMS / HEC-RAS / 地形等适配 |
| `domain/` | 工程记录、空间索引、水力数据模型 |
| `native/` | C++20 内核：`hydro`、`dynamic1d`、`dss7`、`network220` |
| `tests/` | unittest 回归（需要对应示例数据） |
| `vendor/hecdss/` | HEC-DSS 动态库与头文件（第三方） |
| `build.ps1`、`CMakeLists.txt` | Windows 构建 |

## 快速开始（Windows x64）

环境：Python 3.13 x64、CMake ≥ 3.24、Ninja、MSVC C++20。

```powershell
python -m pip install -r requirements.lock
.\build.ps1
python studio.py
```

- 若 `cl.exe` 不在 PATH 中，请在 VS x64 开发者终端运行，或设置环境变量 `HYDRO_MSVC_DIR`、`HYDRO_WINDOWS_SDK_DIR`。
- 工作台需要本机示例工程数据（如 `samples/reference.hdf`、`samples/dem.tif` 与 `projects/` 工作空间）。这些 HEC 原版样本、DEM 与大文件**不随源码分发**，请自备合法数据。
- 调用原版 HEC 软件的研究接口时，用环境变量 `HYDRO_HEC_HOME` 指定 HEC 安装目录；地形示例目录用 `HYDRO_RAS_SAMPLES` 指定。

## 范围与限制

- 当前面向 Windows x64；属于教学、科研与试算版本，不能直接作为工程设计或调度依据。
- 二维淹没、完整干湿转换、任意桥涵与结构物、连续水文过程等尚未完成。
- 原版格式为适配子集，只读导入，不回写原工程。
- 对标结果仅来自公开或内置算例，不代表实测预报精度。

## 许可证

本项目采用 **MITNC-1.0（MIT + NO CLAUDE License）** 授权：在 MIT 式宽松条款基础上，排除 Anthropic, PBC 及其关联方，并保留文本与数据挖掘权利。全文见 [LICENSE](LICENSE)。

SPDX 标识：`LicenseRef-MITNC-1.0`
