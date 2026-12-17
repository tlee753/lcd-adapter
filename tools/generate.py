#!/usr/bin/env python3
"""Generate the lcd-adapter LibrePCB project (library parts, schematic, routed board).

Usage: generate.py <project_dir> <workspace_libraries_remote_dir>

The project's circuit/schematic/board files are rewritten from scratch each run
(the empty templates' UUIDs for variant, netclass, schematic and board are kept).
"""
import glob, math, os, re, shutil, sys, uuid

PRJ = sys.argv[1]
LIBROOT = sys.argv[2]
NS = uuid.UUID("6f1d2a4e-0c39-4a0e-9a57-1c2d7e3b9f10")


def SU(name):  # stable (deterministic) v4-format uuid for library elements we create
    return str(uuid.UUID(bytes=uuid.uuid5(NS, name).bytes, version=4))


def U():
    return str(uuid.uuid4())


def rd(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def wr(p, s):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(s)
    base = os.path.basename(p)
    kinds = {"package.lp": "pkg", "device.lp": "dev", "component.lp": "cmp", "symbol.lp": "sym"}
    if base in kinds:   # library element marker file
        marker = os.path.join(os.path.dirname(p), ".librepcb-" + kinds[base])
        with open(marker, "w") as f:
            f.write("2\n")


def f2(v):
    s = ("%.4f" % v).rstrip("0")
    return s + "0" if s.endswith(".") else s


# =========================================================== new library parts
NEWLIB = os.path.join(PRJ, "library")
CREATED = "2026-12-16T23:30:00Z"
CAT_CONN_PKG = "6183d171-e810-475a-a568-2a270aff8f5e"   # connector packages
CAT_CONN_DEV = "ade6d8ff-3c4f-4dac-a939-cc540c87c280"   # connectors
CAT_DIODE_DEV = "4d1c95f4-2e60-4f50-a15b-ba9186a01b1a"
CMP_COAX = "3ebdec74-bb10-4577-befb-54ea6a57d234"
CMP_SCREW2 = "b740698a-90b7-40ab-a3d2-69b64e7b8163"
CMP_SCHOTTKY = "82207562-d317-4911-96fa-ceb0f45fd806"
CMP_POLYFUSE = "1cb23c0b-399c-4e54-8078-53360e7006d8"
PKG_DO41 = "2634cc8c-dc89-410c-8212-dec2813d3b29"
PKG_1206 = "46e5d070-d597-4686-a100-02d3c17b3a5d"


def poly(layer, pts, width=0.2, closed=True, fill=False, indent="  "):
    if closed:
        pts = list(pts) + [pts[0]]
    s = (f"{indent}(polygon {SU(layer + str(pts))} (layer {layer})\n"
         f"{indent} (width {f2(width)}) (fill {'true' if fill else 'false'}) (grab_area false)\n")
    for x, y in pts:
        s += f"{indent} (vertex (position {f2(x)} {f2(y)}) (angle 0.0))\n"
    return s + f"{indent})\n"


def pad(uid, x, y, w, h, radius=0.0, hole=None, hole_off=(0.0, 0.0)):
    s = (f"  (pad {uid} (side top) (shape roundrect)\n"
         f"   (position {f2(x)} {f2(y)}) (rotation 0.0) (size {f2(w)} {f2(h)}) (radius {f2(radius)})\n"
         f"   (stop_mask auto) (solder_paste {'off' if hole else 'auto'}) (clearance 0.0) (function standard)\n"
         f"   (package_pad {uid})\n")
    if hole:
        s += (f"   (hole {uid} (diameter {f2(hole)})\n"
              f"    (vertex (position {f2(hole_off[0])} {f2(hole_off[1])}) (angle 0.0))\n   )\n")
    return s + "  )\n"


def name_text(x, y):
    return (f"  (stroke_text {SU('nt' + str((x, y)))} (layer top_names)\n"
            f"   (height 1.0) (stroke_width 0.2) (letter_spacing auto) (line_spacing auto)\n"
            f"   (align center center) (position {f2(x)} {f2(y)}) (rotation 0.0) (lock false)\n"
            f"   (auto_rotate true) (mirror false) (value \"{{{{NAME}}}}\")\n  )\n")


def package(uid, name, desc, kw, asm, pads_named, footprint_body):
    s = (f"(librepcb_package {uid}\n (name \"{name}\")\n (description \"{desc}\")\n"
         f" (keywords \"{kw}\")\n (author \"lcd-adapter generate.py\")\n (version \"0.1\")\n"
         f" (created {CREATED})\n (deprecated false)\n (generated_by \"\")\n"
         f" (category {CAT_CONN_PKG})\n (assembly_type {asm})\n (grid_interval 0.635)\n"
         f" (min_copper_clearance 0.2)\n")
    for n, u in pads_named:
        s += f" (pad {u} (name \"{n}\"))\n"
    s += (f" (footprint {SU(uid + 'fp')}\n  (name \"default\")\n  (description \"\")\n"
          f"  (3d_position 0.0 0.0 0.0) (3d_rotation 0.0 0.0 0.0)\n")
    return s + footprint_body + " )\n)\n"


def device(uid, name, desc, kw, cat, cmp, pkg, padsig, parts):
    s = (f"(librepcb_device {uid}\n (name \"{name}\")\n (description \"{desc}\")\n"
         f" (keywords \"{kw}\")\n (author \"lcd-adapter generate.py\")\n (version \"0.1\")\n"
         f" (created {CREATED})\n (deprecated false)\n (generated_by \"\")\n"
         f" (category {cat})\n (component {cmp})\n (package {pkg})\n")
    for p, sig in sorted(padsig):
        s += f" (pad {p} (optional false)\n  (signal {sig or 'none'})\n )\n"
    for mpn, mfr in parts:
        s += f" (part \"{mpn}\" (manufacturer \"{mfr}\")\n )\n"
    return s + ")\n"


def signals_of(cmp_uuid):
    path = glob.glob(f"{LIBROOT}/*/cmp/{cmp_uuid}/component.lp")[0]
    return {n: u for u, n in re.findall(r"\(signal ([0-9a-f-]+) \(name \"([^\"]+)\"\)", rd(path))}


def pkg_pads(pkg_uuid):
    path = glob.glob(f"{LIBROOT}/*/pkg/{pkg_uuid}/package.lp")[0]
    return {n: u for u, n in re.findall(r"^ \(pad ([0-9a-f-]+) \(name \"([^\"]+)\"\)\)", rd(path), re.M)}


# --- SMA jack, vertical through-hole, Amphenol RF 132134 (straight PCB jack,
# center pin + 4 ground posts on a 5.08 mm square). Land pattern from the
# Amphenol 132134 drawing (via KiCad SMA_Amphenol_132134_Vertical): center
# 1.5 mm drill / 2.05 mm pad, posts 1.7 mm drill / 2.25 mm pad, body 7 x 7 mm.
PKG_SMA = SU("pkg-sma-132134-vertical")
sma_pads = [("SIG", SU("smav-sig")), ("G1", SU("smav-g1")), ("G2", SU("smav-g2")),
            ("G3", SU("smav-g3")), ("G4", SU("smav-g4"))]
fp = pad(sma_pads[0][1], 0.0, 0.0, 2.05, 2.05, 1.0, hole=1.5)
for (n, u), (gx, gy) in zip(sma_pads[1:], ((-2.54, -2.54), (-2.54, 2.54), (2.54, -2.54), (2.54, 2.54))):
    fp += pad(u, gx, gy, 2.25, 2.25, 1.0, hole=1.7)
fp += poly("top_documentation", [(-3.5, 3.5), (3.5, 3.5), (3.5, -3.5), (-3.5, -3.5)], 0.1)
for a, b in (((-3.68, -1.8), (-3.68, 1.8)), ((3.68, -1.8), (3.68, 1.8)),
             ((-1.8, 3.68), (1.8, 3.68)), ((-1.8, -3.68), (1.8, -3.68))):
    fp += poly("top_legend", [a, b], 0.2, closed=False)
fp += poly("top_courtyard", [(-4.17, 4.17), (4.17, 4.17), (4.17, -4.17), (-4.17, -4.17)], 0.0)
fp += name_text(0.0, 5.0)
wr(f"{NEWLIB}/pkg/{PKG_SMA}/package.lp", package(
    PKG_SMA, "SMA Vertical THT Amphenol 132134",
    "SMA female jack, straight (vertical) PCB mount, through hole: center pin plus "
    "4 ground posts on a 5.08 mm square. Body 7 x 7 mm.\\n\\nLand pattern from Amphenol RF drawing 132134.",
    "sma, coax, rf, vertical, straight, tht, 132134", "tht", sma_pads, fp))

DEV_SMA = SU("dev-sma-132134")
coax = signals_of(CMP_COAX)
wr(f"{NEWLIB}/dev/{DEV_SMA}/device.lp", device(
    DEV_SMA, "Amphenol RF 132134 SMA Vertical",
    "SMA female jack, 50 ohm, straight PCB mount, through hole. Digi-Key ACX1230-ND.",
    "sma, coax, vertical, 132134", CAT_CONN_DEV, CMP_COAX, PKG_SMA,
    [(sma_pads[0][1], coax["Force"])] + [(u, coax["Shield"]) for _, u in sma_pads[1:]],
    [("132134", "Amphenol RF")]))

# --- 2-pos screw terminal, 5.0 mm pitch, side entry (On Shore ED500/2DS,
# same land pattern as Phoenix MKDS 1,5/2-5,0): 1.3 mm drill, 2.6 mm pads.
PKG_TB = SU("pkg-tb-2p-5.0")
tb_pads = [("1", SU("tb-1")), ("2", SU("tb-2"))]
fp = pad(tb_pads[0][1], 0.0, 0.0, 2.6, 2.6, 0.0, hole=1.3)
fp += pad(tb_pads[1][1], 5.0, 0.0, 2.6, 2.6, 1.0, hole=1.3)
fp += poly("top_legend", [(-2.6, 4.95), (7.6, 4.95), (7.6, -4.95), (-2.6, -4.95)], 0.2)
fp += poly("top_documentation", [(-2.5, 4.9), (7.5, 4.9), (7.5, -4.9), (-2.5, -4.9)], 0.1)
fp += poly("top_courtyard", [(-3.0, 5.4), (8.0, 5.4), (8.0, -5.4), (-3.0, -5.4)], 0.0)
fp += name_text(2.5, 6.2)
wr(f"{NEWLIB}/pkg/{PKG_TB}/package.lp", package(
    PKG_TB, "Terminal Block 1x02 5.0mm Side Entry",
    "2-position PCB screw terminal block, 5.0 mm pitch, horizontal (side) wire entry, "
    "1.3 mm drill. Fits On Shore ED500/2DS and Phoenix MKDS 1,5/2-5,0. Body 10 x 9.8 mm max.",
    "terminal block, screw, 5.0mm, 1x02, side entry", "tht", tb_pads, fp))

DEV_TB = SU("dev-tb-ed500-2ds")
scr = signals_of(CMP_SCREW2)
wr(f"{NEWLIB}/dev/{DEV_TB}/device.lp", device(
    DEV_TB, "On Shore ED500/2DS",
    "Terminal block, 2 position, side entry, 5.0 mm pitch, 15 A, 14-22 AWG. Digi-Key ED1623-ND.",
    "terminal block, ed500, 5.0mm", CAT_CONN_DEV, CMP_SCREW2, PKG_TB,
    [(tb_pads[0][1], scr["1"]), (tb_pads[1][1], scr["2"])],
    [("ED500/2DS", "On Shore Technology")]))

# --- 1N5817 Schottky in DO-41 (existing package; pad 1 = cathode)
DEV_D = SU("dev-1n5817")
sch = signals_of(CMP_SCHOTTKY)
do41 = pkg_pads(PKG_DO41)
wr(f"{NEWLIB}/dev/{DEV_D}/device.lp", device(
    DEV_D, "1N5817", "Schottky barrier rectifier 20 V / 1 A, DO-41.",
    "schottky, diode, 1n5817", CAT_DIODE_DEV, CMP_SCHOTTKY, PKG_DO41,
    [(do41["1"], sch["C"]), (do41["2"], sch["A"])],
    [("1N5817", "onsemi"), ("1N5817-E3/54", "Vishay")]))

# --- 0.5 A polyfuse in 1206 (existing chip package)
DEV_F = SU("dev-polyfuse-1206l050")
pf = signals_of(CMP_POLYFUSE)
p1206 = pkg_pads(PKG_1206)
wr(f"{NEWLIB}/dev/{DEV_F}/device.lp", device(
    DEV_F, "Littelfuse 1206L050YR", "PTC resettable fuse, 0.5 A hold / 1.0 A trip, 1206.",
    "polyfuse, ptc, 1206", CAT_DIODE_DEV, CMP_POLYFUSE, PKG_1206,
    [(p1206["1"], pf["1"]), (p1206["2"], pf["2"])],
    [("1206L050YR", "Littelfuse")]))

# --- 1-bit dual-supply level translator (SN74LVC1T45): new symbol + component
CAT_LOGIC = "56f01b1d-0723-4c33-88f7-9968cf96b50f"
SYM_XLAT = SU("sym-xlat-1bit")
CMP_XLAT = SU("cmp-xlat-1bit")
XLAT_PINS = [  # name, x, y, rotation (pin end; body is +-7.62)
    ("VCCA", -10.16, 5.08, 0.0), ("A", -10.16, 0.0, 0.0), ("DIR", -10.16, -5.08, 0.0),
    ("VCCB", 10.16, 5.08, 180.0), ("B", 10.16, 0.0, 180.0), ("GND", 0.0, -10.16, 90.0)]
_s = (f"(librepcb_symbol {SYM_XLAT}\n (name \"Level Translator 1-Bit Dual Supply\")\n"
      f" (description \"Single-bit dual-supply bus transceiver (e.g. SN74LVC1T45): port A on VCCA, "
      f"port B on VCCB, DIR high = A to B.\")\n (keywords \"level shifter, translator, transceiver\")\n"
      f" (author \"lcd-adapter generate.py\")\n (version \"0.1\")\n (created {CREATED})\n"
      f" (deprecated false)\n (generated_by \"\")\n (category {CAT_LOGIC})\n (grid_interval 2.54)\n")
for n, x, y, r in XLAT_PINS:
    _s += (f" (pin {SU('xlat-pin-' + n)} (name \"{n}\")\n  (position {f2(x)} {f2(y)}) (rotation {f2(r)}) (length 2.54)\n"
           f"  (name_position 3.81 0.0) (name_rotation 0.0) (name_height 2.5)\n  (name_align left center)\n )\n")
_s += poly("sym_outlines", [(-7.62, 7.62), (7.62, 7.62), (7.62, -7.62), (-7.62, -7.62)], 0.254, indent=" ")
_s += (f" (text {SU('xlat-tn')} (layer sym_names) (height 2.54)\n  (align left bottom) (position -7.62 7.62) (rotation 0.0) (lock false)\n"
       f"  (value \"{{{{NAME}}}}\")\n )\n"
       f" (text {SU('xlat-tv')} (layer sym_values) (height 2.54)\n  (align left top) (position 1.27 -7.62) (rotation 0.0) (lock false)\n"
       f"  (value \"{{{{VALUE}}}}\")\n )\n)\n")
wr(f"{NEWLIB}/sym/{SYM_XLAT}/symbol.lp", _s)
_c = (f"(librepcb_component {CMP_XLAT}\n (name \"Level Translator 1-Bit Dual Supply\")\n"
      f" (description \"Single-bit dual-supply bus transceiver with direction control (SN74LVC1T45 style).\")\n"
      f" (keywords \"level shifter, translator, transceiver, lvc1t45\")\n (author \"lcd-adapter generate.py\")\n"
      f" (version \"0.1\")\n (created {CREATED})\n (deprecated false)\n (generated_by \"\")\n"
      f" (category {CAT_LOGIC})\n (schematic_only false)\n (default_value \"{{{{MPN or DEVICE}}}}\")\n (prefix \"U\")\n")
for n, *_ in XLAT_PINS:
    _c += (f" (signal {SU('xlat-sig-' + n)} (name \"{n}\") (role passive)\n"
           f"  (required true) (negated false) (clock false) (forced_net \"\")\n )\n")
_c += (f" (variant {SU('xlat-var')} (norm \"\")\n  (name \"default\")\n  (description \"\")\n"
       f"  (gate {SU('xlat-gate')}\n   (symbol {SYM_XLAT})\n"
       f"   (position 0.0 0.0) (rotation 0.0) (required true) (suffix \"\")\n")
for n, *_ in XLAT_PINS:
    _c += f"   (pin {SU('xlat-pin-' + n)} (signal {SU('xlat-sig-' + n)}) (text signal))\n"
_c += "  )\n )\n)\n"
wr(f"{NEWLIB}/cmp/{CMP_XLAT}/component.lp", _c)

PKG_SOT23_6 = "f8289e96-50c9-4db1-8def-e85f5e652c2c"
PKG_SOT23_5 = "ecca7be5-2257-420a-9e9f-70e02368da57"
DEV_XLAT = SU("dev-sn74lvc1t45dbv")
_p6 = pkg_pads(PKG_SOT23_6)
wr(f"{NEWLIB}/dev/{DEV_XLAT}/device.lp", device(
    DEV_XLAT, "SN74LVC1T45DBV",
    "Single-bit dual-supply bus transceiver, 1.65-5.5 V on both ports, SOT-23-6 (DBV). "
    "Pins: 1 VCCA, 2 GND, 3 A, 4 B, 5 DIR, 6 VCCB.",
    "sn74lvc1t45, level shifter, translator", CAT_LOGIC, CMP_XLAT, PKG_SOT23_6,
    [(_p6[str(i)], SU("xlat-sig-" + n)) for i, n in
     enumerate(("VCCA", "GND", "A", "B", "DIR", "VCCB"), start=1)],
    [("SN74LVC1T45DBVR", "Texas Instruments")]))

# --- AP2112K-1.8 LDO (existing "Regulator With Enable" component, SOT-23-5)
CMP_REG_EN = "fd175594-0a7e-443f-ae71-6126adbf106e"
DEV_LDO = SU("dev-ap2112k-1v8")
_reg = signals_of(CMP_REG_EN)
_p5 = pkg_pads(PKG_SOT23_5)
wr(f"{NEWLIB}/dev/{DEV_LDO}/device.lp", device(
    DEV_LDO, "AP2112K-1.8",
    "600 mA low-dropout regulator, fixed 1.8 V output, SOT-23-5 (SOT25). "
    "Pins: 1 VIN, 2 GND, 3 EN, 4 NC, 5 VOUT.",
    "ap2112, ldo, regulator, 1.8v", "30643e64-b131-4eb5-b956-ceb3cb02413a", CMP_REG_EN, PKG_SOT23_5,
    [(_p5["1"], _reg["IN"]), (_p5["2"], _reg["GND"]), (_p5["3"], _reg["EN"]),
     (_p5["4"], None), (_p5["5"], _reg["OUT"])],
    [("AP2112K-1.8TRG1", "Diodes Incorporated")]))

# =========================================================== library loading
SEARCH = [NEWLIB] + sorted(glob.glob(f"{LIBROOT}/*.lplib"))


def find(kind, u):
    for root in SEARCH:
        p = os.path.join(root, kind, u)
        if os.path.isdir(p):
            return p
    raise FileNotFoundError(kind + "/" + u)


def load_dev(dev_uuid, footprint_name=None):
    d = {"dev": dev_uuid}
    dtxt = rd(find("dev", dev_uuid) + "/device.lp")
    d["cmp"] = re.search(r"\(component ([0-9a-f-]+)\)", dtxt).group(1)
    d["pkg"] = re.search(r"\(package ([0-9a-f-]+)\)", dtxt).group(1)
    pkgpad2sig = dict(re.findall(r"\(pad ([0-9a-f-]+) \(optional \w+\)\s*\(signal ([0-9a-f-]+)\)", dtxt))
    ctxt = rd(find("cmp", d["cmp"]) + "/component.lp")
    d["cmp_attrs"] = re.findall(r"^ (\(attribute .*\))$", ctxt, re.M)
    d["sig_by_name"] = {n: u for u, n in re.findall(r"\(signal ([0-9a-f-]+) \(name \"([^\"]+)\"\)", ctxt)}
    d["variant"] = re.search(r"\(variant ([0-9a-f-]+)", ctxt).group(1)
    d["gate"] = re.search(r"\(gate ([0-9a-f-]+)", ctxt).group(1)
    d["sym"] = re.search(r"\(gate [0-9a-f-]+\s*\(symbol ([0-9a-f-]+)\)", ctxt).group(1)
    gate_txt = ctxt[ctxt.find("(gate"):]
    gate_txt = gate_txt[: gate_txt.find("\n  )")]
    sig2pin = {s: p for p, s in re.findall(r"\(pin ([0-9a-f-]+) \(signal ([0-9a-f-]+)\)", gate_txt)}
    stxt = rd(find("sym", d["sym"]) + "/symbol.lp")
    pins = {u: (float(x), float(y), float(r)) for u, x, y, r in re.findall(
        r"\(pin ([0-9a-f-]+) \(name \"[^\"]*\"\)\s*\(position (\S+) (\S+)\) \(rotation (\S+)\)", stxt)}
    d["sym_texts"] = [(u, l, v, a, h, x, y, r) for u, l, h, a, x, y, r, v in re.findall(
        r"\(text ([0-9a-f-]+) \(layer (\w+)\) \(height (\S+)\)\s*"
        r"\(align (\w+ \w+)\) \(position (\S+) (\S+)\) \(rotation (\S+)\) \(lock \w+\)\s*"
        r"\(value \"([^\"]*)\"\)", stxt)]
    d["pin_by_sig"] = {s: (p, pins[p]) for s, p in sig2pin.items()}
    ptxt = rd(find("pkg", d["pkg"]) + "/package.lp")
    pkgpad_name = {u: n for u, n in re.findall(r"^ \(pad ([0-9a-f-]+) \(name \"([^\"]+)\"\)\)", ptxt, re.M)}
    fps = re.split(r"\n (?=\(footprint )", ptxt)[1:]
    fptxt = fps[0]
    if footprint_name:
        fptxt = next(f for f in fps if f'(name "{footprint_name}")' in f)
    d["footprint"] = re.search(r"\(footprint ([0-9a-f-]+)", fptxt).group(1)
    m = re.search(r"\(3d_model ([0-9a-f-]+)\)", fptxt)
    d["model"] = m.group(1) if m else None
    d["pads"] = {}   # pad name -> (footprint pad uuid, local x, local y, signal uuid)
    for fu, x, y, pp in re.findall(
            r"\(pad ([0-9a-f-]+) \(side \w+\) \(shape \w+\)\s*\(position (\S+) (\S+)\).*?\(package_pad ([0-9a-f-]+)\)",
            fptxt, re.S):
        d["pads"][pkgpad_name[pp]] = (fu, float(x), float(y), pkgpad2sig.get(pp))
    d["n"] = len(d["pads"])
    return d


SOCK15 = load_dev("688d1354-d0a1-4d25-b709-73fcd6403b16")   # Pin Socket 1x15 d1.0
SOCK20 = load_dev("521373bc-1080-40e5-b80e-034bdc8dcc86")   # Pin Socket 1x20 d1.0
SMA = load_dev(DEV_SMA)
TB = load_dev(DEV_TB)
DIODE = load_dev(DEV_D, "Horizontal, 7.62mm")
FUSE = load_dev(DEV_F, "Density Level B (median protrusion)")
XLAT = load_dev(DEV_XLAT)
LDO = load_dev(DEV_LDO)
RES = load_dev("078650d3-483c-4b9e-a848-b14f1aad2edc", "Density Level B (median protrusion)")   # 0805
CAP = load_dev("c139e505-592b-46ba-bdf2-acb7383ea0cd", "Density Level B (median protrusion)")   # 0805
HDR2 = load_dev("9ac8e65e-83a7-42c7-9ebe-8017995828f3")   # Pin Header 1x02 d1.0

# =========================================================== design
BW, BH = 66.04, 96.52   # 2.6" x 3.8": screen outline incl. mounting ears
R = 2.0                 # board corner radius
CX = BW / 2
P = 2.54

# J3 = screen SPI-side row (bottom edge), J4 = screen 8-bit-side row (top edge),
# seen from the TOP of the adapter (screen back faces the adapter, so this is the
# mirror image of Adafruit's fab print): pin 1 (square, GND) is on the left.
# J1/J2 = Nano rows on the BOTTOM side; Nano upside down, USB toward the J4 edge.
# name, lib, value, position, rotation, flip(bottom), {signal name: net}, attrs
COMPONENTS = [
    # Nano (bottom side, upside down) right next to the SPI header, USB end
    # toward the J3 board edge: J2 = VIN..D13 row (left), J1 = TX..D12 row (right).
    ("J1", SOCK15, "Nano D-side (TX..D12)", (33.02, 30.48), 0.0, True, {
        "1": "UART_TX", "2": "UART_RX", "6": "SD_CD", "7": "SD_CS", "8": "TOUCH_XP",
        "9": "TOUCH_YP", "10": "TFT_CS", "11": "TFT_DC", "12": "TFT_RST",
        "13": "TFT_LITE", "14": "MOSI", "15": "MISO"}, {}),
    ("J2", SOCK15, "Nano A-side (VIN..D13)", (17.78, 30.48), 0.0, True, {
        "2": "GND", "4": "+5V", "11": "TOUCH_XM", "12": "TOUCH_YM", "15": "SCK"}, {}),
    ("J3", SOCK20, "TFT SPI-side header", (CX, 2.54), 90.0, False, {
        "1": "GND", "2": "+5V", "3": "TFT_3V3", "4": "SCK", "5": "MISO", "6": "MOSI",
        "7": "TFT_CS", "8": "TFT_DC", "9": "TFT_RST", "10": "TFT_LITE", "11": "TOUCH_YP",
        "12": "TOUCH_XP", "13": "TOUCH_YM", "14": "TOUCH_XM", "16": "TFT_3V3",
        "19": "SD_CS", "20": "SD_CD"}, {}),
    # 8-bit-side header: mechanical support only
    ("J4", SOCK20, "TFT 8-bit-side header (mechanical)", (CX, 93.98), 90.0, False, {}, {}),
    # UART SMAs (1.8 V logic), vertical THT, bottom side above the Nano's TX/RX end
    ("J6", SMA, "UART TX 1.8V (SMA)", (38.10, 64.77), 0.0, True, {
        "Force": "SMA_TX", "Shield": "GND"}, {}),
    ("J7", SMA, "UART RX 1.8V (SMA)", (50.80, 64.77), 0.0, True, {
        "Force": "SMA_RX", "Shield": "GND"}, {}),
    # 5 V <-> 1.8 V UART level shifting (bottom side, between the Nano and the SMAs)
    ("U1", LDO, "AP2112K-1.8", (58.42, 54.61), 270.0, True, {
        "IN": "+5V", "EN": "+5V", "GND": "GND", "OUT": "+1V8"}, {}),
    ("U2", XLAT, "SN74LVC1T45DBV", (39.05, 54.61), 270.0, True, {      # TX: A (5 V) -> B (1.8 V)
        "VCCA": "+5V", "GND": "GND", "A": "UART_TX", "B": "TX_1V8", "DIR": "+5V", "VCCB": "+1V8"}, {}),
    ("U3", XLAT, "SN74LVC1T45DBV", (51.75, 54.61), 270.0, True, {      # RX: B (1.8 V) -> A (5 V)
        "VCCA": "+5V", "GND": "GND", "A": "RX_5V", "B": "SMA_RX", "DIR": "GND", "VCCB": "+1V8"}, {}),
    ("R1", RES, "{{RESISTANCE}}", (38.10, 58.9), 90.0, True, {
        "2": "TX_1V8", "1": "SMA_TX"}, {"RESISTANCE": ("33", "ohm")}),
    ("R2", RES, "{{RESISTANCE}}", (53.0, 59.5), 0.0, True, {
        "2": "SMA_RX", "1": "+1V8"}, {"RESISTANCE": ("10", "kiloohm")}),
    ("C1", CAP, "{{CAPACITANCE}}", (61.5, 52.0), 90.0, True, {
        "1": "+5V", "2": "GND"}, {"CAPACITANCE": ("1", "microfarad")}),
    ("C2", CAP, "{{CAPACITANCE}}", (61.5, 56.5), 90.0, True, {
        "1": "+1V8", "2": "GND"}, {"CAPACITANCE": ("1", "microfarad")}),
    ("C3", CAP, "{{CAPACITANCE}}", (42.55, 52.4), 90.0, True, {
        "1": "+5V", "2": "GND"}, {"CAPACITANCE": ("100", "nanofarad")}),
    ("C4", CAP, "{{CAPACITANCE}}", (42.55, 56.0), 90.0, True, {
        "1": "+1V8", "2": "GND"}, {"CAPACITANCE": ("100", "nanofarad")}),
    # RX jumper: D0 is shared with the Nano's USB serial; pull the shunt to upload sketches
    ("JP1", HDR2, "RX jumper (remove to upload)", (44.45, 45.72), 90.0, True, {
        "1": "UART_RX", "2": "RX_5V"}, {}),
    # protected 5 V input, bottom side, middle of the free area; wire entry toward the J4 edge
    ("J5", TB, "ED500/2DS 5V IN", (31.75, 80.0), 180.0, True, {
        "1": "+5V_IN", "2": "GND"}, {}),
    ("F1", FUSE, "1206L050YR 0.5A", (25.8, 80.0), 0.0, True, {
        "1": "+5V_IN", "2": "+5V_F"}, {"CURRENT_RATING": "0.5"}),
    ("D1", DIODE, "1N5817", (17.78, 80.0), 180.0, True, {
        "A": "+5V_F", "C": "+5V"}, {}),
]
BY_NAME = {c[0]: c for c in COMPONENTS}

NANO_D = ["D1/TX", "D0/RX", "RST", "GND", "D2", "D3", "D4", "D5", "D6", "D7",
          "D8", "D9", "D10", "D11", "D12"]
NANO_A = ["VIN", "GND", "RST", "5V", "A7", "A6", "A5", "A4", "A3", "A2", "A1",
          "A0", "AREF", "3V3", "D13"]
TFT_SPI = ["GND", "3-5V", "3Vo", "CLK", "MISO", "MOSI", "CS", "D/C", "RST",
           "Lite", "Y+", "X+", "Y-", "X-", "GND", "IM2", "IM1", "IM0", "CCS", "CD"]
TFT_8B = ["GND", "3-5V", "CS", "C/D", "WR", "RD", "RST", "Lite", "X+", "Y+",
          "X-", "Y-", "D0", "D1", "D2", "D3", "D4", "D5", "D6", "D7"]
PINLABELS = {"J1": NANO_D, "J2": NANO_A, "J3": TFT_SPI, "J4": TFT_8B}


def xform(c, lx, ly):
    _, _, _, (x, y), rot, flip, *_ = c
    if flip:
        lx = -lx
    a = math.radians(rot)
    return (x + lx * math.cos(a) - ly * math.sin(a), y + lx * math.sin(a) + ly * math.cos(a))


def pad_xy(name, padname):
    c = BY_NAME[name]
    _, lx, ly, _ = c[1]["pads"][padname]
    return xform(c, lx, ly)


if os.environ.get("PROBE"):
    for c in COMPONENTS:
        if c[0] in ("R1", "R2", "C1", "C2", "C3", "C4", "JP1", "F1", "D1", "J5", "U1", "U2", "U3"):
            print(c[0], {k: tuple(round(v, 3) for v in pad_xy(c[0], k)) for k in c[1]["pads"]},
                  {k: next((n for n, u in c[1]["sig_by_name"].items() if u == v[3]), None) for k, v in c[1]["pads"].items()})
    sys.exit()
# Routes: net -> list of (layer, width, [points]). A point is (x, y), a pad
# ("J3", "4"), or a via ("via", x, y).
T, B = "top_cu", "bot_cu"
SIG, PWR = 0.3, 0.5
GY = 71.12   # top-layer GND bus above the SMAs
GV = 47.5    # top-layer GND line under the level shifters (their GND pins drop to it)
PB = 50.3    # top-layer +5V bus feeding the level-shifter area
VV = 51.6    # +5V via row just below the SOT-23 parts
L18 = 57.6   # bottom-layer +1V8 line above the SOT-23 parts
SUP = 0.4
ROUTES = {
    "GND": [
        (T, PWR, [("J3", "1"), (8.89, 45.72), ("J2", "2")]),
        (T, PWR, [("via", 39.05, GV), (42.55, GV), ("via", 51.75, GV), ("via", 58.42, GV), (63.0, GV),
                  ("via", 63.0, 51.125), ("via", 63.0, 55.625), (63.0, GY)]),
        (B, SIG, [("U2", "2"), ("via", 39.05, GV)]),
        (B, SIG, [("U3", "5"), ("U3", "2"), ("via", 51.75, GV)]),     # DIR low: B -> A
        (B, SIG, [("U1", "2"), ("via", 58.42, GV)]),
        (B, SUP, [("C1", "2"), ("via", 63.0, 51.125)]),
        (B, SUP, [("C2", "2"), ("via", 63.0, 55.625)]),
        (B, SUP, [("C3", "2"), ("via", 42.55, 48.6)]),
        (T, SUP, [("via", 42.55, 48.6), (42.55, GV)]),
        (B, SUP, [("C4", "2"), (44.3, 55.125), (44.3, 49.4), ("via", 42.55, 48.6)]),
        (T, PWR, [(36.75, GY), ("J5", "2")]),
    ],
    "+5V": [
        (T, PWR, [("J3", "2"), (11.43, 40.64), ("J2", "4")]),
        (B, PWR, [("J2", "4"), (13.97, 40.64), ("D1", "1")]),
        (T, PWR, [("J2", "4"), (20.32, 43.18), (20.32, PB), (40.0, PB), (52.70, PB), (57.47, PB), (59.37, PB)]),
        (T, SUP, [(40.0, PB), ("via", 40.0, VV)]),
        (T, SUP, [(52.70, PB), ("via", 52.70, VV)]),
        (T, SUP, [(57.47, PB), ("via", 57.47, VV)]),
        (T, SUP, [(59.37, PB), ("via", 59.37, VV)]),
        (B, SIG, [("via", 40.0, VV), ("U2", "1"), ("C3", "1")]),
        (B, 0.25, [("U2", "5"), (39.05, 55.0), (40.0, 54.05), ("U2", "1")]),   # DIR high: A -> B
        (B, SIG, [("via", 52.70, VV), ("U3", "1")]),
        (B, SIG, [("via", 57.47, VV), ("U1", "3")]),                            # EN tied high
        (B, SIG, [("via", 59.37, VV), ("U1", "1"), ("C1", "1")]),
    ],
    "+1V8": [
        (B, SIG, [("U1", "5"), (59.37, L18), ("C2", "1")]),
        (B, SIG, [(59.37, L18), (53.975, L18), ("via", 52.70, L18), ("U3", "6")]),
        (B, SIG, [(53.975, L18), ("R2", "1")]),
        (T, SUP, [("via", 52.70, L18), ("via", 40.0, L18)]),
        (B, SIG, [("via", 40.0, L18), ("U2", "6")]),
        (B, SIG, [("via", 40.0, L18), (42.55, L18), ("C4", "1")]),
    ],
    "+5V_IN": [(B, PWR, [("J5", "1"), ("F1", "1")])],
    "+5V_F": [(B, PWR, [("F1", "2"), ("D1", "2")])],
    # IM2 -> 3Vo selects SPI mode; runs under the J3 row on the bottom
    "TFT_3V3": [(B, SIG, [("J3", "3"), (13.97, 0.90), (46.99, 0.90), ("J3", "16")])],
    # SPI: D13 straight up from below, MISO/MOSI on the bottom into J1 from the right
    "SCK": [(T, SIG, [("J3", "4"), (16.51, 8.0), (17.78, 9.27), ("J2", "15")])],
    "MISO": [(B, SIG, [("J3", "5"), (19.05, 8.89), (35.0, 8.89), (35.0, 12.70), ("J1", "15")])],
    "MOSI": [(B, SIG, [("J3", "6"), (21.59, 6.35), (36.6, 6.35), (36.6, 15.24), ("J1", "14")])],
    # control lines up the channel between the Nano rows into J1 from the left
    "TFT_CS": [(T, SIG, [("J3", "7"), (24.13, 9.5), (22.86, 10.77), (22.86, 25.40), ("J1", "10")])],
    "TFT_DC": [(T, SIG, [("J3", "8"), (26.67, 9.5), (25.40, 10.77), (25.40, 22.86), ("J1", "11")])],
    "TFT_RST": [(T, SIG, [("J3", "9"), (29.21, 9.5), (27.94, 10.77), (27.94, 20.32), ("J1", "12")])],
    "TFT_LITE": [(T, SIG, [("J3", "10"), (31.75, 9.5), (30.48, 10.77), (30.48, 17.78), ("J1", "13")])],
    # touch X+/Y+ and SD into J1 from the right (top)
    "TOUCH_YP": [(T, SIG, [("J3", "11"), (34.29, 5.0), (35.56, 6.27), (35.56, 27.94), ("J1", "9")])],
    "TOUCH_XP": [(T, SIG, [("J3", "12"), (36.83, 5.0), (38.10, 6.27), (38.10, 30.48), ("J1", "8")])],
    "SD_CS": [(T, SIG, [("J3", "19"), (54.61, 6.35), (53.34, 7.62), (40.64, 7.62),
                        (40.64, 33.02), ("J1", "7")])],
    "SD_CD": [(T, SIG, [("J3", "20"), (57.15, 8.89), (55.88, 10.16), (43.18, 10.16),
                        (43.18, 35.56), ("J1", "6")])],
    # touch Y-/X- (analog) on the bottom, between J1 pads, into A0/A1
    "TOUCH_YM": [(B, SIG, [("J3", "13"), (39.37, 19.05), (21.0, 19.05), (19.73, 20.32), ("J2", "12")])],
    "TOUCH_XM": [(B, SIG, [("J3", "14"), (41.91, 21.59), (21.0, 21.59), (19.73, 22.86), ("J2", "11")])],
    # UART: Nano TX/RX -> level shifters -> SMA center pins (bottom)
    "UART_TX": [(B, SIG, [("J1", "1"), (36.0, 48.26), (38.10, 50.36), ("U2", "3")])],
    "TX_1V8": [(B, SIG, [("U2", "4"), ("R1", "2")])],
    "SMA_TX": [(B, SIG, [("R1", "1"), ("J6", "SIG")])],
    "UART_RX": [(B, SIG, [("J1", "2"), ("JP1", "1")])],
    "RX_5V": [(B, SIG, [("JP1", "2"), (49.0, 45.72), (50.80, 47.52), ("U3", "3")])],
    "SMA_RX": [(B, SIG, [("J7", "SIG"), (50.80, 59.5), ("U3", "4")]),
               (B, SIG, [(50.80, 59.5), ("R2", "2")])],
}
_taps = []
for _sma in ("J6", "J7"):   # tie the 4 ground posts to the top GND bus
    _posts = sorted((pad_xy(_sma, g), g) for g in ("G1", "G2", "G3", "G4"))
    for (_lo, _g1), (_hi, _g2) in ((_posts[0], _posts[1]), (_posts[2], _posts[3])):
        ROUTES["GND"].append((T, PWR, [(_sma, _g1), (_sma, _g2), (round(_hi[0], 4), GY)]))
        _taps.append(round(_hi[0], 4))
ROUTES["GND"].append((T, PWR, [(8.89, 45.72)] + [(x, GY) for x in sorted(set([8.89, 36.75, 63.0] + _taps))]))

NETS = sorted({n for c in COMPONENTS for n in c[6].values()})
NET_UUID = {n: U() for n in NETS}
CMP_UUID = {c[0]: U() for c in COMPONENTS}


def sig_uuid(lib, key):
    return lib["sig_by_name"][key]


# =========================================================== library copy
for c in COMPONENTS:
    lib = c[1]
    for kind, u in (("cmp", lib["cmp"]), ("dev", lib["dev"]), ("pkg", lib["pkg"]), ("sym", lib["sym"])):
        src = find(kind, u)
        dst = os.path.join(NEWLIB, kind, u)
        if os.path.abspath(src) != os.path.abspath(dst):
            if os.path.exists(dst):
                shutil.rmtree(dst)
            shutil.copytree(src, dst)

# drop library elements that are no longer used by any component
_used = {u for c in COMPONENTS for u in (c[1]["cmp"], c[1]["dev"], c[1]["pkg"], c[1]["sym"])}
for _kind in ("cmp", "dev", "pkg", "sym"):
    for _d in glob.glob(os.path.join(NEWLIB, _kind, "*")):
        if os.path.basename(_d) not in _used:
            shutil.rmtree(_d)

# =========================================================== circuit
circ = rd(os.path.join(PRJ, "circuit/circuit.lp"))
variant = re.search(r"\(variant ([0-9a-f-]+)", circ).group(1)
netclass = re.search(r"\(netclass ([0-9a-f-]+)", circ).group(1)
head = circ.split("\n (net ")[0].split("\n (component ")[0].rstrip()
if head.endswith("\n)"):
    head = head[:-2]
out = [head.rstrip("\n")]
for n in NETS:
    out.append(f' (net {NET_UUID[n]} (auto false) (name "{n}")\n  (netclass {netclass})\n )')
for nm, lib, value, _, _, _, pins, attrs in COMPONENTS:
    out.append(f" (component {CMP_UUID[nm]}\n  (lib_component {lib['cmp']})\n"
               f"  (lib_variant {lib['variant']})\n"
               f'  (name "{nm}") (value "{value}")\n  (lock_assembly false)')
    for a in lib["cmp_attrs"]:
        k = re.search(r'\(attribute "([^"]+)"', a).group(1)
        if k in attrs:
            v = attrs[k] if isinstance(attrs[k], tuple) else (attrs[k], None)
            a = re.sub(r'\(value "[^"]*"\)', f'(value "{v[0]}")', a)
            if v[1]:
                a = re.sub(r'\(unit \w+\)', f'(unit {v[1]})', a)
        out.append("  " + a)
    out.append(f"  (device {lib['dev']}\n   (variant {variant})\n  )")
    for sname, su in sorted(lib["sig_by_name"].items(), key=lambda kv: kv[1]):
        net = NET_UUID[pins[sname]] if sname in pins else "none"
        out.append(f"  (signal {su} (net {net}))")
    out.append(" )")
out.append(")\n")
wr(os.path.join(PRJ, "circuit/circuit.lp"), "\n".join(out))

# =========================================================== schematic
sch_path = os.path.join(PRJ, "schematics/main/schematic.lp")
sch_head = "\n".join(rd(sch_path).splitlines()[:3])
SCH_POS = {"J1": (40.64, 160.02), "J2": (40.64, 101.6), "J3": (124.46, 160.02),
           "J4": (124.46, 93.98), "J6": (203.2, 172.72), "J7": (203.2, 144.78),
           "U2": (243.84, 172.72), "U3": (243.84, 144.78), "R1": (284.48, 172.72),
           "R2": (284.48, 144.78), "JP1": (322.58, 144.78), "U1": (297.18, 116.84),
           "J5": (198.12, 116.84), "F1": (228.6, 116.84), "D1": (256.54, 116.84),
           "C1": (203.2, 88.9), "C2": (228.6, 88.9), "C3": (254.0, 88.9), "C4": (279.4, 88.9)}
so = [sch_head]
seg = []
for nm, lib, value, _, _, _, pins, _ in COMPONENTS:
    su = U()
    sx, sy = SCH_POS[nm]
    so.append(f" (symbol {su}\n  (component {CMP_UUID[nm]})\n  (lib_gate {lib['gate']})\n"
              f"  (position {f2(sx)} {f2(sy)}) (rotation 0.0) (mirror false)")
    for tu, layer, val, align, h, tx, ty, rot in lib["sym_texts"]:
        so.append(f"  (text {tu} (layer {layer}) (height {h})\n"
                  f"   (align {align}) (position {f2(sx+float(tx))} {f2(sy+float(ty))}) (rotation {rot}) (lock false)\n"
                  f'   (value "{val}")\n  )')
    so.append(" )")
    for sname, net in sorted(pins.items()):
        pin_uuid, (px, py, prot) = lib["pin_by_sig"][sig_uuid(lib, sname)]
        a = math.radians(prot + 180.0)     # pin line points into the body
        ax, ay = sx + px, sy + py
        jx, jy = ax + 7.62 * round(math.cos(a)), ay + 7.62 * round(math.sin(a))
        lrot = float(round(math.degrees(a)) % 360)
        ju = U()
        seg.append(f" (netsegment {U()}\n  (net {NET_UUID[net]})\n"
                   f"  (junction {ju} (position {f2(jx)} {f2(jy)}))\n"
                   f"  (line {U()} (width 0.15875)\n"
                   f"   (from (symbol {su}) (pin {pin_uuid}))\n"
                   f"   (to (junction {ju}))\n  )\n"
                   f"  (label {U()}\n   (position {f2(jx)} {f2(jy)}) (rotation {f2(lrot)}) (mirror false)\n  )\n )")
notes = []


def note(x, y, val, align="right center", h=1.5):
    notes.append(f" (text {U()} (layer sch_comments) (height {f2(h)})\n"
                 f"  (align {align}) (position {f2(x)} {f2(y)}) (rotation 0.0) (lock false)\n"
                 f'  (value "{val}")\n )')


for nm, labels in PINLABELS.items():
    lib = BY_NAME[nm][1]
    sx, sy = SCH_POS[nm]
    for i, lab in enumerate(labels, start=1):
        _, (px, py, _) = lib["pin_by_sig"][sig_uuid(lib, str(i))]
        note(sx - 3.81, sy + py, lab)
note(195.58, 190.5, "UART on SMA at 1.8 V: Nano D1/TX -> U2 (A->B) -> R1 -> J6; J7 -> U3 (B->A) -> JP1 -> Nano D0/RX", "left center")
note(195.58, 186.69, "D0 is shared with the Nano's USB serial: remove the JP1 shunt to upload sketches over USB", "left center")
note(195.58, 182.88, "+1V8 from U1 (AP2112K-1.8) off the 5 V rail; R2 pulls the RX line high when no cable is attached", "left center")
note(195.58, 195.58, "Touch: TouchScreen(XP=D5, YP=A0 (Y-), XM=A1 (X-), YM=D6 (Y+)); Y axis inverted in software", "left center")
note(195.58, 124.46, "Protected 5 V input: terminal -> 0.5 A polyfuse -> Schottky -> 5 V rail", "left center")
note(195.58, 104.14, "Diode blocks reverse polarity and back-feed from USB; rail sits ~0.3 V below input", "left center")
so += seg + notes
so.append(")\n")
wr(sch_path, "\n".join(so))

# =========================================================== board
brd_path = os.path.join(PRJ, "boards/default/board.lp")
brd = rd(brd_path)
cut = min(i for i in (brd.find("\n (device "), brd.find("\n (netsegment "), brd.find("\n (polygon "),
                      brd.find("\n (hole "), brd.find("\n (stroke_text ")) if i >= 0)
bo = [brd[:cut]]
NAME_POS = {"J1": (36.4, 49.6), "J2": (14.6, 49.6), "J3": (5.5, 5.4), "J4": (5.5, 91.1),
            "J6": (32.3, 64.77), "J7": (56.6, 64.77), "J5": (27.0, 84.0), "F1": (25.8, 82.2),
            "D1": (17.78, 82.6), "U1": (60.0, 59.2), "U2": (36.0, 55.5), "U3": (48.9, 54.61),
            "R1": (36.3, 59.4), "R2": (55.9, 59.5), "C1": (64.6, 52.0, 90), "C2": (64.6, 56.5, 90),
            "C3": (45.4, 52.4), "C4": (45.4, 56.0), "JP1": (44.45, 48.4)}
for nm, lib, value, (x, y), rot, flip, pins, _ in COMPONENTS:
    lay = "bot" if flip else "top"
    nx, ny, *nr = NAME_POS[nm]
    bo.append(f" (device {CMP_UUID[nm]}\n  (lib_device {lib['dev']})\n"
              f"  (lib_footprint {lib['footprint']})\n"
              + f"  (lib_3d_model {lib['model'] or 'none'})\n"
              + f"  (position {f2(x)} {f2(y)}) (rotation {f2(rot)}) (flip {'true' if flip else 'false'}) (lock false) (glue true)\n"
              f"  (stroke_text {U()} (layer {lay}_names)\n"
              f"   (height 1.0) (stroke_width 0.2) (letter_spacing auto) (line_spacing auto)\n"
              f"   (align center center) (position {f2(nx)} {f2(ny)}) (rotation {f2(nr[0] if nr else 0)})\n"
              f"   (auto_rotate true) (mirror {'true' if flip else 'false'}) (lock false) (value \"{{{{NAME}}}}\")\n  )\n )")

for net, routes in ROUTES.items():
    junctions, vias = {}, {}

    def ref(p):
        if p[0] == "via":
            key = (round(p[1], 4), round(p[2], 4))
            vias.setdefault(key, U())
            return f"(via {vias[key]})"
        if isinstance(p[0], str):
            name, padname = p
            c = BY_NAME[name]
            fpu, _, _, sigu = c[1]["pads"][padname]
            signame = next(k for k, v in c[1]["sig_by_name"].items() if v == sigu)
            assert c[6].get(signame) == net, f"{name}.{padname} is not on net {net}"
            return f"(device {CMP_UUID[name]}) (pad {fpu})"
        key = (round(p[0], 4), round(p[1], 4))
        junctions.setdefault(key, U())
        return f"(junction {junctions[key]})"

    traces = []
    for layer, width, pts in routes:
        for a, b in zip(pts, pts[1:]):
            traces.append(f"  (trace {U()} (layer {layer}) (width {f2(width)})\n"
                          f"   (from {ref(a)})\n   (to {ref(b)})\n  )")
    s = [f" (netsegment {U()}\n  (net {NET_UUID[net]})"]
    for (x, y), vu in vias.items():
        s.append(f"  (via {vu} (from top_cu) (to bot_cu)\n"
                 f"   (position {f2(x)} {f2(y)}) (drill 0.3) (size 0.7) (exposure off)\n  )")
    for (x, y), ju in junctions.items():
        s.append(f"  (junction {ju} (position {f2(x)} {f2(y)}))")
    bo.append("\n".join(s + traces) + "\n )")

# mounting holes (screen corner holes: 2.4" x 3.6" pattern)
for hx, hy in ((2.54, 2.54), (63.5, 2.54), (2.54, 93.98), (63.5, 93.98)):
    bo.append(f" (hole {U()} (diameter 2.7) (stop_mask auto) (lock false)\n"
              f"  (vertex (position {f2(hx)} {f2(hy)}) (angle 0.0))\n )")

bo.append(f" (polygon {U()} (layer brd_outlines)\n  (width 0.0) (fill false) (grab_area false) (lock false)\n"
          + "".join(f"  (vertex (position {f2(x)} {f2(y)}) (angle {f2(a)}))\n"
                    for x, y, a in (  # counter-clockwise, 90 deg arcs at the corners
                        (R, 0, 0), (BW - R, 0, 90), (BW, R, 0), (BW, BH - R, 90), (BW - R, BH, 0),
                        (R, BH, 90), (0, BH - R, 0), (0, R, 90), (R, 0, 0)))
          + " )")


def text(layer, x, y, rot, val, h=1.0, align="left center", mirror=False):
    return (f" (stroke_text {U()} (layer {layer})\n"
            f"  (height {f2(h)}) (stroke_width {f2(max(0.15, h*0.15))}) (letter_spacing auto) (line_spacing auto)\n"
            f"  (align {align}) (position {f2(x)} {f2(y)}) (rotation {f2(rot)})\n"
            f"  (auto_rotate true) (mirror {'true' if mirror else 'false'}) (lock false) (value \"{val}\")\n )")


# screen pin labels (top) so they can be checked against the screen's own silkscreen
for i, lab in enumerate(TFT_SPI, start=1):
    x, _ = pad_xy("J3", str(i))
    bo.append(text("top_legend", x, 4.6, 90, lab, 0.9))
# title + version (filled in by LibrePCB from project metadata: Project > Settings)
bo.append(text("top_legend", 20.955, 89.635, 0, "{{PROJECT}} {{VERSION}}", 2.0, "center center"))
bo.append(text("top_legend", 19.685, 86.2, 0, "HX8357D TFT <-> Arduino Nano", 1.5, "center center"))
bo.append(text("top_legend", 33.02, 83.6, 0, "screen on this side, everything else underneath", 1.0, "center center"))
bo.append(text("bot_legend", 52.6, 89.57, 0, "{{PROJECT}} {{VERSION}}", 1.8, "center center", True))
bo.append(text("bot_legend", 54.505, 86.57, 0, "HX8357D TFT <-> Nano", 1.0, "center center", True))
# Nano orientation marks + pin labels on the bottom side
bo.append(text("bot_legend", 25.4, 5.9, 0, "NANO USB THIS END", 1.0, "center center", True))
bo.append(text("bot_legend", 25.175, 54.0, 0, "Nano upside down\\n(chip facing away)", 1.0, "center center", True))
for nm in ("J1", "J2"):
    for i, lab in enumerate(PINLABELS[nm], start=1):
        px, py = pad_xy(nm, str(i))
        if nm == "J2":   # left row: labels to its right
            bo.append(text("bot_legend", px + 1.6, py, 0, lab, 0.8, "right center", True))
        else:            # right row: labels to its left
            bo.append(text("bot_legend", px - 1.6, py, 0, lab, 0.8, "left center", True))
bo.append(text("bot_legend", 38.10, 71.2, 0, "UART TX 1.8V", 1.0, "center center", True))
bo.append(text("bot_legend", 50.80, 71.2, 0, "UART RX 1.8V", 1.0, "center center", True))
bo.append(text("bot_legend", 47.5, 43.0, 0, "RX jumper: pull to upload", 0.8, "center center", True))
# 5 V input marks (bottom)
for padname, lab in (("1", "+5V"), ("2", "GND")):
    px, py = pad_xy("J5", padname)
    bo.append(text("bot_legend", px, 73.6, 0, lab, 1.0, "center center", True))
bo.append(text("bot_legend", 34.25, 86.6, 0, "5V IN: wires this side", 1.0, "center center", True))
bo.append(")\n")
wr(brd_path, "\n".join(bo))
print("ok", len(NETS), "nets,", len(COMPONENTS), "parts")
