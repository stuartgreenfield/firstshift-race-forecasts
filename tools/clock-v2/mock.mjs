const { tick } = await import('./worker.mjs');
const now = Date.now(), iso = m => new Date(now - m * 60000).toISOString(), b = m => new Date(now - m * 60000).toISOString().slice(0, 16) + 'Z';
let calls;
function setup({ runs, jobs = {}, site, live, test, deny = {} }) {
  calls = [];
  globalThis.fetch = async (url, init = {}) => {
    url = String(url); const m = init.method || 'GET'; calls.push(m + ' ' + url.replace('https://api.github.com/repos/stuartgreenfield/firstshift-race-forecasts', '').split('?t=')[0]);
    const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s });
    if (url.includes('/runs?branch')) return J({ workflow_runs: runs });
    const jm = url.match(/runs\/(\d+)\/jobs/); if (jm) return J({ total_count: jobs[jm[1]] ?? 3 });
    if (url.includes('/dispatches')) return new Response(null, { status: deny.dispatch || 204 });
    if (url.match(/runs\/\d+/)) return new Response('', { status: deny.fix || 202 });
    if (url.includes('raw.githubusercontent')) return J({ built: site });
    if (url.includes('test.firstshift')) return J({ built: test });
    if (url.includes('firstshift-race.pages.dev')) return J({ built: live });
    if (url.includes('ntfy')) return new Response('', { status: 200 });
    return new Response('?', { status: 500 });
  };
}
const env = { GH_TOKEN: 'x', NTFY_TOPIC: 't' }, q = new Date(Date.UTC(2026, 11, 8, 9, 0)), nq = new Date(Date.UTC(2026, 11, 8, 9, 5));
const cases = {
  'ghost then start': [{ runs: [{ id: 1, status: 'queued', created_at: iso(30), event: 'workflow_dispatch' }, { id: 2, status: 'completed', created_at: iso(60) }], jobs: { 1: 0 }, deny: { fix: 409 }, site: b(60), live: b(60), test: b(60) }, q],
  'queued 10 min not ghost': [{ runs: [{ id: 1, status: 'queued', created_at: iso(10) }], jobs: { 1: 0 }, site: b(60), live: b(60), test: b(60) }, q],
  'queued 30 min with jobs': [{ runs: [{ id: 1, status: 'queued', created_at: iso(30) }], jobs: { 1: 5 }, site: b(60), live: b(60), test: b(60) }, q],
  'stuck 110 min': [{ runs: [{ id: 3, status: 'in_progress', created_at: iso(110) }], site: b(60), live: b(60), test: b(60) }, q],
  'nothing, off quarter': [{ runs: [{ id: 2, status: 'completed', created_at: iso(60) }], site: b(60), live: b(60), test: b(60) }, nq],
  'behind 100 min': [{ runs: [{ id: 2, status: 'completed', created_at: iso(60) }], site: b(100), live: b(400), test: b(100) }, nq],
  'behind 182 min alarm': [{ runs: [{ id: 2, status: 'completed', created_at: iso(60) }], site: b(182), live: b(400), test: b(400) }, nq],
  'stale 7h01': [{ runs: [{ id: 2, status: 'completed', created_at: iso(60) }], site: b(421), live: b(421), test: b(421) }, nq],
  'stale 7h30 no repeat': [{ runs: [{ id: 2, status: 'completed', created_at: iso(60) }], site: b(450), live: b(450), test: b(450) }, nq],
};
for (const [name, [s, t]] of Object.entries(cases)) { setup(s); const o = await tick(env, false, t); console.log('== ' + name + '\n' + o + '\n   calls: ' + calls.filter(c => !c.startsWith('GET')).join(' | ')); }
