---
name: picasso-video
description: >-
  Directs picture edits from visual landmarks and renders archive match cuts,
  transparent cutouts, frame-by-frame animation, motion graphics, mixed audio
  and video delivery. Use for video, shape matching, launch films, explainers,
  short-form edits, cutouts, cycles, contact sheets, trailers or picassoVideo.
---

# Picasso Video

First install is [projectPicasso](https://github.com/Picassoify/projectPicasso): `npx picassoify setup`, then clone this repo. This file is the layer guide once `picassoVideo` is on disk.

You are the editor and the worker. Use the vision capabilities of the model running this skill in Cursor, Codex, Claude, or Gemini. The CLI supplies measurable images, transforms and timing. You choose the sources, the shared shape and the cut. The tools do not write the brief or invent the film. Work from actual pixels. If you cannot inspect images, surface that limitation before rendering.

## Start

Read [production.md](production.md) for the V8 standard, workflow selection and release checks. V8 is the approved execution benchmark across niches, not a default aesthetic. No hidden detectors, automatic storytelling or model calls. Never include `videoInspiration/discouragement` in the inspiration set. Use its README to find a specific failure clip only for diagnosis.

```bash
node src/cli.mjs doctor
node src/cli.mjs root
node src/cli.mjs help
```

Run from the picassoVideo root. Use Node, Python 3.10+ with Pillow, NumPy and OpenCV, and FFmpeg/ffprobe. Resolve Design via the sibling folder or `PICASSO_DESIGN`. Read existing `videoInspiration/refs/<id>/notes.md` and `sheet.jpg`. For a new reference, extract stills into `scratch/`:

```bash
node src/cli.mjs sheet path/to/reference.mp4 --out scratch/ref.jpg
ffmpeg -ss 00:00:03 -i path/to/reference.mp4 -frames:v 12 scratch/ref-%03d.png
```

Use `benkaluza-matchcut` for the finished picture, `match-cut-workflow-search`, `match-cut-workflow-eyes` and `match-cut-workflow-pearl` for editorial decisions. The screen recordings show the process, not the output format.

Before building a product interaction or vector effect, query Design by behavior, then inspect the relevant local `sources` and `open` file. Try `node src/cli.mjs library "elastic carousel" --kind ui`, `node src/cli.mjs library "walk cycle" --kind svg` or `node src/cli.mjs library "click" --kind sfx`. Read `look`, then open the study. These snippets are human-made. Reuse the mechanism when it fits the shot. Apply the principle, not the sample branding or linked media. Do not force UI beats into other genres. If library returns no matches, say so. With no Design installed, supplied-media full-bleed plans, boards, cutouts and delivery checks still work.

## Match cut

Use the approved `../picassoDesign/videoDemo/renders/demo-matchcut.mp4` as a quality reference when present. Inspect `../picassoDesign/videoDemo/renders/match-pairs.jpg` or step through frames 68/69, 174/175, 364/365 and 667/668: pupil to eclipse, painted rider to photographic rider, painted sun to solar disk, moon to pearl. Carry that precision into a new sequence with its own subjects and pacing. When the local film is absent, use the same review criteria below. The public CDN can serve those files under 25 MiB. Write new work to `scratch/`.

1. Describe the edit as handoffs. For each cut name the outgoing contour and the incoming contour, where they meet, and which way they move. Example: a clock rim becomes a wheel; zoom toward a rider on its rim; the rider's torso becomes the pivot for a gallop. Two pictures of horses can be a bad match. A pupil and an eclipse can be a good one. Do not deliver a chain of frozen screenshots. Every shot needs motion in the scene: a push, drift, rotation, or a sequence. A locked rim can stay registered while the camera or subject moves. A still hold is only a one-frame insert or a short settle after a move.
2. Search by the next detail you need. Open the candidates side by side. Keep the source and license sidecars. Favor sufficient resolution, clear silhouettes, matching perspective and enough room around the mark.

```bash
node src/cli.mjs archive search "rose window"
node src/cli.mjs archive fetch "full moon"
node src/cli.mjs board --images scratch/archive --out scratch/board
```

3. Read `board-*.jpg`, then the shortlisted `NNN.jpg` and `NNN-grid.jpg` at full scale. Read coordinates **on the 1000px-wide proxy**. Measure both edges of the shared feature. Use its midpoint and span. Use the whole implied lunar limb for a crescent, the dark pupil under a glint, or the stable torso through a stride. For non-circles, match two landmarks: use their midpoint, distance and orientation. Pick a different source if the profile still disagrees after rotation. Use the same source with several marks to change the focus within it. After the marks are in the plan, run `marks` and open every proof. Do not invent a one-off measuring script for this step.

```bash
node src/cli.mjs marks --plan scratch/edit.json --out scratch/marks
```

4. Write `scratch/edit.json`. Copy selected entries from `scratch/board/sources.json` into `assets`, give them meaningful keys and replace each null `mark`. Use absolute files or paths relative to the plan's `root` (itself relative to the plan). This example uses the local demo archive:

```json
{
  "fps": 25, "root": "curated-archive",
  "assets": {
    "iris": {"file":"Eye-iris.jpg","width":1000,"mark":[411,332,165]},
    "eclipse": {"file":"April-8-2024-Solar-Eclipse-Totality.jpg","width":1000,"mark":[502,481,574]}
  },
  "shots": [
    {"frames":12,"layers":[{"asset":"iris","lock":"rim","to":[0.5,0.5,0.48],"end":[0.5,0.5,0.76]}]},
    {"frames":6,"layers":[{"asset":"eclipse","lock":"rim","to":[0.5,0.5,0.76]}]}
  ]
}
```

- `mark`: `[x,y,span]` in proxy pixels. Omit `width` only for original source pixels. Origin is top left.
- `to` and optional `end`: `[x,y,span,rotationDegrees?]`. Position is a fraction of the active picture width and height. Span is a fraction of picture **height**. Positive rotation is counterclockwise. Use identical exit and entry targets for a fixed match. `ease:false` disables easing; match velocity across moving cuts by advancing one frame at the new entry.
- Put the same `lock` name on the outgoing and incoming layers of each intended fixed handoff. This checks the actual exit against the next entry, including inserts on different layers. A center shift over 1% of picture height or span difference over 2% stops the render. Change names only for an intentional pivot change. The check validates the coordinates; verify the **visible** contour yourself.
- Layers paint back to front. Use transparent PNGs for silhouettes. For disks use `mask:"circle"` on the asset or `mask:[x,y,diameter]` for a rim independent of the zoom pivot. Preserve the surroundings of full-bleed shots. Inspect the edges. A circle mask on a flat `background` stamps the subject and reads as a collage. Use that only when the source cannot cover the canvas at the locked pose.
- Optional asset controls in proxy coordinates: `crop:[left,top,right,bottom]`, `polygon:[[x,y],...]` for a hand-traced matte, `tile:true` for repeating strips, `ink:[opaqueLuma,transparentLuma]` with RGB `color` for dark engravings on paper. The CLI never chooses what to cut out. A crop that also carries a circular mask must contain the whole mask circle.
- Use integer frames. `click` is opt-in at the start of a noninitial shot. Carry motion across cuts. Give moving shots an `end` pose, or a sequence. Do not author a film of identical `to` holds. Set `"loop": true` when the last frame must match the first. The engine then checks the closing exit against the opening entry. A loop can still move: return to the opening pose on the last frame. For the square archive card set `title`, `subtitle`, `credit` in the plan. Use `""` for any omitted line.
- For a plain canvas instead, add top-level `canvas:[1080,1920]`, `[1920,1080]` or another even pair. Omit the card fields and `size`. Recompose for that frame. Span is a fraction of picture **height**, so at 1080x1920 a centered locked disk is cropped by the sides once span exceeds `0.5625`. Each shot may set `background:[R,G,B]` under its layers. See [plans.md](plans.md) for a portable example with sound, ducking and a perspective change.

5. Proof before encoding:

```bash
node src/cli.mjs stills --plan scratch/edit.json --out scratch/stills
node src/cli.mjs check --plan scratch/edit.json --out scratch/check
node src/cli.mjs matchcut --plan scratch/edit.json --preview --out scratch/renders/film.mp4 --work scratch/proofs
```

On Windows run those same `node` commands. Do not paste Bash heredocs into PowerShell.

6. Open `scratch/stills/seam-*.jpg`, `loop.jpg` and `phone.jpg`, then the first, mid and last shot frames. Each seam is the last outgoing frame, a 50% overlay, and the first incoming frame. Compare first, mid and last: if they are the same picture, the shot is a frozen screenshot. `check` validates the plan, probes the bed, and writes those stills without encoding. Gate on `ok`, not on a missing report. Inspect `motion-*.jpg` for the intermediate frames in moving shots. Reject doubled rims, jumping centers, missing limbs, paper corners, bars, stamped disks on empty fields, still-screenshot chains, and accidental reversals. Fix the marks, matte or source and repeat. Keep the proofs separate from the film.
7. Run the same command without `--preview`. Then `check --film` the encoded movie against the plan. Inspect encoded frames around difficult cuts and inside pushes. Compare to the reference at the same timestamps. Deliver the MP4, editable plan, and `.credits.json`. Check attributions before publication. Keep new projects independent of `demo`, which replays one specific authored edit.

## Cutouts and frame-by-frame animation

Read [frames.md](frames.md) for the plan format and examples. Use measured assets from the same edit plan for stills, animation and final composition. For a continuous run use `clock:"timeline"` and named `level` and `constantSpan` where appropriate. Inspect planted contact, toe and feather tips, erased lines and the loop seam. Never apply the horse-specific retouch or pose order to other material.

```bash
node src/cli.mjs cutout --plan scratch/edit.json --asset pose1 --out scratch/cutouts/pose1.png
node src/cli.mjs frames --plan scratch/edit.json --sequence stride --out scratch/frames/stride
```

Check the light/dark proof at full size, every pose, and the last-to-first motion. Correct individual masks and pivots before reusing the sequence in a film. Use the image-only command only for a rough draft.

## Launch film

Study `shipper-launch-short` and the Muse sheets for pacing. Map the reference in frames: when the promise becomes legible, when the user acts, when the product proves the claim and how long the final action stays readable. Write new copy for the actual product. Do not invent interfaces, results, offers or endorsements.

For a short ad, choose one specific transformation. Show the input, follow a single action into a few connected steps and let the result take over the screen. Keep the same subject and motion through the last card and the first full-screen frame. Use short type, Design fonts and sound cues timed to picture. Leave room to read the ending.

`node src/cli.mjs launch-demo --preview` replays the V8 storyboard using the inputs in the README. See `examples/launch_master.py` for the picture, `examples/launch_mix.py` for the score and `examples/launch_night.py` for the closing zoom. For new work author a separate story with its own assets, timing, score and output path. Use full-resolution originals and inspect their actual visible edges against a common contour at delivery size.

picassoVideo is a general video skill. For this ad, open from black through a circular aperture into the horse prompt over a dark olive halftone sky. Show the cutout, exposures and matched stride across the paintings. Turn the last painting into an ASCII print in the same camera coordinates. Hold the gallop's baseline, pose clock and scale as it exits right. Reveal the borderless panel behind the tail, then retire the horse completely, including printed reproductions. Keep the same UI and give each prompt a different entrance and backdrop.

Use the first solar image as the second submit button, matching the crop, color, center and radius on both sides of the click. Keep a disk registered to the pupil on every iris frame. Let the moon become the white period in `picassoVideo.` on black. Zoom through a solid white stroke of the actual type, hold white and fade the audio to silence. Check the last frames at delivery size.

For a push into a UI control, animate the control's center in screen space and derive the panel position from it. Track the pointer tip, not the sprite center. Check that neither reverses during the push. Remove the cursor and icon on the click frame before expanding the fill from the existing radius.

Use the supplied track when provided. Measure its beat grid and place the main action on a musical change. For this cut narrow and filter the score inside each prompt, then restore the dry mix from the press frame. Align the transient of each click, not the file start. Leave space for quiet directional sweeps by lowering the music briefly. Omit keyboard and gallop effects. Avoid automatic taps on every cut and melodic notifications. Inspect foot contacts and the cycle seam against the original scan, especially where printed lines cross the silhouette.

Inspect `uiSnippets`, `svgSnippets` and `videoEssentials` in Design. Adapt mechanisms to the product, such as revealing the source behind the matte and showing the current exposure. Separate camera sampling from stop-motion holds. Keep UI children in their parent coordinate space. Inspect intermediate frames for stale layers, overlap and disappearing edges; hide outgoing text before an expanding object crosses it. Check the full sentence bounds and baseline, including punctuation, after all transforms.

Preview from the same frame function used for export. Inspect the moving type at full size, each side of a camera push, and each shape handoff. Fix clipped labels, mismatched spans or broken strides. Verify the encoded MP4, audio duration and peaks, and include the source credits with the film.

## Output

Write titles and end-card lines with Taste `unslop.md`. Say what the film shows. Do not invent claims.

Write to `scratch/`. Leave picassoDesign read-only. Use unique movie names and `--work` for independent proof folders. Do not overwrite V8 or another approved master. Verify after the last mux: `node src/cli.mjs verify scratch/renders/film.mp4 --fps 60 --size 1920x1080 --frames 1440 --require-audio` (substitute actual targets). Inspect the first and last frames, motion overlays and sound in context. Hand off the movie, plan or script, credits and any unresolved rights or review limits. A green technical report does not replace editorial review.
