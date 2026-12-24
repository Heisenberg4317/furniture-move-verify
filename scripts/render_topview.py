"""Render authored room geometry as an explicitly estimated SVG top view."""
import argparse
import json
import math
import unicodedata
from pathlib import Path
import xml.etree.ElementTree as ET

from score_verification import CONFIDENCES, nonempty, number, require
from regularize_room import regularize


NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)


def element(parent, tag, text=None, **attributes):
    node = ET.SubElement(parent, f"{{{NS}}}{tag}", {k.replace("_", "-"): str(v) for k, v in attributes.items()})
    node.text = text
    return node


def coords(points, minimum):
    require(isinstance(points, list) and len(points) >= minimum, f"At least {minimum} points required")
    for point in points:
        require(isinstance(point, list) and len(point) == 2, "Point must contain x,y")
        for axis in point:
            number(axis, "coordinate", upper=1)
    return points


def pixel(point, aspect_ratio=1):
    width, height = (650, 650 / aspect_ratio) if aspect_ratio >= 1 else (650 * aspect_ratio, 650)
    return 40 + (650-width)/2 + width * point[0], 790 - (650-height)/2 - height * point[1]


def points_attr(points, aspect_ratio=1):
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in (pixel(p, aspect_ratio) for p in points))


def wrapped(text, width=55):
    lines, line, used = [], "", 0
    for char in text:
        units = 2 if unicodedata.east_asian_width(char) in {"W", "F"} else 1
        if char == "\n" or used + units > width:
            lines.append(line)
            line, used = "", 0
            if char == "\n":
                continue
        line += char
        used += units
    if line:
        lines.append(line)
    return lines


def draw_numbers(root, labels):
    """Draw all map numbers above furniture, reserving space for each number."""
    layer = element(root, "g", id="furniture-numbers")
    leaders = element(layer, "g")
    occupied = []
    for index, cx, cy, offset in labels:
        half_width = 7 * len(str(index)) + 3
        preferred = (cx + offset[0], cy + offset[1])
        # Search outward from the requested label position, including dense stacks.
        for radius in range(0, 1000, 24):
            for dx, dy in ((0,-1), (1,0), (0,1), (-1,0), (1,-1), (-1,-1), (1,1), (-1,1)):
                x = min(690-half_width, max(40+half_width, preferred[0]+radius*dx))
                y = min(780, max(150, preferred[1]+radius*dy))
                box = (x-half_width, y-12, x+half_width, y+12)
                if all(box[2] < b[0] or b[2] < box[0] or box[3] < b[1] or b[3] < box[1] for b in occupied):
                    break
            else:
                continue
            break
        else:
            raise ValueError("No readable map position for furniture number " + str(index))
        occupied.append(box)
        if math.hypot(x-cx,y-cy) > 18:
            element(leaders, "line", x1=cx, y1=cy, x2=x, y2=y, stroke="#657278", stroke_width=1.3)
        element(layer, "text", str(index), x=x, y=y+6, text_anchor="middle", font_size=20,
                font_weight="bold", fill="#182b32", stroke="white", stroke_width=3,
                paint_order="stroke", data_object_number=index)


def draw_wall_normals(root, segments, aspect, row):
    confidence_labels = {"high": "高", "medium": "中", "low": "低", "unknown": "未知"}
    color = "#006d77"
    for index, segment in enumerate(segments, 1):
        if not any(k in segment for k in ("normal_confidence", "interior_unit_normal")):
            continue
        wall = f"W{index}"
        confidence = segment.get("normal_confidence")
        require(confidence in CONFIDENCES, f"{wall}: invalid normal_confidence")
        normal = segment.get("interior_unit_normal")
        ids = segment.get("evidence_ids", [])
        require(isinstance(ids, list) and all(nonempty(i) for i in ids), f"{wall}: invalid evidence_ids")
        direction = "未知"
        if normal is not None:
            require(confidence != "unknown" and ids, f"{wall}: estimated normal needs confidence and evidence")
            require(isinstance(normal, list) and len(normal) == 3 and all(
                type(x) in (int, float) and math.isfinite(x) for x in normal), f"{wall}: invalid 3D normal")
            nx, ny, nz = normal
            require(abs(math.hypot(nx, ny, nz) - 1) <= 0.01, f"{wall}: expected unit normal")
            horizontal = math.hypot(nx, ny)
            require(horizontal > 1e-5, f"{wall}: wall normal has no plan direction")
            require(len(segment["points"]) == 2, f"{wall}: split wall at each change of plane")
            a, b = segment["points"]
            dx, dy = (b[0] - a[0]) * aspect, b[1] - a[1]
            length = math.hypot(dx, dy)
            require(length > 1e-7 and abs(dx * nx + dy * ny) <= 0.04 * length * horizontal,
                    f"{wall}: normal must be perpendicular in the room frame")
            x, y = pixel([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], aspect)
            ux, uy = nx / horizontal, -ny / horizontal
            end_x, end_y = x + 38 * ux, y + 38 * uy
            layer = element(root, "g", data_wall=wall)
            element(layer, "line", x1=x, y1=y, x2=end_x, y2=end_y, stroke=color, stroke_width=3,
                    stroke_dasharray="4 3" if confidence == "low" else "none")
            element(layer, "polygon", points=f"{end_x},{end_y} "
                    f"{end_x-9*ux-4*uy},{end_y-9*uy+4*ux} {end_x-9*ux+4*uy},{end_y-9*uy-4*ux}",
                    fill=color)
            element(layer, "text", wall, x=end_x+5, y=end_y-5, font_size=13, fill=color,
                    stroke="white", stroke_width=3, paint_order="stroke")
            heading = math.degrees(math.atan2(ny, nx)) % 360
            direction = f"{round(heading) % 360}°"
        else:
            require(confidence == "unknown", f"{wall}: unresolved normal needs unknown confidence")
        label = f"{wall} {segment.get('label', '')}  内法向 {direction}  置信度{confidence_labels[confidence]}"
        if ids:
            label += "  依据 " + "、".join(ids)
        for line in wrapped(label, 52):
            element(root, "text", line, x=725, y=row, font_size=14, fill=color)
            row += 23
    return row


def render(data, destination):
    if "room_fit" in data:
        data = regularize(data)
    require(nonempty(data.get("title")) and nonempty(data.get("frame")), "title and frame required")
    aspect = data.get("room_aspect_ratio", 1)
    require(isinstance(aspect, (int, float)) and not isinstance(aspect, bool) and math.isfinite(aspect) and aspect > 0,
            "room_aspect_ratio must be finite and positive")
    project = lambda p: pixel(p, aspect)
    project_points = lambda p: points_attr(p, aspect)
    objects, constraints, segments, notes = (data.get(k, []) for k in ("objects", "constraints", "boundary_segments", "notes"))
    require(all(isinstance(x, list) for x in (objects, constraints, segments, notes)), "Expected lists")
    require(all(nonempty(note) for note in notes), "Notes must be strings")
    height = max(920, 220 + len(objects) * 82 + (len(notes) + len(constraints)) * 32)
    root = ET.Element(f"{{{NS}}}svg", {"viewBox": f"0 0 1240 {height}", "width": "1240", "height": str(height),
                                              "font-family": "Microsoft YaHei, Noto Sans CJK SC, sans-serif"})
    background = element(root, "rect", x=0, y=0, width=1240, height=height, fill="#ffffff")
    element(root, "text", data["title"], x=32, y=38, font_size=24, fill="#202326")
    element(root, "text", "估计顶视图 / 非测量平面图", x=32, y=69, font_size=17, fill="#62676b")
    element(root, "text", data["frame"], x=32, y=98, font_size=15, fill="#62676b")
    defs = element(root, "defs")
    marker = element(defs, "marker", id="arrow", markerWidth=8, markerHeight=8, refX=6, refY=3,
                     orient="auto", markerUnits="strokeWidth")
    element(marker, "path", d="M0,0 L6,3 L0,6 Z", fill="#202326")
    floor = coords(data.get("floor_polygon"), 3)
    element(root, "polygon", points=project_points(floor), fill="#edf4f2")
    for segment in segments:
        require(type(segment.get("observed")) is bool, "Boundary segment needs observed boolean")
        element(root, "polyline", points=project_points(coords(segment["points"], 2)), fill="none", stroke="#383e42",
                stroke_width=3, stroke_dasharray="none" if segment["observed"] else "9 6")
        if segment.get("label"):
            sx, sy = project(segment["points"][0])
            element(root, "text", segment["label"], x=sx-5 if sx>580 else sx+5, y=sy-9,
                    text_anchor="end" if sx>580 else "start", font_size=13, fill="#383e42")
    for gap in data.get("openings", []):
        a, b = coords(gap["points"], 2)
        gx, gy = project([(a[0]+b[0])/2, (a[1]+b[1])/2])
        element(root, "text", gap["label"], x=gx, y=gy-7, font_size=12,
                text_anchor="end" if gx>580 else "start" if gx<155 else "middle", fill="#225f85")
    for annotation in data.get("annotations", []):
        require(nonempty(annotation.get("text")), "Annotation text required")
        ax, ay = project(coords([annotation["point"]], 1)[0])
        element(root, "text", annotation["text"], x=ax, y=ay, font_size=13, fill="#56677a")
    for index, constraint in enumerate(constraints, 1):
        require(nonempty(constraint.get("label")), "Constraint label required")
        if not constraint.get("polygon") and constraint.get("geometry_status") == "unknown":
            continue
        points = coords(constraint["polygon"], 3)
        element(root, "polygon", points=project_points(points), fill="none", stroke="#ba6c17",
                stroke_width=2, stroke_dasharray="5 5")
        cx, cy = project(points[0])
        element(root, "text", f"C{index}", x=cx + 4, y=cy - 4, font_size=15, fill="#99500b")
    seen, row = set(), 154
    map_numbers = []
    for index, obj in enumerate(objects, 1):
        require(nonempty(obj.get("id")) and obj["id"] not in seen, "Unique object id required")
        seen.add(obj["id"])
        require(nonempty(obj.get("label")), "Object label required")
        require(type(obj.get("requested")) is bool and type(obj.get("estimated")) is bool,
                "requested and estimated booleans required")
        confidence = obj.get("confidence", {})
        require(set(confidence) == {"position", "orientation", "identity"}, "Three confidence fields required")
        require(all(c in CONFIDENCES for c in confidence.values()), "Invalid object confidence")
        points = coords(obj.get("footprint"), 0)
        require(not points or len(points) >= 3, "Footprint must be unknown/empty or polygon")
        require(points or confidence["position"] == "unknown", "Unlocated footprint needs unknown position confidence")
        facing = obj.get("facing_degrees")
        if facing is not None:
            number(facing, "facing_degrees", upper=360)
        basis = obj.get("evidence_basis", "photo")
        require(basis in {"photo", "prompt_assumed", "candidate_unresolved"}, "Invalid evidence_basis")
        assumed = basis != "photo"
        if assumed:
            require(nonempty(obj.get("assumption_note")), "Assumed/unresolved object needs assumption_note")
        color = "#8661a5" if assumed else "#347e64" if obj["requested"] else "#687178"
        if points:
            element(root, "polygon", points=project_points(points), fill="#eee6f5" if assumed else "#d5e8de" if obj["requested"] else "#e0e4e6",
                    stroke=color, stroke_width=2, stroke_dasharray="3 5" if assumed else "7 4" if obj["estimated"] else "none")
            for detail in obj.get("detail_lines", []):
                element(root, "polyline", points=project_points(coords(detail, 2)), fill="none", stroke="#202326", stroke_width=4)
            cx, cy = project((sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)))
            offset = obj.get("label_offset_px", [0, 0])
            require(isinstance(offset, list) and len(offset) == 2 and
                    all(isinstance(v, (int,float)) and math.isfinite(v) for v in offset), "Invalid label_offset_px")
            map_numbers.append((index, cx, cy, offset))
            if facing is not None:
                angle = math.radians(facing)
                element(root, "line", x1=cx + 14 * math.cos(angle), y1=cy - 14 * math.sin(angle),
                        x2=cx + 44 * math.cos(angle), y2=cy - 44 * math.sin(angle),
                        stroke="#202326", stroke_width=2, marker_end="url(#arrow)")
        for line in wrapped(f"{index}. {obj['label']} ({obj['id']})", 52):
            element(root, "text", line, x=725, y=row, font_size=17, fill=color)
            row += 25
        labels = {"high": "高", "medium": "中", "low": "低", "unknown": "未知"}
        element(root, "text", "置信度：位置 " + labels[confidence["position"]] + " / 朝向 " +
                labels[confidence["orientation"]] + " / 身份 " + labels[confidence["identity"]],
                x=725, y=row, font_size=15, fill="#383e42")
        element(root, "text", ("指定移动" if obj["requested"] else "未指定移动") +
                ("；位置未知" if not points else "") + ("；无确定朝向" if facing is None else ""),
                x=725, y=row + 24, font_size=14, fill="#62676b")
        row += 57
        if assumed:
            tag = "Prompt假定：" if basis == "prompt_assumed" else "成图未确认："
            for line in wrapped(tag + obj["assumption_note"], 55):
                element(root, "text", line, x=725, y=row-6, font_size=14, fill=color)
                row += 23
    row += 14
    for index, constraint in enumerate(constraints, 1):
        for line in wrapped(f"C{index}: {constraint['label']}"):
            element(root, "text", line, x=725, y=row, font_size=14, fill="#99500b")
            row += 25
        row += 7
    for note in notes:
        for line in wrapped(note):
            element(root, "text", line, x=725, y=row, font_size=14, fill="#62676b")
            row += 25
        row += 7
    if "room_decision" in data:
        result = data["room_decision"]
        description = {"regular":"规整房间，按直角绘制", "irregular":"异形房间，保留原有转折",
                       "partial":"仅绘制有证据的局部墙面"}[result["mode"]]
        if result["max_deviation_deg"] is not None:
            description += f'　最大偏差 {result["max_deviation_deg"]:.1f}°　阈值 {result["threshold_deg"]:g}°'
        element(root, "text", description, x=725, y=row, font_size=15, fill="#006d77")
        row += 29
    row = draw_wall_normals(root, segments, aspect, row)
    element(root, "text", "后方 +y", x=40, y=126, font_size=15)
    element(root, "text", "前景 / 镜头侧；右方 +x", x=40, y=825, font_size=15)
    element(root, "text", "浅色区域：估计地面；虚线：推测边界或占地", x=40, y=855, font_size=15, fill="#62676b")
    draw_numbers(root, map_numbers)
    height = max(920, row + 35)
    root.set("viewBox", f"0 0 1240 {height}")
    root.set("height", str(height))
    background.set("height", str(height))
    destination.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(destination, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    require(args.layout.resolve() != args.output.resolve(), "Output must not overwrite layout input")
    render(json.loads(args.layout.read_text(encoding="utf-8-sig")), args.output)
    print(args.output)
