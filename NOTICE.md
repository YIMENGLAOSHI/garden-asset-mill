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

## 跨仓接缝已闭合（本轮合并记录）

| 接缝 | PR | 状态 | 上游 commit |
|---|---|---|---|
| garden-adapter-core：`DOMAINS += manufacturing`、`MCP_SERVER_IDS` + `is_known_server()` | **#3** | **已合并** | `d96eb89` |
| ai-revit-refactored：`src/GeoDraw/`（DXF 原语 + A3 图框，逐字节搬出） | **#23** | **已合并** | `23d5347` |

### 这两条现在是可以被机器验证的事实，不是声明

`tests/test_gates.py::TestSeamAgainstUpstreamContracts` 直接加载**权威仓**的
`core/gsis.py` 与 `core/contracts.py`，断言：

- `manufacturing in gsis.DOMAINS`
- `"asset-mill" in contracts.MCP_SERVER_IDS`，且 `is_known_server("Asset-Mill") is False`

两条都在 CI 上**实跑通过、无 skip**。若上游把改动回退，本仓测试立刻红。

### vendor 互检对象已变更

上游 #23 合并后，本仓 `mill/draw.py` 里搬来的 DXF/`Sheet` 原语对应的**权威来源**
从 `src/Print3D/drawing.py` 变为 **`src/GeoDraw/dxf.py` + `src/GeoDraw/sheet.py`**。
本地 `tools/write_notice.py` 的比对路径需随之更新；在跨仓互检脚本改完前，
NOTICE 里记录的仍是 `src/Print3D/drawing.py` 的原始哈希（f1b168d6 时点），
因为那才是本仓当前副本的真实出处——**不把出处指向自己还没同步的代码**。

### 回执 domain 已切真

`mill/seal.py` 的 `build_receipt()` 现在写 `domain="manufacturing"`，
不再是借用的 `simulation`。回执仍由权威 `core.gsis.validate()` 校验通过（G5 PASS）。
