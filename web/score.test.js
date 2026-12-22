const test = require('node:test'), assert = require('node:assert')
const { score, render, TUNE, RATE } = require('./score.js')

const tool = (start, args, extra = {}) => ({ op: 'execute_tool', tool: 'get_work', args, start, end: start + 0.001, status: 'ok', ...extra })
const chat = (start, end, input_tokens = 1000) => ({ op: 'chat', start, end, input_tokens, status: 'ok' })
const run = (spans, status = 'ok') => ({ spans: [{ op: 'invoke_agent', start: 100, end: 112, status }, ...spans] })
const tune = (s) => s.notes.filter((n) => 'n' in n)

test('new calls walk through the tune, a repeat plays its old note', () => {
  const s = score(run([chat(100, 102), tool(102, '{"a":1,"b":2}'), chat(102, 104), tool(104, '{"a":2}'), chat(104, 106), tool(106, '{"b":2,"a":1}')]))
  assert.deepEqual(tune(s).map((n) => [n.kind, n.midi[0], n.times]), [['tool', TUNE[0], 1], ['tool', TUNE[1], 1], ['repeat', TUNE[0], 2]])
})
test('four seconds of the run are one second of music, and the clock waits one beat for a short call', () => {
  const s = score(run([chat(100, 104), tool(104, '{}'), chat(104.001, 112)]))
  assert.deepEqual(s.notes.map((n) => +n.t.toFixed(2)), [0, 1, 1.25, 3.25])
  assert.equal(+s.end.toFixed(3), 3.25)
})
test('calls of one model answer play one after another', () => {
  const s = score(run([chat(100, 104), tool(104, '{"a":1}'), tool(104.001, '{"a":2}'), chat(104.002, 108), tool(108, '{"a":3}')]))
  assert.deepEqual(tune(s).map((n) => +n.t.toFixed(2)), [1, 1.25, 2.5])
})
test('an error adds the half tone below; a run without an answer has no home chord', () => {
  const s = score(run([chat(100, 104), tool(104, '{}', { status: 'error' })], 'error'))
  assert.deepEqual(tune(s)[0].midi, [TUNE[0], TUNE[0] - 1])
  assert.ok(!s.notes.some((n) => n.kind === 'end'))
})
test('the score never looks at the grade', () => {
  const t = run([chat(100, 104), tool(104, '{}')])
  assert.deepEqual(score({ ...t, correct: true }), score({ ...t, correct: false }))
})
test('the sound is finite, not silent and not clipped', () => {
  const out = render(score(run([chat(100, 104), tool(104, '{}'), chat(104, 111, 60000)])))
  let peak = 0; for (const v of out) peak = Math.max(peak, Math.abs(v))
  assert.ok(peak > 0.05 && peak < 1, String(peak)); assert.ok(Math.abs(out.length - 6.25 * RATE) < 99)
})
