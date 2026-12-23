// Write an ordinary plan. The renderer has no knowledge of horses or birds.
import fs from "node:fs";
import path from "node:path";
import { demoPlan } from "../src/demo.mjs";
import { demoRoot, scratchDir } from "../src/paths.mjs";

const originals = demoPlan().assets;
const assets = {};
const sequences = {};
const shots = [];
const names = (prefix, count) => Array.from({ length: count }, (_, i) => prefix+i);
for (const key of ["moon", "time", "stars", "turner", "sea", ...names("run",11),
                   ...names("print",11), ...names("light",11)]) {
  assets[key] = { ...originals[key], file: path.join(demoRoot(), "curated-archive", originals[key].file) };
}
for (const [name, prefix] of [["gallop","run"],["gilt","light"],["plate","print"]]) {
  const poses = names(prefix,11);
  if (name !== "plate") {
    poses.forEach(key => Object.assign(assets[key], {median:5, ink:[62,97]}));
    // Follow the diagonal legs through the ruled part of the scan.
    assets[poses[3]].polygon = [[754,38],[754,140],[848,140],[866,159],
      [873,159],[871,154],[855,140],[962,140],[962,38]];
    assets[poses[10]].polygon = [[522,351],[522,456],[617,456],[611,463],
      [609,474],[619,474],[616,465],[625,456],[722,456],[722,351]];
  }
  sequences[name] = { poses, hold:2, canvas:[420,320], to:[.5,.5,1] };
}
sequences.plate.mode = "plate";

// Wing hinge in each adjoining exposure. The extended wings change the
// bounding box dramatically. The body crosses the frame on one continuous path.
const flight = [
  [260,474,220,452,298,495], [349,476,307,462,393,496],
  [438,476,401,458,483,521], [530,473,494,458,568,516],
  [620,469,588,448,661,501], [712,470,677,436,746,494],
  [805,474,773,404,834,504], [895,475,864,412,929,504],
  [984,475,950,434,1011,504],
];
// Restore the midtones inside the raised wings without thickening the tips.
const wingFill = [
  [[242,477],[267,462],[283,463],[270,475]],
  [[337,473],[354,468],[365,472],[377,485],[358,483]],
  [[422,470],[447,466],[468,492],[474,506],[441,493]],
  [[512,473],[535,465],[552,475],[559,503],[538,488]],
  [[611,463],[638,454],[652,487],[630,478],[611,472]],
  [[698,462],[721,444],[727,449],[716,464],[724,476],[708,476]],
  [[795,474],[786,460],[794,464],[785,454],[793,457],[785,446],[792,449],
   [785,437],[793,442],[786,428],[795,437],[786,419],[797,431],[789,412],
   [800,427],[795,408],[804,426],[804,417],[809,435],[813,427],[818,447],[811,469]],
  [[882,474],[874,462],[882,466],[874,455],[882,458],[874,446],[882,452],
   [876,437],[884,445],[878,429],[887,441],[881,423],[891,439],[888,417],
   [897,439],[897,423],[902,440],[906,429],[909,447],[914,437],[909,456],[903,472]],
  [[970,482],[964,469],[973,473],[964,461],[973,465],[965,453],[974,457],
   [968,445],[978,453],[973,439],[982,451],[981,436],[987,452],[990,440],
   [993,453],[1000,445],[999,457],[1007,450],[1001,463],[989,478]],
];
flight.forEach(([x,y,...crop],i) => {
  const source = {
    file: path.join(demoRoot(), "motion-plates", "Animal-locomotion.-Plate-766-Boston-Public-Library-.jpg"),
    crop, mark:[x,y,68], ink:i>=6 ? [86,114] : [110,140], median:3, fill:[wingFill[i]],
  };
  assets[`wing${i}`] = source;
  assets[`ivory${i}`] = { ...source, color:[255,234,184] };
});
for (const prefix of ["wing", "ivory"]) {
  sequences[prefix] = { poses:names(prefix,9), hold:2, canvas:[260,240], to:[.5,.6,.56] };
}

const layer = (asset,to,end) => ({asset,to,end,ease:false});
const cycle = (sequence,to,end,offset=0) => ({sequence,to,end,offset,ease:false});
const shot = (frames,...layers) => shots.push({frames, layers, click:.13});
const disc = (d,end=d) => ({...layer("moon",[.5,.5,d],[.5,.5,end]), lock:"lunar rim"});
const center = d => [.5,.5,d];
const sky = id => layer(id,[.56,.5,2.06],[.44,.5,2.06]);

// A moving print, its ink freed from the page, then the same gesture in flight.
const stride = (...args) => ({...cycle(...args),lock:"torso"});
shot(22, stride("plate",center(.36),center(.91)));
shot(22, sky("sea"),stride("gallop",[.5,.5,.91],[.5,.53,.58]));
shot(22, sky("stars"),stride("gilt",[.5,.53,.58],[.5,.5,.58]));
shot(22, disc(.92,.82),stride("gallop",center(.58),center(.36)));
shot(18, disc(.82,.82),cycle("wing",center(.36),center(.29)));
shot(36, sky("turner"),
  cycle("wing",[.17,.49,.13],[.69,.32,.13],6),
  cycle("wing",[.08,.62,.1],[.60,.46,.10],12),
  cycle("wing",[.5,.50,.29],[.74,.52,.23]));
shot(36, sky("stars"),
  cycle("ivory",[.69,.32,.13],[1.14,.22,.13],6),
  cycle("ivory",[.60,.46,.10],[1.05,.34,.10],12),
  cycle("ivory",[.74,.52,.23],[.50,.50,.32]));
shot(18, disc(.82,.92),cycle("wing",center(.32),center(.36)));
shot(22, disc(.92),cycle("gallop",center(.36)));
shot(22, cycle("plate",center(.36)));
const plan = { fps:25, title:"In motion", subtitle:"Eadweard Muybridge, 1887",
  credit:"Images from public archives", score:"archive", root: demoRoot(), assets, sequences, shots };
const file = path.join(scratchDir(), "locomotion.json");
fs.writeFileSync(file, JSON.stringify(plan, null, 2));
console.log(file);
