# From stills to a moving cutout

Use this workflow for a series of drawings, separate photographs, a sprite sheet, or a motion plate. The CLI places real exposures in order. It does not invent intermediate anatomy.

## Measure and isolate

1. Make a `board` and inspect the actual scans. Read the direction of travel, find a full cycle and discard captions, index frames and repeated endpoint poses. For a dense plate, request a larger proxy with `python3 src/board.py plate.jpg --width 2000 --out scratch/board` (`py -3` on Windows).
2. Give each exposure a separate asset. Several assets may reference one file. `width` is the proxy width. Omit it when measuring the original. All source coordinates, including `crop` and matte vertices, are relative to the **uncropped** image. Choose a stable landmark such as the rib cage, wing hinge or axle. Keep its span consistent across a scan. Let feet, hands and feathers move.
3. Use one or more matte controls on each asset:
   - Transparent PNG: preserve the original alpha. For full color on an opaque scan, trace `polygon:[[x,y],...]` or supply `matte:"alpha.png"` (grayscale, original oriented dimensions, white retains, black removes, gray partially retains). For a round subject use `mask:"circle"` with the diameter as the mark span.
   - Dark print on paper: `ink:[60,100]` keeps pixels up to luma 60, fades between 60 and 100, then removes lighter paper. Adjust the two levels against the source. `invert:true` keys a light subject on dark paper. `color:[R,G,B]` sets the ink color.
   - `median:3` or `5` can suppress scan dots and fine rules; inspect toes and feathers after filtering. `fill:[[[x,y],...]]` restores interior patches lost to keying. `holes:[[[x,y],...]]` carves out gaps and leftover rules. Both accept multiple polygons. Original alpha and external matte boundaries still apply.
4. Use `cutout --plan ... --asset ...` for a straight-alpha PNG with a crop-relative mark and source sidecar. Inspect its `.proof.png` against both backgrounds. Remove halos and stray lines. Keep negative spaces like the gap between an arm and the torso.

## Author a cycle

Example for a three-cell strip measured at width 900 and two 1000 by 600 backgrounds. Replace the coordinates and thresholds with measurements of the actual sources. The background changes on film frame 9 while the subject keeps moving.

```json
{
  "fps": 25,
  "assets": {
    "coast": {"file":"coast.jpg","mark":[500,300,500]},
    "field": {"file":"field.jpg","mark":[500,300,500]},
    "pose1": {"file":"plate.jpg","width":900,"crop":[10,8,290,235],"mark":[146,126,160],"ink":[60,100],"color":[255,234,184]},
    "pose2": {"file":"plate.jpg","width":900,"crop":[310,8,590,235],"mark":[447,122,160],"ink":[60,100],"color":[255,234,184]},
    "pose3": {"file":"plate.jpg","width":900,"crop":[610,8,890,235],"mark":[751,124,160],"ink":[60,100],"color":[255,234,184]}
  },
  "sequences": {
    "stride":{"poses":["pose1","pose2","pose3"],"hold":[2,3,2],"canvas":[480,360],"to":[0.5,0.5,0.6]}
  },
  "shots": [
    {"frames":9,"layers":[
      {"asset":"coast","to":[0.5,0.5,0.95]},
      {"sequence":"stride","clock":"timeline","level":"runner","constantSpan":"runner",
       "to":[0.16,0.5,0.3],"end":[0.48,0.5,0.3],"ease":false}
    ]},
    {"frames":9,"layers":[
      {"asset":"field","to":[0.5,0.5,0.95]},
      {"sequence":"stride","clock":"timeline","level":"runner","constantSpan":"runner",
       "to":[0.52,0.5,0.3],"end":[0.84,0.5,0.3],"ease":false}
    ]}
  ]
}
```

- `hold` is a single frame count for all poses or one count per pose. Start on twos (2 film frames per exposure). Count through a loop to evaluate cadence. At 25 fps, 11 poses on twos take 22 frames, or 0.88 seconds.
- `canvas` and the sequence's `to` place all exported PNGs on one fixed transparent canvas. Use two integer dimensions from 2 to 16383 pixels. Leave breathing room around the widest pose. In cutout mode, `frames` rejects opaque source rectangles, projected alpha outside the canvas (even detached pieces) and output alpha touching an edge. It cannot recover a limb already missing from a source crop. For intact photos or an opaque moving strip, use `mode:"plate"` and fill the canvas. A tiled strip can use `tile:true` and a crop strictly inside the printed border.
- `frames` writes `pose-*.png`, `loop.webp`, `proof.png` and `frames.json` with ordered filenames, timing, canvas mark and credits. Use the manifest rather than alphabetical guesses. `matchcut` renders from the original source at full resolution, so edits to the plan must be re-exported.

## Carry motion through a cut

- Put `clock:"timeline"` on each sequence layer to select exposures by absolute film frame, including time offscreen. In this seven-frame cycle, film frame 9 lands on phase 2, the first frame of `pose2`. The default `clock:"shot"` restarts each shot. Either clock adds signed integer `offset` in film frames before wrapping. Use `offset:-9` on all timeline layers to start pose one at film frame 9, or stagger copies of a flock with different offsets.
- On an asset or sequence layer, `level:true` requires the target mark's y to stay fixed; `constantSpan:true` fixes its span. Use either independently. A nonempty name instead of `true` also checks exact equality across adjacent shots with the same name for that control, regardless of layer order. Use one layer per name per control per shot. A gap ends the link. Omit or set to `false` for unconstrained motion. A one-frame shot displays only `to`.
- These checks leave x and rotation free. Use the existing named `lock` for a fixed center and span handoff. For travel, match velocity yourself: nine frames have eight intervals. With `ease:false` the example advances 0.04 picture widths per frame, including 0.48 to 0.52 at the cut. Repeating 0.48 would pause the subject. Only the drawing is held, not the camera.
- Register the same physical landmark in every pose. The checks compare authored coordinates, not anatomy or visible edges. Inspect contacts, direction and apparent size at delivery scale. A moving subject may intentionally leave the film frame even though each exported pose must fit its own canvas.

## Review before delivery

Inspect each pose on light and dark backgrounds. Look for print bars, specks, transparent interiors, clipped extremities and changes in apparent body size. Check the loop at speed and step through first/last exposures. Then inspect the film's cut pairs and motion sheets. A clean still with a jumping pivot is a failed animation. Revise the individual marks, not the canvas size for each drawing.

### Contact and seam test

1. Pick the stable supporting structure and one moving detail. Check them separately. The rider's torso, bird's shoulder, machine casing or hub can remain steady as a foot, feather, lever or spoke moves.
2. Follow a planted contact backward across three exposures and through the wrap. An unintended reversal, duplicate phase or missing interval can look like a bad matte. Fix order and holds before retouching. Do not pin every foot to the floor during a jump.
3. Inspect negative spaces and extremities at 100%. A ruled line can become a false limb. Compare to the scan, repair just that exposure with a measured matte, `holes` or `fill`, then recheck the cutout and film. Do not globally erode thin features or delete disconnected parts merely because they are small.
4. Hold the camera still for a proof of one cycle, then play two cycles at delivery speed with the actual background change. The path moves every film frame even while the pose holds. Maintain direction and baseline through the handoff unless the story calls for a change. Keep the moving subject clear of incoming graphics. Inspect the final trailing edge offscreen.

For the specific V8 horse only, generate the original `scratch/frames/gallop` from `examples/locomotion.mjs` as described in the README, then run `py -3 examples/launch_stride.py` or `python3 examples/launch_stride.py`. The corrected 11 poses, seam, five-frame holds, proof and WebP are in `scratch/frames/gallop-v8`. `scratch/stride-v8.json` is a separate, reusable 60 fps plan. V8 itself still reads the unretouched source once. Never feed corrected exposures back through the retouch.
