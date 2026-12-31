#!/usr/bin/env python3
"""KLayout steps of the place-and-route run. Needs the ``klayout`` package.

    layout_tools.py seal-add  in.gds out.gds    # temporary EdgeSeal ring
    layout_tools.py seal-strip in.gds out.gds
    layout_tools.py rows   in.gds in.def        # is every row rail on its supply?
    layout_tools.py layers in.gds               # metal and via layers drawn
    layout_tools.py cut-strap in.gds out.gds    # control: drop one Metal4 VDD strap
    layout_tools.py cut-straps in.gds out.gds   # control: drop every Metal4 VDD strap
    layout_tools.py cut-rail in.gds out.gds in.def   # control: take one rail off the grid

``rows`` and ``layers`` print JSON.

The PDK's metal filler fills ``EdgeSeal.holes``. A block has no seal ring, so
the filler adds nothing to it; ``seal-add`` draws a ring whose hole is exactly
the top cell's bounding box, and ``seal-strip`` removes it again.
"""

from __future__ import annotations

import json
import re
import sys

import klayout.db as kdb

EDGESEAL = (39, 0)
METALS = {"Metal1": (8, 0), "Metal2": (10, 0), "Metal3": (30, 0), "Metal4": (50, 0), "TopMetal1": (126, 0)}
VIAS = (("Via1", (19, 0), "Metal1", "Metal2"), ("Via2", (29, 0), "Metal2", "Metal3"),
        ("Via3", (49, 0), "Metal3", "Metal4"), ("TopVia1", (125, 0), "Metal4", "TopMetal1"))
LABEL = (126, 25)
#: Layers this process does not have (Metal5, TopMetal2 and their vias).
ABSENT = {"Via4": (66, 0), "Metal5": (67, 0), "TopVia2": (133, 0), "TopMetal2": (134, 0)}
ROW_HEIGHT_UM = 3.78
SITE_UM = 0.48
STRAP_WIDTH_UM = 1.0


def read(path: str) -> kdb.Layout:
    layout = kdb.Layout()
    layout.read(path)
    return layout


def def_rows(path: str) -> list[dict]:
    text = open(path, encoding="utf-8").read()
    dbu = int(re.search(r"^UNITS DISTANCE MICRONS (\d+)", text, re.M).group(1))
    rows = []
    for x, y, orient, count in re.findall(r"^ROW \S+ \S+ (\d+) (\d+) (\S+) DO (\d+) BY 1", text, re.M):
        rows.append({"x0": int(x) / dbu, "x1": int(x) / dbu + int(count) * SITE_UM, "y": int(y) / dbu,
                     "orient": orient})
    if not rows or {r["orient"] for r in rows} - {"N", "FS"}:
        raise SystemExit(f"{path}: no rows, or a row orientation this check does not know")
    return rows


def rails(rows: list[dict]) -> list[dict]:
    """The supply rail expected on each row edge. N has ground at the bottom."""
    found: dict[float, dict] = {}
    for row in rows:
        bottom, top = ("VSS", "VDD") if row["orient"] == "N" else ("VDD", "VSS")
        for y, net in ((row["y"], bottom), (row["y"] + ROW_HEIGHT_UM, top)):
            rail = {"y": round(y, 3), "net": net, "x0": row["x0"], "x1": row["x1"]}
            if found.setdefault(rail["y"], rail)["net"] != net:
                raise SystemExit(f"rows disagree about the rail at y = {rail['y']}")
    return [found[y] for y in sorted(found)]


def check_rows(gds: str, def_path: str) -> dict:
    """Probe every row rail and compare its net with the labelled supply pin."""
    layout = read(gds)
    top = layout.top_cell()
    top.flatten(True)
    l2n = kdb.LayoutToNetlist(kdb.RecursiveShapeIterator(layout, top, []))
    conductors = {name: l2n.make_layer(layout.layer(*ld), name) for name, ld in METALS.items()}
    for metal in conductors.values():
        l2n.connect(metal)
    for name, ld, lower, upper in VIAS:
        via = l2n.make_layer(layout.layer(*ld), name)
        l2n.connect(via)
        l2n.connect(conductors[lower], via)
        l2n.connect(via, conductors[upper])
    l2n.extract_netlist()

    supplies = {}
    for shape in top.shapes(layout.layer(*LABEL)).each():
        if shape.is_text() and shape.text.string in ("VDD", "VSS"):
            at = kdb.DPoint(shape.text.x * layout.dbu, shape.text.y * layout.dbu)
            net = l2n.probe_net(conductors["TopMetal1"], at)
            if net is not None:
                supplies[shape.text.string] = net.cluster_id
    if set(supplies) != {"VDD", "VSS"} or supplies["VDD"] == supplies["VSS"]:
        return {"status": "fail", "reason": f"supply pins not found or shorted: {supplies}", "open_rails": []}

    metal1 = kdb.Region(top.begin_shapes_rec(layout.layer(*METALS["Metal1"]))).merged()
    open_rails = []
    every = rails(def_rows(def_path))
    for rail in every:
        band = kdb.DBox(rail["x0"], rail["y"] - 0.1, rail["x1"], rail["y"] + 0.1).to_itype(layout.dbu)
        pieces = list((metal1 & kdb.Region(band)).merged().each())
        whole = len(pieces) == 1 and pieces[0].bbox().left == band.left and pieces[0].bbox().right == band.right
        net = l2n.probe_net(conductors["Metal1"], kdb.DPoint((rail["x0"] + rail["x1"]) / 2, rail["y"]))
        if not whole or net is None or net.cluster_id != supplies[rail["net"]]:
            open_rails.append({"y_um": rail["y"], "net": rail["net"], "continuous": whole})
    return {
        "status": "fail" if open_rails else "pass",
        "rows": len(def_rows(def_path)),
        "rails": len(every),
        "open_rails": open_rails,
    }


def check_layers(gds: str) -> dict:
    layout = read(gds)
    top = layout.top_cell()

    def drawn(ld: tuple[int, int]) -> bool:
        index = layout.find_layer(*ld)
        return index is not None and not top.begin_shapes_rec(index).at_end()

    return {
        "metals_and_vias_drawn": [n for n, ld in {**METALS, **{v[0]: v[1] for v in VIAS}}.items() if drawn(ld)],
        "absent_layers_drawn": [n for n, ld in ABSENT.items() if drawn(ld)],
        "fill": check_fill(layout),
    }


def check_fill(layout: kdb.Layout) -> dict:
    """Width and spacing of the metal fill (datatype 22), which the PDK deck only partly checks.

    Its filler table has no minimum width or filler-to-filler spacing rule.
    The values here are the smallest the PDK's filler macro draws or allows:
    1.0 and 0.42 um on the thin metals, 5.0 and 3.0 um on TopMetal1.
    """
    top = layout.top_cell()
    out = {}
    for name, (layer, _) in METALS.items():
        width, space = (5.0, 3.0) if name == "TopMetal1" else (1.0, 0.42)
        index = layout.find_layer(layer, 22)
        region = kdb.Region() if index is None else kdb.Region(top.begin_shapes_rec(index)).merged()
        out[name] = {
            "shapes": region.count(),
            "min_width_um": width,
            "width_violations": region.width_check(round(width / layout.dbu)).count(),
            "min_space_um": space,
            "space_violations": region.space_check(round(space / layout.dbu)).count(),
        }
    return out


def seal(mode: str, source: str, target: str) -> None:
    layout = read(source)
    top = layout.top_cell()
    index = layout.layer(*EDGESEAL)
    if mode == "seal-add":
        if not top.begin_shapes_rec(index).at_end():
            raise SystemExit("the input already draws EdgeSeal")
        hole = top.dbbox()
        ring = kdb.Region(hole.enlarged(10.0, 10.0).to_itype(layout.dbu)) - kdb.Region(hole.to_itype(layout.dbu))
        top.shapes(index).insert(ring)
    else:
        layout.delete_layer(index)
    layout.write(target)


def vdd_straps(layout: kdb.Layout) -> list[kdb.Shape]:
    """The vertical Metal4 PDN straps of VDD."""
    top = layout.top_cell()
    index = layout.layer(*METALS["Metal4"])
    width = round(STRAP_WIDTH_UM / layout.dbu)
    straps = sorted(
        (s for s in top.shapes(index).each()
         if not s.is_text() and s.bbox().width() == width and s.bbox().height() > 100 * width),
        key=lambda s: s.bbox().left,
    )
    # The preset draws the straps in VSS/VDD pairs, VDD on the right (the DEF
    # SPECIALNETS section says which net each x coordinate is on).
    if len(straps) < 2 or len(straps) % 2:
        raise SystemExit(f"expected pairs of Metal4 straps, found {len(straps)}")
    return straps[1::2]


def cut_straps(source: str, target: str, every: bool) -> None:
    layout = read(source)
    top = layout.top_cell()
    index = layout.layer(*METALS["Metal4"])
    chosen = vdd_straps(layout)
    for shape in chosen if every else chosen[:1]:
        print(f"removed Metal4 strap {shape.dbbox()}", file=sys.stderr)
        top.shapes(index).erase(shape)
    layout.write(target)


def cut_rail(source: str, target: str, def_path: str) -> None:
    """Remove the grid's vias from one mid-core rail, cutting it off the grid.

    Only instances are deleted: the standard cells stay placed, so the result
    can still be extracted with them as black boxes. The PDN's Via1 stacks are
    the ``VIA_via1_*`` cells; the router's signal vias are named differently.
    """
    layout = read(source)
    top = layout.top_cell()
    all_rails = rails(def_rows(def_path))
    rail = all_rails[len(all_rails) // 2]
    band = kdb.DBox(rail["x0"], rail["y"] - 0.3, rail["x1"], rail["y"] + 0.3)
    hit = [i for i in top.each_inst() if i.cell.name.startswith("VIA_via1_") and i.dbbox().touches(band)]
    if not hit or any(i.size() != 1 for i in hit):
        raise SystemExit(f"no single PDN via instances on the rail at y = {rail['y']}")
    for instance in hit:
        instance.delete()
    print(f"removed {len(hit)} PDN via stacks from the {rail['net']} rail at y = {rail['y']} um", file=sys.stderr)
    layout.write(target)


def main(argv: list[str]) -> None:
    command, *args = argv
    if command in ("seal-add", "seal-strip"):
        seal(command, *args)
    elif command == "rows":
        print(json.dumps(check_rows(*args)))
    elif command == "layers":
        print(json.dumps(check_layers(*args)))
    elif command in ("cut-strap", "cut-straps"):
        cut_straps(*args, every=command == "cut-straps")
    elif command == "cut-rail":
        cut_rail(*args)
    else:
        raise SystemExit(f"unknown command {command}")


if __name__ == "__main__":
    main(sys.argv[1:])
