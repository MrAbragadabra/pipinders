// Fixed coordinates keep the fox, cabin and path aligned at every crop.
export const W = 1440, H = 600;
export const winter = document.documentElement.dataset.theme === 'winter';
export const { sin, cos, PI, floor, round, abs, min, max } = Math;

export function randomStream(seed) {
  return () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
}

export function layer(w = W, h = H) {
  const tile = document.createElement('canvas');
  tile.width = w;
  tile.height = h;
  return tile.getContext('2d');
}

export function rect(c, color, x, y, w, h) {
  c.fillStyle = color;
  c.fillRect(x, y, w, h);
}

export function glow(c, x, y, r, color) {
  const gradient = c.createRadialGradient(x, y, 0, x, y, r);
  gradient.addColorStop(0, color);
  gradient.addColorStop(1, color.slice(0, 7) + '00');
  rect(c, gradient, x - r, y - r, r * 2, r * 2);
}

export function shadow(c, x, y, w, h) {
  c.save();
  c.translate(x, y);
  c.scale(w, h);
  glow(c, 0, 0, 1, '#130a35c9');
  c.restore();
}

// Textures are material swatches only. Project the top, front and right faces separately.
const atlas = new Image();
atlas.src = '/assets/images/gouache-blocks.webp';
export const ready = atlas.decode();
const tile = 1254 / 4;

export function face(c, material, x, y, w, h, shade) {
  if (typeof material === 'string') {
    rect(c, material, x, y, w, h);
  } else {
    c.drawImage(atlas, (material % 4) * tile + 3, floor(material / 4) * tile + 3,
      tile - 6, tile - 6, x, y, w, h);
  }
  if (shade) rect(c, shade, x, y, w, h);
}

export function block(c, x, y, w, h, depth, front, top = front, shade) {
  face(c, front, x, y, w, h, shade);
  if (!depth) return;
  c.save();
  c.translate(x, y);
  c.transform(1, 0, -.62, .32, 0, 0);
  face(c, top, 0, -depth, w, depth, '#fff1de22');
  c.restore();
  c.save();
  c.translate(x + w, y);
  c.transform(.62, -.32, 0, 1, 0, 0);
  face(c, front, 0, 0, depth, h, '#17113985');
  c.restore();
}

// Wind passes across the hillside. Short ripples ride on slower, larger gusts.
export function wind(t, x) {
  const p = t - x / 310;
  return .47 * sin(p * 1.65) + .27 * sin(p * 2.71) + .16 * sin(p * 5.3) + .28;
}
