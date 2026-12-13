'use strict';

function galleryImage(value, allowedRoot) {
  if (typeof value !== 'string') return null;
  try {
    const url = new URL(value, document.baseURI);
    const root = new URL(allowedRoot, document.baseURI);
    if (!['http:', 'https:'].includes(url.protocol) || url.origin !== root.origin ||
        url.username || url.password || !url.pathname.startsWith(root.pathname) || url.search || url.hash) return null;
    const name = decodeURIComponent(url.pathname.slice(root.pathname.length));
    if (!name || name.startsWith('.') || /[\\/\x00-\x1f\x7f]/.test(name) || !/\.(png|jpe?g|webp)$/i.test(name)) return null;
    return url.href;
  } catch { return null; }
}

// Share horizontal swipes between the homepage reel and the open photo.
function bindGallerySwipe(surface, step) {
  let start = null;
  surface.addEventListener('touchstart', event => {
    start = event.touches.length === 1 && !event.target.closest('button') &&
      !(window.visualViewport?.scale > 1) ? event.touches[0] : null;
  }, { passive: true });

  surface.addEventListener('touchcancel', () => { start = null; }, { passive: true });
  surface.addEventListener('touchend', event => {
    const first = start;
    start = null;
    if (!first || event.touches.length || event.changedTouches.length !== 1) return;
    const last = event.changedTouches[0];
    if (last.identifier !== first.identifier) return;
    const dx = last.clientX - first.clientX;
    const dy = last.clientY - first.clientY;
    if (Math.abs(dx) < 30 || Math.abs(dx) <= Math.abs(dy) * 1.25) return;

    // A swipe on a linked thumbnail must not also open it.
    if (event.cancelable) event.preventDefault();
    step(dx < 0 ? 1 : -1);
  }, { passive: false });
}
