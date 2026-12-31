// inazuma_city.scad  —  稻妻城 · 原创参数化模型（本仓自作，无第三方著作权内容）
//
// 用途：证明 C8 链能把 .scad 一路推到「可加工图纸」，并且是一个**多件装配体**，
// 而不是单件支架。单位 = mm，出图后按 GB/T 1804-m 给未注公差。
//
// 设计取向（为了让重建规则族能判定，而不是为了让它好看）：
//   * 全部立面用阶梯棱柱近似唐破风曲线 —— 曲线面会被 S2 判为不可参数化；
//   * 每件自带装配销孔 Ø6 通孔，作为 holed-prism 规则的真实用例；
//   * 每件单独导出、各自置于原点（加工态），city() 负责装配态（预览态）。

/* 参数（装配比例 1:200 陈列模型） */
PLATE = 3.0;          // 石垣台阶厚
TOTAL_H = 205;        // 天守总高（含石垣）

module part(n) {
    if (n == 1) {                     // 石垣下层（含 4 个排水孔）
        difference() {
            cube([180, 140, 30]);
            for (a = [[20, 0], [160, 0], [20, 140], [160, 140]]) {
                translate([a[0], a[1] - 1, 12])
                    rotate([-90, 0, 0]) cylinder(h = 140 + 2, d = 8, $fn = 40);
            }
        }
    } else if (n == 2) {              // 石垣上层
        cube([148, 108, 26]);
    } else if (n == 3) {              // 天守台
        difference() {
            cube([116, 84, 20]);
            translate([58, 42, -1]) cylinder(h = 22, d = 6, $fn = 36);
        }
    } else if (n == 4) {              // 一层主体（门洞 + 4 柱销孔）
        difference() {
            cube([92, 66, 30]);
            translate([46, -1, 0]) cube([16, 68, 20]);           // 门洞
            for (p = [[10, 10], [82, 10], [10, 56], [82, 56]]) {
                translate([p[0], p[1], -1]) cylinder(h = 32, d = 6, $fn = 36);
            }
        }
    } else if (n == 5) {              // 一层屋檐
        translate([0, 0, 0]) cube([120, 92, 9]);
    } else if (n == 6) {              // 二层主体
        difference() {
            cube([78, 56, 26]);
            for (p = [[8, 8], [70, 8], [8, 48], [70, 48]]) {
                translate([p[0], p[1], -1]) cylinder(h = 28, d = 6, $fn = 36);
            }
        }
    } else if (n == 7) {              // 二层屋檐
        cube([104, 78, 8]);
    } else if (n == 8) {              // 三层主体
        cube([62, 44, 22]);
    } else if (n == 9) {              // 三层屋檐
        cube([86, 64, 7]);
    } else if (n == 10) {             // 顶层主体（千鸟形）
        difference() {
            cube([46, 36, 18]);
            translate([23, 18, -1]) cylinder(h = 20, d = 6, $fn = 36);
        }
    } else if (n == 11) {             // 最上屋檐
        cube([62, 48, 6]);
    } else if (n == 12) {             // 望楼 + 鸱尾座
        difference() {
            union() {
                cube([26, 20, 14]);
                translate([7, 4, 14]) cube([12, 12, 12]);
            }
            translate([13, 10, -1]) cylinder(h = 28, d = 6, $fn = 36);
        }
    } else if (n == 13) {             // 鸟居 · 右柱（带榫）
        difference() {
            union() {
                cube([14, 14, 96]);
                translate([0, 0, 96]) cube([14, 14, 6]);
            }
            translate([7, 7, -1]) cylinder(h = 8, d = 6, $fn = 36);
        }
    } else if (n == 14) {             // 鸟居 · 左柱
        difference() {
            cube([14, 14, 96]);
            translate([7, 7, -1]) cylinder(h = 8, d = 6, $fn = 36);
        }
    } else if (n == 15) {             // 鸟居 · 岛木（横梁）
        cube([140, 12, 10]);
    } else if (n == 16) {             // 鸟居 · 笠木
        cube([152, 16, 8]);
    } else if (n == 17) {             // 石灯笼 · 基础
        cube([34, 34, 10]);
    } else if (n == 18) {             // 石灯笼 · 竿（带上下销）
        difference() {
            union() {
                translate([0, 0, 10]) cube([12, 12, 34]);
            }
            translate([6, 6, 8]) cylinder(h = 6, d = 6, $fn = 36);
        }
    } else if (n == 19) {             // 石灯笼 · 火袋（四向透孔）
        difference() {
            cube([26, 26, 22]);
            for (i = [0:3]) {
                rotate([0, 0, i * 90])
                translate([13, -1, 6]) cube([1, 28, 10]);
            }
        }
    } else if (n == 20) {             // 石灯笼 · 笠（盖）
        cube([40, 40, 8]);
    }
}

/* ---- 装配态（仅用于整体预览与总尺寸） ---- */
module city() {
    translate([0, 0, 0]) part(1);
    translate([16, 16, 30]) part(2);
    translate([32, 28, 56]) part(3);
    translate([44, 37, 76]) part(4);
    translate([30, 24, 106]) part(5);
    translate([53, 55, 115]) part(6);
    translate([40, 43, 141]) part(7);
    translate([59, 68, 149]) part(8);
    translate([47, 60, 171]) part(9);
    translate([67, 74, 178]) part(10);
    translate([59, 68, 196]) part(11);
    translate([77, 84, 202]) part(12);
    translate([-70, 60, 0]) part(13);
    translate([-36, 60, 0]) part(14);
    translate([-74, 61, 96]) part(15);
    translate([-80, 59, 106]) part(16);
    translate([196, 60, 0]) part(17);
    translate([207, 71, 10]) part(18);
    translate([203, 67, 44]) part(19);
    translate([196, 60, 66]) part(20);
}

/* ---- 出图态：PN>0 时只导出第 PN 件（置于原点）；PN=0 导出装配体做预览 ----
   openscad -D PN=7 ... 会覆盖下面的顶层赋值，这是逐件导出的开关。 */
PN = 0;

if (PN > 0) {
    part(PN);
} else if ($preview) {
    city();
} else {
    city();
}
