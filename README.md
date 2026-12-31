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

- 往复门 DeviceIR 走通 S2→S5，产出逐件 DXF/SVG/STEP + BOM + 加工清单。
- S3 在**上游自带的样例 IR 里查出安全包络自相矛盾**：声明急停距离 0.08 m／时间 250 ms，
  但 `max_acceleration=1.6 m/s²` 从 0.8 m/s 停住实际需要 0.20 m／500 ms。G3 判红，不自行改数。
- 图纸产物因来源包未声明许可，G0 判红 → **仅限本地参考，不得分发**。
- 参数化重建的适用域是棱柱类零件；非棱柱件由 G2 残差退回并给出量化理由。
