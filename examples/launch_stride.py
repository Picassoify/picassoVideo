"""Retouch the printed ground rules on the registered 420 x 320 exposures."""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Each patch replaces only the part of a limb that crosses a line on the
# original plate. Coordinates are in pose space, not in the delivery frame.
TRACES = {
    0: [
        ((218,248,273,280),[(231,246),(237,246),(237,253),(244,258),(246,262),
                            (250,265),(250,268),(236,268),(231,265),(228,258)]),
    ],
    1: [
        ((176,235,216,247),[(183,239),(189,235),(194,236),(200,238),(210,236),
                            (207,233),(213,233),(219,239),(215,242),(183,243)]),
    ],
    3: [
        ((198,252,241,280),[(197,250),(209,250),(216,255),(222,257),(226,263),
                            (228,268),(216,268),(210,264),(207,259)]),
    ],
    4: [
        ((132,251,186,276),[(145,249),(153,249),(157,255),(165,258),(170,264),
                            (170,267),(155,266),(149,261)]),
        ((222,228,259,244),[(216,225),(225,225),(235,229),(246,230),(250,234),
                            (245,238),(235,237),(227,234)]),
    ],
    5: [
        ((71,248,116,275),[(86,246),(94,246),(93,251),(99,254),(105,262),
                           (104,266),(94,265),(89,259),(82,255)]),
        ((167,252,213,274),[(177,250),(186,250),(191,255),(197,256),(203,264),
                             (202,267),(188,266),(183,261)]),
        ((344,221,382,239),[(340,220),(346,220),(353,224),(364,225),(369,228),
                             (365,232),(354,231),(347,228)]),
    ],
    6: [
        ((84,247,129,278),[(101,245),(109,245),(109,251),(115,255),(119,263),
                           (118,266),(105,266),(101,262),(99,254)]),
        ((323,255,358,277),[(321,251),(330,251),(336,255),(343,258),(347,264),
                            (345,266),(333,266),(329,261),(326,259)]),
    ],
    7: [
        ((250,249,305,277),[(267,247),(274,247),(277,253),(285,255),(290,261),
                            (290,266),(276,266),(270,263)]),
        ((60,228,87,239),[(73,225),(81,225),(67,243),(61,241)]),
    ],
    8: [
        ((202,249,261,274),[(220,246),(228,246),(227,251),(234,255),(240,256),
                            (246,263),(244,266),(231,266),(225,261),(218,254)]),
    ],
    9: [
        ((176,221,242,248),[(231,220),(241,220),(236,231),(232,235),(221,239),
                            (199,240),(193,242),(183,241),(181,238),(188,232),
                            (194,231),(201,234),(217,232),(225,229)]),
        ((245,253,310,284),[(266,251),(274,251),(277,256),(286,258),(291,263),
                            (291,267),(275,267),(267,263)]),
    ],
    10: [
        ((174,251,214,280),[(190,249),(197,249),(196,256),(201,262),(201,267),
                            (187,267),(186,263),(189,258)]),
    ],
}


def clean_stride(poses):
    if len(poses)!=11 or any(p.size!=(420,320) or p.mode!="RGBA" for p in poses):
        raise ValueError("The V8 retouch requires the 11 original 420x320 RGBA plate exposures")
    clean = []
    for i,pose in enumerate(poses):
        alpha = pose.getchannel("A").resize((1260,960),Image.Resampling.BICUBIC)
        pen = ImageDraw.Draw(alpha)
        for box,outline in TRACES.get(i,()):
            pen.rectangle(tuple(3*c for c in box),fill=0)
            pen.polygon([(3*x,3*y) for x,y in outline],fill=255)
        # Discard isolated flecks of ink below the bridle and the rear hoof.
        pixels = np.array(alpha)
        _,labels,stats,_ = cv2.connectedComponentsWithStats((pixels>32).astype(np.uint8))
        pixels[stats[:,cv2.CC_STAT_AREA][labels]<180] = 0
        alpha = Image.fromarray(pixels)
        tile = Image.new("RGBA",pose.size,(12,12,17))
        tile.putalpha(alpha.filter(ImageFilter.GaussianBlur(1.45)).resize(pose.size,Image.Resampling.LANCZOS))
        clean.append(tile)
    # The two plates either side of the seam overlap in time. Follow the
    # planted front leg backwards (x=274, 233, 193) before it leaves the ground.
    clean[0],clean[10] = clean[10],clean[0]
    return clean


def export_approved():
    """Expose the retouched V8 sequence without changing the source plate or applying it twice."""
    import json
    import sys
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/"src"))
    from cutout import export_cycle
    scratch = root/"scratch"
    design_demo = root.parent/"picassoDesign"/"videoDemo"
    source = (design_demo/"frames/gallop") if (design_demo/"frames/gallop").is_dir() else scratch/"frames/gallop"
    manifest = json.loads((source/"frames.json").read_text("utf8"))
    names = [item["asset"] for item in manifest["poses"]]
    if names != [f"run{i}" for i in range(11)]:
        raise ValueError("Expected the source gallop from examples/locomotion.mjs, in scan order")
    poses = clean_stride([Image.open(source/item["file"]).convert("RGBA") for item in manifest["poses"]])
    # Retouch before tinting or projecting. These coordinates are specific to this plate.
    out = scratch/"frames/gallop-v8"
    out.mkdir(exist_ok=True)
    assets = {}
    for i,pose in enumerate(poses,1):
        file = out/f"pose-{i:03}.png"
        pose.save(file)
        assets[f"step{i}"] = {"file":file.relative_to(scratch).as_posix(),"mark":[210,160,320]}
    sequence = {"poses":list(assets),"hold":5,"canvas":[420,320],"to":[.5,.5,1]}
    plan = {"fps":60,"canvas":[1280,720],"assets":assets,"sequences":{"stride":sequence},
            "shots":[{"frames":110,"background":[245,241,228],"layers":[{"sequence":"stride","clock":"timeline",
                "level":"track","constantSpan":"track","to":[.18,.5,.52],"end":[1.18,.5,.52],"ease":False}]}]}
    # Use the same proof writer as any other cycle, then preserve archive provenance.
    result = export_cycle(plan,scratch,"stride",out)
    info = json.loads((out/"frames.json").read_text("utf8"))
    info["credits"] = manifest["credits"]
    (out/"frames.json").write_text(json.dumps(info,indent=2),encoding="utf8")
    for item in info["poses"]:
        sidecar = out/(item["file"]+".json")
        sidecar.write_text(json.dumps(manifest["credits"][0],indent=2),encoding="utf8")
    target = scratch/"stride-v8.json"
    target.write_text(json.dumps(plan,indent=2),encoding="utf8")
    print(json.dumps({"plan":str(target),**result}))


if __name__=="__main__":
    export_approved()
