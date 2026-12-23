// Draws one trace as a piano roll on a staff and plays it. Needs score.js and traces.js before it.
(function () {
  const NS = 'http://www.w3.org/2000/svg'
  const el = (name, attrs = {}, parent) => { const e = document.createElementNS(NS, name); for (const k in attrs) e.setAttribute(k, attrs[k]); parent?.append(e); return e }
  const LINES = [64, 67, 71, 74, 77] // E4 G4 B4 D5 F5, the five lines of the treble staff
  const DEGREE = { 0: 0, 2: 1, 4: 2, 5: 3, 7: 4, 9: 5, 11: 6 }
  const step = (midi) => Math.floor(midi / 12) * 7 + (DEGREE[midi % 12] ?? DEGREE[midi % 12 + 1])
  let audio, volume, playing

  const say = { get_work: 'read one work', search_works: 'search the library', get_composer: 'look up a composer', check_parts: 'check the parts', last_played: 'ask when it was last played', save_programme: 'save the programme' }
  function args(span) {
    try { return Object.values(JSON.parse(span.args || '{}')).map((v) => Array.isArray(v) ? v.join(', ') : v).join(', ') } catch { return span.args }
  }
  const nth = (n) => n + (n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th')
  function words(note) { // what is heard, for people who do not hear it: [text, is it a wrong or repeated note]
    if (note.kind === 'model') return [`The low note: the model is working (${(note.span.input_tokens ?? 0).toLocaleString('en')} tokens in).`]
    if (note.kind === 'end') return ['The home chord: the agent gave its answer.']
    const call = `${say[note.span.tool] ?? note.span.tool} (${args(note.span)})`
    if (note.kind === 'error') return [`A wrong note: this call failed: ${call}.`, true]
    if (note.kind === 'repeat') return [`The same note again: ${call}, asked for the ${nth(note.times)} time.`, true]
    return [`The next note of the tune: ${call}.`]
  }

  class View {
    constructor(figure, trace, opts = {}) {
      this.figure = figure; this.trace = trace; this.opts = opts
      this.score = Score.score(trace)
      const agent = trace.spans.find((s) => s.op === 'invoke_agent'); this.took = Math.round(agent.end - agent.start)
      figure.classList.add('score')
      figure.innerHTML = `<div class="sheet"><svg role="img"></svg><button class="play" type="button"></button></div><p class="said" aria-live="polite"></p>
        <div class="tools"><label>Volume <input type="range" min="0" max="1" step="0.01" value="0.8"></label><span class="time"></span></div>`
      this.svg = figure.querySelector('svg'); this.button = figure.querySelector('.play'); this.said = figure.querySelector('.said'); this.time = figure.querySelector('.time')
      this.svg.setAttribute('aria-label', opts.label ?? this.summary())
      this.said.textContent = opts.before ?? this.summary()
      this.icon(false)
      this.button.onclick = () => playing === this ? this.stop() : this.play()
      const v = figure.querySelector('input'); v.oninput = () => { if (volume) volume.gain.value = +v.value; document.querySelectorAll('.score input').forEach((o) => { o.value = v.value }) }
      new ResizeObserver(() => this.draw()).observe(figure.querySelector('.sheet'))
      this.draw(); this.clock(0)
    }
    summary() {
      const n = this.score.notes.filter((x) => 'n' in x), again = n.filter((x) => x.times > 1).length, bad = n.filter((x) => x.kind === 'error').length
      return `${n.length} tool calls: ${n.length - again} new, ${again} repeated, ${bad} failed.`
    }
    icon(on) {
      this.button.innerHTML = on ? '<svg viewBox="0 0 10 10"><path d="M1 1h3v8H1zM6 1h3v8H6z"/></svg>' : '<svg viewBox="0 0 10 10"><path d="M2 .6 9.4 5 2 9.4z"/></svg>'
      this.button.setAttribute('aria-label', on ? 'Stop' : `Play ${this.opts.name ?? 'this run'}`)
    }
    clock(t) { const f = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`; this.time.textContent = `${f(Math.min(t, this.score.end))} of ${f(this.score.end)}. The run took ${this.took} seconds.` }
    draw() {
      const box = this.svg.parentNode, W = box.clientWidth; if (!W) return
      const small = W < 640, gap = small ? 15 : Math.min(26, W / 44), play = small ? 64 : gap * 5.2, left = play + (small ? 16 : 34), top = gap * 2.6
      const y = (midi) => top + (step(77) - step(midi)) * gap / 2 // centre of a note
      const x = (t) => left + t / this.score.end * (W - left - 8)
      const base = y(64) + gap * 1.7, H = base + gap * 2.3
      this.x = x
      box.style.setProperty('--play', play + 'px'); box.style.setProperty('--mid', y(71) + 'px')
      this.svg.setAttribute('viewBox', `0 0 ${W} ${H}`); this.svg.style.height = H + 'px'; this.svg.replaceChildren()
      for (const m of LINES) el('line', { class: 'staff', x1: 0, x2: W, y1: y(m), y2: y(m) }, this.svg)
      const firsts = new Map(), ties = el('g', {}, this.svg)
      const next = this.score.notes.filter((n) => 'n' in n)
      for (const note of this.score.notes) {
        if (note.kind === 'model') {
          const h = gap * 0.35 + gap * 1.5 * (note.gain - 0.25) / 0.75
          note.el = el('rect', { class: 'model', x: x(note.t), y: base, width: Math.max(1, x(note.t + note.d) - x(note.t) - 1.5), height: h }, this.svg)
        } else if (note.kind === 'end') {
          note.el = el('path', { class: 'bar', d: `M${W - 6} ${y(77)}V${y(64)}h6V${y(77)}z` }, this.svg)
        } else {
          const i = next.indexOf(note), room = i + 1 < next.length ? x(next[i + 1].t) - x(note.t) - 1.5 : 99
          const w = Math.max(small ? 3 : 5, Math.min(x(note.t + note.d) - x(note.t), room)), cy = y(note.midi[0])
          note.el = el('rect', { class: 'bar ' + note.kind, x: x(note.t), y: cy - gap * 0.4, width: w, height: gap * 0.8, rx: 1.5 }, this.svg)
          if (note.times > 1) {
            const from = firsts.get(note.n), to = x(note.t) + w / 2, lift = Math.min(gap * 2, 6 + (to - from) * 0.16)
            el('path', { class: 'tie', d: `M${from} ${cy - gap * 0.5}Q${(from + to) / 2} ${cy - gap * 0.5 - lift} ${to} ${cy - gap * 0.5}` }, ties)
          }
          firsts.set(note.n, x(note.t) + w / 2)
        }
      }
      if (this.opts.axis !== false) {
        const t = el('text', { class: 'axis', x: left, y: base + gap * 2.2 }, this.svg); t.textContent = small ? 'bars: tool calls. below: the model' : 'each bar on the staff is a tool call; the band below is the model, thicker with more tokens'
      }
      this.head = el('line', { class: 'head', y1: top - gap * 1.8, y2: base + gap, x1: left, x2: left, visibility: playing === this ? 'visible' : 'hidden' }, this.svg)
      this.show(this.at ?? 0)
    }
    show(t) { // everything that has sounded is inked
      this.at = t
      for (const n of this.score.notes) n.el?.classList.toggle('on', t > 0 && n.t <= t || this.done === true)
      const px = this.x(Math.min(t, this.score.end)); this.head.setAttribute('x1', px); this.head.setAttribute('x2', px)
    }
    async play() {
      playing?.stop()
      audio ??= new AudioContext({ sampleRate: Score.RATE }); await audio.resume()
      if (!volume) { volume = audio.createGain(); volume.connect(audio.destination) }
      volume.gain.value = +this.figure.querySelector('input').value
      if (!this.buffer) { const s = Score.render(this.score); this.buffer = audio.createBuffer(1, s.length, Score.RATE); this.buffer.copyToChannel(s, 0) }
      this.source = audio.createBufferSource(); this.source.buffer = this.buffer; this.source.connect(volume)
      const start = audio.currentTime + 0.05; this.source.start(start); playing = this; this.done = false
      this.icon(true); this.head.setAttribute('visibility', 'visible'); let last
      const loud = (n) => n.kind === 'error' ? 3 : n.kind === 'repeat' ? 2 : n.kind === 'model' ? 0 : 1
      const tick = () => {
        if (playing !== this) return
        const t = Math.max(0, audio.currentTime - start - (audio.outputLatency || 0)); this.show(t || 0.001); this.clock(t)
        const now = this.score.notes.filter((n) => n.t <= t && n.t > t - 0.6).sort((a, b) => loud(b) - loud(a) || b.t - a.t)[0]
        if (now && now !== last && !(now.kind === 'model' && last && t - last.t < 1.2)) { last = now; this.tell(now) }
        if (t > this.score.length) return this.stop(true)
        requestAnimationFrame(tick)
      }
      tick()
    }
    tell(note) {
      const [text, bad] = words(note); this.said.textContent = ''
      if (bad) { const i = text.indexOf(':'); const b = document.createElement('b'); b.textContent = text.slice(0, i); this.said.append(b, text.slice(i)) } else this.said.textContent = text
    }
    stop(finished) {
      try { this.source?.stop() } catch { /* already ended */ }
      playing = undefined; this.done = finished === true; this.icon(false); this.head.setAttribute('visibility', 'hidden')
      this.show(0); this.clock(finished ? this.score.end : 0); this.said.textContent = this.opts.after ?? this.opts.before ?? this.summary()
    }
  }
  window.View = View
})()
