# garden-asset-mill

游戏资产 → 修复 → LLM 重建模 → **可加工工程图纸** 的跨仓编排层。

设计文档见账号内 `游戏资产到工程图纸_一条龙管线设计.md`；本仓是它的垂直切片实现。

## 六段流水线

| 段 | 做什么 | 门禁 | 实现 |
|---|---|---|---|
| S0 | 游戏建模库接入（USDA/glTF/引擎导出） | **G0** 许可与来源，缺字段即拒 | `mill/geom.py::parse_usda` |
| S1 | 规范化到 DCS-1 + 白名单修复 | **G1** 独立审计水密 + 体积守恒 | `mill/geom.py::repair` |
| S2 | LLM 参数化重建 / 二创 | **G2** schema + 几何残差双锁 | `mill/recon.py` |
| S3 | 定长数运动学与机构复核 | **G3** 两次运行字节一致 + 机构自洽 | `mill/mech.py` |
| S4 | DXF/SVG/BOM/1:1 加工清单/STEP | **G4** 图上每个尺寸可反查 IR 字段 | `mill/draw.py` |
| S5 | dpack 封装 + GSIS 回执 | **G5** 指纹稳定且不含墙钟 | `mill/seal.py` |

## 三条设计红线（来自本账号已实测的缺陷）

1. **缺省值不得伪装成数据** —— 所有字段无默认，缺即拒收（G0/G2）。
2. **身份哈希不得含墙钟** —— 车辆仓现场抓到同输入 300 次产生 11 个不同 `verdict_id`，
   根因是墙上时钟进了哈希。本仓 `created_at` 明确排除在身份摘要外，有单测锁住。
3. **局部指标不得代替独立审计** —— 修复器自己的结论不算数，G1 只认独立 `audit()`。

## 尺寸出处制度

每个尺寸是 `Dim(value_mm, basis, source)`：

- `measured` 几何实测 / `standard` 标准件或规范表 → 正常标注 + GB/T 1804-m 公差
- `inferred` 推断 → 图上画成 `(40)`，**不给公差**；若被标公差，G4 直接判红

## 用法

```bash
# 单件资产体检（S0→S2）
python tools/run_pipeline.py asset path/to/model.usda --out build/asset

# 资产库批量（取样规则写进结果，不假装全量）
python tools/run_pipeline.py library --max 40 --size-cap 6291456 --out build/library

# DeviceIR -> 图纸包 + 六道门禁 + 回执（需先 git commit，回执要真实 40 位 SHA）
python tools/run_pipeline.py gate --out build/gate

# 门禁反向注入测试
python -m unittest discover -s tests -p "test_*.py"
```

## 依赖

- 主路径零第三方依赖：`geom` / `recon` / `draw` / `mech` / `gates` 只用标准库。
- `jsonschema`：schema 校验（G2）。
- `cadquery`：可选，缺则 STEP 如实报未产，不影响 DXF/SVG。
- 回执校验需同账号 `garden-adapter-core`（可用 `GARDEN_ADAPTER_CORE` 指定路径）；
  **取不到时直接报错，不用本地副本冒充校验**。

## 当前真实状态

- 往复门 DeviceIR 走通 S0→S5：产出 13 个工件（3 零件 DXF + 3 SVG + **3 个真 STEP** + BOM + 加工清单 + scene_ir + device_ir.sealed）。
- **自用交付流程**：`python tools/make_delivery.py` 产出自包含交付目录（`index.html` + `BASIS.md` + `MANIFEST.json` + `RECEIPT.json` + 图纸原件）。G0 双轨：`internal_only` 需人工显式签署才放行（签署原话入台账），`distribution` **独立判定、当前为 RED**，自用不会让它变绿。
- S3 在**上游自带的样例 IR 里查出安全包络自相矛盾**：声明急停距离 0.08 m／时间 250 ms，
  但 `max_acceleration=1.6 m/s²` 从 0.8 m/s 停住实际需要 0.20 m／500 ms。G3 判红，不自行改数。
- 图纸产物因来源包未声明许可，G0 判红 → **仅限本地参考，不得分发**。
- 参数化重建适用域：叠层棱柱 / 带孔棱柱 / 回转体代理；其余由 G2 残差退回并给量化理由。
- **S2 扩规则族的实测是负面结论**：225 件同批对照，旧口径 48 通过（41.7%）→ 新口径 49（42.6%），仅 +1 件。探针显示真正流失在 S1（103 件判不水密），而其中绝大多数 `gap/diag >= 1e-3` 是**真实开壳**（assimp/trimesh 测试夹具本身就是 1-2 个三角形的平面），拒绝是正确的。下一个杠杆是给单面片加厚（solidify），不是继续加规则族。


## 与 score-universal-ir 的对照：要不要训练 / 权重 / 约束

结论先说：**主链不需要训练权重，但需要它已有的那四样东西。**
下表每条都是从 `score-universal-ir` 直接搬过来的机制，不是类比。

| ScoreIR 里的东西 | 本仓落点 | 解决什么 |
|---|---|---|
| `rules/*.json` + `schema/rule.schema.json` | `rules/` + `schema/rule.v0.1.schema.json` | 规则即数据：新零件族加 JSON，不改代码；但只能组合已注册算子 |
| `scoreir/ai_output_guard.py` | `mill/guard.py` | 生成物**形态**先过关：散文结论、markdown 围栏、`<EV:>` 残留、自称"我已成功"、无出处数字、偷改阈值，一律拒 |
| `scoreir/calibration.py` | `mill/calib.py` | 标定前审四个前提；任一不成立，标定是在**制造误差**而不是修正误差 |
| `meta_audit` + `mutation` | `mill/mutation.py` | 12 个故障注入算子，判据响应率必须 100%，否则那条门禁形同虚设 |
| `models/split_asap.py` | `models/split.py` | 按来源分层 + 按目录分组 + 固定 seed + 相对路径清单入 sha256 台账 |
| `corpus/expand.py` | `corpus/export.py` + `mill/license.py` | 逐模型许可（glTF `asset.copyright` 与同目录 LICENSE/README 的本地字节证据） |

### 训练实测（不是意见）

```
语料 133 条（许可闸门后）  划分 99/34，跨集泄漏 0，清单重建一致 True
零依赖逻辑回归（确定性零初始化，不含随机数）
  val AUC = 1.0000   accuracy = 1.0000
  单特征消融 planar_area_ratio AUC = 0.9107
  前提审计：val 正例 6 / 负例 28 < 30  ->  calibratable = false
判定：权重不接入主链。
```

三点要坦白：

1. `AUC=1.0` 是**小样本假象**，不是模型强。我用自己写的 `calib.py` 审自己的模型，
   它给了 `calibratable=false`，所以 `rules.prismatic_score` 保持 0、不进判定。
2. 单几何特征已经 0.91，说明**可重建性是几何事实**，用平面占比 + 残差门禁就能定，
   学出来的东西没有超过"直接量"。
3. 真要接权重，前置条件是扩语料到正负各 ≥30 并让它显著超过消融基线；
   这一步做不做，取决于资产库里非棱柱件的占比（实测只有 ~16-26% 能棱柱化），
   那是 S2 的算法适用域问题，训练解决不了。

## 本地资产库（全部落盘，不依赖在线接口）

| 目录 | 规模 | 内容 |
|---|---|---|
| `asset-libraries/assimp-testmodels` | 844 文件 137 MB | gltf/obj/fbx/lwo/mdl/3ds 等多格式测试集 |
| `asset-libraries/gltf-khronos` | 2646 文件 1.45 GB | 224 gltf + 129 glb，引擎就绪 |
| `asset-libraries/gltf-old` | 1755 文件 1.70 GB | 230 gltf + 93 glb |
| `asset-libraries/trimesh-models` | 97 件解析 | obj/stl/ply 通用件（抽样许可全为 CC-BY-NC，不入语料） |
| `asset-libraries/scad3dlib` | 66 `.scad` | 参数化 CAD 库（需 OpenSCAD 求值，只登记不解析） |
| `garden-sand3d-adapter/_dl/s3d_samples` | 319 `.usda` | 游戏资产库（根目录无许可声明） |

许可判定是**逐模型**的：Khronos 140 件里 96 件（CC0 + CC-BY-4.0）放行、17 件 CC-BY-NC 拒绝。
FBX/LWO/MDL/3DS/DAE/BLEND 等专有格式在 `mill/formats.py` 的 `REGISTERED_ONLY` 里**只登记不解析**。
