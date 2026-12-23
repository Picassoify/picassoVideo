// The edit is data, separate from the compositor. Marks were read on 1000px
// proxies. Running demo saves the expanded, editable JSON beside the movie.
export function demoPlan() {
  const assets = {};
  const shots = [];
  function mark(id, file, x, y, span, options = {}) {
    assets[id] = { file, width: 1000, mark: [x, y, span], ...options };
  }
  const disk = { mask: "circle" };
  const vermeer = "1665-Girl-with-a-Pearl-Earring.jpg";
  const vincent = "Vincent-van-Gogh---Self-Portrait---Google-Art-Project-454045-.jpg";
  mark("paint", vermeer, 464, 466, 27);
  mark("pearl", vermeer, 624, 643, 48);
  mark("brush", vincent, 542, 477, 40);
  mark("blue", "Blue-eye.jpg", 266, 280, 214);
  mark("hazel", "Eye-iris.jpg", 411, 332, 165);
  mark("black", "Human-eye-iris-2.jpg", 499, 369, 207);
  mark("gold", "Iris-Macro-Eye-close-up-11622304153-.jpg", 394, 273, 199);
  mark("slit", "PPM-cat-iris-iris.JPG", 451, 403, 247);
  mark("lime", "Green-cat-eyes-in-macro-Unsplash-cropped-.jpg", 561, 516, 221);
  mark("amber", "Amber-cat-eye-close-up.jpg", 533, 426, 208);
  mark("total", "April-8-2024-Solar-Eclipse-Totality.jpg", 502, 481, 574);
  mark("flare", "Solar-eclipse-1999-4.jpg", 497, 497, 455);
  mark("corona", "Total-solar-eclipse.jpg", 498, 750, 304);
  mark("sun", "Full-disk-of-the-Sun-eso1703e-comparisona-.jpg", 500, 500, 866, disk);
  mark("fire", "Sun-Releases-Two-Strong-Flares-on-February-21-and-22-SVS14533---20240221-230634-.jpg", 500, 500, 806, disk);
  mark("earth", "Blue-Marble-Western-Hemisphere.jpg", 500, 500, 914, disk);
  mark("day", "North-America-from-low-orbiting-satellite-Suomi-NPP.jpg", 500, 500, 842);
  mark("jupiter", "Jupiter.jpg", 501, 500, 931);
  mark("moon", "Full-Moon-Luc-Viatour.jpg", 498, 504, 872, disk);
  mark("gibbous", "2012-10-25-20-41-01-waxing-gibbous-moon.jpg", 462, 574, 924);
  mark("quarter", "The-First-Quarter-Moon.png", 239, 606, 777);
  mark("crescent", "Waxing-crescent-moon.jpg", 501, 324, 653);
  mark("compass", "Compass-rose-detail-from-1748-Bowen-Mariner-s-Compass-and-Armillary-Sphere---Geo.jpg", 499, 505, 963, disk);
  mark("stone", "Aztec-Sun-Stone-Replica-cropped.jpg", 499, 482, 943, disk);
  mark("dial", "Czech-2013-Prague-Astronomical-clock-face.jpg", 497, 396, 606, disk);
  mark("time", "Roman-numerals-on-alarm-clock-Unsplash-.jpg", 500, 462, 377, disk);
  mark("lens", "The-front-element-of-a-Zeiss-55mm-F1.8-Sony-lens-on-January-5-2023.jpg", 513, 340, 347, disk);
  mark("seed", "Dandelion-clock.jpg", 507, 350, 470);
  mark("vault", "Interior-oculus-of-the-Rome-Pantheon.jpg", 505, 260, 193);
  mark("glass", "Round-stained-glass-rose-window-in-Sacred-Heart-Cathedral-1-.jpg", 503, 550, 770, disk);
  mark("dean", "Lincoln-Cathedral-Deans-eye-window-38137302184-.jpg", 500, 438, 840, disk);
  mark("spokes", "Angers-Cathedral-South-Rose-Window-of-Christ-with-Zodiac.jpg", 506, 404, 793, disk);
  mark("boxers", "The-zoopraxiscope-Athletes-Boxing-LOC-13624696275.jpg", 499, 496, 932, disk);
  const wheel = "The-zoopraxiscope-Horse-galloping-LOC-13624980914.jpg";
  mark("wheel", wheel, 494, 499, 931, disk);
  const strip = "The-Horse-in-Motion-high-res.jpg";
  // Torso, not the bounding box: the legs travel while the back stays level.
  const poses = [[138,101],[379,100],[623,101],[864,102],[138,260],[379,262],
    [624,263],[865,262],[138,418],[379,418],[623,417]];
  // Trace just below each hoof, above the photographer's ruled ground lines.
  const feet = [
    [[34,140],[144,141],[149,160],[166,160],[157,140],[242,140]],
    [[279,140],[346,140],[352,144],[384,144],[404,140],[480,140]],
    [[522,141],[722,141]], [[754,141],[856,141],[870,160],[880,160],[869,141],[962,141]],
    [[34,299],[94,299],[104,316],[118,316],[104,299],[242,299]],
    [[279,298],[312,298],[307,316],[327,316],[321,298],[354,298],[363,318],[376,318],[361,298],[480,298]],
    [[522,299],[554,304],[560,299],[564,299],[561,319],[574,319],[572,299],[669,299],[686,319],[696,319],[677,299],[722,299]],
    [[754,299],[774,299],[762,313],[785,313],[791,299],[889,299],[893,318],[908,318],[898,299],[962,299]],
    [[34,454],[144,454],[138,472],[158,472],[153,454],[196,454],[210,470],[226,470],[210,454],[242,454]],
    [[279,457],[400,457],[403,476],[424,476],[410,457],[480,457]],
    [[522,456],[605,456],[596,473],[614,473],[618,456],[722,456]],
  ];
  poses.forEach(([x,y], i) => {
    const col = i % 4, row = Math.floor(i/4);
    const crop = [[34,279,522,754][col], [38,195,351][row], [242,480,722,962][col], [161,320,481][row]];
    const polygon = [[crop[0],crop[1]], ...feet[i], [crop[2],crop[1]]];
    const ink = { crop, polygon, ink: [41,72] };
    mark(`print${i}`, strip, x, y, 169, {crop:[19,20,979,491],tile:true});
    mark(`run${i}`, strip, x, y, 169, ink);
    mark(`light${i}`, strip, x, y, 169, { ...ink, color: [255,223,146] });
  });
  mark("sea", "Edgar-Degas---Promenade-beside-the-Sea-c.-1860-.jpg", 500, 350, 1000);
  mark("turner", "The-Fighting-Temeraire-JMW-Turner-National-Gallery.jpg", 500, 382, 1000);
  mark("stars", "Van-Gogh---Starry-Night---Google-Art-Project.jpg", 500, 320, 1000);
  mark("monet", "Claude-Monet-Impression-soleil-levant.jpg", 610, 240, 32);

  const center = (span, angle = 0) => [.5,.5,span,angle];
  const layer = (asset, start, end, ease = true) => ({
    asset, to: Array.isArray(start) ? start : center(start),
    ...(end === undefined ? {} : { end: Array.isArray(end) ? end : center(end), ease }),
  });
  let frame = 0;
  function cut(frames, layers, click = .22) {
    shots.push({ frames, layers, click });
    frame += frames;
  }
  function single(frames, asset, start, end, click) {
    cut(frames, [layer(asset, start, end)], click);
  }
  function until(stop, asset, start, end, click) {
    if (frame >= stop) throw new Error(`Edit overshot frame ${stop}`);
    single(stop-frame, asset, start, end, click);
  }

  // One crop expressed relative to two different landmarks, for a seamless loop.
  const portrait = id => {
    const [x,y,d] = assets[id].mark;
    return [.5+(x-475)/880, .5+(y-490)/(880*9/16), d/(880*9/16)];
  };
  single(10, "paint", portrait("paint"));
  single(12, "paint", portrait("paint"), .18, 0);
  single(4, "brush", .18, .24);
  single(5, "paint", .24, .41);
  single(6, "black", .41, .58);
  single(5, "hazel", .58, .70);
  single(4, "gold", .70, .76);
  single(4, "blue", .76);
  single(5, "slit", .76);
  single(3, "lime", center(.76,-14));
  single(3, "amber", center(.76,-4));
  single(4, "slit", .76);
  single(4, "hazel", .76);
  single(4, "total", .76);
  single(5, "flare", .76);
  single(9, "corona", .76, .83);
  until(100, "sun", .83, .91);

  // The clock advances through a family of radial designs. Land on one rider.
  for (const id of ["fire","stone","compass","glass","dean","dial","time","boxers"]) {
    single(5, id, .91);
  }
  single(18, "wheel", center(.91,-48), center(.91,4));
  // Re-express the wide wheel as a view of the lower horse on its rim.
  mark("rider", wheel, 524, 860, 165, {mask:assets.wheel.mark});
  const a = 4*Math.PI/180, s = .91/931;
  const fromWheel = [.5+(30*Math.cos(a)+361*Math.sin(a))*s*9/16,
    .5+(361*Math.cos(a)-30*Math.sin(a))*s,165*s,4];
  until(175, "rider", fromWheel, center(.94,0), 0);

  // Animate the actual photographic exposures, then carry their ink through
  // paintings. Time the background changes independently of the stride.
  for (let i=0; i<22; i++) {
    const z = i < 11 ? .94-.046*i : .48+.046*(i-11);
    single(2, `print${i%11}`, z, undefined, i%3 === 0 ? .16 : .035);
  }
  for (let i=0; i<66; i++) {
    const j = i%11;
    const id = i<11 ? "sea" : i<22 ? "turner" : i<44 ? "stars" : "monet";
    const x = .55-.10*(id === "stars" ? (i-22)/21 : j/10);
    const background = id === "monet" ? [.61,.26,.061] : [x,.5,2.05];
    const horse = i<11 ? .94-.034*i : i<44 ? .60 : .60-.016*(i-44);
    const exit = Math.max(0, (i-54)/11) ** 2;
    cut(2, [layer(id, background), layer(`${id === "stars" ? "light" : "run"}${j}`, [.5+.61*exit,.53,horse])],
      i%11 === 0 ? .23 : 0);
  }
  // Monet's red sun is the next pivot. The last rider clears the horizon.
  until(365, "monet", [.61,.26,.061], .32, 0);
  until(375, "fire", .32, .68);
  single(6, "sun", .68, .77);
  single(6, "jupiter", .77);
  single(6, "day", .77);
  until(400, "earth", .77);
  for (const id of ["moon","gibbous","quarter","crescent","quarter","gibbous"]) {
    single(5, id, .77);
  }
  single(12, "moon", .77, .48);
  until(450, "vault", .48, .41);
  // The stone opening is a physical matte for the next set of inserts.
  for (const id of ["moon","lens","time","compass","spokes","glass"]) {
    cut(5, [layer("vault", .41),layer(id,.41)]);
  }
  cut(20, [layer("vault",.41,.97),layer("glass",.41,.97)], 0);
  single(5, "dean", .97);
  single(5, "spokes", .97);
  single(5, "compass", .97);
  single(5, "seed", .97);
  single(5, "sun", .97);
  single(5, "stone", .97);
  single(5, "dial", .97);
  single(5, "time", .97);
  until(550, "lens", .97, .7);
  single(6, "flare", .70);
  single(6, "gold", .70);
  single(6, "blue", .74);
  until(575, "hazel", .74,.64);
  // Recall the whole journey inside the pupil.
  for (const id of ["earth","sun","glass","compass","wheel"]) {
    cut(5, [layer("hazel",.64),layer(id,.64)]);
  }
  for (let i=0; i<22; i++) {
    const diameter = .64 - .012*i;
    const layers = [];
    if (i < 11) layers.push(layer("hazel", diameter));
    layers.push(layer("moon",diameter),layer(`run${i%11}`, [.5,.50,.76*diameter]));
    cut(2, layers, i%11 === 0 ? .2 : 0);
  }
  until(656, "moon", .388, .22);
  until(662, "crescent", .22);
  until(668, "moon", .22);
  until(691, "pearl", .22, portrait("pearl"));
  until(700, "pearl", portrait("pearl"), undefined, 0);
  return { root: "../curated-archive", fps: 25, score: "archive", assets, shots };
}

export function demoPlanFor(root) {
  return { ...demoPlan(), root };
}
