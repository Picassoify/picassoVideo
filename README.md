<p align="center">
  <img src="assets/ip-wordmark.svg" alt="Picasso" width="320">
</p>

<p align="center">
  <img src="https://github.com/Picassoify/.github/blob/main/picasso.gif?raw=true" alt="Picassoify" />
</p>

Local, model-directed video tools.

```bash
git clone https://github.com/Picassoify/projectPicasso.git
node projectPicasso/bin/picasso.mjs setup
git clone https://github.com/Picassoify/picassoVideo.git
```

Start at [projectPicasso](https://github.com/Picassoify/projectPicasso). A company ad is a new film. Read [skills/picasso-video/SKILL.md](skills/picasso-video/SKILL.md) and [production.md](skills/picasso-video/production.md), then run the commands below from this folder.

The model inspects the inputs and directs the edit. picassoVideo runs the plan, renders proofs, mixes sound and verifies the delivery. There is no inference service or required model API key.

**V8 is the approved quality reference.** The [production guide](skills/picasso-video/production.md) translates it into checks that apply to new styles. The UI, palette, horse and score belong to that ad only. The [skill](skills/picasso-video/SKILL.md) is the operating guide for agents.

## Setup

Use Node 18+, Python 3.10+ and a modern FFmpeg/ffprobe build with libx264, AAC, drawtext and the audio meters. Run `py -3 -m pip install -r requirements.txt` on Windows or `python3 -m pip install -r requirements.txt` elsewhere. No npm packages required. Run `node src/cli.mjs doctor` for dependency checks and `node src/cli.mjs help` for the command list.

Keep `picassoDesign` beside this directory or point `PICASSO_DESIGN` at it. Full-bleed plans with local assets, boards, cutouts and verification do not need Design. A missing library appears in `doctor` because the complete toolkit needs it. Demo stills, plates, poses and approved films live in `picassoDesign/videoDemo`. `scratch/` is output only.

## New projects

Start with the [portable example](skills/picasso-video/plans.md). Choose top-level `canvas` for landscape, vertical, square or custom full-bleed frames. Leave it out only for the square archive card. Use `audio.music`, `audio.effects` and optional `audio.focus` for a supplied score, timed accents and perspective changes. Every full `matchcut` export is staged and decoded before the movie is replaced. Use distinct output names and a project-specific `--work` directory for proofs.

`library` searches the Design catalog by mechanism. UI and SVG are separate filters. Read the actual local files listed in `sources`. `ingest` reads top-level MP4s only and writes derived material to `scratch/videoInspiration/index.json` and `scratch/videoInspiration/refs/<id>/`. It leaves Design untouched and excludes `videoInspiration/discouragement`. That folder is for diagnosis only.

## Commands

```bash
node src/cli.mjs root
node src/cli.mjs library "elastic carousel" --kind ui --limit 3
node src/cli.mjs library "walk cycle" --kind svg --limit 3
node src/cli.mjs library "click" --kind sfx --limit 3
node src/cli.mjs sheet ../picassoDesign/videoInspiration/benkaluza-matchcut.mp4 --out scratch/reference.jpg
node src/cli.mjs archive search "rose window cathedral"
node src/cli.mjs archive fetch "full moon"
node src/cli.mjs board --images scratch/archive --out scratch/board
node src/cli.mjs marks --plan scratch/edit.json --out scratch/marks
node src/cli.mjs stills --plan scratch/edit.json --out scratch/stills
node src/cli.mjs check --plan scratch/edit.json --out scratch/check
node src/cli.mjs matchcut --plan scratch/edit.json --preview --out scratch/renders/matchcut.mp4
node src/cli.mjs matchcut --plan scratch/edit.json --out scratch/renders/matchcut.mp4
node src/cli.mjs verify scratch/renders/matchcut.mp4
node src/cli.mjs cutout --plan scratch/edit.json --asset pose1 --out scratch/cutouts/pose1.png
node src/cli.mjs frames --plan scratch/edit.json --sequence stride --out scratch/frames/stride
```

`board --images` replaces the old automatic image-list workflow. Open the numbered boards and grids, then write `scratch/edit.json` using the [plan example](skills/picasso-video/SKILL.md). Run `marks` and open every authored circle before preview. Name the same `lock` on both sides of a fixed handoff to reject accidental changes of center or span. Set `"loop": true` when the film must return to its first frame. Inspect delivery-size `stills`, then `cuts-*.jpg` and `motion-*.jpg` in the `--work` folder. Each cut row shows the last outgoing frame, an overlay for checking registration, and the first incoming frame. Correct the plan and repeat.

`node src/cli.mjs demo` rebuilds the 28-second archive edit from `picassoDesign/videoDemo/curated-archive`. It writes an editable `scratch/renders/demo-plan.json`, movie, credits, sheet and, when the reference is present, a synchronized comparison. Edit a copy of the plan and run `matchcut --plan` to keep changes. `demo` regenerates its own plan.

## Cutouts and animation

Follow the [frame-by-frame guide](skills/picasso-video/frames.md) to use your own images. Stills, motion cycles and films share one set of landmarks and mattes. `frames` exports registered PNGs, a lossless animated WebP, a timing manifest and light/dark proofs. Use `cutout --plan` for authored work; `cutout image.jpg` is a rough draft.

The local example uses the horse, full moon and paintings from `picassoDesign/videoDemo/curated-archive` plus [Muybridge plate 766](https://commons.wikimedia.org/wiki/File:Animal_locomotion._Plate_766_(Boston_Public_Library).jpg) in `picassoDesign/videoDemo/motion-plates/Animal-locomotion.-Plate-766-Boston-Public-Library-.jpg`. It leaves the approved film intact. `gallop` is the original scan extraction. Use `gallop-v8` for the corrected seam and hooves. Never apply the plate-specific patches to a different subject.

```bash
node examples/locomotion.mjs
node src/cli.mjs cutout --plan scratch/locomotion.json --asset run6 --out scratch/cutouts/horse.png
node src/cli.mjs frames --plan scratch/locomotion.json --sequence gallop --out scratch/frames/gallop
py -3 examples/launch_stride.py
node src/cli.mjs matchcut --plan scratch/stride-v8.json --out scratch/renders/stride-v8.mp4
node src/cli.mjs frames --plan scratch/locomotion.json --sequence wing --out scratch/frames/flight
node src/cli.mjs frames --plan scratch/locomotion.json --sequence plate --out scratch/frames/print
node src/cli.mjs matchcut --plan scratch/locomotion.json --preview --out scratch/renders/in-motion.mp4
node src/cli.mjs matchcut --plan scratch/locomotion.json --out scratch/renders/in-motion.mp4
```

## Launch ad

The default launch demo reads `videoDemo/renders/demo-plan.json`, the 11 gallop PNGs, the curated archive, Design fonts and `videoDemo/launch/Cumulus-clouds.jpg`. The full export uses `put me in a box.mp3` from the user's Downloads folder and `videoEssentials/videoSfx/effects/click.mp3` from Design. Pass `--music "path/to/put me in a box.mp3"` if it moves. All edits have distinct outputs.

```bash
node src/cli.mjs launch-demo --preview
node src/cli.mjs launch-demo
```

The approved file is `../picassoDesign/videoDemo/renders/picasso-launch-v8.mp4`. That master is over 25 MiB, so it stays in the local Design library. The CDN can serve the preview, sheet, and films under 25 MiB. The full command writes `picasso-launch-v8-replay.mp4` (1440 frames, 1920 x 1080, 60 fps), a `.sheet.jpg` proof, stereo mix and source credits under `scratch/renders`. Override with `--out` for another name. Never replace the approved file. Check the music, click and archive rights before publication.

[V8](examples/launch_master.py) keeps the stride on a level track as the painting becomes a registered ASCII print. The panel reveals behind the tail. The second submit button is the first solar disk, sampled from the same source as the montage. The wordmark and its lunar period finish in white on black. [The stereo mix](examples/launch_mix.py) narrows and filters the track during each prompt, opens it on the exact press frame and dips under quiet camera sweeps. The picture and music use 34 beats at 85 BPM starting at beat 10 of the original recording.

`--v7` replays [V7](examples/launch_night.py), which opens from black into dark halftone clouds. The same five-frame horse exposures continue across the painting, the night sky and the second prompt. The montage uses the lens, clock and planets in place of the horse wheel and bare pupils. The moon becomes the period on black. The final camera move targets a solid stroke of the wordmark and holds white while the stereo mix fades to silence.

`--v6` replays [V6](examples/launch_final.py), the light two-prompt cut. In both V6 and V7 the first bass entrance at picture beat 6 reveals the source frames. After the paintings, the same prompt shows six images for a shape match. The second submit button becomes the sun at the head of the montage. The mix starts at beat 10 of the recording and runs for 34 beats at 85 BPM, without typing or hoof effects.

V5 through V8 use a halftone adaptation of [Cumulus clouds](https://commons.wikimedia.org/wiki/File:Cumulus_clouds.jpg) by T.Voekler ([CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)). `--v5` replays [V5](examples/launch_olive.py), starting at beat 6 with the Earth and circular print collection. That version also needs `Full-Disk-of-Saturn.jpg`.

`--v4` replays [V4](examples/launch_film.py), which opens directly on a registered stride. [Hoof patches](examples/launch_stride.py) are hand-traced on this specific 420 x 320 cycle, in memory. The montage samples full-resolution originals using the plan's landmarks, with optical rim adjustments for this crop. The same moon turns into the period of `picassoVideo.` before `Coming Soon`. [Sound design](examples/launch_dub.py) uses the picture's five-frame holds to place hoof contacts. The film begins on beat 4 of the story clock; subtract 4 before converting beats to elapsed time.

[V3](examples/launch_studio.py) uses one 115 BPM clock for the camera, the proof and [the mix](examples/launch_score.py). Beat 16 opens the source plate, 30 takes the card full screen, 34 starts the matched disks and 42 lands the moon on the period. The camera runs at the export rate while the horse advances through discrete exposures. For another product, author a separate story with measured inputs and its own output path. [The renderer](src/launch.py) provides compositing, type, previews and encoding.

The earlier versions require `demo-matchcut.mp4`. `--v3` replays `picasso-launch-v3`. V1 and V2 use `in-motion.mp4` too. `--v1` replays `picasso-launch`, and `--v2` replays `picasso-launch-v2` at 30 fps.

[The second cut](examples/launch_remix.py) reuses the prompt and shape matches. Its [effects](examples/launch_fx.py) adapt the text-intro, elastic-carousel, keyboard-key, share-widget, SVG animated icons and path sampling studies to frame numbers. The original movies are never used as time sources for the effects.

V2 only: the reaction videos `question-mark-what.mp4` and `cat-meme.mp4` are from `videoEssentials/memes`, a development library. Check rights or substitute cleared footage and sprites (`videoEssentials/videoFx/pixelParticles`, JE1 explosion 0-15 and smoke 1-7) before publishing. Include the archive attributions and the Phosphor icon license for `stack`, `scissors`, `film-strip`, `check`, and `arrow-elbow-down-left` from `icons/phosphor-thin`.

## Release checks

```bash
node src/cli.mjs verify ../picassoDesign/videoDemo/renders/picasso-launch-v8.mp4 --size 1920x1080 --fps 60 --frames 1440 --require-audio
```

Use `python3` instead of `py -3` on macOS/Linux. Local reference comparisons skip when their assets are missing. `verify` decodes the file, checks frame count and timing, and reports peak and integrated loudness. It supports one video and up to one audio stream. Inspect the actual transitions, spelling and rights separately. External archive availability and media licenses are not guaranteed.

## Layout

- `src/` match cut, cutout, archive, ingest, render
- `skills/picasso-video/` agent skill
- `scratch/` generated frames and films. Shared demo media lives in picassoDesign/videoDemo.

Do not write renders back into picassoDesign.

<p align="right">
  <img src="https://github.com/Picassoify/.github/blob/main/ip.png?raw=true" alt="Picassoify Mark" width="36" />
</p>
