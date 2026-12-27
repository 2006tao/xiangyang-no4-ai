# 襄阳四中 · 3D 校园漫游

从南大门出发，绕过至善广场的校徽花坛，沿林荫路走进明德楼，顺着楼梯上二楼。也可以飞到空中俯瞰教学楼群、体育馆和学海，或从西门出发前往冠通·水云墅三期。

**[下载最新版 ZIP](https://github.com/Tao20060602/xiangyang-no4-ai/archive/refs/heads/main.zip)** · [桌面客户端下载](https://github.com/Tao20060602/xiangyang-no4-ai/releases/latest) · [操作按键](#操作按键)

![傍晚从至善广场向西看，WebGL 实机画面](docs/images/campus-sunset.jpg)

## 启动最新版

推荐使用支持 WebGL 2 的桌面版 Chrome 或 Edge。实时漫游使用 Three.js。主分支包含日常版校园模型和传送点，无需安装 Blender。

1. 安装 [Node.js LTS](https://nodejs.org/zh-cn/download)，解压上方 ZIP。
2. 在包含 `README.md` 的文件夹打开终端，依次执行以下两条命令。首次安装依赖需要联网。

   ```sh
   npm --prefix viewer ci
   npm --prefix viewer start
   ```

3. 打开 [本机校园漫游](http://127.0.0.1:5173/viewer/)，等待模型加载，点击画面后用鼠标转向。再次启动只需第二条命令，按 `Ctrl+C` 关闭服务。

**Linux 双显卡电脑**可以在项目目录运行 `./tools/launch-rtx.sh`，用独立的 Chrome 窗口体验。左下角显示显卡和实时帧率。如果仍显示 Intel，请确认在新窗口内体验。页面右上角可以切换画质。

**第一次来**可以按 `1` 看南门，按 `2` 到校徽岛，按 `3` 站在明德楼二楼外廊，按 `4` 进入高三（29）班。想看屋顶和连廊，按 `F` 进入飞行模式，再按住空格升高。

**想看日出和晚霞？** 按 `Esc` 释放鼠标，点右上角「襄阳时间」。默认跟随北京时间，也可以拖动滑条、选择清晨、正午、傍晚或夜晚，或点「播放一天」用 60 秒看完一个昼夜。点「跟随北京时间」恢复实时光照。

**看学海夜景**可以按 `7` 到至美楼，按 `F` 飞到楼外，绕到临水一侧，找到湖心的柳树。切到夜晚，树池灯带和分区亮起的窗灯会映入水面。固定时间后水波仍会流动。

| 从学海看至美楼 | 体育馆与游泳馆 |
| --- | --- |
| ![至美楼临水立面与前后楼高差](docs/images/campus-zhimei.jpg) | ![体育馆南立面和游泳馆屋顶](docs/images/campus-arena.jpg) |
| **南大门** | **明德楼** |
| ![南门实机画面](docs/images/campus-gate.jpg) | ![明德楼实机画面](docs/images/campus-mingde.jpg) |
| **校徽岛** | **至善广场** |
| ![校徽石浮雕与弧形石阶](docs/images/campus-crest.jpg) | ![从南向北俯瞰至善广场](docs/images/campus-plaza.jpg) |
| **立德楼与东运动场** | **学海倒影** |
| ![从至善广场看立德楼、内庭院和东运动场](docs/images/campus-lide.jpg) | ![学海岸边的柳树和至美楼倒影](docs/images/campus-lake.jpg) |
| **广场林荫道** | **学海夜色** |
| ![林荫道的阔叶树与银杏](docs/images/campus-canopy.jpg) | ![学海树岛和至美楼窗灯](docs/images/campus-night.jpg) |

## 操作按键

| 按键 | 功能 |
| --- | --- |
| `W A S D` / `Shift` / 空格 | 移动 / 加速 / 跳跃 |
| `F` 或双击空格 | 切换步行与飞行。飞行时空格上升，`C` 下降 |
| `Esc` / `T` | 释放鼠标或收起手机 / 展开或收起传送栏 |
| `1` `2` `3` `4` | 南门、校徽岛、明德楼外廊、教室 |
| `5` `6` `7` | 教师办公室、理化实验室、至美楼图书馆 |
| `8` `9` `0` | 百味轩、体育馆、水云墅三期 |
| `M` / `K` / `B` `N` | 举起或收起手机 / 播放或暂停 / 上一首、下一首 |

漫游与本地音乐可独立使用。需要在线音乐时，在项目根目录另开终端，依次运行 `npm --prefix music-server ci` 和 `npm --prefix music-server start`，再刷新页面。

## 桌面客户端

[安装包 v6.1.0](https://github.com/Tao20060602/xiangyang-no4-ai/releases/tag/v6.1.0) 内置独立场景。要体验本页截图中的模型，请使用上方主分支 ZIP。安装包文件名中的版本号为 `5.0.0`，每个平台只需下载对应格式的 **4 个分卷**，放在同一文件夹。

- **Windows x64** 下载 `XiangyangNo4-5.0.0-win.zip.001` 到 `.004`，用 7-Zip 打开 `.001` 并解压，再运行 `XiangyangNo4.exe`。
- **Linux x64** 下载 `XiangyangNo4-5.0.0.AppImage.part1` 到 `.part4`，在下载目录用 Bash 执行以下命令。

  ```bash
  cat XiangyangNo4-5.0.0.AppImage.part{1..4} > XiangyangNo4.AppImage
  chmod +x XiangyangNo4.AppImage
  ./XiangyangNo4.AppImage
  ```

## 模型说明

本项目根据襄阳四中环城南路新校区的平面图、[公开航拍](https://www.bilibili.com/video/BV17841137KZ/) 和实景资料制作。建筑尺寸与室内陈设包含估算，仅供虚拟漫游。太阳方向和日出日落时刻按新校区经纬度及当天日期用 [NOAA 近似公式](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) 计算。楼宇和树木会遮挡阳光，天色与夜间灯光为美术模拟。独立冬景模型未随 ZIP 提供。

阔叶和柳叶贴图使用 [Poly Haven · Tree Small 02](https://polyhaven.com/a/tree_small_02) 的叶面颜色样本（[CC0](https://polyhaven.com/license)）。枝叶、树皮、石材、窗灯和水面细节由 `viewer/` 加载，单独打开 GLB 只能看到基础材质。

<details>
<summary>本地制作与性能检查</summary>

完整制作工作区使用 Linux、Blender 4.5 LTS 和 Python 3。Blender 可在 PATH 或 `~/.local/blender/blender`，也可设置 `BLENDER`。日常漫游无需这些工具。检查校园需要本地母版和烘焙输入，源码 ZIP 里的 GLB 可以直接漫游。

| 目标 | 在项目根目录执行 |
| --- | --- |
| 创建、保存、重新打开并渲染测试廊架 | `tools/studio sample` |
| 测试和只读校园审计 | `tools/studio check` |
| 检查其他 Blender 资产 | `tools/studio audit 路径.blend` |
| 单张至善广场小样 | `tools/studio proof 02` |
| 只检查成片缺帧 | `tools/studio frames` |
| 校园服务运行后对比浏览器默认显卡和独显 | 依次执行 `tools/studio bench default`、`tools/studio bench rtx` |

浏览器基准需要本机 Chrome 和 Playwright Core，可用 `npm --prefix renders/qa install --no-save playwright-core@1.66.1` 准备。结果在 `renders/perf/`，工作约定见 [AGENTS.md](AGENTS.md)。

</details>

<details>
<summary>开发者选读 · 重建日常模型</summary>

在仓库根目录使用 Blender 4.5 LTS、Python 3、NumPy、Pillow。中文标牌使用 Noto CJK，南门校名优先使用文鼎楷书（Linux 软件包 `fonts-arphic-ukai`）。以下命令会重新生成模型和传送点。烘焙前需具备 `assets/pbr_hq/` 中的 asphalt_04、leafy_grass、red_brick_03 和 bark_brown_02 三通道素材。已有可用烘焙贴图可跳过第一步。

```sh
python3 src/bake_pbr_textures.py
blender -b --python-exit-code 1 -P src/assemble.py -- --season normal
blender -b xiangyang_no4_shuiyunshu.blend --python-exit-code 1 -P src/export_glb.py -- --out export/campus_normal.glb
```

</details>
