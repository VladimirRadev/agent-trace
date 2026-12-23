// The five sounds, each with its small picture on the staff. Text and shapes only, no data.
(function () {
  const bar = (x, y, w, c = 'bar on') => `<rect class="${c}" x="${x}" y="${y}" width="${w}" height="11" rx="1.5"/>`
  const staff = [3, 15, 27, 39, 51].map((y) => `<line class="staff" x1="0" x2="240" y1="${y}" y2="${y}"/>`).join('')
  const RULES = [
    ['New work moves the tune on', 'Each tool call the agent has not made before plays the next note of the melody.', bar(20, 10, 26) + bar(58, 22, 26) + bar(96, 28, 26) + bar(134, 34, 26) + bar(172, 28, 26)],
    ['The same call again plays its old note', 'Same tool, same arguments, same note. An agent that is stuck cannot get past it.', bar(20, 10, 26) + bar(58, 22, 26) + bar(96, 22, 26, 'bar repeat on') + bar(134, 22, 26, 'bar repeat on') + bar(172, 22, 26, 'bar repeat on') + '<path class="tie" d="M71 20Q90 10 109 20M109 20Q128 10 147 20M147 20Q166 10 185 20"/>'],
    ['A failed call is a wrong note', 'The note sounds together with the half tone below it.', bar(20, 10, 26) + bar(58, 22, 26) + bar(96, 28, 26, 'bar error on') + bar(134, 34, 26)],
    ['The model is the low sound', 'It lasts as long as the model call, and it is louder when more tokens go in.', '<rect class="model on" x="20" y="24" width="50" height="7"/><rect class="model on" x="73" y="24" width="38" height="12"/><rect class="model on" x="114" y="24" width="84" height="19"/>'],
    ['The home chord is an answer', 'It sounds when the agent finished with an answer. It does not say that the answer was right.', bar(20, 28, 26) + bar(58, 34, 26) + '<rect class="bar on" x="150" y="3" width="6" height="48"/>'],
  ]
  document.getElementById('rules').innerHTML = RULES.map(([t, d, s], i) => `<li><svg class="note" viewBox="0 0 240 54" preserveAspectRatio="xMinYMid meet" aria-hidden="true">${i === 3 ? '' : staff}${s}</svg><b>${t}</b><p>${d}</p></li>`).join('')
})()
