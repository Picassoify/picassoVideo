#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { downloadResult, searchCommons } from "./archive.mjs";
import { ingestInspiration } from "./ingest.mjs";
import { doctor, library } from "./library.mjs";
import { demoRoot, resolveDesign, scratchDir, videoRoot } from "./paths.mjs";
import { concatVideos, extractSheet, python, pythonStatus, renderMatchcut, renderTitle } from "./render.mjs";

function print(data) {
  process.stdout.write(`${JSON.stringify(data, null, 2)}\n`);
}

function arg(flag, fallback = null) {
  const i = process.argv.indexOf(flag);
  if (i === -1) return fallback;
  const value = process.argv[i + 1];
  if (!value || value.startsWith("--")) throw new Error(`${flag} needs a value`);
  return value;
}

function argsAfter(flag) {
  const i = process.argv.indexOf(flag);
  if (i === -1) return [];
  const out = [];
  for (let n = i + 1; n < process.argv.length; n++) {
    if (process.argv[n].startsWith("--")) break;
    out.push(process.argv[n]);
  }
  return out;
}

const cmd = process.argv[2] || "help";
const flags = {
  direct: ["format","brief","plan","strict"], start: ["plan"], root: [], doctor: ["job"], ingest: [], library: ["kind","limit"], archive: ["limit"],
  board: ["images","out","width"], marks: ["plan","out"], stills: ["plan","out","preview","at"],
  check: ["plan","out","strict","film"], matchcut: ["plan","out","preview","work"],
  cutout: ["plan","asset","out"], frames: ["plan","sequence","out"],
  title: ["text","out"], concat: ["files","out"], sheet: ["out"],
  demo: ["preview"], "launch-demo": ["preview","music","out",...Array.from({length:8},(_,i)=>`v${i+1}`)],
  capture: ["url","html","out","size","mobile"], stage: ["html","out","captions","audio","fps","frames","size"],
  cut: ["film","start","end","out"], fit: ["film","out","crop","size","speed"], use: ["session","out"]
};

function terms(start) {
  return process.argv.slice(start)
    .filter((x,i,arr) => !x.startsWith("--") && !["--kind","--limit"].includes(arr[i-1]))
    .join(" ").trim();
}

process.on("uncaughtException", error => {
  console.error(`picassoVideo: ${error.message}`);
  process.exitCode = 1;
});

if (Object.hasOwn(flags,cmd)) {
  for (const flag of process.argv.slice(3).filter(s => s.startsWith("--"))) {
    if (!flags[cmd].includes(flag.slice(2))) throw new Error(`Unknown flag for ${cmd}: ${flag}`);
    if (process.argv.indexOf(flag) !== process.argv.lastIndexOf(flag)) throw new Error(`Repeated flag: ${flag}`);
  }
  if (cmd === "start" && process.argv.length !== (arg("--plan") ? 5 : 3)) {
    throw new Error("Usage: start [--plan PLAN]");
  }
  const out = arg("--out");
  const formats = {title:[".mp4"],concat:[".mp4"],cutout:[".png"],sheet:[".png",".jpg",".jpeg"],"launch-demo":[".mp4"],matchcut:[".mp4"],stage:[".mp4"],cut:[".mp4"],fit:[".mp4"],use:[".mp4"]};
  if (out && formats[cmd] && !formats[cmd].includes(path.extname(out).toLowerCase())) {
    throw new Error(`Expected --out with ${formats[cmd].join(" or ")} extension`);
  }
  const masters = [
    path.join(videoRoot,"scratch","renders","picasso-launch-v8.mp4"),
    path.join(videoRoot,"..","picassoDesign","videoDemo","renders","picasso-launch-v8.mp4"),
  ];
  if (process.env.PICASSO_DESIGN) {
    masters.push(path.join(process.env.PICASSO_DESIGN,"videoDemo","renders","picasso-launch-v8.mp4"));
  }
  if (out && masters.some((master) => fs.existsSync(master) && path.resolve(out).toLowerCase() === path.resolve(master).toLowerCase())) {
    throw new Error("V8 is the approved master. Export to a new --out path.");
  }
}

// Refresh is explicit. Lookup, validation and render must never walk unrelated projects.
if (["direct","revision","survey","proxy","capture","stage","cut","fit","use"].includes(cmd)) {
  const report = pythonStatus(cmd === "direct" ? "direction.py" : cmd + ".py", process.argv.slice(3));
  if (report.stdout) print(JSON.parse(report.stdout));
  if (report.status !== 0) {
    if (report.stderr) console.error(report.stderr.trim());
    process.exitCode = 1;
  }
} else if (cmd === "start") {
  const plan = arg("--plan");
  const brief = JSON.parse(python("memory.py", plan ? [path.resolve(plan)] : []));
  print(brief);
  if (brief.ok === false) process.exitCode = 1;
} else if (["warm","status","review","play"].includes(cmd)) {
  print(JSON.parse(python("session.py",process.argv.slice(2))));
} else if (cmd === "root") {
  print({ video: videoRoot, design: resolveDesign() });
} else if (cmd === "doctor") {
  const report = doctor(arg("--job"));
  print(report);
  if (!report.ok) process.exitCode = 1;
} else if (cmd === "verify") {
  print(JSON.parse(python("verify.py",process.argv.slice(3))));
} else if (cmd === "library") {
  const query = terms(3), kind = arg("--kind"), limit = Number(arg("--limit",6));
  if (!query || !Number.isInteger(limit) || limit<1 || limit>30) throw new Error("Supply a query and --limit 1..30");
  if (kind==="spec") {
    const home=path.dirname(videoRoot);
    const roots=process.env.PICASSO_TASTE ? [path.resolve(process.env.PICASSO_TASTE)] :
      ["picassoTaste","projectPicasso",".cursor",".agents"].map(d=>path.join(home,d));
    const script=roots.map(d=>path.join(d,"skills","picasso-taste","scripts","specs.mjs")).find(f=>fs.existsSync(f));
    if (!script) throw new Error("Run node projectPicasso spec <platform> or set PICASSO_TASTE to the Taste repo.");
    const {specSearch}=await import(pathToFileURL(script).href);
    print(specSearch(query,limit));
    process.exit(0);
  }
  const root = resolveDesign();
  const shared = path.join(root,"scripts","catalog.mjs");
  if (fs.existsSync(shared)) {
    const { openCatalog } = await import(pathToFileURL(shared).href);
    const found = openCatalog(root)(query,kind,limit);
    print(found);
  } else {
    // Older standalone Design checkouts only provide the raw asset list.
    print(library(query,kind,limit,root));
  }
} else if (cmd === "ingest") {
  print({ refs: ingestInspiration() });
} else if (cmd === "archive") {
  const sub = process.argv[3];
  const query = terms(4);
  const limit = Number(arg("--limit",sub === "search" ? 8 : 6));
  if (!query || !Number.isInteger(limit) || limit < 1 || limit > 50) {
    throw new Error("usage: archive search|fetch <query> [--limit 1..50]");
  }
  if (sub === "search") {
    print({ query, results: await searchCommons(query, limit) });
  } else if (sub === "fetch") {
    const results = await searchCommons(query, limit);
    const saved = [];
    for (const item of results) saved.push(await downloadResult(item));
    print({ query, saved });
  } else {
    throw new Error("usage: archive search|fetch <query>");
  }
} else if (cmd === "board") {
  const images = argsAfter("--images");
  if (!images.length) throw new Error("usage: board --images folder-or-stills --out scratch/board");
  print(JSON.parse(python("board.py", [...images, "--width",arg("--width","1000"),"--out", arg("--out", scratchDir("board"))])));
} else if (cmd === "marks" || cmd === "stills") {
  const plan = arg("--plan");
  if (!plan) throw new Error(`usage: ${cmd} --plan scratch/edit.json --out scratch/${cmd}\nFix: pass the authored edit.json`);
  const out = arg("--out", path.join(path.dirname(path.resolve(plan)), cmd));
  const extra = [];
  if (cmd === "stills" && process.argv.includes("--preview")) extra.push("--preview");
  if (cmd === "stills" && arg("--at")) extra.push("--at", arg("--at"));
  print(JSON.parse(python(`${cmd}.py`, ["--plan", plan, "--out", out, ...extra])));
} else if (cmd === "check") {
  const plan = arg("--plan");
  if (!plan) throw new Error("usage: check --plan scratch/edit.json [--out scratch/check] [--film film.mp4] [--strict]\nFix: validate the plan before encoding");
  const out = arg("--out", path.join(path.dirname(path.resolve(plan)), "check"));
  const extra = [];
  if (process.argv.includes("--strict")) extra.push("--strict");
  if (arg("--film")) extra.push("--film", arg("--film"));
  const result = pythonStatus("check.py", ["--plan", plan, "--out", out, ...extra]);
  if (result.stdout) process.stdout.write(result.stdout.endsWith("\n") ? result.stdout : `${result.stdout}\n`);
  if (result.status !== 0) {
    if (result.stderr) console.error(result.stderr.trim());
    process.exitCode = 1;
  }
} else if (cmd === "matchcut") {
  const plan = arg("--plan");
  const out = arg("--out", path.join(scratchDir("renders"), "matchcut.mp4"));
  if (!plan || process.argv.includes("--images")) {
    throw new Error("Use board --images ... to inspect stills, then matchcut --plan scratch/edit.json. Each shot needs an authored landmark.");
  }
  print(renderMatchcut({ plan, out, work:arg("--work"), preview: process.argv.includes("--preview") }));
} else if (cmd === "cutout" || cmd === "frames") {
  const plan = arg("--plan");
  const frames = cmd === "frames";
  const selector = frames ? "--sequence" : "--asset";
  const name = arg(selector);
  const folder = (name || "cycle").replace(/[^a-z0-9_-]+/gi,"-");
  const out = arg("--out", frames ? path.join(scratchDir("frames"),folder) : path.join(scratchDir("cutouts"), "cutout.png"));
  const image = process.argv[3];
  if (plan && name) {
    print(JSON.parse(python("cutout.py", ["--plan", plan, selector, name, "--out", out])));
  } else if (!frames && !plan && !name && image && !image.startsWith("--")) {
    print(JSON.parse(python("cutout.py", [image, "--out", out])));
  } else {
    throw new Error(`usage: ${cmd} --plan scratch/edit.json ${selector} name --out ${frames ? "scratch/frames/name" : "scratch/cutouts/name.png"}`);
  }
} else if (cmd === "title") {
  const text = arg("--text", "Match cut");
  const out = arg("--out", path.join(scratchDir("renders"), "title.mp4"));
  print(renderTitle({ text, out }));
} else if (cmd === "concat") {
  const files = argsAfter("--files");
  if (!files.length) throw new Error("usage: concat --files one.mp4 two.mp4 --out joined.mp4");
  const out = arg("--out", path.join(scratchDir("renders"), "film.mp4"));
  print(concatVideos(files, out));
} else if (cmd === "sheet") {
  const video = process.argv[3];
  if (!video || video.startsWith("--")) throw new Error("usage: sheet <video> [--out sheet.jpg]");
  const out = arg("--out", path.join(scratchDir("sheets"), "sheet.jpg"));
  print(extractSheet(video, out));
} else if (cmd === "launch-demo") {
  const scriptNames = ["picasso_launch", "launch_remix", "launch_studio", "launch_film", "launch_olive", "launch_final", "launch_night", "launch_master"];
  if (process.argv.filter(a=>/^--v\d+$/.test(a)).length>1) throw new Error("Select just one launch version");
  const selected = scriptNames.findIndex((_, i) => process.argv.includes(`--v${i + 1}`));
  const version = selected < 0 ? scriptNames.length : selected + 1;
  const script = scriptNames[version - 1];
  if (version < 5 && arg("--music")) throw new Error("Custom music requires V5 or later");
  const name = `picasso-launch-v${version}-replay`;
  process.stdout.write(python(`../examples/${script}.py`, [
    "--design", resolveDesign(),
    "--out", arg("--out",path.join(scratchDir("renders"), `${name}.mp4`)),
    ...(version >= 5 && arg("--music") ? ["--music", arg("--music")] : []),
    ...(process.argv.includes("--preview") ? ["--preview"] : []),
  ]));
} else if (cmd === "demo") {
  const { demoPlanFor } = await import("./demo.mjs");
  const dir = scratchDir("renders");
  const plan = path.join(dir, "demo-plan.json");
  const out = path.join(dir, "demo-matchcut.mp4");
  const preview = process.argv.includes("--preview");
  fs.writeFileSync(plan, JSON.stringify(demoPlanFor(path.join(demoRoot(), "curated-archive")), null, 2));
  const result = renderMatchcut({ plan, out, preview });
  if (!preview) {
    result.sheet = path.join(dir, "demo-sheet.jpg");
    extractSheet(out, result.sheet);
    const reference = path.join(resolveDesign(), "videoInspiration", "benkaluza-matchcut.mp4");
    if (fs.existsSync(reference)) {
      result.compare = path.join(dir, "compare-sheet.jpg");
      python("compare.py", ["--reference", reference, "--render", out, "--out", result.compare]);
    }
  }
  print({ plan, ...result });
} else {
  if (!["help","--help","-h"].includes(cmd)) throw new Error(`Unknown command: ${cmd}. See: node src/cli.mjs help`);
  print({
    commands: [
      "root",
      "doctor [--job proxy|verify|revision|render]",
      "library <terms> [--kind ui|svg|sfx|video|video-asset|font|icon|texture|spec|knowledge|lut|inspiration] [--limit 6]",
      "proxy --film scratch/job/master.mp4 [--edge 768]",
      "verify film.mp4 [--fps 60] [--size 1920x1080] [--frames 1440] [--require-audio]",
      "ingest",
      "archive search <query>",
      "archive fetch <query>",
      "board --images folder-or-stills [--width 1000] --out scratch/board",
      "marks --plan scratch/edit.json --out scratch/marks",
      "stills --plan scratch/edit.json [--preview] [--at 0,65,66] --out scratch/stills",
      "check --plan scratch/edit.json [--out scratch/check] [--film film.mp4] [--strict]",
      "warm --project DIR --plan edit.json [--film cut.mp4] [--preset portrait|story|action] [--intent TEXT] [--feedback TEXT] [--preference TEXT] [--keep TEXT] [--avoid TEXT]",
      "direct --format NAME", "direct --brief FILE [--plan PLAN] [--strict]",
      "start [--plan PLAN]", "survey --root scratch", "revision --before V1.mp4 --after V2.mp4 --hold 120:180 [--same-audio]", "play --project DIR", "status --project DIR",
      "review --project DIR",
      "matchcut --plan scratch/edit.json [--preview] [--work proofs] --out scratch/renders/matchcut.mp4",
      "cutout --plan scratch/edit.json --asset subject --out scratch/cutouts/subject.png",
      "frames --plan scratch/edit.json --sequence walk --out scratch/frames/walk",
      "title --text \"Match cut\" --out title.mp4",
      "concat --files a.mp4 b.mp4 --out film.mp4",
      "sheet film.mp4 --out sheet.jpg",
      "capture --url https://example.com --out scratch/capture [--size 1920x1080] [--mobile]",
      "capture --html scratch/page.html --out scratch/capture",
      "use --session scratch/use.json --out scratch/renders/use.mp4",
      "cut --film scratch/source.mp4 --start 1.2 --end 4.0 --out scratch/cut.mp4",
      "fit --film scratch/cut.mp4 --crop 0,0,1280,720 --size 1280x720 --speed 1 --out scratch/fit.mp4",
      "stage --html scratch/film.html --out scratch/renders/film.mp4 [--captions scratch/captions.json] [--audio scratch/bed.wav]",
      "demo",
      "launch-demo [--preview] [--music path] [--out replay.mp4] [--v1 ... --v8]",
    ],
  });
}
