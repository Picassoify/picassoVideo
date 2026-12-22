# A portable edit

Create a project under `scratch/` with `edit.json` and a `media/` directory. These names and measurements illustrate a vertical cut from a dial to a lens. Replace them with actual measurements. `root` is relative to the plan. Image files, mattes and audio are relative to that root. Omit `audio` entirely for an intentional silent track.

```json
{
  "root": "media",
  "fps": 30,
  "canvas": [1080, 1920],
  "assets": {
    "dial": {"file":"dial.jpg","width":1000,"mark":[480,360,525],"mask":"circle"},
    "lens": {"file":"lens.png","width":1000,"mark":[530,455,712],"mask":"circle"}
  },
  "shots": [
    {"frames":45,"background":[10,12,14],"layers":[
      {"asset":"dial","lock":"rim","to":[0.5,0.5,0.24],"end":[0.5,0.5,0.46]}
    ]},
    {"frames":45,"background":[10,12,14],"layers":[
      {"asset":"lens","lock":"rim","to":[0.5,0.5,0.46],"end":[0.5,0.5,0.32]}
    ]}
  ],
  "audio": {
    "music":{"file":"bed.wav","start":2,"gain":0.65,"fadeIn":0.12,"fadeOut":0.5},
    "focus":[[5,45]],
    "effects":[{"file":"shutter.wav","frame":45,"gain":0.14,"duckDb":1.5}]
  }
}
```

```bash
node src/cli.mjs board --images scratch/project/media --out scratch/project/board
node src/cli.mjs marks --plan scratch/project/edit.json --out scratch/project/marks
node src/cli.mjs stills --plan scratch/project/edit.json --out scratch/project/stills
node src/cli.mjs check --plan scratch/project/edit.json --out scratch/project/check
node src/cli.mjs matchcut --plan scratch/project/edit.json --preview --out scratch/project/cut.mp4 --work scratch/project/proofs
node src/cli.mjs matchcut --plan scratch/project/edit.json --out scratch/project/cut.mp4 --work scratch/project/export
node src/cli.mjs verify scratch/project/cut.mp4 --size 1080x1920 --fps 30 --frames 90 --require-audio
```

## Picture

- `canvas` is the full output `[width,height]`, both even, 16 to 8192. Choose by delivery spec and available memory. Preview uses the same scene coordinates at up to 720 px on the longer side. Thumbnails are fitted, never stretched. Review the actual encoded file at delivery size.
- Without `canvas`, the legacy layout is a square of `size` (default 1080) with a 16:9 picture band and title, subtitle and credit. Never combine mount fields with `canvas`. A sequence's own `canvas` is only for its PNG/WebP export.
- Use 1 to 120 integer fps. Count frames from zero. A shot with 45 frames displays 0 to 44. The next starts at 45. A one-frame insert uses `to`, not `end`. For a moving subject, use [the motion controls](frames.md) rather than freezing the center across a traveling cut. A film of identical `to` holds is a still-screenshot chain; give shots an `end` pose or a sequence.
- Each shot starts over `background` (three RGB bytes, default black). Paint `layers` in order. Inspect first and last frames, rotation and negative space. Full-frame photography may need new crops for portrait. A radius is **half** the authored span. At 1080x1920 a centered disk occupies the full width at `span=0.5625`. A locked circular rim that leaves the canvas stops the render.
- `"loop": true` checks the last shot against the first. Use it for endless playback. Keep the opening and closing poses identical.
- Open `marks` proofs before preview. The green circle is the authored mark, the blue rectangle is the crop, the yellow circle is an independent mask.

## Sound

- `music.start`, `fadeIn` and `fadeOut` are seconds. The supplied bed must cover the whole edit after `start`. `gain` is linear. Avoid relying on peak protection to set the balance. Use either `audio.music` or the old 28-second `score:"archive"`. Do not use that demo score for arbitrary durations.
- For a loop, set `"loop": true` on the music and omit fades. `loopFade` defaults to 0.12 seconds and needs that extra source after the edit. A hard cut from the last sample back to the first will click.
- `focus` entries are `[firstFrame,releaseFrame]`. A narrower, filtered parallel signal enters over at most 450 ms and restores the dry music over 340 ms after release. This fits a perspective change, not a default treatment for every shot. It requires `audio.music`.
- `effects` are short local sounds. Trim each to its intended accent before use. The mixer reads up to the shorter of 30 seconds and film length plus one second. It aligns the strongest sample to `frame`, with `gain` as the desired peak (default 0.15). `duckDb` lowers the bed briefly by 0 to 24 dB; overlapping dips use the strongest, not their sum. Effects outside the edit are trimmed. The bed fades do not fade separate effects.
- A noninitial shot can request the Design click with `click:0.1`. Omitting `click` is silent. Avoid doubling an authored effect. The full mix is in memory, so segment long programs and master them separately. Use `concat` only for streams already matching in codec, dimensions, rate, channel layout and time base.

## Handoff

Keep the source measurements, editable JSON, media provenance and delivery report. The export stages a movie, fully decodes it, and only publishes it on success. A preview is a picture proof, not an audio render. `verify` checks the encoded streams and drift; `--require-audio` checks for a stream, not audible content. Null peak and loudness indicate silence. Confirm rights and listen before distributing.
