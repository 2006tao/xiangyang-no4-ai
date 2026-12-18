# 湖北省襄阳市第四中学（环城南路校区）↔ 冠通·水云墅三期 · Blender 4.5 多气象光追重制存档（v2.0）

> 引擎：**Blender 4.5.18 LTS + Cycles NVIDIA OptiX（RTX 3080 Laptop 16GB）**
> 项目路径：`/home/tmz/.gemini/antigravity/scratch/xiangyang-no4-blender`

## v2.0 核心规模与升级指标
- 主工程文件：`xiangyang_no4_shuiyunshu.blend`（**101.33 MB**，内嵌全部 **55 张** 2K CC0 Poly Haven 贴图、Alpha 镂空多叶枝条与中文招牌贴图）
- 场景体量：**2,580 组对象** ｜ 唯一多边形：**899,031** ｜ 实例多边形：**1,183,722** ｜ **78 组 Cycles 物理 PBR 材质**
- 物理气象系统（`src/weather.py`）：Nishita 物理大气天空 + 真实可见太阳盘 + 3D 体积云层（`Weather_3D_Clouds`）+ 程序化雨后水洼反光节点，支持 **4 套气象预设**：
  1. `sunset_glow`（日落晚霞：低角度夕阳、金粉晚霞体积云、微湿反光广场、外廊与门楼暖灯亮起）
  2. `golden_clouds`（晴空积云：深蓝物理天穹 + 翻涌白积云）
  3. `after_rain`（雨后初霁：阴云破光 + 全路面/广场高反光雨湿水洼镜面）
  4. `dusk_bluehour`（蓝调暮色：紫蓝黄昏天光 + 学海湖畔流线暖光灯带 + 劝学长廊内透 + 水云墅万家灯火）
- 抖音实景 + AI 参考图闭环：采集 6 条抖音实景视频 22 帧拼图（`refs/douyin_collage.png`）并生成 2 张 AI 建筑与天光参考图板（`refs/ai_corridor_sunset_ref.jpg`、`refs/ai_xuehai_corridor_clouds_ref.jpg`），据此全面升级：
  - 教学楼 **1.85m 真深度开放式外廊**（玻璃+不锈钢护栏、红陶竖向框架、走廊暖光筒灯、教室走廊窗台与橙色储物柜、屋顶玻璃采光盒、深邃暗凹镂空楼梯间花格）
  - 明德/立德/厚德/至善楼 **干挂银灰花岗岩红字门廊 + 双联白圆柱深灰石柱墩 + 3 座多层空中连廊**
  - 学海 **坡面钢玻顶劝学长廊 + 低矮深灰花岗岩湖畔观景栏杆 + 蓝调湖畔暖光灯带**
  - **423 棵 Alpha 镂空多叶真枝叶乔木**（香樟/银杏/樱花/玉兰/垂柳，350 万+独立叶片）+ **186 丛真叶灌木** + **1,132 丛 3D 立体草丛** + **150 簇郁金香花坛** + **100 丛湖畔芦苇** + **73 处银杏/樱花落叶** + **18 张 2K Poly Haven 漫反射/粗糙度/法线 PBR 贴图**

## 交付清单
- [x] **12 张 1920×1080（80 采样 OptiX 降噪）多气象成图**：`renders/final_v2/01..12.png`
- [x] **v2 7 镜 420 帧 24fps 多气象日落→暮色漫游成片**：`film/xiangyang_no4_to_shuiyunshu_walkthrough.mp4`（15.96 MB）
- [x] **本地多气象筛选画廊与视频展示页**：`http://127.0.0.1:5173/`（`index.html`）
- [x] **1:1 可交互第一人称漫游主工程**：`xiangyang_no4_shuiyunshu.blend`
