// bracket.scad — C8 链的自证用例（本仓原创，无第三方许可负担）
// 一块带安装孔与加强筋的连接板：板体 + 2 个 Ø9 通孔 + 1 条筋
plate_L = 120;   // mm
plate_W = 60;
plate_T = 8;
hole_d = 9;
hole_pitch = 90;
rib_t = 6;
rib_h = 25;

difference() {
    union() {
        translate([0, 0, 0]) cube([plate_L, plate_W, plate_T]);
        translate([plate_L/2 - rib_t/2, plate_W/2 - 12, plate_T])
            cube([rib_t, 24, rib_h]);
    }
    translate([(plate_L - hole_pitch)/2, plate_W/2, -1])
        cylinder(h = plate_T + 2, d = hole_d, $fn = 48);
    translate([(plate_L + hole_pitch)/2, plate_W/2, -1])
        cylinder(h = plate_T + 2, d = hole_d, $fn = 48);
}
