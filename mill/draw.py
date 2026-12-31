# -*- coding: utf-8 -*-
"""draw.py — S4 工程出图：DXF（R12，1:1 真实 mm）+ SVG（A3 图框）+ BOM + 加工清单。

DXF 原语层与 Sheet 图框层 vendor 自
ai-revit-refactored/src/Print3D/drawing.py（同作者、同 MIT，见 NOTICE.md），
保持与源仓逐字节一致以便 CI 互检；本文件新增的是机械件视图与尺寸出处登记。

坐标约定沿用源仓：DXF 用**米制毫米、模型 1:1**（$INSUNITS=4），CAD 里量出即真实尺寸。
尺寸标注是手算的标注线 + 文字（不是 DIMENSION 实体），原因见源仓 docstring。
"""
from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

MM_TO_M = 0.001
A3 = (420.0, 297.0)                       # 纸面毫米
MARGIN = 12.0
TITLE_W, TITLE_H = 150.0, 38.0

LAYERS = ["AXIS", "WALL", "OPENING", "MEP", "DIM", "TEXT", "FRAME", "BED", "ROOM"]
LAYERS_MECH = ["OUTLINE", "HOLE", "CENTER", "DIM", "TEXT", "FRAME", "TABLE"]


def _out(path):
    """写出前建父目录。"""
    from pathlib import Path as _P
    p = _P(path)
    if str(p.parent) not in ("", ".") and not p.parent.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _f(v: float, nd: int = 3) -> str:
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


# ==================================================================== DXF
def dxf_header(layers: Sequence[str] = LAYERS) -> List[str]:
    out = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009",
           "9", "$INSUNITS", "70", "4",                      # 4 = 毫米
           "9", "$MEASUREMENT", "70", "1", "0", "ENDSEC",
           "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(layers))]
    for name in layers:
        out += ["0", "LAYER", "2", name, "70", "0", "62", "7", "6", "CONTINUOUS"]
    out += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    return out


def dxf_line(x1: float, y1: float, x2: float, y2: float, layer: str) -> List[str]:
    return ["0", "LINE", "8", layer, "10", _f(x1), "20", _f(y1), "30", "0",
            "11", _f(x2), "21", _f(y2), "31", "0"]


def dxf_poly(pts: Sequence[Sequence[float]], layer: str, closed: bool = True) -> List[str]:
    out = ["0", "POLYLINE", "8", layer, "70", "1" if closed else "0"]
    for p in pts:
        out += ["0", "VERTEX", "8", layer, "10", _f(p[0]), "20", _f(p[1]), "30", "0"]
    return out + ["0", "SEQEND"]


def dxf_text(x: float, y: float, h: float, s: str, layer: str = "TEXT") -> List[str]:
    return ["0", "TEXT", "8", layer, "10", _f(x), "20", _f(y), "30", "0",
            "40", _f(h), "1", str(s)]


def dxf_dims_linear(pts: Sequence[Tuple[float, float, float, float, str]],
                    layer: str = "DIM") -> List[str]:
    """(x1,y1,x2,y2,label) —— 标注线 + 延伸线 + 文字（文字里是真实 mm 数值）。"""
    out: List[str] = []
    for x1, y1, x2, y2, label in pts:
        out += dxf_line(x1, y1, x2, y2, layer)
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1.0
        ox, oy = -dy / n * 3000.0, dx / n * 3000.0        # 6m 图纸上 30mm 的延伸（模型 mm）
        out += dxf_line(x1, y1, x1 + ox, y1 + oy, layer)
        out += dxf_line(x2, y2, x2 + ox, y2 + oy, layer)
        out += dxf_text((x1 + x2) / 2.0 + ox, (y1 + y2) / 2.0 + oy, 2500.0, label, "DIM")
    return out


DXF_FOOTER = ["0", "ENDSEC", "0", "EOF"]


def write_dxf(entities: List[str], path: str | Path, layers: Sequence[str] = LAYERS_MECH) -> Path:
    e = dxf_header(layers) + list(entities) + DXF_FOOTER
    out = _out(path)
    out.write_text("\n".join(e) + "\n", encoding="utf-8")
    return out


def scan_dxf_dims(path: str | Path) -> List[str]:
    """从写出的 DXF 里**独立读回** DIM/TABLE 层的文字，用于 G4 反查。"""
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    vals, layer = [], None
    i = 0
    while i < len(lines) - 1:
        code, data = lines[i].strip(), lines[i + 1].strip()
        if code == "8":
            layer = data
        elif code == "1" and layer in ("DIM", "TABLE"):
            vals.append(data)
        i += 2
    return vals


# ==================================================================== SVG
class Sheet:
    """A3 横向图框，坐标 = 纸面毫米，Y 向上。"""

    def __init__(self, size: Tuple[float, float] = A3, title: str = "",
                 subtitle: str = "", rows: Optional[List[Tuple[str, str]]] = None) -> None:
        self.w, self.h = size
        self.title = title
        self.subtitle = subtitle
        self.rows = rows or []
        self.body: List[str] = []

    def _pt(self, x: float, y: float) -> Tuple[float, float]:
        return (x, self.h - y)

    def line(self, x1, y1, x2, y2, stroke="#222", width=0.25, dash=None, layer="") -> None:
        p1, p2 = self._pt(x1, y1), self._pt(x2, y2)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.body.append(f'<line x1="{p1[0]:.2f}" y1="{p1[1]:.2f}" x2="{p2[0]:.2f}" '
                         f'y2="{p2[1]:.2f}" stroke="{stroke}" stroke-width="{width}"{da}/>')

    def poly(self, pts: Iterable[Sequence[float]], fill="none", stroke="#222", width=0.25,
             opacity=1.0, dash=None) -> None:
        s = " ".join(f"{self._pt(p[0], p[1])[0]:.2f},{self._pt(p[0], p[1])[1]:.2f}" for p in pts)
        da = f' stroke-dasharray="{dash}"' if dash else ""
        self.body.append(f'<polygon points="{s}" fill="{fill}" fill-opacity="{opacity}" '
                         f'stroke="{stroke}" stroke-width="{width}"{da}/>')

    def circle(self, cx, cy, r, stroke="#222", width=0.25, fill="none") -> None:
        p = self._pt(cx, cy)
        self.body.append(f'<circle cx="{p[0]:.2f}" cy="{p[1]:.2f}" r="{r:.2f}" '
                         f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"/>')

    def text(self, x, y, s, size=3.2, anchor="start", color="#111", weight="400") -> None:
        p = self._pt(x, y)
        self.body.append(f'<text x="{p[0]:.2f}" y="{p[1]:.2f}" font-size="{size}" '
                         f'text-anchor="{anchor}" fill="{color}" font-weight="{weight}" '
                         f'font-family="ui-sans-serif,system-ui,sans-serif">{s}</text>')

    def dim_h(self, x1, x2, y, label, size=2.6) -> None:
        self.line(x1, y - 2.2, x1, y + 2.2, "#999", 0.18)
        self.line(x2, y - 2.2, x2, y + 2.2, "#999", 0.18)
        self.line(x1, y, x2, y, "#333", 0.3)
        for ex, ey in ((x1, y), (x2, y)):     # 箭头（两个小三角）
            d = 1.6
            self.poly([(ex, ey), (ex + (d if ex == x1 else -d), ey + 0.45),
                       (ex + (d if ex == x1 else -d), ey - 0.45)], fill="#333", stroke="none")
        self.text((x1 + x2) / 2.0, y + 1.5, label, size, "middle", "#111")

    def dim_v(self, y1, y2, x, label, size=2.6) -> None:
        self.line(x - 2.2, y1, x + 2.2, y1, "#999", 0.18)
        self.line(x - 2.2, y2, x + 2.2, y2, "#999", 0.18)
        self.line(x, y1, x, y2, "#333", 0.3)
        self.text(x - 1.2, (y1 + y2) / 2.0, label, size, "end", "#111")

    def render(self) -> str:
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}mm" height="{self.h}mm" '
                f'viewBox="0 0 {self.w} {self.h}">')
        frame = [
            f'<rect x="0" y="0" width="{self.w}" height="{self.h}" fill="#fff"/>',
        ]
        x0, y0 = MARGIN, MARGIN
        x1, y1 = self.w - MARGIN, self.h - MARGIN
        tb = [
            f'<rect x="{x0}" y="{y0}" width="{x1 - x0:.2f}" height="{y1 - y0:.2f}" fill="none" stroke="#333" stroke-width="0.5"/>',
            f'<rect x="{x1 - TITLE_W:.2f}" y="{y1 - TITLE_H:.2f}" width="{TITLE_W}" height="{TITLE_H}" fill="#f7f7f7" stroke="#333" stroke-width="0.35"/>',
        ]
        tx, ty = x1 - TITLE_W + 3, y1 - TITLE_H + 5.5
        txt = [f'<text x="{tx}" y="{ty}" font-size="4.2" font-weight="600">{self.title}</text>']
        for r, (k, v) in enumerate(self.rows):
            txt.append(f'<text x="{tx}" y="{ty + 4.4 + r * 3.4}" font-size="2.6" fill="#444">{k}</text>')
            txt.append(f'<text x="{tx + 26}" y="{ty + 4.4 + r * 3.4}" font-size="2.6">{v}</text>')
        if self.subtitle:
            txt.append(f'<text x="{x0 + 3}" y="{y0 + 6}" font-size="3.2" fill="#444">{self.subtitle}</text>')
        return head + "".join(frame + tb + txt + self.body) + "</svg>"


def _fit(bb: Sequence[float], box_w: float, box_h: float) -> Tuple[float, float, float]:
    """返回 (scale, ox, oy)：模型 mm -> 纸面 mm，居中放进入口区。"""
    x0, y0, x1, y1 = bb
    mw, mh = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
    s = min(box_w / mw, box_h / mh)
    return s, (box_w - mw * s) / 2.0 - x0 * s, (box_h - mh * s) / 2.0 - y0 * s


# ==================================================================== 公差
# GB/T 1804-2000 一般公差 m 级（线性尺寸）。数值取自该标准的尺寸分段与极限偏差。
GBT1804_M = [(0.5, 3, 0.1), (3, 6, 0.1), (6, 30, 0.2), (30, 120, 0.3), (120, 400, 0.5),
             (400, 1000, 0.8), (1000, 2500, 1.2), (2500, 4000, 1.5), (4000, 6300, 2.0)]


def tol_m(nominal_mm: float) -> Optional[float]:
    for lo, hi, t in GBT1804_M:
        if lo < nominal_mm <= hi:
            return t
    return None


def dim_label(d) -> str:
    """Dim -> 图面文字。inferred 走括号且不给公差。"""
    lab = d.label()
    if not d.toleranced:
        return lab
    t = tol_m(d.value_mm)
    return f"{lab}±{_f(t, 1)}" if t is not None else lab
