import hashlib
import io
import os

K = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = {
    "ai-revit-refactored/src/Print3D/drawing.py":
        r"D:\github-music\ai-revit-refactored\src\Print3D\drawing.py",
    "ai-revit-refactored/src/Mesh3D/mesh_clip.py":
        r"D:\github-music\ai-revit-refactored\src\Mesh3D\mesh_clip.py",
    "garden-sand3d-adapter/tools/usda_mesh.py":
        r"D:\github-music\garden-sand3d-adapter\tools\usda_mesh.py",
    "garden-adapter-core/core/gsis.py":
        r"D:\github-music\garden-adapter-core\core\gsis.py",
    "DeterminismPack.zip":
        r"C:\Users\qiaoh\Downloads\DeterminismPack.zip",
    "DeterminismPack_v0.1_补丁与DeviceIR模板.zip":
        r"C:\Users\qiaoh\Downloads\DeterminismPack_v0.1_补丁与DeviceIR模板.zip",
    "DeterminismInteropPack_v0.3.zip":
        r"C:\Users\qiaoh\Downloads\DeterminismInteropPack_v0.3.zip",
    "upstream: DeterminismPack/Runtime/Fix32.cs":
        r"D:\github-music\_dl\detpack\DeterminismPack\DeterminismPack\Runtime\Fix32.cs",
    "upstream: DeterminismPack/Runtime/DeterminismHash.cs":
        r"D:\github-music\_dl\detpack\DeterminismPack\DeterminismPack\Runtime\DeterminismHash.cs",
    "device_ir.v0.1.schema.json":
        r"D:\github-music\_dl\detpack\DeterminismPack_v0.1_补丁与DeviceIR模板"
        r"\DeterminismPack_v0.1_补丁与DeviceIR模板\device_ir\device_ir.v0.1.schema.json",
    "scene_ir.v0.1.schema.json":
        r"D:\github-music\_dl\detpack\DeterminismInteropPack_v0.3"
        r"\DeterminismInteropPack_v0.3\schemas\scene_ir.v0.1.schema.json",
    "mesh_asset.v0.1.schema.json":
        r"D:\github-music\_dl\detpack\DeterminismInteropPack_v0.3"
        r"\DeterminismInteropPack_v0.3\schemas\mesh_asset.v0.1.schema.json",
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


L = ["# NOTICE — 第三方与同源代码出处", "",
     "本仓是跨仓编排层，大量能力来自同账号既有仓与 Determinism 三包。",
     "以下哈希在 2026-12-31 由 `tools/write_notice.py` 现场计算，用于 CI 互检比对。", ""]
for label, p in SRC.items():
    ok = os.path.isfile(p)
    L.append("- **%s**" % label)
    L.append("  - 本机路径：`%s`" % p)
    L.append("  - sha256：`%s`" % (sha(p) if ok else "（取不到文件）"))
    L.append("")

L += [
    "## 各阶段的复用关系",
    "",
    "| 本仓位置 | 来源 | 方式 |",
    "|---|---|---|",
    "| `mill/draw.py` 的 `dxf_header/dxf_line/dxf_poly/dxf_text/dxf_dims_linear/_f/_out/"
    "Sheet/_fit/MM_TO_M/A3/MARGIN/TITLE_W/TITLE_H/LAYERS` | "
    "ai-revit-refactored `src/Print3D/drawing.py` | 逐字节 vendor（同作者、同 MIT），"
    "保持与源一致以便互检；本仓只新增 `dxf_circle/write_dxf/scan_dxf_dims/GBT1804_M/dim_label` |",
    "| USDA 解析思路 | garden-sand3d-adapter `tools/usda_mesh.py` | 参考实现，本仓为 DCS-1 输出重写 |",
    "| 体积守恒拒绝放行 | ai-revit-refactored `src/Print3D/gate.py` 的 `PrintGate` 纪律 | 沿用判据，非复制代码 |",
    "| 回执契约 | garden-adapter-core `core/gsis.py` | **不 fork**：运行时按路径 import 权威模块校验，"
    "取不到即报错，不做本地降级 |",
    "| `device_ir.v0.1` / `scene_ir.v0.1` / `mesh_asset.v0.1` schema | Determinism 三包 | "
    "原样 vendor 到 `schemas/` |",
    "| `mill/mech.py` 的 `Fix32` / FNV-1a | 包内 `Runtime/Fix32.cs`、`Runtime/DeterminismHash.cs` | "
    "按 C# 语义逐项移植；差异点（整数除法向零截断、unchecked 回绕）在文件头列出并有单测 |",
    "",
    "## 许可",
    "",
    "- 同账号来源均为 MIT（作者相同）。",
    "- Determinism 三包**未附带 LICENSE 文件**，因此本仓对由它们派生的图纸一律标",
    "  `allows_derivative=false`，G0 门禁判红，产出仅限本地参考、不得分发。",
    "  这不是保守，是现状：许可未声明就没有分发依据。",
    "",
]
missing = [l for l, p in SRC.items() if not os.path.isfile(p)]
if missing:
    # 源仓不在场时绝不覆盖已写好的 NOTICE —— 那会把真实哈希换成"取不到文件"，
    # 等于用一次无关运行污染出处台账。本脚本仅限本地全量环境使用。
    print("有 %d 个来源不在场，拒绝改写 NOTICE.md：%s" % (len(missing), missing[:3]))
    raise SystemExit(4)
io.open(os.path.join(K, "NOTICE.md"), "w", encoding="utf-8").write("\n".join(L))
print("NOTICE.md 写入，%d 行，%d 个哈希" % (len(L), len(SRC)))

