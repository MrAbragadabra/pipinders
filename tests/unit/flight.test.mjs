import test from 'node:test';
import assert from 'node:assert/strict';
import { Run } from '../../site/js/flight/run.js';

test('each row has a reachable path of stars, including at top speed', () => {
  const run = new Run();
  for (let row = 0; row < 300; row++) {
    const next = run.objects.filter(item => item.at > run.distance);
    const stars = next.slice(0, 4);
    const target = stars[0].lane;
    assert.ok(stars.every(s => s.kind === 'star' && s.lane === target));
    const obstacle = next[4];
    assert.notEqual(obstacle.kind, 'star');
    assert.ok(next.filter(o => o.at === obstacle.at).every(o => o.lane !== target));
    assert.ok(Math.abs(target - run.lane) <= 1);
    if (target !== run.lane) run.steer(target < run.lane ? 'left' : 'right');
    while (run.distance < obstacle.at && run.lives) run.step(1 / 30);
    assert.equal(run.lives, 3);
    assert.equal(run.stars, (row + 1) * 4);
    assert.ok(run.objects.length < 50);
  }
});

test('vertical dodges clear their own obstacle and return to cruise height', () => {
  for (const [direction, clear, crash] of [['up', 'rise', 'dive'], ['down', 'dive', 'rise']]) {
    const run = new Run();
    run.steer(direction);
    for (let i = 0; i < 12; i++) run.step(1 / 30);
    run.encounter({ kind: clear, lane: 0 });
    assert.equal(run.lives, 3);
    run.encounter({ kind: crash, lane: 0 });
    assert.equal(run.lives, 2);
    for (let i = 0; i < 42; i++) run.step(1 / 30);
    assert.ok(Math.abs(run.altitude) < .001);
  }
});

test('a crossed obstacle only hits once, with a cooldown and a terminal third hit', () => {
  const run = new Run();
  run.objects = [1, 2, 31, 62].map(at => ({ kind: 'tower', lane: 0, at }));
  run.next = 94;
  for (let i = 0; i < 25; i++) run.step(.05);
  assert.equal(run.lives, 2);
  for (let i = 0; i < 70; i++) run.step(.05);
  assert.equal(run.lives, 0);
  const distance = run.distance;
  run.step(.05);
  assert.equal(run.distance, distance);
});
