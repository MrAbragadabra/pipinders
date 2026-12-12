'use strict';

(() => {
  const canvas = document.querySelector('.terrain .weather');
  const ctx = canvas?.getContext('2d');
  if (!ctx) return;
  const terrain = canvas.parentElement;
  const winter = document.documentElement.dataset.theme === 'winter';
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const { width, height } = canvas;
  const { sin, cos, PI, random } = Math;

  // Coordinates are in the original 1374 × 568 paintings, before mobile cropping.
  const stars = winter ? [
    [1020,52], [366,57], [306,71], [247,54], [1216,31], [1338,22], [1090,141],
    [968,85], [375,16], [1168,18], [934,44], [1186,86], [658,6], [333,33],
    [463,5], [141,38], [1296,37], [1079,5], [1047,85], [414,73], [827,47],
    [1127,43], [212,25], [982,10], [1273,69], [262,8], [1352,57], [559,12],
    [1087,72], [715,70], [800,21], [904,14], [994,114], [881,49], [1152,152]
  ] : [
    [1327,31], [989,70], [729,43], [1060,27], [358,59], [312,33], [590,57],
    [786,71], [184,18], [453,105], [946,45], [567,28], [661,46], [282,9],
    [757,13], [1168,11], [666,9], [1032,63], [503,97], [839,42], [1120,25],
    [993,30], [1222,87], [949,89], [797,10], [914,67], [913,25], [763,154],
    [1348,140], [1274,15], [699,132], [105,56], [516,9], [859,81]
  ];
  const branches = [
    // Near evergreens, hillside shrubs, then the forest on the far bank.
    [17,89,43,78], [46,166,91,64], [85,234,96,60], [138,296,142,58],
    [49,371,142,76], [89,452,136,68], [113,519,132,71], [181,404,76,58],
    [215,503,79,80], [159,202,54,78], [201,245,52,84], [270,317,79,104],
    [327,301,59,80], [380,356,54,64], [431,318,63,76], [464,456,71,55],
    [365,472,78,95], [280,516,61,83], [568,518,85,69], [738,468,75,63],
    [705,378,48,32], [747,359,51,39], [807,340,36,49], [849,412,39,89],
    [884,430,53,112], [937,447,52,96], [969,495,61,117], [1027,511,61,92],
    [1093,534,48,66], [1140,532,54,72], [1226,531,46,74], [1301,426,49,82],
    [1350,423,47,105]
  ];
  if (winter) {
    branches.push([541,242,65,57], [513,291,71,66], [577,287,59,65],
      [492,329,61,38], [594,324,49,42], [614,278,32,62]);
  } else {
    branches.push([411,266,108,97], [467,228,100,98], [514,199,92,68],
      [555,250,109,106], [601,266,70,84], [447,289,75,52], [477,343,39,34],
      [575,341,70,42], [388,393,93,47], [443,421,87,42], [493,437,65,48],
      [670,431,68,49], [322,507,61,54], [824,523,78,84], [450,511,56,41]);
  }

  // Cache soft-edged cutouts at a phase change. No pixel readback during animation.
  function cutout(image, x, y, w, h, cloud) {
    const tile = document.createElement('canvas');
    tile.width = w;
    tile.height = h;
    const c = tile.getContext('2d');
    c.drawImage(image, x - w / 2, y - h / 2, w, h, 0, 0, w, h);
    c.globalCompositeOperation = 'destination-in';
    if (cloud) {
      for (const [dx, dy] of [[w, 0], [0, h]]) {
        const fade = c.createLinearGradient(0, 0, dx, dy);
        fade.addColorStop(0, 'transparent');
        fade.addColorStop(.09, 'black');
        fade.addColorStop(.91, 'black');
        fade.addColorStop(1, 'transparent');
        c.fillStyle = fade;
        c.fillRect(0, 0, w, h);
      }
    } else {
      c.scale(w, h);
      const fade = c.createRadialGradient(.5, .5, .23, .5, .5, .5);
      fade.addColorStop(0, 'black');
      fade.addColorStop(1, 'transparent');
      c.fillStyle = fade;
      c.fillRect(0, 0, 1, 1);
    }
    return { tile, x, y };
  }

  let image, trees, clouds, phase, chimney, fire;
  function prepare() {
    const sky = winter && phase === 'dusk'
      ? [[1212,137,123,54], [948,104,181,70]]
      : [[1091,200,119,51], [947,178,177,71]];
    if (!winter) sky.push([609,118,212,87], [151,89,205,76]);
    else if (phase === 'day') sky.push([455,140,146,56], [1077,62,254,108], [650,158,113,52]);
    else if (phase === 'night') sky.push([615,125,133,51]);
    else if (phase === 'dusk') sky.push([553,61,338,95]);
    if (winter && phase !== 'dusk') sky.push([150,88,212,76]);
    clouds = sky.map(box => cutout(image, ...box, true));
    trees = branches.map(box => cutout(image, ...box, false));
  }

  function breeze(t) {
    return .55 + .3 * sin(1.7 * t) + .15 * sin(3.9 * t + 1);
  }

  const cloudColors = {
    night: ['#a693db', '#695b9b'], dawn: ['#ffd4cb', '#ca9acc'],
    day: ['#ffffff', '#bfdbff'], dusk: ['#ffb16e', '#e26a63']
  };
  function highCloud(x, y, scale) {
    const [light, shade] = cloudColors[phase];
    ctx.save();
    ctx.translate(x, y);
    ctx.scale(scale, scale);
    ctx.globalAlpha = phase === 'night' ? .31 : .54;
    ctx.fillStyle = light;
    ctx.fillRect(0, 0, 67, 8);
    ctx.fillRect(13, -5, 37, 5);
    ctx.fillRect(26, -11, 19, 6);
    ctx.fillRect(67, 4, 12, 4);
    ctx.fillStyle = shade;
    ctx.fillRect(9, 8, 63, 5);
    ctx.fillRect(21, 13, 30, 4);
    ctx.fillRect(44, -7, 7, 11);
    ctx.restore();
  }

  function landscape(t) {
    clouds.forEach(({ tile, x, y }, i) => {
      const travel = Math.min(14, tile.width * .075);
      const dx = travel * sin(t * (.21 + i * .025) + i * .6);
      ctx.drawImage(tile, x - tile.width / 2 + dx, y - tile.height / 2);
    });
    // A higher layer travels continuously, above the mountain silhouettes.
    for (let i = 0; i < 4; i++) {
      const x = (t * (6 + i * 1.4) + 360 * i + 105) % (width + 120) - 120;
      const y = 31 + 17 * i + 4 * sin(t * .22 + i);
      highCloud(x, y, .64 + .14 * i);
    }
    trees.forEach(({ tile, x, y }, i) => {
      const local = t - x / 340; // A gust crosses the valley from left to right.
      const sway = breeze(local) * (.8 + .5 * sin(local * 5 + i));
      ctx.save();
      ctx.translate(x, y + tile.height / 2);
      ctx.rotate(sway * (winter ? .047 : .079));
      ctx.drawImage(tile, -tile.width / 2, -tile.height);
      ctx.restore();
    });
    if (winter) return;
    // Petals carry the direction of the wind beyond the cherry canopy.
    for (let i = 0; i < 17; i++) {
      const a = (t / 4.7 + i * .618) % 1;
      const x = 432 + 130 * sin(i * 9) ** 2 + a * 95 + 7 * sin(i + t * 3);
      const y = 243 + (i % 5) * 10 + a * 128 + 9 * sin(i + t * 2);
      ctx.globalAlpha = sin(PI * a) * (phase === 'night' ? .55 : .95);
      ctx.fillStyle = i % 2 ? '#ff97bd' : '#ffe4f9';
      ctx.fillRect(x, y, 2.7 + 1.8 * cos(t * 5 + i), 2.4);
    }
    ctx.globalAlpha = 1;
  }

  function glow(x, y, size, color) {
    const light = ctx.createRadialGradient(x, y, 0, x, y, size);
    light.addColorStop(0, color);
    light.addColorStop(1, 'transparent');
    ctx.fillStyle = light;
    ctx.fillRect(x - size, y - size, size * 2, size * 2);
  }

  function hearth(t, gust) {
    const [cx, cy] = chimney;
    const [fx, fy] = fire;
    for (let i = 0; i < 19; i++) {
      const a = (t / 5 + i / 19) % 1;
      const spread = a * a * (winter ? 91 : 61);
      const x = cx + spread * (.75 + .4 * breeze(t - a * 3)) + (2 + 6 * a) * sin(12 * a + i);
      const y = cy - 4 - 93 * a;
      const size = 5 + 15 * a;
      ctx.globalAlpha = .57 * (1 - a ** 2);
      ctx.fillStyle = a < .25 ? '#ffe4bf' : phase === 'night' ? '#bcb5e0' : '#fff6ec';
      ctx.fillRect(x - size / 2, y - size * .32, size, size * .64);
      ctx.fillRect(x - size * .3, y - size / 2, size * .6, size);
    }
    const flicker = .68 + .18 * sin(13 * t) + .13 * sin(23 * t);
    ctx.globalAlpha = flicker;
    ctx.globalCompositeOperation = 'lighter';
    glow(fx, fy, 75, '#ff7625ab');
    ctx.globalCompositeOperation = 'source-over';
    for (let i = 0; i < 15; i++) {
      const a = (t * (1.3 + .08 * i) + .37 * i) % 1;
      const x = fx + (i - 7) * 1.7 + a * (gust * 8 + sin(i + 8 * a) * 3);
      const y = fy - a * (38 - Math.abs(i - 7) * 3);
      const size = 6 - 4 * a;
      ctx.globalAlpha = .8 * (1 - a ** 3);
      ctx.fillStyle = a < .31 ? '#fffddb' : a < .63 ? '#ffdd37' : '#ff730b';
      ctx.fillRect(x - size / 2, y - size, size, size);
      ctx.fillRect(x - size / 4, y - size * 1.65, size / 2, size * .7);
    }
    for (let i = 0; i < 12; i++) {
      const a = (t * .62 + .19 * i) % 1;
      ctx.globalAlpha = sin(PI * a);
      ctx.fillStyle = i % 2 ? '#fff4af' : '#ffae29';
      ctx.fillRect(fx + 14 * sin(i * 5 + a * 6) + gust * 21 * a, fy - 14 - 59 * a, 2, 3);
    }
    ctx.globalAlpha = 1;
  }

  let meteor;
  function scheduleMeteor(t, delay) {
    meteor = {
      start: t + delay, x: 590 + random() * 242, y: 8 + random() * 25,
      dx: -145 - random() * 76, dy: 70 + random() * 52
    };
  }

  function nightSky(t) {
    stars.forEach(([x, y], i) => {
      const pulse = sin(t * (1.3 + i % 7 * .19) + i * 4);
      if (pulse < 0) {
        ctx.fillStyle = 'rgba(7, 18, 60, ' + (-pulse * .66) + ')';
        ctx.fillRect(x - 2.5, y - 2.5, 5, 5);
        return;
      }
      const r = 2 + pulse ** 4 * (3 + i % 4);
      ctx.globalAlpha = pulse ** 2;
      glow(x, y, r * 2, '#c6eaffc2');
      ctx.fillStyle = '#fffce7';
      ctx.fillRect(x - r, y - .65, 2 * r, 1.3);
      ctx.fillRect(x - .65, y - r, 1.3, 2 * r);
      ctx.globalAlpha = 1;
    });
    const a = (t - meteor.start) / .95;
    if (a < 0) return;
    if (a >= 1) {
      scheduleMeteor(t, 28 + random() * 45);
      return;
    }
    const { x, y, dx, dy } = meteor;
    ctx.save();
    ctx.translate(x + a * dx, y + a * dy);
    ctx.rotate(Math.atan2(dy, dx));
    ctx.globalAlpha = sin(PI * a) ** .65;
    const tail = ctx.createLinearGradient(-96, 0, 0, 0);
    tail.addColorStop(0, 'transparent');
    tail.addColorStop(.7, '#a0dcffbb');
    tail.addColorStop(1, '#fffce4');
    ctx.fillStyle = tail;
    ctx.beginPath();
    ctx.moveTo(-96, 0);
    ctx.lineTo(0, -1.6);
    ctx.lineTo(0, 1.6);
    ctx.fill();
    glow(0, 0, 13, '#96dcff');
    ctx.fillStyle = '#fff';
    ctx.fillRect(-2, -2, 4, 4);
    ctx.restore();
  }

  // The sound is opt-in. Two filtered bands of the same noise follow the gusts.
  const button = document.getElementById('wind-toggle');
  const Audio = window.AudioContext || window.webkitAudioContext;
  let audio, volume, rustle, enabled = false;
  function makeWind() {
    audio = new Audio();
    volume = audio.createGain();
    volume.gain.value = 0;
    volume.connect(audio.destination);
    const noise = audio.createBufferSource();
    noise.buffer = audio.createBuffer(1, audio.sampleRate * 7, audio.sampleRate);
    const data = noise.buffer.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = random() * 2 - 1;
    noise.loop = true;
    function band(frequency, gain) {
      const filter = audio.createBiquadFilter();
      filter.type = 'bandpass';
      filter.frequency.value = frequency;
      const level = audio.createGain();
      level.gain.value = gain;
      noise.connect(filter).connect(level).connect(volume);
      return level.gain;
    }
    band(290, .55);
    rustle = band(3600, .04);
    noise.start();
  }

  let visible = true, soundTimer, gustTimer;
  function rustleLeaves() {
    const gust = breeze(reduced.matches ? audio.currentTime : time);
    rustle.setTargetAtTime(.025 + .13 * gust ** 2, audio.currentTime, .09);
  }
  function syncSound() {
    if (!audio) return;
    clearTimeout(soundTimer);
    clearInterval(gustTimer);
    const playing = enabled && visible && !document.hidden;
    volume.gain.setTargetAtTime(playing ? .29 : 0, audio.currentTime, .08);
    if (playing) {
      audio.resume().catch(soundError);
      gustTimer = setInterval(rustleLeaves, 100);
    } else {
      soundTimer = setTimeout(() => audio.suspend().catch(() => {}), 400);
    }
  }

  function soundError() {
    enabled = false;
    clearInterval(gustTimer);
    audio?.close().catch(() => {});
    audio = null;
    button.setAttribute('aria-pressed', 'false');
    button.title = 'Включить звуки леса';
    window.showToast?.('Не удалось включить звуки леса');
  }
  if (button && Audio) {
    button.hidden = false;
    button.addEventListener('click', () => {
      try {
        if (!audio) makeWind();
        enabled = !enabled;
        button.setAttribute('aria-pressed', String(enabled));
        button.title = enabled ? 'Выключить звуки леса' : 'Включить звуки леса';
        syncSound();
      } catch {
        soundError();
      }
    });
  }

  let time = 0, last = 0, request;
  function draw(now) {
    request = requestAnimationFrame(draw);
    if (now - last < 1000 / 30 - 1) return;
    if (last) time += Math.min(.1, (now - last) / 1000);
    last = now;
    const gust = breeze(time);
    ctx.clearRect(0, 0, width, height);
    if (phase === 'night') nightSky(time);
    landscape(time);
    hearth(time, gust);
  }

  function sync() {
    cancelAnimationFrame(request);
    last = 0;
    if (reduced.matches) ctx.clearRect(0, 0, width, height);
    if (image && visible && !document.hidden && !reduced.matches) {
      if (!trees) prepare();
      request = requestAnimationFrame(draw);
    }
    syncSound();
  }

  terrain.addEventListener('landscape', event => {
    image = event.detail;
    trees = null;
    phase = image.dataset.phase;
    chimney = winter ? [729, { dawn: 246, day: 241, dusk: 243, night: 238 }[phase]] : [727, 238];
    fire = winter ? [528, phase === 'dawn' ? 393 : 385] : [529, 383];
    if (phase === 'night') scheduleMeteor(time, 7 + random() * 12);
    sync();
  });
  document.addEventListener('visibilitychange', sync);
  reduced.addEventListener('change', sync);
  if ('IntersectionObserver' in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      sync();
    }).observe(terrain);
  }
})();
