<p align="center">
  <img src="assets/ip-wordmark.svg" alt="Picasso" width="320">
</p>

<p align="center">
  <img src="https://github.com/Picassoify/.github/blob/main/picasso.gif?raw=true" alt="Picassoify" />
</p>

Open-source, model-directed video tools. Design search can use the public CDN. Match cuts, capture, site use, footage fit, and HTML staging run on this machine.

```bash
git clone https://github.com/Picassoify/projectPicasso.git
node projectPicasso setup
git clone https://github.com/Picassoify/picassoVideo.git
```

Start at [projectPicasso](https://github.com/Picassoify/projectPicasso). A company ad is a new film. Read [skills/picasso-video/SKILL.md](skills/picasso-video/SKILL.md) and [production.md](skills/picasso-video/production.md), then run the commands below from this folder.

The model inspects the inputs and directs the edit. picassoVideo runs the plan, renders proofs, mixes sound and verifies the delivery. There is no inference service or required model API key.

**V8 is the approved quality reference.** The [production guide](skills/picasso-video/production.md) translates it into checks that apply to new styles. The UI, palette, horse and score belong to that ad only. The [skill](skills/picasso-video/SKILL.md) is the operating guide for agents.

## Setup

Use Node 18+, Python 3.10+ and a modern FFmpeg/ffprobe build with libx264, AAC, drawtext and the audio meters. Run `py -3 -m pip install -r requirements.txt` on Windows or `python3 -m pip install -r requirements.txt` elsewhere. Capture, use, and stage also need Playwright and Chromium: `py -3 -m pip install playwright` then `py -3 -m playwright install chromium`. Run `node src/cli.mjs doctor` for dependency checks and `node src/cli.mjs help` for the command list.

Keep `picassoDesign` beside this directory or point `PICASSO_DESIGN` at it. Full-bleed plans with local assets, boards, cutouts and verification do not need Design. A missing library appears in `doctor` because the complete toolkit needs it. Demo stills, plates, poses and approved films live in `picassoDesign/videoDemo`. `scratch/` is output only.

## Direct a new film

Run `node src/cli.mjs direct --format narrative` for a question, the take to look for and a viewer test. Choose a route from the [field guide](skills/picasso-video/field-guide.md). The [editor's guide](skills/picasso-video/direction.md) includes the paper edit, casting and source decisions, review passes and verification limits.

```sh
node src/cli.mjs direct --brief skills/picasso-video/ferry.direction.json --plan skills/picasso-video/ferry.json
```

The example is an invented paper edit. Three rights notes are expected. Use --strict to reject advisory notes in a release check. A sibling file named edit.direction.json binds to edit.json. A malformed binding stops check, warm and matchcut. Existing plans with no sibling retain the old render path. Read the [research and validation notes](skills/picasso-video/evidence.md) for the limits of each check.

## Fast playback and shared effects

Run `node src/cli.mjs doctor --job proxy` then `node src/cli.mjs proxy --film scratch/job/master.mp4`. The receipt prices a single decoded frame. Review receipts price the first contact sheet and include asset IDs. Only the host can report actual usage, so `tokensSpent` stays null. The verified timing copy keeps frame cadence and copies AAC audio. It caps the long edge at 768 pixels by default. Change `--edge` for other review sizes. Identical content and settings reuse the checked file under `scratch/proxies`. Keep the original for release checks.

Search `node src/cli.mjs library click --kind sfx --limit 2`. Audition the result and put `design:` followed by the full ID in an `audio.effects` file field. Existing project-relative paths still work. The library stays in Design. The [Video skill](https://github.com/Picassoify/picassoTaste/tree/main/skills/picasso-video) lives in Taste.

## Revisions and project history

```sh
node src/cli.mjs start --plan scratch/job/edit.json
node src/cli.mjs revision --before scratch/job/first.mp4 --after scratch/job/second.mp4 --hold 120:180 --same-audio
node src/cli.mjs survey --root scratch
```

Use `start --plan` for the active project’s notes and motion checks. Ordinary commands no longer refresh unrelated jobs. Bare `start` explicitly refreshes all registered projects. Survey reads plan structure and local filenames without running scripts or opening private briefs. Its feature counts include revisions and are useful for finding repeated work.

Revision checks compare the same frame range in two constant-rate exports. The second frame number is exclusive. Repeat `--hold` for other locked sections. The tool reports changes on a small proxy, the worst frame and a possible timing shift within two frames. A null offset means the motion was inconclusive. Inspect fine text and masks in the full-size delivery. Add `--same-audio` only for an unchanged encoded audio track.

## New projects

Start with the [portable example](skills/picasso-video/plans.md). Choose top-level `canvas` for landscape, vertical, square or custom full-bleed frames. Leave it out only for the square archive card. Use `audio.music`, `audio.effects` and optional `audio.focus` for a supplied score, timed accents and perspective changes. Every full `matchcut` export is staged and decoded before the movie is replaced. Use distinct output names and a project-specific `--work` directory for proofs.

`library` searches the Design catalog by mechanism. UI and SVG are separate filters. Read the actual local files listed in `sources`. `ingest` reads top-level MP4s only and writes derived material to `scratch/videoInspiration/index.json` and `scratch/videoInspiration/refs/<id>/`. It leaves Design untouched and excludes `videoInspiration/discouragement`. That folder is for diagnosis only.

### Edit footage with voice and music

The [video and dialogue example](skills/picasso-video/plans.md#video-and-dialogue) uses a moving source, an excerpt from a recording and music. Add `"video":{"start":12.5}` to a measured asset to take picture from that source time. Set the film placement of each speech excerpt with `audio.voice`. The music dips under speech and recovers during longer pauses. No extra packages or online services are needed.

For a speaker on camera, set `"syncVoice":true` inside the asset's `video` object. Run `check` to compare the original camera sound with the voice cues throughout that shot. This can catch a different take or a pause cut from only one track. The option is off by default and uses the existing local audio tools.

## Commands

```bash
node src/cli.mjs root
node src/cli.mjs library "elastic carousel" --kind ui --limit 3
node src/cli.mjs library "walk cycle" --kind svg --limit 3
node src/cli.mjs library "click" --kind sfx --limit 3
node src/cli.mjs sheet ../picassoDesign/videoInspiration/benkaluza-matchcut.mp4 --out scratch/reference.jpg
node src/cli.mjs capture --url http://localhost:5173 --out scratch/capture --mobile
node src/cli.mjs use --session examples/use/session.json --out scratch/renders/use.mp4
node src/cli.mjs cut --film scratch/source.mp4 --start 1.2 --end 4.0 --out scratch/cut.mp4
node src/cli.mjs fit --film scratch/cut.mp4 --size 1280x720 --out scratch/fit.mp4
node src/cli.mjs stage --html examples/stage/film.html --out scratch/renders/stage.mp4 --captions examples/stage/captions.json
node src/cli.mjs stage --html examples/stage/data.html --out scratch/renders/data.mp4
node src/cli.mjs archive search "rose window cathedral"
node src/cli.mjs archive fetch "full moon"
node src/cli.mjs board --images scratch/archive --out scratch/board
node src/cli.mjs marks --plan scratch/edit.json --out scratch/marks
node src/cli.mjs stills --plan scratch/edit.json --out scratch/stills
node src/cli.mjs check --plan scratch/edit.json --out scratch/check
node src/cli.mjs matchcut --plan scratch/edit.json --preview --out scratch/renders/matchcut.mp4
node src/cli.mjs matchcut --plan scratch/edit.json --out scratch/renders/matchcut.mp4
node src/cli.mjs check --plan scratch/edit.json --film scratch/renders/matchcut.mp4 --out scratch/delivery --strict
node src/cli.mjs verify scratch/renders/matchcut.mp4
node src/cli.mjs cutout --plan scratch/edit.json --asset pose1 --out scratch/cutouts/pose1.png
node src/cli.mjs frames --plan scratch/edit.json --sequence stride --out scratch/frames/stride
```

`board --images` replaces the old automatic image-list workflow. Open the numbered boards and grids, then write `scratch/edit.json` using the [plan example](skills/picasso-video/SKILL.md). Run `marks` and open every authored circle before preview. Name the same `lock` on both sides of a fixed handoff to reject accidental changes of center or span. Set `"loop": true` when the film must return to its first frame. Inspect delivery-size `stills`, then `cuts-*.jpg` and `motion-*.jpg` in the `--work` folder. Each cut row shows the last outgoing frame, an overlay for checking registration, and the first incoming frame. Correct the plan and repeat.

`node src/cli.mjs demo` rebuilds the 28-second archive edit from `picassoDesign/videoDemo/curated-archive`. It writes an editable `scratch/renders/demo-plan.json`, movie, credits, sheet and, when the reference is present, a synchronized comparison. Edit a copy of the plan and run `matchcut --plan` to keep changes. `demo` regenerates its own plan.

### Keep a move going across cuts

Give consecutive layers the same `"move":"push"` and define its first and last targets once in [`moves`](skills/picasso-video/plans.md#continuous-motion). The camera advances one frame through each cut. Use `clock:"timeline"` on a sequence to keep the drawing cycle going too. Stills, individual frame requests and the encoder share that clock.

Open `encoded-cuts-*.jpg` in the delivery folder to inspect both sides of each cut and the return to the opening. `check --film` compares each shot's first, middle and last frames with the plan. The report includes frame numbers and local differences. `--strict` fails on warnings as well as errors.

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

The regression tests use generated plates and run without Design or network access.

```bash
py -3 -m unittest discover -s tests -v
node src/cli.mjs verify ../picassoDesign/videoDemo/renders/picasso-launch-v8.mp4 --size 1920x1080 --fps 60 --frames 1440 --require-audio
```

Use `python3` instead of `py -3` on macOS/Linux. The reference comparison requires the local film. `verify` decodes the file, checks frame count and timing, and reports sample peak in dBFS, true peak in dBTP and integrated loudness in LUFS. It supports one video and up to one audio stream. Inspect the actual transitions, spelling and rights separately. External archive availability and media licenses are not guaranteed.

## Layout

- `src/` match cut, cutout, archive, ingest, render
- `skills/picasso-video/` agent skill
- `scratch/` generated frames and films. Shared demo media lives in picassoDesign/videoDemo.

Do not write renders back into picassoDesign.

<p align="right">
  <img src="https://github.com/Picassoify/.github/blob/main/ip.png?raw=true" alt="Picassoify Mark" width="36" />
</p>
