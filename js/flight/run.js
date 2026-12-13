// Distances are in metres. Only crossing an object's plane can trigger a hit.
const lanes = [-1, 0, 1];
const choose = items => items[Math.floor(Math.random() * items.length)];
export const clamp = x => Math.max(0, Math.min(1, x));
export const ease = x => clamp(x) ** 2 * (3 - 2 * clamp(x));

export class Run {
  constructor() {
    this.distance = this.time = this.stars = this.shield = 0;
    this.lane = this.x = this.altitude = this.vertical = this.bank = this.until = 0;
    this.lives = 3;
    this.objects = [];
    this.particles = [];
    this.next = 62;
    this.row = 0;
    this.safe = 0;
    this.fill();
  }

  fill() {
    while (this.next < this.distance + 176) {
      // Always reserve one empty lane reachable from the previous opening in one move.
      const options = lanes.filter(lane => Math.abs(lane - this.safe) <= 1);
      const safe = this.row === 0 ? -1 : choose(options);
      const lanesToBlock = lanes.filter(lane => lane !== safe);
      const count = this.row > 2 && Math.random() < .65 ? 2 : 1;
      const blocked = count === 2 ? lanesToBlock : [this.row === 0 ? 0 : choose(lanesToBlock)];
      const gap = 30 + Math.random() * 5;
      for (let i = 1; i <= 4; i++) {
        const at = this.next - (5 - i) * gap / 6;
        this.objects.push({ kind: 'star', at, lane: safe });
      }
      for (const lane of blocked) {
        const kind = this.row === 0 ? 'rise' : choose(['tower', 'rise', 'dive']);
        this.objects.push({ kind, at: this.next, lane });
      }
      this.next += gap;
      this.safe = safe;
      this.row++;
    }
  }

  steer(direction) {
    if (direction === 'left' || direction === 'right') {
      this.lane = Math.min(1, Math.max(-1, this.lane + (direction === 'left' ? -1 : 1)));
    } else {
      this.vertical = direction === 'up' ? 1 : -1;
      this.until = this.time + .87;
    }
  }

  encounter(item) {
    const close = Math.abs(this.x - item.lane);
    if (item.kind === 'star') {
      if (close > .52 || Math.abs(this.altitude) > .67) return;
      this.stars++;
    } else {
      if (this.shield > 0 || close > .58) return;
      if (item.kind === 'rise' && this.altitude > .54) return;
      if (item.kind === 'dive' && this.altitude < -.54) return;
      this.lives--;
      this.shield = 1.65;
    }
    item.hit = true;
    this.particles.push({ x: this.x, y: this.altitude, age: 0, gold: item.kind === 'star' });
  }

  step(dt) {
    if (!this.lives) return;
    this.time += dt;
    this.shield = Math.max(0, this.shield - dt);
    const speed = 15 + Math.min(14, this.distance / 47);
    const from = this.distance;
    this.distance += dt * speed;
    if (this.time > this.until) this.vertical = 0;
    this.x += (this.lane - this.x) * (1 - Math.exp(-13 * dt));
    this.bank += (this.lane - this.x - this.bank) * (1 - Math.exp(-10 * dt));
    this.altitude += (this.vertical - this.altitude) * (1 - Math.exp(-10 * dt));
    for (const p of this.particles) p.age += dt;
    this.particles = this.particles.filter(p => p.age < .55);
    for (const item of this.objects) {
      if (item.at > from && item.at <= this.distance) this.encounter(item);
    }
    while (this.objects[0].at < this.distance - 13) this.objects.shift();
    this.fill();
  }
}
