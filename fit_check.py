"""Check round mounting holes and the edge connector on one EasyEDA PCB."""

import argparse
import json
import math
from pathlib import Path


MM_PER_MIL = 0.0254
ROUNDING_MM = 0.00001
ANGLE_TOLERANCE_DEG = 0.0001
CONNECTOR_PART = ("TYPE-C-31-M-12", "C165948")


def read_project(project):
    if project.suffix.lower() != ".eprj3":
        raise ValueError("请选择嘉立创 EDA 专业版的 .eprj3 项目文件")
    manifest = json.loads(project.read_text(encoding="utf-8-sig"))
    boards = manifest["profile"]["pcbs"]
    if len(boards) != 1:
        raise ValueError("首版要求工程包含一块 PCB")
    pcb_id, pcb = next(iter(boards.items()))
    title = pcb["title"]
    if not title or any(char in title for char in "/\\:"):
        raise ValueError("工程索引中的 PCB 标题无效")
    return title, pcb_records(project.parent / "pcb" / f"{title}.epcb2", pcb_id)


def pcb_records(path, pcb_id):
    records = []
    active = False
    device_id = None
    matches = 0
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if not line.strip():
                continue
            header, separator, raw = line.strip().partition("||")
            if not separator:
                raise ValueError(f"无法读取 PCB 源文件中的图元记录 · {path.name}")
            head = json.loads(header)
            kind = head["type"]
            if kind == "DOCHEAD":
                doc = json.loads(raw.removesuffix("|"))
                active = doc.get("docType") == "PCB" and doc.get("uuid") == pcb_id
                device_id = doc["uuid"] if doc.get("docType") == "DEVICE" else None
                matches += int(active)
            elif device_id and kind == "META":
                records.append(("DEVICE", device_id, json.loads(raw.removesuffix("|"))))
            elif active and kind in {"ATTR", "COMPONENT", "PAD"}:
                records.append((kind, head["id"], json.loads(raw.removesuffix("|"))))
    if matches != 1:
        raise ValueError(f"PCB 源文件中的文档编号与工程索引不一致 · {path.name}")
    return records


def number(value, field):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"{field} 需要填写有限数值")
    return float(value)


def pair(value, field):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{field} 需要填写两个坐标")
    return tuple(number(x, field) for x in value)


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} 需要填写名称")
    return value


def project_xy(x, y, datum):
    return tuple(number(number(v, "PCB 坐标") * MM_PER_MIL - d, "换算坐标")
                 for v, d in zip((x, y), datum))


def hole_geometry(pad, datum):
    hole = pad.get("hole") or {}
    diameter = number(hole.get("height"), "孔径")
    if (pad.get("plated") is not False or pad.get("layerId") != 12
            or hole.get("holeType") != "ROUND" or diameter <= 0
            or hole.get("width") != diameter
            or pad.get("padOffsetX", 0) != 0 or pad.get("padOffsetY", 0) != 0):
        raise ValueError("安装孔需要使用无偏心的独立圆形非金属化孔（NPTH）")
    return project_xy(pad["centerX"], pad["centerY"], datum), diameter * MM_PER_MIL


def associate_holes(records, targets, datum):
    pads = [body for kind, _, body in records if kind == "PAD"]
    actual = {}
    for hole_id, _ in targets:
        matches = [pad for pad in pads if pad.get("num") == hole_id]
        if len(matches) != 1:
            raise ValueError(f"无法唯一定位安装孔 · {hole_id}")
        actual[hole_id] = hole_geometry(matches[0], datum)
    return actual


def connector_position(records, name, datum, part):
    ids = {body["parentId"] for kind, _, body in records
           if kind == "ATTR" and body.get("key") == "Designator" and body.get("value") == name}
    matches = [body for kind, key, body in records if kind == "COMPONENT" and key in ids]
    if len(ids) != 1 or len(matches) != 1:
        raise ValueError(f"无法唯一定位接口器件 · {name}")
    component = matches[0]
    if component.get("layerId") != 1:
        raise ValueError(f"只支持顶层接口器件 · {name}")

    attributes = [body for kind, _, body in records if kind == "ATTR" and body.get("parentId") in ids]
    devices = [body["value"] for body in attributes if body.get("key") == "Device"]
    footprints = [body["value"] for body in attributes if body.get("key") == "Footprint"]
    metadata = [body["attributes"] for kind, key, body in records if kind == "DEVICE" and key in devices]
    if len(devices) != 1 or len(metadata) != 1:
        raise ValueError(f"无法从 PCB 核对接口的制造商型号和立创编号 · {name}")
    properties = metadata[0]
    actual_part = (properties.get("Manufacturer Part"), properties.get("Supplier Part"))
    if actual_part != part:
        raise ValueError(f"接口器件与尺寸表型号不匹配 · {name}")
    if len(footprints) != 1 or not footprints[0] or footprints[0] != properties.get("Footprint"):
        raise ValueError(f"接口器件的封装与器件库不一致 · {name}")
    return project_xy(component["x"], component["y"], datum), number(component["angle"], "接口方向")


def check_connector(records, fixture, datum):
    name = text(fixture["designator"], "接口位号")
    part = (text(fixture["manufacturer_part"], "制造商型号"), text(fixture["supplier_part"], "立创编号"))
    expected_rotation = number(fixture["rotation_deg"], "标称接口方向")
    if (part != CONNECTOR_PART or fixture.get("edge") != "y_min"
            or abs(math.remainder(expected_rotation, 360)) > ANGLE_TOLERANCE_DEG):
        raise ValueError("首版只支持 TYPE-C-31-M-12（C165948）朝向板的 Y 最小边")

    anchor = pair(fixture["anchor_mm"], "标称接口锚点")
    opening_left, opening_right = pair(fixture["opening_x_mm"], "开口 X 范围")
    width = number(fixture["body_width_mm"], "接口外壳宽度")
    tolerance = number(fixture["normal_tolerance_mm"], "接口法向公差")
    if opening_left >= opening_right or width <= 0 or tolerance < 0:
        raise ValueError("接口开口范围、外壳宽度或法向公差无效")

    (x, y), angle = connector_position(records, name, datum, part)
    angle_error = abs(math.remainder(math.remainder(angle, 360) - math.remainder(expected_rotation, 360), 360))
    facing = angle_error <= ANGLE_TOLERANCE_DEG
    normal_offset = number(abs(y - anchor[1]), "接口法向偏差")
    violations = []
    if not facing:
        violations.append("wrong_orientation")
    if normal_offset > tolerance + ROUNDING_MM:
        violations.append("normal_offset")

    projection = None
    overhang = None
    if facing:
        left = number(x - width / 2, "接口左边界")
        right = number(x + width / 2, "接口右边界")
        left_overhang = number(max(0, opening_left - left), "接口左侧越界")
        right_overhang = number(max(0, right - opening_right), "接口右侧越界")
        if left_overhang > ROUNDING_MM:
            violations.append("left_overhang")
        if right_overhang > ROUNDING_MM:
            violations.append("right_overhang")
        projection = [round(left, 6), round(right, 6)]
        overhang = {"left": round(left_overhang, 6), "right": round(right_overhang, 6)}
    return {
        "status": "fail" if violations else "pass",
        "designator": name,
        "anchor_mm": [round(x, 6), round(y, 6)],
        "rotation_deg": angle,
        "projection_x_mm": projection,
        "opening_x_mm": [opening_left, opening_right],
        "overhang_mm": overhang,
        "normal_offset_mm": round(normal_offset, 6),
        "normal_tolerance_mm": tolerance,
        "violations": violations,
    }


def check(project, fixture):
    title, records = read_project(project)
    datum = pair(fixture["datum_mm"], "datum_mm")
    targets = fixture["holes"]
    if not isinstance(targets, list) or not targets:
        raise ValueError("尺寸表需要填写至少一个安装孔")
    targets_by_id = [(text(h["id"], "安装孔编号"), pair(h["center_mm"], "安装孔中心")) for h in targets]
    if len({key for key, _ in targets_by_id}) != len(targets) or len({xy for _, xy in targets_by_id}) != len(targets):
        raise ValueError("尺寸表的安装孔编号和坐标不得重复")
    actual = associate_holes(records, targets_by_id, datum)
    if len({xy for xy, _ in actual.values()}) != len(targets):
        raise ValueError("PCB 中的安装孔中心重合")

    result = []
    for target, (hole_id, center) in zip(targets, targets_by_id):
        measured, diameter = actual[hole_id]
        expected_diameter = number(target["diameter_mm"], "标称孔径")
        tolerance = number(target["center_tolerance_mm"], "中心公差")
        if tolerance < 0 or expected_diameter <= 0:
            raise ValueError(f"安装孔的尺寸或公差无效 · {hole_id}")
        if not math.isclose(diameter, expected_diameter, abs_tol=ROUNDING_MM, rel_tol=0):
            raise ValueError(f"{hole_id} 孔径需要复核 · 实际 {diameter:.4f} mm，标称 {expected_diameter:g} mm")
        offset = number(math.dist(measured, center), "安装孔偏差")
        result.append({
            "id": hole_id,
            "status": "pass" if offset <= tolerance + ROUNDING_MM else "fail",
            "center_mm": [round(v, 6) for v in measured],
            "expected_center_mm": center,
            "diameter_mm": round(diameter, 6),
            "center_offset_mm": round(offset, 6),
            "center_tolerance_mm": tolerance,
        })
    connector = check_connector(records, fixture["connector"], datum)
    passed = all(hole["status"] == "pass" for hole in result) and connector["status"] == "pass"
    return {
        "status": "pass" if passed else "fail",
        "pcb": title,
        "datum_mm": datum,
        "holes": result,
        "connector": connector,
    }


def main():
    parser = argparse.ArgumentParser(description="检查嘉立创 EDA 工程中的安装孔和板边接口位置")
    parser.add_argument("project", type=Path, help=".eprj3 项目文件")
    parser.add_argument("fixture", type=Path, help="装配基准 JSON 文件")
    args = parser.parse_args()
    try:
        result = check(args.project, json.loads(args.fixture.read_text(encoding="utf-8-sig")))
    except (OSError, OverflowError, TypeError, KeyError, AttributeError, ValueError) as error:
        result = {"status": "incomplete", "error": str(error)}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return {"pass": 0, "fail": 1, "incomplete": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
