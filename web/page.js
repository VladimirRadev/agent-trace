// Which runs the page shows. Everything said about a run is in its trace.
{
  const $ = (id) => document.getElementById(id), run = (task, seed, version) => TRACES.find((t) => t.task === task && t.seed === seed && t.release.endsWith('@' + version))
  const name = (t) => `Task ${t.task}, seed ${t.seed}, release ${t.release.split('@')[1]}, trace ${t.trace_id.slice(0, 8)}`
  const stuck = run('T16', 1, '1.0.0'), fixed = run('T16', 1, '1.3.0'), fine = run('T01', 1, '1.0.0')
  $('who').textContent = name(stuck)
  new View($('stuck'), stuck, { name: 'the run that gets stuck', before: '“Plan 16 July 2027 for string orchestra: 4 pieces by 4 different composers, exactly 60 minutes in total.”' })
  new View($('fixed'), fixed, { name: 'the same task after the fix', axis: false, before: name(fixed) + '.' })
  $('limit').textContent = 'A wrong answer that was reached without repeating anything plays a clean tune. Here the agent told the user that the programme lasts 43 minutes. It lasts 63, and the wish was 40 to 45. Loops over a whole group of calls are hard to notice too: the tune walks back over notes it has already played.'
  new View($('fine'), fine, { name: 'the wrong run that sounds fine', axis: false })
}
