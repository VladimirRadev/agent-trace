// Sentry spans of one trace -> notes -> sound samples. Pure functions, no Web Audio, so the page, the tests and the
// video use the same code. The rules are in docs/sound-rules.md.
(function (root) {
  const SPEED = 4, GRID = 0.125, STRUM = 0.04, RING = 0.4, RATE = 44100
  // Grieg, "Morning Mood" (1875), first 24 notes, moved to G major so it sits inside the staff, as MIDI numbers
  const TUNE = [74, 71, 69, 67, 69, 71, 74, 71, 69, 67, 69, 71, 69, 71, 74, 71, 74, 76, 71, 76, 74, 71, 69, 67]
  const HOME = [43, 50, 59, 67]

  const sorted = (v) => Array.isArray(v) ? v.map(sorted)
    : v && typeof v === 'object' ? Object.fromEntries(Object.keys(v).sort().map((k) => [k, sorted(v[k])])) : v
  function callKey(span) {
    try { return span.tool + ' ' + JSON.stringify(sorted(JSON.parse(span.args || '{}'))) } catch { return span.tool + ' ' + span.args }
  }

  function score(trace) {
    const spans = [...trace.spans].sort((a, b) => a.start - b.start)
    const agent = spans.find((s) => s.op === 'invoke_agent')
    const seen = new Map(), notes = []
    let turn = -1, inTurn = 0, turnStart = 0
    for (const s of spans) {
      const t = (s.start - agent.start) / SPEED, d = (s.end - s.start) / SPEED
      if (s.op === 'chat') {
        turn++; inTurn = 0
        const loud = Math.min(1, Math.max(0, Math.log2(Math.max(1, s.input_tokens || 1) / 500) / 7)) // 500 tokens = quiet, 64,000 = full
        notes.push({ kind: 'model', t, d, midi: [43, 50], gain: 0.25 + 0.75 * loud, span: s, turn })
      } else if (s.op === 'execute_tool') {
        const key = callKey(s), before = seen.get(key)
        const n = before ? before.n : seen.size
        if (inTurn === 0) turnStart = Math.round(t / GRID) * GRID
        const note = { kind: s.status === 'error' ? 'error' : before ? 'repeat' : 'tool', t: turnStart + STRUM * inTurn++, d: Math.max(d, RING),
          n, times: before ? ++before.times : 1, midi: [TUNE[n % TUNE.length]], gain: 1, span: s, turn }
        if (!before) seen.set(key, { n, times: 1 })
        if (note.kind === 'error') note.midi.push(note.midi[0] - 1)
        notes.push(note)
      }
    }
    const end = (agent.end - agent.start) / SPEED
    if (agent.status !== 'error') notes.push({ kind: 'end', t: Math.max(end, turnStart + GRID), d: 2.5, midi: HOME, gain: 0.8, span: agent, turn })
    return { notes, end, length: end + 3 }
  }

  // --- sound ---------------------------------------------------------------------------------------------------------
  const hz = (m) => 440 * 2 ** ((m - 69) / 12)
  function partial(out, from, count, freq, amp, decay, attack, release) {
    // one decaying sine by rotation, cheap enough for thousands of partials
    const w = 2 * Math.PI * freq / RATE, c = Math.cos(w), s = Math.sin(w), k = Math.exp(-1 / (decay * RATE))
    let x = 0, y = 1, a = amp
    const up = attack * RATE, down = release * RATE
    for (let i = 0; i < count && from + i < out.length; i++) {
      const env = Math.min(1, i / up) * Math.min(1, (count - i) / down)
      out[from + i] += x * a * env
      const nx = x * c + y * s; y = y * c - x * s; x = nx; a *= k
    }
  }
  function render({ notes, length }) {
    const out = new Float32Array(Math.ceil(length * RATE))
    for (const n of notes) {
      const from = Math.round(n.t * RATE)
      for (const m of n.midi) {
        const f = hz(m)
        if (n.kind === 'model') for (const [h, a] of [[1, 1], [2, 0.5], [3, 0.22], [4, 0.1]])
          partial(out, from, Math.max(1, Math.round(n.d * RATE)), f * h, 0.1 * n.gain * a, 60, Math.min(0.08, n.d / 3), Math.min(0.12, n.d / 3))
        else {
          const long = n.kind === 'end' ? 2.6 : n.d + 0.9
          for (const [h, a, q] of [[1, 1, 1], [2.001, 0.45, 0.6], [3.004, 0.22, 0.4], [4.01, 0.12, 0.28], [6.03, 0.05, 0.12]])
            partial(out, from, Math.round(long * RATE), f * h, (n.kind === 'end' ? 0.12 : 0.26) * n.gain * a, (0.5 + n.d) * q, 0.004, 0.25)
        }
      }
    }
    // a small room: four echoes feeding back
    const wet = new Float32Array(out.length)
    for (const [ms, g] of [[29.7, 0.74], [37.1, 0.72], [41.1, 0.7], [43.7, 0.69]]) {
      const d = Math.round(ms * RATE / 1000), line = new Float32Array(d); let low = 0
      for (let i = 0; i < out.length; i++) { const v = line[i % d]; low += 0.45 * (v - low); line[i % d] = out[i] * 0.25 + low * g; wet[i] += v }
    }
    // fixed output level for every run: a run is never made louder or quieter to fit
    for (let i = 0; i < out.length; i++) out[i] = Math.tanh((out[i] + 0.32 * wet[i]) * 1.1)
    return out
  }

  root.Score = { score, render, callKey, TUNE, RATE, SPEED }
  if (typeof module !== 'undefined') module.exports = root.Score
})(typeof window === 'undefined' ? globalThis : window)
