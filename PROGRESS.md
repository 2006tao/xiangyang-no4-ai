# 湖北省襄阳市第四中学（环城南路校区）↔ 冠通·水云墅三期 · Blender 4.5 + RTX 3080 Cycles 光追重制存档

> 引擎：**Blender 4.5.18 LTS + Cycles NVIDIA OptiX（RTX 3080 16GB）**，参考 `FangWHao/Shuimu-Tsinghua` 架构，1:1 米制尺度重建并同步导出高精交互资产。
> 项目路径：`/home/tmz/.gemini/antigravity/scratch/xiangyang-no4-blender`

## 里程碑存档清单
- [x] **B0**: 克隆研究 `Shuimu-Tsinghua`，安装 Blender 4.5.18 LTS，验证 RTX 3080 OptiX 硬件光追，准备 OSM 1:1 坐标与 CC0 Poly Haven 2K PBR + 4K HDRI
- [ ] **B1**: 查看 B 站参考视频（`BV16HC2zdEtz` / `BV16GCkzjEXh`）与襄阳四中新校区/水云墅三期真实实景照片，定稿 1:1 建筑外观与材质设计规范
- [ ] **B2**: 搭建 Cycles 写实材质与物理世界库（`src/materials.py`、`src/world.py`、`src/geom.py`）：含真实世界坐标多尺度风化/雨痕/墙根暗部、三层物理玻璃窗+室内景深盒、沥青磨耗与潮湿驳岸、4K HDRI + AgX 电影级调色
- [ ] **B3**: 精细建模襄阳四中核心建筑、南大门、西门、至善广场、学海劝学长廊、真实 3D 室内教室与红底黄字横幅/立体牌匾/空调外机（`src/build_campus.py`）
- [ ] **B4**: 精细建模鱼梁坪大道（斑马线开口、交通灯龙门架、公交站台、写实车流）、西门陪读商业底商（玻璃内景+发光门头+雨棚）与冠通·水云墅三期（桃李湾）11 栋住宅、新中式大门、中心镜面水池与桃李亭（`src/build_shuiyunshu.py`、`src/build_foliage.py`）
- [ ] **B5**: 多轮 RTX 3080 OptiX 渲染抽查 + 肉眼像素级审图迭代（对照真实照片逐一修复穿模、材质、光影、植被、门面清晰度）
- [ ] **B6**: 渲染 1920×1080 Cycles 光追写实大片组图 + 1080p 丝滑第一人称漫游成片（`ffmpeg` 合成），并保留完整 `.blend` 工程与导出高精 GLB 接入网页端 1:1 第一人称漫游
