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
