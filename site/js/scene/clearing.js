import { H, sin, cos, PI, abs, round, randomStream, winter, rect, glow, face, layer, block, wind, shadow } from './paint.js';

function plateau(c, rand) {
  // The clearing, terraces and rock faces all use the same material atlas.
  const top = winter ? 0 : 8;
  const edge = winter ? 0 : 9;
  for (let i = 0; i < 13; i++) {
    const x = 340 + i * 42;
    const y = [514,495,480,486,500,509,504,482,473,463,446,428,416][i];
    const back = 356 + round(abs(i - 7) ** 2 * .7);
    for (let row = back; row < y; row += 32) {
      face(c, top, x, row, 43, 33, rand() > .5 ? '#fff29f13' : '#7752a213');
    }
    for (let j = y; j < H; j += 42) {
      block(c, x, j, 42, 43, 29, 1, 1, rand() > .5 ? '#0e144168' : '#25133b33');
    }
    block(c, x, y, 42, winter ? 12 : 32, 29, edge, top);
  }
  for (const [x, y, w] of [[420,537,67],[482,576,77],[610,571,64],[712,522,56],
    [757,552,73],[827,510,60],[866,474,48],[327,558,47]]) {
    block(c, x, y, w, H - y, 36, 1, top);
    block(c, x, y, w, winter ? 12 : 29, 36, edge, top);
  }
  const shine = c.createLinearGradient(380, 0, 880, 0);
  shine.addColorStop(0, '#08195370');
  shine.addColorStop(.58, winter ? '#ffebff40' : '#ffeb5528');
  shine.addColorStop(1, '#2543991a');
  c.globalCompositeOperation = 'source-atop';
  rect(c, shine, 310, 340, 620, 260);
  c.globalCompositeOperation = 'source-over';
  // Trampled trail from the porch towards the fox.
  for (let i = 0; i < 44; i++) {
    const p = i / 44;
    rect(c, winter ? '#736ac335' : '#fad35e70', 702 - p * 80 + rand() * 27, 381 + 69 * p, 5 + rand() * 13, 3);
  }
  shadow(c, 731, 378, 168, 36);
  shadow(c, 538, 390, 107, 27);
  shadow(c, 557, 426, 64, 21);
}

const windows = [[656,323,29,30], [740,323,29,30], [700,264,24,24]];
function cabin(c) {
  const roof = winter ? 0 : 5;
  block(c, 626, 369, 168, 13, 75, 12);
  block(c, 638, 297, 145, 75, 61, 4);
  for (let i = 0; i < 6; i++) {
    const x = 638 + 12 * i;
    block(c, x, 286 - i * 12, 144 - i * 24, 13, 61, 4);
  }
  rect(c, '#38132966', 637, 298, 147, 12);
  rect(c, '#39162a66', 637, 307, 147, 9);
  for (const x of [636,687,728,774]) block(c, x, 296, 10, 78, 8, 3);
  block(c, 697, 320, 31, 51, 6, 3);
  face(c, 6, 704, 326, 16, 16);
  rect(c, '#ffdc6b', 720, 348, 4, 4);
  for (const [x, y, w, h] of windows) {
    face(c, 3, x - 5, y - 5, w + 10, h + 10);
    face(c, 6, x, y, w, h);
    block(c, x - 6, y + h, w + 11, 5, 6, 4, roof);
  }
  for (let i = 0; i < 4; i++) {
    block(c, 683 - i * 3, 371 + i * 5, 52 + i * 6, 6, 11, 3, 4);
  }
  // Each roof stair projects back into the hillside.
  for (let i = 0; i < 8; i++) {
    for (const side of [-1, 1]) {
      const x = 710 + side * (91 - i * 12) - 7;
      const y = 304 - 12 * i;
      block(c, x, y, 15, 13, 82, 3, 5);
      block(c, x - 1, y - 6, 16, 7, 85, roof, roof);
      rect(c, '#ffc17177', x, y + 1, 2, 10);
    }
  }
  // Snow caps on the exposed roof steps and the chimney.
  if (winter) {
    for (let i = 0; i < 8; i++) {
      const x = 710 + (91 - i * 12) - 8;
      const y = 298 - 12 * i;
      c.save();
      c.translate(x + 16, y);
      c.transform(.62, -.32, 0, 1, 0, 0);
      face(c, 0, 0, 0, 85, 7, '#c6e7ff60');
      c.restore();
      rect(c, '#f4f3ffac', x, y, 16, 3);
      rect(c, '#f4f3ffac', 1404 - x, y, 16, 3);
    }
  }
  block(c, 772, 211, 21, 43, 18, 12);
  block(c, 768, 207, 29, 8, 22, 12, roof);
  for (const x of [632,784]) {
    rect(c, '#49202b', x, 308, 3, 17);
    block(c, x - 5, 324, 13, 18, 5, '#522935');
    face(c, 6, x - 4, 327, 11, 12);
  }
  for (const x of [625,772]) {
    for (let i = 0; i < 4; i++) block(c, x + 12 * i, 359, 5, 22, 6, 3);
    block(c, x - 2, 360, 46, 5, 6, 4, roof);
  }
}

function bulbs(c, k, row, t) {
  const colors = ['#ffc144', '#ff5652', '#76fef0', '#ffe375'];
  for (let j = -3; j <= 3; j++) {
    const x = j * 21 * k;
    const y = 5 + sin(j + row) * 5;
    const color = colors[(j + 3 + row) % colors.length];
    c.globalAlpha = .82 + .18 * sin(3 * t + j * 2 + row);
    glow(c, x, y, 12, color);
    rect(c, color, x - 2, y - 2, 5, 5);
    rect(c, '#fffee4', x, y - 1, 3, 3);
    c.globalAlpha = 1;
  }
  if (row === 6) {
    glow(c, 0, -26, 29, '#ffb822');
    c.fillStyle = '#ffdb26';
    c.beginPath();
    for (let i = 0; i < 10; i++) {
      const r = i % 2 ? 9 : 22;
      c.lineTo(sin(i * PI / 5) * r, -26 - cos(i * PI / 5) * r);
    }
    c.fill();
    glow(c, 0, -26, 13, '#fffee2');
  }
}

function presents(c) {
  for (const [x, y, size, color] of [[457,369,27,'#be2444'],[481,366,32,'#214179'],
    [509,371,20,'#b71932'],[568,371,21,'#b7234b'],[588,366,28,'#285895']]) {
    block(c, x, y, size, size * .82, size * .64, color);
    rect(c, '#ffbd44', x + size * .42, y, 4, size * .82);
    rect(c, '#ffa31c', x, y + 4, size, 3);
  }
}

function cherry(c, t, crown) {
  block(c, 516, 273, 23, 118, 22, 3);
  for (const dir of [-1,1]) {
    for (let i = 0; i < 4; i++) block(c, 520 + dir * (i + 1) * 12, 310 - i * 13, 16, 22, 16, 3);
  }
  for (const { x, y, size } of crown) {
    const bend = wind(t, x) * ((350 - y) / 18) + sin(y + t * 3) * 1.4;
    block(c, x + bend, y + bend * .33, size, size * .84, size * .57, 10, 10);
  }
  for (let i = 0; i < 26; i++) {
    const p = (t / 5 + i * .618) % 1;
    const x = 441 + 126 * sin(i * 9) ** 2 + p * 94 + 8 * sin(i + t * 3);
    const y = 255 + (i % 5) * 10 + p * 128 + 9 * sin(i + t * 2);
    c.globalAlpha = sin(PI * p);
    rect(c, i % 2 ? '#ff97bd' : '#ffe4f9', x, y, 3 + 2 * cos(t * 5 + i), 3);
  }
  c.globalAlpha = 1;
}

function plants(c, t, meadow) {
  for (const { x, y, h, color } of meadow) {
    const sway = wind(t, x) * h * .54 + sin(x + t * 4) * .8;
    for (let j = 0; j < 3; j++) {
      rect(c, winter ? '#47768b' : '#48732b', x + j * sway / 3, y - (j + 1) * h / 3, 3, h / 3 + 1);
    }
    const tip = x + sway;
    rect(c, winter ? '#a4bbec' : '#c0d843', tip, y - h, 3, h * .44);
    if (color) {
      rect(c, color, tip - 4, y - h - 1, 10, 4);
      rect(c, color, tip - 1, y - h - 4, 5, 10);
      rect(c, '#ffd23c', tip, y - h, 3, 3);
    }
  }
}

export function createClearing(pine) {
  const rand = randomStream(439);
  const base = layer();
  plateau(base, rand);
  cabin(base);

  for (let i = 0; i < 11; i++) {
    const angle = 2 * PI * i / 11;
    block(base, 551 + 27 * cos(angle), 421 + 8 * sin(angle), 13, 8, 9, 12);
  }
  const crown = [];
  for (let j = -4; j <= 4; j++) {
    for (let i = 0; i < 5 - abs(j); i++) {
      crown.push({ x: 508 + j * 22 + rand() * 10, y: 286 - i * 20 - rand() * 15, size: 32 + rand() * 12 });
    }
  }
  const meadow = [];
  for (const [cx, cy] of [[410,454],[455,423],[480,475],[545,493],[676,466],[760,429],
    [805,401],[839,383],[440,532],[733,519],[859,501],[525,569],[790,550]]) {
    for (let i = 0; i < (winter ? 9 : 23); i++) {
      const flower = !winter && rand() > .78;
      meadow.push({ x: cx + rand() * 50 - 25, y: cy + rand() * 9,
        h: (winter ? 4 : 7) + rand() * (flower ? 21 : 12),
        color: flower && ['#fffefa','#ff4e3f','#ffbe24'][round(rand() * 2)] });
    }
  }
  // Reuse the branch transforms so each light follows its own branch exactly.
  const sockets = [];
  function trackBranch(ctx, scale, row) {
    sockets[row] = { matrix: ctx.getTransform(), scale };
  }
  function draw(c, t) {
    c.drawImage(base.canvas, 0, 0);
    if (winter) {
      pine(c, t, 554, 390, 204, trackBranch);
      presents(c);
    } else {
      cherry(c, t, crown);
    }
    plants(c, t, meadow);
  }
  function illuminate(c, t, light) {
    c.save();
    sockets.forEach(({ matrix, scale }, row) => {
      c.setTransform(matrix);
      bulbs(c, scale, row, t);
    });
    c.restore();
    hearth(c, t, light);
  }
  return { draw, illuminate };
}

// Emissive objects are painted after ambient shading.
function hearth(c, t, light) {
  const warmth = light.night;
  c.save();
  c.globalCompositeOperation = 'lighter';
  c.globalAlpha = .28 + warmth * .59;
  c.scale(1, .34);
  glow(c, 712, 389 / .34, 96, '#ff942abf');
  glow(c, 557, 426 / .34, 83, '#ff781baa');
  c.restore();
  for (const [x, y, w, h] of windows) {
    c.globalAlpha = .44 + warmth * .56;
    face(c, 6, x, y, w, h);
    c.globalCompositeOperation = 'lighter';
    glow(c, x + w / 2, y + h / 2, 59, '#ff730b70');
    for (const dx of [.25, .75]) {
      for (const dy of [.25, .75]) {
        rect(c, '#ffda7060', x + w * dx - 4, y + h * dy - 4, 8, 8);
      }
    }
    c.globalCompositeOperation = 'source-over';
  }
  for (const x of [633,785]) {
    glow(c, x, 333, 31, '#ff9123cf');
    rect(c, '#fff0a1', x - 3, 328, 7, 9);
  }
  c.globalAlpha = 1;
  for (let i = 0; i < 17; i++) {
    const p = (t / 5 + i / 17) % 1;
    const x = 789 + 65 * p * p + wind(t - p * 3, 789) * p * 27 + sin(i + p * 7) * (3 + 6 * p);
    const y = 201 - 105 * p;
    const size = 8 + 22 * p;
    c.globalAlpha = .7 * (1 - p);
    rect(c, '#fff4e7', x - size / 2, y - size, size, size);
    rect(c, '#ffc3a0', x - size / 2, y - size * .27, size, size * .27);
  }
  const gust = wind(t, 557);
  c.globalCompositeOperation = 'lighter';
  c.globalAlpha = .8 + .1 * sin(13 * t) + .09 * sin(23 * t);
  glow(c, 557, 416, 64 + warmth * 36, '#ff6a08ce');
  c.globalCompositeOperation = 'source-over';
  for (let i = 0; i < 30; i++) {
    const p = (t * (1.4 + .25 * sin(i)) + .618 * i) % 1;
    const x = 557 + (i - 15) * 1.1 + p * (gust * 11 + sin(i + 8 * p) * 4);
    const y = 420 - p * (43 - abs(i - 15) * 1.8);
    const size = 10 - 7 * p;
    c.globalAlpha = 1 - p ** 4;
    const color = p < .33 ? '#fffddb' : p < .63 ? '#ffdd37' : '#ff730b';
    rect(c, color, x - size / 2, y - size, size, size);
    rect(c, color, x - size / 4, y - size * 1.65, size / 2, size * .7);
  }
  for (let i = 0; i < 14; i++) {
    const p = (t * .62 + .19 * i) % 1;
    c.globalAlpha = sin(PI * p);
    rect(c, '#ffd861', 557 + 14 * sin(i * 5 + p * 6) + gust * 21 * p, 406 - 59 * p, 2, 3);
  }
  c.globalAlpha = 1;
}
