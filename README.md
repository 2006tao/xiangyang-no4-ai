# 湖北省襄阳市第四中学（环城南路新校区）↔ 冠通·水云墅三期 · AI 1:1 3D 校园还原

> 基于真实 OSM 地理底图、官方《襄阳四中校园平面图》、B站航拍/宣传片实景与抖音素材，由 AI 驱动 **Blender 4.5 + Cycles 光追** 1:1 米制重建，并配套 **Three.js 第一人称实时漫游客户端（支持按 `M` 举起手机切入 YesPlayMusic 网易云扫码听歌与本地离线音乐）** 与 **Linux / Windows 桌面安装包**。

## 实景光追预览

| 全校路网与双食堂鸟瞰 | 至善广场与至美楼 |
| :---: | :---: |
| ![校园鸟瞰](docs/images/01_campus_aerial.jpg) | ![至善广场](docs/images/02_zhishan_plaza.jpg) |

| 明德楼高三(29)班真实教室 | 百味轩（一食堂）开放餐厅 |
| :---: | :---: |
| ![真实教室](docs/images/03_classroom_interior.jpg) | ![百味轩食堂](docs/images/04_canteen_dining.jpg) |

| 至美楼双层挑高中庭图书馆 | 雪后学海与劝学长廊（冬日版） |
| :---: | :---: |
| ![至美楼中庭](docs/images/05_zhimei_atrium.jpg) | ![冬雪学海](docs/images/06_winter_xuehai.jpg) |

| 外倾梯形深灰体育馆（含游泳馆） | 体育馆室内可进入枫木篮球馆 |
| :---: | :---: |
| ![体育馆外景](docs/images/07_gym_exterior.jpg) | ![室内篮球馆](docs/images/08_gym_interior.jpg) |

| 明德楼银灰平檐方柱门厅与单廊外墙 | 全校 6F 宿舍区（楚玉/抱玉/荆玉/兰质楼） |
| :---: | :---: |
| ![明德楼门厅](docs/images/09_mingde_portal.jpg) | ![校园鸟瞰](docs/images/01_campus_aerial.jpg) |

---

## 核心特性

- **1:1 官方平面图全校总平、路网与实景建筑考据重制**：
  - **西大门外倾梯形体育馆（T1）与阶梯式游泳馆**：严格对照航拍重制外倾 ~17° 深枪灰金属立面、南向赤陶红凹槽格栅入口、蓝防水凹顶与可步行进入的室内枫木篮球馆（红蓝阶梯看台、钢桁架、记分牌与玻璃篮板）；
  - **教学楼（明德/立德/厚德/至善/至真楼）真实 4 层与单廊逻辑**：连续 1F 银灰干挂花岗岩基座、银灰平檐方柱门厅与直接红字招牌（无假罗马柱）、内庭院无玻璃开放外廊与外街立面横向赤陶饰条严格区分、高出屋面的银灰转角穿孔格栅楼梯塔，并在明德楼内建有贯通 1F–4F 的双向折返步行楼梯；
  - **宿舍区（楚玉/抱玉/荆玉/兰质/兰蕙/兰心楼）真实 6 层**：配深炭灰穿孔端头楼梯塔、横向白板阳台与屋顶太阳能集热阵列；
  - **全校路网与水云墅三期延伸**：完整还原南大门（含双侧阶梯立柱）、校徽石圆环广场、至善广场（8 根顶部金色浮雕文化柱、升旗台、LED 屏）、学海、劝学长廊、彩虹桥、东西运动场，以及 **迎宾路 / 聚智路 / 创举路 / 沐阳路 / 培英路 / 畅新路 / 拓末路**，并一路延伸出西门经鱼梁坪大道抵达 **冠通·水云墅三期**。
- **全校 112 间可进入室内 + 双地标食堂 + 至美楼中庭 + 室内篮球馆**：
  - `明德楼 / 立德楼 / 厚德楼 / 至善楼 / 至真楼` 单廊贯通 **76 间真实高三教室**（水磨石、蓝边课桌椅与书本水杯、推拉黑板与希沃一体机、6 吊扇、后黑板报/高考横幅、立式空调）、**22 间教师办公室** 与 **14 间物理化学实验室**；
  - 重建 **百味轩（一食堂，含西南弧形玻璃大厅）** 与 **思味轩（二食堂）**，内置打饭窗口、发光菜单灯箱与餐桌椅；
  - 打造 **至美楼双层挑高中庭图书馆**（仪式木楼梯、玻璃夹层、3,861 册立体藏书）。
- **独立冬日初雪版本**：3D 起伏积雪、至善广场铲雪湿石主道与雪堤、41 栋屋顶积雪帽、劝学长廊坡顶积雪、学海锯齿薄冰岸线、顶面法线常绿树积雪与 3000K 暖黄走廊内透。
- **第一人称漫游 + 按 `M` 举起手机听歌（YesPlayMusic）**：
  - `WASD` 步行、`Shift` 冲刺、`Space` 跳跃、双击 `Space` 飞行、`1–9 / 0` 一键传送全校核心点位与室内；
  - 按 **`M` 键** 播放 3D 右手举起钛金属手机动画并平滑切入 **YesPlayMusic** 界面，支持 **网易云音乐真实二维码登录 / 歌单 / 搜歌 / 滚动歌词**，同时支持 **100% 离线本地音乐（预置 4 首校园原声 MP3，并支持导入/拖拽本地 `.mp3/.flac/.wav/.ogg` 文件或文件夹）**。

---

## 快速开始

### 1. 直接运行桌面客户端（推荐）
- **Linux**：从 `desktop/dist/` 或 GitHub Releases 下载 `.deb`（`sudo apt install ./xiangyang-no4-campus_*.deb`）或直接双击 `.AppImage` 运行。
- **Windows**：下载 `XiangyangNo4-5.0.0-win.zip` 解压后双击 `XiangyangNo4.exe` 运行（内置离线服务器与网易云 API，无需安装 Node/Python）。

### 2. 从源码重建 Blender 场景与导出漫游模型
需安装 **Blender 4.5 LTS** 与 Python（`numpy` / `pillow`）：
```bash
# 1. 生成 1K glTF-ready PBR 贴图与零黑边植叶簇
python3 src/bake_pbr_textures.py

# 2. 装配晴日常规版与独立冬日初雪版 .blend 主工程
blender -b --python src/assemble.py -- --season normal
blender -b --python src/assemble.py -- --season winter

# 3. 导出 WebGL 1K PBR Draco 压缩漫游模型
blender -b xiangyang_no4_shuiyunshu.blend --python src/export_glb.py -- --out export/campus_normal.glb
blender -b xiangyang_no4_winter.blend --python src/export_glb.py -- --out export/campus_winter.glb --winter
```

### 3. 本地网页开发模式运行
```bash
# 启动网易云音乐扫码后端 (127.0.0.1:5174)
cd music-server && npm install && node server.mjs

# 另开终端启动静态服务 (127.0.0.1:5173)
python3 -m http.server 5173 --bind 127.0.0.1
# 浏览器打开 http://127.0.0.1:5173/viewer/
```

### 4. 重新打包桌面安装包（Linux + Windows）
```bash
cd desktop && npm install
npm run build:linux   # 生成 .deb + .AppImage
npm run build:win     # 生成 Windows x64 便携压缩包 (含 XiangyangNo4.exe)
```

---

## 项目结构
```text
├── src/                # Blender 4.5 Python 程序化建模、材质、气象、室内、食堂与冬雪模块
├── viewer/             # Three.js 1:1 第一人称漫游器、3D 举手机视模与 YesPlayMusic 界面
├── music-server/       # YesPlayMusic 同源网易云音乐 API 后端 (@neteasecloudmusicapienhanced/api)
├── desktop/            # Electron 桌面客户端与 Linux/Windows 安装包打包配置
├── audio/              # 4 首离线校园氛围原声 MP3 与生成脚本
├── assets/             # 校徽、招牌、教室黑板报、食堂菜单灯箱与 1K 透明叶簇
└── data/               # 襄阳四中及水云墅三期 OSM 地理轮廓数据
```
