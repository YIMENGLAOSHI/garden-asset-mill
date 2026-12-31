# NOTICE — 第三方与同源代码出处

本仓是跨仓编排层，大量能力来自同账号既有仓与 Determinism 三包。
以下哈希在 2026-12-31 由 `tools/write_notice.py` 现场计算，用于 CI 互检比对。

- **ai-revit-refactored/src/Print3D/drawing.py**
  - 本机路径：`D:\github-music\ai-revit-refactored\src\Print3D\drawing.py`
  - sha256：`e0c1a192a3b8b8a60170f53e9bb760da316bc1f91841f3900ae5288b54afab4c`

- **ai-revit-refactored/src/Mesh3D/mesh_clip.py**
  - 本机路径：`D:\github-music\ai-revit-refactored\src\Mesh3D\mesh_clip.py`
  - sha256：`aa9c35e496baf61dd7208eaedd4137ab547b24a5a7d843475991b110f9b62906`

- **garden-sand3d-adapter/tools/usda_mesh.py**
  - 本机路径：`D:\github-music\garden-sand3d-adapter\tools\usda_mesh.py`
  - sha256：`434e6debe7c931254a27a11100fa1da36f28c03a5dda518bd88808840fc37883`

- **garden-adapter-core/core/gsis.py**
  - 本机路径：`D:\github-music\garden-adapter-core\core\gsis.py`
  - sha256：`d20af173b0785b0a826196d44f6c10180918a483a846fb784d56b8e7845c208c`

- **DeterminismPack.zip**
  - 本机路径：`C:\Users\qiaoh\Downloads\DeterminismPack.zip`
  - sha256：`7b51c7177c02680eead3967acad0b92a85caba901298615403c12617671a45b2`

- **DeterminismPack_v0.1_补丁与DeviceIR模板.zip**
  - 本机路径：`C:\Users\qiaoh\Downloads\DeterminismPack_v0.1_补丁与DeviceIR模板.zip`
  - sha256：`895c454af9d954b111ee085aee1435d72424c6a165cbef87c025c824c90239a8`

- **DeterminismInteropPack_v0.3.zip**
  - 本机路径：`C:\Users\qiaoh\Downloads\DeterminismInteropPack_v0.3.zip`
  - sha256：`0e29b689138f8006d4738a67636d45e5b9e4104c20e4c5dbc2bd3ed63f563a0d`

- **upstream: DeterminismPack/Runtime/Fix32.cs**
  - 本机路径：`D:\github-music\_dl\detpack\DeterminismPack\DeterminismPack\Runtime\Fix32.cs`
  - sha256：`e4c5d1e2b7fed27232cb39c0b3334dbc325263585b991f5460bf0e567e7f61a9`

- **upstream: DeterminismPack/Runtime/DeterminismHash.cs**
  - 本机路径：`D:\github-music\_dl\detpack\DeterminismPack\DeterminismPack\Runtime\DeterminismHash.cs`
  - sha256：`70d3c403942ec2c83a19ef784365b1571b4dc7fd798a15175de45388655a1087`

- **device_ir.v0.1.schema.json**
  - 本机路径：`D:\github-music\_dl\detpack\DeterminismPack_v0.1_补丁与DeviceIR模板\DeterminismPack_v0.1_补丁与DeviceIR模板\device_ir\device_ir.v0.1.schema.json`
  - sha256：`f63b1e850b105c6f2d5878eb9825ff71717752c819609f19c1fa945aa2a290c7`

- **scene_ir.v0.1.schema.json**
  - 本机路径：`D:\github-music\_dl\detpack\DeterminismInteropPack_v0.3\DeterminismInteropPack_v0.3\schemas\scene_ir.v0.1.schema.json`
  - sha256：`ea6c03b7dc4f97c31c47c9113e71abb4c318f2aa29ad7e8432878a36cd792a3b`

- **mesh_asset.v0.1.schema.json**
  - 本机路径：`D:\github-music\_dl\detpack\DeterminismInteropPack_v0.3\DeterminismInteropPack_v0.3\schemas\mesh_asset.v0.1.schema.json`
  - sha256：`bc1ba528c86d723be52ba5f6fbf6363e9ccdac9ace736eab766b2e00826bbc81`

## 各阶段的复用关系

| 本仓位置 | 来源 | 方式 |
|---|---|---|
| `mill/draw.py` 的 `dxf_header/dxf_line/dxf_poly/dxf_text/dxf_dims_linear/_f/_out/Sheet/_fit/MM_TO_M/A3/MARGIN/TITLE_W/TITLE_H/LAYERS` | ai-revit-refactored `src/Print3D/drawing.py` | 逐字节 vendor（同作者、同 MIT），保持与源一致以便互检；本仓只新增 `dxf_circle/write_dxf/scan_dxf_dims/GBT1804_M/dim_label` |
| USDA 解析思路 | garden-sand3d-adapter `tools/usda_mesh.py` | 参考实现，本仓为 DCS-1 输出重写 |
| 体积守恒拒绝放行 | ai-revit-refactored `src/Print3D/gate.py` 的 `PrintGate` 纪律 | 沿用判据，非复制代码 |
| 回执契约 | garden-adapter-core `core/gsis.py` | **不 fork**：运行时按路径 import 权威模块校验，取不到即报错，不做本地降级 |
| `device_ir.v0.1` / `scene_ir.v0.1` / `mesh_asset.v0.1` schema | Determinism 三包 | 原样 vendor 到 `schemas/` |
| `mill/mech.py` 的 `Fix32` / FNV-1a | 包内 `Runtime/Fix32.cs`、`Runtime/DeterminismHash.cs` | 按 C# 语义逐项移植；差异点（整数除法向零截断、unchecked 回绕）在文件头列出并有单测 |

## 许可

- 同账号来源均为 MIT（作者相同）。
- Determinism 三包**未附带 LICENSE 文件**，因此本仓对由它们派生的图纸一律标
  `allows_derivative=false`，G0 门禁判红，产出仅限本地参考、不得分发。
  这不是保守，是现状：许可未声明就没有分发依据。

## 本轮新增的复用与数据来源

| 来源 | 学的是什么 | 落到哪里 |
|---|---|---|
| score-universal-ir `rules/*.json` + `schema/rule.schema.json` | 规则即数据：新族加 JSON 不改代码 | `rules/`、`schema/rule.v0.1.schema.json`、`mill/rules.py` |
| score-universal-ir `scoreir/ai_output_guard.py` | 生成物形态护栏先于数值门禁 | `mill/guard.py` |
| score-universal-ir `scoreir/calibration.py` | 标定前审计四个前提，否则标定是在制造误差 | `mill/calib.py` |
| score-universal-ir `meta_audit + mutation` | 判据是否真响应由实测决定 | `mill/mutation.py` |
| score-universal-ir `models/split_asap.py` | 分层划分 + 固定 seed + 相对路径清单入 sha256 台账 | `models/split.py` |
| score-universal-ir `corpus/expand.py` | 每条语料登记来源与许可，不过的不入语料 | `corpus/export.py`、`mill/license.py` |

### 本地资产库台账（一律以本地字节为准，不依赖在线接口）

| 目录 | 内容 | 取法 | 许可判定 |
|---|---|---|---|
| `D:\github-music\garden-sand3d-adapter\_dl\s3d_samples` | 319 个 `.usda` 游戏资产 | 既有本地 | 根目录无 LICENSE，逐模型 UNKNOWN -> 不入语料 |
| `D:\github-music\asset-libraries\assimp-testmodels` | 844 文件 136.7 MB，gltf/obj/fbx/lwo/mdl/... | git sparse clone | 仓库 MIT；但逐模型许可多为 UNKNOWN |
| `D:\github-music\asset-libraries\gltf-khronos` | 2646 文件 1.45 GB，224 gltf + 129 glb | codeload tar.gz，`sha256=aecd54d3…` | 逐模型：CC-BY-4.0 / CC0 / CC-BY-NC 混合 |
| `D:\github-music\asset-libraries\gltf-old` | 1755 文件 1.70 GB | codeload tar.gz | 逐模型混合 |
| `D:\github-music\asset-libraries\trimesh-models` | obj/stl/ply/gltf 通用件 | codeload tar.gz | 抽样 97 件全为 CC-BY-NC -> 不入语料 |
| `D:\github-music\asset-libraries\scad3dlib` | 66 个 `.scad` 参数化库 | git clone | MIT；需 OpenSCAD 求值，本切片只登记不解析 |

专有/未解析格式（fbx、lwo、mdl、3ds、dae、blend、max）**只登记不解析**，
不提供"看起来支持"的假接口；`mill/formats.py` 的 `REGISTERED_ONLY` 列出清单。

### 随仓携带的上游样例

- `upstream/example_reciprocating_gate.device_ir.json`
  - 来自 `DeterminismPack_v0.1_补丁与DeviceIR模板.zip`，用于让测试与变异算子在**离线、无外部路径**条件下也能跑（否则 CI 上因缺样例而静默 skip，响应率统计就成了自证）。
  - 副本 sha256：`f46ecaead66f6e42524fd4c2e9fab1c782f310664928cce7d535e83a8e7ae88a`
- `upstream/gate_assembly.step`（sha256 `e0fe6ef2688c541751d1ceeb0af7e61da1883975ac73a3c2eeb392658836e1dc`）与 `upstream/gate_assembly.step.sha256`（sha256 `24423e05469f006f8b8fcdd9a19a5359212b87849dd244b3be7bdc44fbc66bb1`）：随仓携带的**不可复现证据**，供单测在离线环境实跑。

## 一条由本仓测试抓到的仓库级缺陷

`upstream/gate_assembly.step` 首次提交后，CI 上的单测报**记录校验和与检出字节不符**（`e0fe6ef2…` vs `da80387d…`）。原因不是文件坏了，而是 git 把 STEP 当文本做了行尾归一化：`core.autocrlf=true` 下 checkout 改写了字节。

这与本账号在 TOE-CX / genome-evolution-platform 上遇到的"磁盘≠blob 但 git status 报 clean"是同一个坑，只是这次它伪装成"上游校验和不可信"。
**处置**：加 `.gitattributes` 把 `*.step/*.stl/*.ply/*.obj/*.usda` 等按 binary 处理，并重建 index；随后校验"index blob = 工作区文件 = 记录在案的 sha256"三者一致。修完 CI 复验。
