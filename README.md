# 襄阳四中 3D 校园漫游

基于 Three.js 与 Blender 构建的湖北省襄阳市第四中学（环城南路新校区）3D 实时第一人称校园漫游软件。打开即可直接以步行或飞行视角游览校园全境，支持高清画质切换、实时太阳轨迹、冬日初雪、随身手机听歌（本地音乐 / 网易云扫码登录）及横竖屏原图直出拍照。

![至善广场与至美楼实机画面](docs/images/campus-plaza.jpg)

## 下载客户端（推荐）

桌面客户端内置完整的 3D 校园模型、离线渲染引擎与本地网易云音乐接口，无需安装 Node.js 或 Blender，下载后即可运行。

| 平台 | 下载文件 | 大小 | 使用方式 |
| --- | --- | --- | --- |
| **Windows (x64)** | [XiangyangNo4-7.0.0-win.zip](https://github.com/Tao20060602/xiangyang-no4-ai/releases/download/v7.0.0/XiangyangNo4-7.0.0-win.zip) | 151 MB | 解压后双击运行 `XiangyangNo4.exe` |
| **Linux (x64 AppImage)** | [XiangyangNo4-7.0.0.AppImage](https://github.com/Tao20060602/xiangyang-no4-ai/releases/download/v7.0.0/XiangyangNo4-7.0.0.AppImage) | 148 MB | 执行 `chmod +x XiangyangNo4-7.0.0.AppImage && ./XiangyangNo4-7.0.0.AppImage` |
| **Linux (Ubuntu / Debian)** | [xiangyang-no4-campus_7.0.0_amd64.deb](https://github.com/Tao20060602/xiangyang-no4-ai/releases/download/v7.0.0/xiangyang-no4-campus_7.0.0_amd64.deb) | 122 MB | 执行 `sudo apt install ./xiangyang-no4-campus_7.0.0_amd64.deb` |

全部发布文件与校验信息可在 [Releases 页面](https://github.com/Tao20060602/xiangyang-no4-ai/releases/latest) 查看。

## 校园实景一览

| 南大门与校训石书 | 校徽岛与至善广场 |
| --- | --- |
| ![南大门实机画面](docs/images/campus-gate.jpg) | ![校徽岛实机画面](docs/images/campus-crest.jpg) |
| **明德楼与五层教学区** | **至美楼中庭图书馆** |
| ![明德楼实机画面](docs/images/campus-mingde.jpg) | ![至美楼中庭图书馆实机画面](docs/images/campus-atrium.jpg) |
| **学海与木质劝学长廊** | **樱花大道** |
| ![学海与劝学长廊实机画面](docs/images/campus-pergola.jpg) | ![樱花大道实机画面](docs/images/campus-sakura.jpg) |
| **百味轩食堂** | **体育馆、架空乒乓球区与室外篮球场** |
| ![百味轩食堂实机画面](docs/images/campus-canteen.jpg) | ![体育馆与室外篮球场实机画面](docs/images/campus-arena.jpg) |
| **傍晚至善广场** | **学海夜景倒影** |
| ![傍晚至善广场实机画面](docs/images/campus-sunset.jpg) | ![学海夜景实机画面](docs/images/campus-night.jpg) |

![襄阳四中全校全景俯瞰](docs/images/campus-aerial.jpg)

## 当前特性

- **全校三维空间漫游**：涵盖南大门、校徽岛、至善广场、至美楼（含可步入的中庭图书馆）、明德楼 / 立德楼 / 至真楼 / 至善楼 / 厚德楼五层教学楼群（含二楼走廊与书柜、高三教室、教师办公室、理化实验室）、学海与木质劝学长廊、樱花大道与银杏路、体育馆（含一楼架空乒乓球区与室内篮球场）、室外篮球场与双 400 米田径场、百味轩 / 思味轩双食堂、男女宿舍区、小卖部与校园小桥。
- **高清画质与实时光影**：右上角提供「流畅 / 标准 / 高画质」三档切换。独立显卡高画质自动开启超采样分辨率、GTAO 环境光遮蔽、SSGI / SSR 反射、太阳体积光束与自适应锐化；核显采用单 Pass 硬件 MSAA 前向渲染与高倍率各向异性过滤，兼顾清晰度与帧率。
- **实时襄阳时间与冬日初雪**：按校园经纬度实时跟随北京时间计算太阳高度角与方位角，支持手动拖动任意时刻、一键切换清晨 / 正午 / 傍晚 / 夜晚、60 秒昼夜延时播放以及「冬日初雪」降雪效果。
- **随身手机（听歌与拍照）**：按 `M` 举起手机，可导入本地音频文件或文件夹（支持拖拽 `.mp3 / .flac / .wav / .ogg / .m4a`）离线播放，也可使用网易云音乐扫码登录同步个人歌单、在线搜歌与实时歌词；点击手机顶部「拍照」可选择横屏或竖屏原图直出并保存高清 PNG 到本地。

## 操作按键

| 按键 | 功能 |
| --- | --- |
| `W A S D` | 前后左右移动 |
| `Shift` | 加速 / 冲刺 |
| `Space` | 跳跃；快速双击 `Space` 或按 `F` 切换步行 / 飞行模式 |
| `Space` / `C`（飞行模式） | 上升 / 下降 |
| `M` | 举起或收起手机（听歌、网易云扫码登录、拍照） |
| `K` / `B` / `N` | 音乐播放暂停 / 上一首 / 下一首 |
| `Esc` | 释放鼠标指针或关闭手机 / 相机界面 |

## 浏览器源码运行

如需直接从源码在桌面浏览器（推荐 Chrome 或 Edge）中运行：

1. 安装 [Node.js LTS](https://nodejs.org/zh-cn/download) 并克隆或下载本仓库。
2. 在项目根目录执行：

   ```bash
   npm --prefix viewer ci
   npm --prefix viewer start
   ```

3. 浏览器打开 [http://127.0.0.1:5173/viewer/](http://127.0.0.1:5173/viewer/) 即可体验。
4. **Linux 双显卡设备**可运行 `./tools/launch-rtx.sh`，自动通过独立显卡启动浏览窗口。
5. **浏览器版开启网易云扫码登录**：另开终端执行 `npm --prefix music-server ci && npm --prefix music-server start`，刷新页面即可连接本地网易云接口（桌面客户端已内置，无需额外启动）。

## 项目结构

```text
├── viewer/         Three.js 实时漫游前端、高清光影管线、随身手机与拍照界面
├── desktop/        Electron 桌面客户端封装（支持打包 Windows / Linux 安装包）
├── export/         实时漫游使用的 Draco 压缩校园场景模型与坐标数据
├── src/            Blender 4.5 校园建模、材质与 GLB 导出脚本
├── assets/         树叶、校牌与材质贴图资源
├── data/           校园建筑与路网基础数据
├── music-server/   浏览器版可选的本地网易云音乐接口服务
├── tools/          本地启动、测试与场景检查脚本
└── docs/images/    当前版本实机截图
```

<details>
<summary>开发者文档：桌面端打包与 Blender 模型重建</summary>

### 打包 Windows / Linux 客户端

```bash
npm --prefix viewer ci
npm --prefix desktop ci
npm --prefix desktop run build:all
```

产物生成在 `desktop/dist/` 下，包含 Windows x64 ZIP、Linux AppImage 与 Debian `.deb` 安装包。

### 重建 3D 校园模型（需 Blender 4.5 LTS + Python 3）

```bash
blender -b --python-exit-code 1 -P src/assemble.py -- --season normal
blender -b xiangyang_no4_shuiyunshu.blend --python-exit-code 1 -P src/export_glb.py -- --out export/campus_normal.glb
./tools/studio check
```

</details>

## 声明与素材致谢

- 校园三维场景依据湖北省襄阳市第四中学环城南路新校区公开平面图、航拍与实景资料制作，部分建筑尺寸与室内陈设含合理估算，仅供学习交流与虚拟漫游体验。
- 太阳轨迹按新校区经纬度采用 [NOAA 太阳位置近似公式](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) 实时计算。
- 部分阔叶与垂柳叶面纹理素材源自 [Poly Haven · Tree Small 02](https://polyhaven.com/a/tree_small_02)（[CC0 协议](https://polyhaven.com/license)）。
