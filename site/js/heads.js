const bundled = new Set([
  '97281951975986b671a73c746d530f7c5cc2b262fccb852e6bb9865737cb042e',
  '5b2cafb4e1c67b2abe0b6bc9f3b144d31dcf2bf00e5f323c4690f576c734f9a4',
]);
const cache = new Map();

function texture(hash) {
  if (!cache.has(hash)) {
    const img = new Image();
    img.src = bundled.has(hash) ? '/assets/images/heads/' + hash + '.png'
      : 'https://textures.minecraft.net/texture/' + hash;
    cache.set(hash, img.decode().then(() => img).catch(() => null));
  }
  return cache.get(hash);
}

// Each side samples an 8×8 tile. The hat has its own, slightly larger cube.
export function head(player) {
  const box = document.createElement('span');
  box.className = 'head';
  box.setAttribute('aria-hidden', 'true');
  const model = document.createElement('span');
  model.className = 'model';
  box.append(model);
  const tiles = [[1,1,0,0], [2,1,0,90], [3,1,0,180], [0,1,0,-90], [1,0,90,0], [2,0,-90,0]];
  model.style.setProperty('--tone', parseInt(player.id.slice(0, 4), 16) % 360 + 'deg');
  function layer(overlay, image) {
    for (const [x,y,rx,ry] of tiles) {
      const tile = document.createElement('i');
      tile.style.transform = 'rotateX(' + rx + 'deg) rotateY(' + ry + 'deg) translateZ(.5em)' +
        (rx === -90 ? ' rotateX(180deg) rotateY(180deg)' : '');
      if (ry) tile.style.filter = 'brightness(.73)';
      if (rx === 90) tile.style.filter = 'brightness(1.2)';
      if (image) {
        const unit = image.naturalWidth / 8;
        tile.style.backgroundImage = 'url("' + image.src + '")';
        tile.style.backgroundSize = '800% ' + (image.naturalHeight / unit * 100) + '%';
        tile.style.backgroundPosition = -(x + (overlay ? 4 : 0)) + 'em ' + (-y) + 'em';
        tile.style.backgroundColor = 'transparent';
      } else if (!rx && !ry) tile.className = 'face';
      if (overlay) tile.style.transform = 'scale3d(1.12,1.12,1.12) ' + tile.style.transform;
      model.append(tile);
    }
  }
  layer(false);
  if (/^[a-f0-9]{40,64}$/.test(player.texture)) {
    texture(player.texture).then(img => {
      if (!img) return;
      model.replaceChildren();
      layer(false, img);
      layer(true, img);
    });
  }
  return box;
}
