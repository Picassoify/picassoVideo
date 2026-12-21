import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { resolveDesign, scratchDir, videoRoot } from "./paths.mjs";
import { extractSheet, probeVideo } from "./render.mjs";

const NOTES = {
  "match-cut-reel": {
    kind: "match-cut",
    title: "Finished archive match-cut reel",
    summary:
      "Square film. Title card, then rapid cuts between public-archive images whose circular subjects stay locked in the center: eye, sun, plate, clock, moon, rose window, dome, Girl with a Pearl Earring.",
    steal: [
      "Keep one anchor shape in the same place and scale",
      "Cut on the subject, not on a transition effect",
      "Use public archive stills",
    ],
    reject: ["Random collage", "Unaligned subjects", "Decorative transitions between stills"],
  },
  "match-cut-workflow-eyes": {
    kind: "match-cut-workflow",
    title: "Match-cut workflow: eyes to circles",
    summary:
      "Screen recording of an agent finding archive images. Starts on Girl with a Pearl Earring, then cat eyes, butterfly markings, eclipse. Later sequence uses sun, pizza, plate, Muybridge horse, Hokusai wave, moon.",
    steal: ["Search by subject", "Inspect candidates side by side", "Push in on the shared marking"],
    reject: ["Using the chat UI as the film", "Leaving subjects unaligned"],
  },
  "match-cut-workflow-search": {
    kind: "match-cut-workflow",
    title: "Match-cut workflow: archive search",
    summary:
      "Agent searches public archives for clocks, horses, plates, and circular motifs, then checks whether the subject can sit on the same center.",
    steal: ["Query the archive with the subject name", "Reject images where the subject is tiny or off-center"],
    reject: ["Downloading a pile of images with no alignment check"],
  },
  "match-cut-workflow-pearl": {
    kind: "match-cut-workflow",
    title: "Match-cut workflow: pearl portrait chain",
    summary:
      "Longer pass through the same method: portrait, iris, citrus slice, sun, moon, archive search, then back to the portrait.",
    steal: ["A chain can change subject family if the shape still matches", "Return to the opening image to close the loop"],
    reject: ["Holding one still too long", "Letting the subject drift"],
  },
  "benkaluza-matchcut": {
    kind: "match-cut",
    title: "Ben Kaluza archive match cut",
    source: "https://www.instagram.com/reel/Dg-kbK-tfoJ/",
    summary:
      "The linked reference reel. Same language as match-cut-reel: public archive stills, circular anchors, fast cuts, title and archive credit.",
    steal: ["Public archive sources", "Locked center", "Short holds"],
    reject: ["Copying the exact image sequence"],
  },
  "shipper-claude-gtm": {
    kind: "launch",
    title: "Shipper Claude for GTM launch",
    source: "https://x.com/shipper_now/status/2118284136456847380",
    summary:
      "23 second landscape launch. Soft type intro, product UI, map, chat, confetti, one offer. Clean, fast, store-ready.",
    steal: ["One idea per beat", "Real product UI", "Short kinetic type", "Light field"],
    reject: ["Fake dashboards", "Long logo holds", "Random 3D"],
  },
  "shipper-launch-short": {
    kind: "launch",
    title: "Shipper short launch",
    summary:
      "Same launch language as the GTM film: introducing line, product surfaces, map, chat, giveaway beat.",
    steal: ["Type then product", "UI as proof"],
    reject: ["Decoration without a product beat"],
  },
  "muse-launch": {
    kind: "launch",
    title: "Muse product launch",
    summary:
      "Longer product film. Soft white field, large type, real chat and calendar UI, phone mock, one claim at a time.",
    steal: ["Readable type", "Real interface", "Quiet backgrounds"],
    reject: ["Crowded frames", "Hype copy"],
  },
  "grok-bot-launch": {
    kind: "launch",
    title: "Grok Bot product launch",
    summary:
      "Product film with real UI, chat, research cards, and people using the product. Mix of interface and live footage.",
    steal: ["Show the product doing the job", "Cut from UI to the person using it"],
    reject: ["Stock montage with no product"],
  },
  "motto-player": {
    kind: "player",
    title: "Motto player capture",
    summary:
      "Dark player UI with a square artwork and transport controls. Useful as a media-player reference, not as a launch film.",
    steal: ["Artwork stays the subject", "Controls stay quiet"],
    reject: ["Using this dark player chrome as the default Picasso look"],
  },
};

function extractFrames(source, cwd) {
  // Pass only the sequence pattern to image2. A reference name can contain "%".
  const result = spawnSync("ffmpeg", [
    "-v", "error", "-nostdin", "-xerror", "-abort_on", "empty_output",
    "-i", source, "-map", "0:V:0", "-vf", "setpts=PTS-STARTPTS,fps=1:eof_action=pass",
    "%03d.jpg",
  ], { cwd, encoding: "utf8" });
  if (result.status !== 0) {
    throw new Error(`FFmpeg failed on ${source}: ${result.error || result.stderr || result.stdout}`);
  }
}

function slug(name) {
  const id = name.replace(/\.[^.]+$/, "");
  if (!id || id === "." || id === "..") throw new Error(`Invalid reference name: ${name}`);
  return id;
}

export function ingestInspiration() {
  const root = path.join(resolveDesign(), "videoInspiration");
  // Only top-level regular files. Never follow links or descend into discouragement.
  const videos = fs.readdirSync(root, { withFileTypes: true })
    .filter((entry) => entry.isFile() && /\.mp4$/i.test(entry.name))
    .map((entry) => entry.name).sort();
  const refs = scratchDir("videoInspiration", "refs");
  const index = [];

  for (const name of videos) {
    const id = slug(name);
    const source = path.join(root, name);
    const dir = path.join(refs, id);
    const relative = path.relative(videoRoot, dir).split(path.sep).join("/");
    const video = probeVideo(source);
    extractSheet(source, path.join(dir, "sheet.jpg"), { rows: 5, width: 240, duration: video.duration });
    const staged = fs.mkdtempSync(path.join(dir, ".frames-"));
    try {
      extractFrames(source, staged);
      // A shorter replacement clip must not inherit stills from an older run.
      const frames = path.join(dir, "frames");
      fs.rmSync(frames, { recursive: true, force: true });
      fs.renameSync(staged, frames);
    } finally {
      fs.rmSync(staged, { recursive: true, force: true });
    }
    const note = Object.hasOwn(NOTES, id) ? NOTES[id] : {
      kind: "reference",
      title: id,
      summary: "Unannotated reference video.",
      steal: [],
      reject: [],
    };
    const meta = {
      id,
      file: name,
      source: note.source || "local library",
      duration: video.duration,
      width: video.width || null,
      height: video.height || null,
      fps: video.r_frame_rate || null,
      sheet: `${relative}/sheet.jpg`,
      frames: `${relative}/frames`,
      notes: `${relative}/notes.md`,
      ...note,
    };
    fs.writeFileSync(path.join(dir, "meta.json"), JSON.stringify(meta, null, 2));
    fs.writeFileSync(
      path.join(dir, "notes.md"),
      [
        `# ${note.title}`,
        "",
        note.summary,
        "",
        `Source: ${meta.source}`,
        `Duration: ${meta.duration.toFixed(2)}s`,
        `Frame: ${meta.width}x${meta.height}`,
        "",
        "## Steal",
        ...note.steal.map((line) => `- ${line}`),
        "",
        "## Reject",
        ...note.reject.map((line) => `- ${line}`),
        "",
        "Open `sheet.jpg` first. Open individual frames only when a cut or type beat needs a closer look.",
        "",
      ].join("\n")
    );
    index.push(meta);
  }

  fs.writeFileSync(path.join(path.dirname(refs), "index.json"), JSON.stringify(index, null, 2));
  return index;
}
