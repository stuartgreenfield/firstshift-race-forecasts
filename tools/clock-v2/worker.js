/* FirstShift Race forecast clock, alarm and watchdog.
   Version 1 ("A plus", Stuart 30 Nov 2026 11:38; alarm "L1 phone push" 11:40): every 15 minutes start the "Race forecasts" workflow
   (collect.yml, clock=true) unless a run is going; push to Stuart's phone (ntfy) when the forecasts are over 7 hours old.
   Version 2, stage 1 watchdog (FORECASTS window, Stuart 8 Dec 2026 07:44 "1. You take over mac and create"; plan
   Records/FORECAST-STAGE1-PLAN-2026-12-08.md). Why: on 7 to 8 Dec one run (47899792457) sat "queued" with no jobs for 12 hours; version 1
   read it as "a run is going" and started nothing all night. Version 2 ticks every 5 minutes and FIXES first, ALERTS second:
   1. GHOST: a run of main "queued" over 20 minutes with no job at all: tries cancel, force-cancel and delete, and whatever GitHub says,
      no longer counts it as going, so a fresh run is started past it.
   2. STUCK: a run of main going over 100 minutes: cancel (then force-cancel), and start a fresh run past it.
   3. START: on the quarter-hour ticks (as version 1) a run with clock=true, unless a real run of main is going or began in the last 12
      minutes. The workflow's gate still decides whether it collects. Runs from other branches (tests) never block or count.
   4. BEHIND: when Race live or test serve forecasts older than the published ones (branch site) for over 90 minutes and no run is going,
      starts a copy only run (input copy_only, needs stage 1 part B on main; until then GitHub refuses it and /check says so).
   5. ALARM (ntfy, the existing topic), only when fixing has not worked: forecasts over 7 hours old (first tick past 7 h, then every 6 h,
      as version 1), or Race still behind 3 hours after publishing (once). No storage: every rule is worked out from times alone.
   Secrets and variables (set by Stuart in Cloudflare, never in this file):
     GH_TOKEN    fine-grained GitHub token, repository firstshift-race-forecasts only, "Actions: Read and write"
     NTFY_TOPIC  the private ntfy topic name his phone is subscribed to
   Cron Trigger: every 5 minutes. /check shows what a tick would do now and changes nothing. */
const REPO = 'stuartgreenfield/firstshift-race-forecasts', WF = 'collect.yml', BR = 'main';
const SITE = 'https://raw.githubusercontent.com/' + REPO + '/site/status.json';
const RACE = { live: 'https://firstshift-race.pages.dev/status.json', test: 'https://test.firstshift-race.pages.dev/status.json' };
const STALE_H = 7, REPEAT_H = 6, TICK_MIN = 5, GHOST_MIN = 20, STUCK_MIN = 100, RECENT_MIN = 12, BEHIND_MIN = 90, BEHIND_ALARM_MIN = 180;
const MIN = 60000;
const gh = (env, path, init = {}) => fetch('https://api.github.com/repos/' + REPO + path, { ...init, headers: { authorization: 'Bearer ' + env.GH_TOKEN, accept: 'application/vnd.github+json', 'user-agent': 'firstshift-race-forecast-clock', 'x-github-api-version': '2022-11-28', ...(init.headers || {}) } });
const ageMin = t => (Date.now() - Date.parse(t)) / MIN;
const builtMs = b => Date.parse(String(b).replace(/Z?$/, 'Z'));
async function builtOf(url) {
  const r = await fetch(url + '?t=' + Date.now(), { cf: { cacheTtl: 0 } });
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return (await r.json()).built;
}
async function ntfy(env, dry, title, body) {
  if (dry || !env.NTFY_TOPIC) return ' (would alert' + (env.NTFY_TOPIC ? '' : ', no NTFY_TOPIC set') + ')';
  const r = await fetch('https://ntfy.sh/' + encodeURIComponent(env.NTFY_TOPIC), { method: 'POST', headers: { Title: title, Priority: 'high', Tags: 'warning' }, body });
  return r.ok ? ' (alert sent)' : ' (ntfy said ' + r.status + ')';
}
async function tryAll(env, id, steps) {   // steps: [label, method, path]; stops at the first GitHub accepts
  const said = [];
  for (const [label, method, path] of steps) {
    const r = await gh(env, '/actions/runs/' + id + path, { method });
    said.push(label + ' ' + r.status); if (r.ok) break;
  }
  return said.join(', ');
}
/* 1 and 2: look at the newest runs of main; fix ghosts and stuck runs; return what still really counts as going or recent */
async function watch(env, dry, out) {
  const r = await gh(env, '/actions/workflows/' + WF + '/runs?branch=' + BR + '&per_page=10'); if (!r.ok) throw new Error('GitHub runs ' + r.status);
  const runs = ((await r.json()).workflow_runs || []).filter(x => x.event !== 'push');
  let going = null;
  for (const x of runs) {
    if (x.status === 'completed') { if (!going && ageMin(x.created_at) < RECENT_MIN) going = x; continue; }
    const age = ageMin(x.created_at);
    if (x.status === 'queued' && age > GHOST_MIN) {
      const j = await gh(env, '/actions/runs/' + x.id + '/jobs?per_page=1'); const jobs = j.ok ? (await j.json()).total_count : -1;
      if (jobs === 0) {
        out.push('ghost: run ' + x.id + ' queued ' + Math.round(age) + ' min with no job, ignored' + (dry ? ' (would cancel, force-cancel, delete)' :
          ': ' + await tryAll(env, x.id, [['cancel', 'POST', '/cancel'], ['force-cancel', 'POST', '/force-cancel'], ['delete', 'DELETE', '']])));
        continue;
      }
    }
    if (x.status === 'in_progress' && age > STUCK_MIN) {
      out.push('stuck: run ' + x.id + ' going ' + Math.round(age) + ' min, ignored' + (dry ? ' (would cancel)' :
        ': ' + await tryAll(env, x.id, [['cancel', 'POST', '/cancel'], ['force-cancel', 'POST', '/force-cancel']])));
      continue;
    }
    if (!going) going = x;
  }
  return going;
}
async function dispatch(env, dry, inputs, what) {
  if (dry) return 'would start ' + what;
  const r = await gh(env, '/actions/workflows/' + WF + '/dispatches', { method: 'POST', body: JSON.stringify({ ref: BR, inputs }) });
  return r.status === 204 ? 'started ' + what : 'could not start ' + what + ': GitHub said ' + r.status + ' ' + (await r.text()).slice(0, 160);
}
async function tick(env, dry, now = new Date()) {
  const out = [], quarter = now.getUTCMinutes() % 15 < TICK_MIN;
  let going = null, watched = false;
  try { going = await watch(env, dry, out); watched = true; } catch (e) { out.push('watch failed: ' + e.message); }
  /* 3: the collection start, on the quarter-hour ticks only */
  if (watched) {
    if (going) out.push('a run is going or began at ' + going.created_at + ' (' + going.status + ', ' + going.id + '): nothing to start');
    else if (quarter || dry) out.push(await dispatch(env, dry, { clock: 'true' }, 'a run (clock=true); the gate decides whether it collects') + (quarter ? '' : ' (next quarter-hour tick)'));
    else out.push('no run going; next start at the quarter-hour tick');
  }
  /* 4 and 5: Race behind the published forecasts, and the alarms */
  let site = null;
  try { site = await builtOf(SITE); } catch (e) { out.push('could not read the published status.json: ' + e.message); }
  if (site) {
    const sAge = (Date.now() - builtMs(site)) / MIN;
    if (!(sAge >= 0)) out.push('published status.json has no time: ' + site);
    else {
      const msg = 'published forecasts built ' + site + ', ' + (sAge / 60).toFixed(1) + ' h ago';
      if (sAge < STALE_H * 60) out.push('fresh: ' + msg);
      else {
        const due = (sAge - STALE_H * 60) % (REPEAT_H * 60) < TICK_MIN;
        out.push((due ? 'stale, alert due: ' : 'stale, already told: ') + msg + (due ? await ntfy(env, dry, 'Race forecasts not updating',
          'FirstShift Race: the newest forecasts were built ' + site + ' UTC, ' + Math.floor(sAge / 60) + ' hours ago. The watchdog could not get a collection through. Check firstshift-race-forecasts, Actions, or ask the FORECASTS window.') : ''));
      }
      const behind = [];
      for (const [name, url] of Object.entries(RACE)) {
        try { const b = await builtOf(url); if (builtMs(b) < builtMs(site)) behind.push(name + ' has ' + b); else out.push(name + ': up to date (' + b + ')'); }
        catch (e) { out.push(name + ': could not read (' + e.message + ')'); }
      }
      if (behind.length) {
        const line = 'Race behind: ' + behind.join(', ') + ' (published ' + site + ', ' + Math.round(sAge) + ' min ago)';
        if (sAge < BEHIND_MIN) out.push(line + ': within ' + BEHIND_MIN + ' min, the run copies it');
        else if (going && watched) out.push(line + ': a run is going, it copies it');
        else out.push(line + ': ' + (watched ? await dispatch(env, dry, { copy_only: 'true' }, 'a copy only run') : 'not fixed, runs unknown'));
        if (sAge >= BEHIND_ALARM_MIN && sAge - BEHIND_ALARM_MIN < TICK_MIN)
          out.push('Race still behind after ' + BEHIND_ALARM_MIN / 60 + ' h' + await ntfy(env, dry, 'Race forecasts not reaching the app',
            'FirstShift Race: forecasts built ' + site + ' UTC are published but ' + behind.join(', ') + '. The watchdog tried a copy. Ask the FORECASTS window.'));
      }
    }
  }
  return out.join('\n');
}
export default {
  async scheduled(ev, env, ctx) { ctx.waitUntil(tick(env, false, new Date(ev.scheduledTime)).then(t => console.log(t))); },
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname === '/check') return new Response(await tick(env, true) + '\n', { headers: { 'content-type': 'text/plain; charset=utf-8' } });
    return new Response('FirstShift Race forecast clock and watchdog (version 2, 8 Dec 2026). /check shows what the next tick would do and changes nothing.\n', { headers: { 'content-type': 'text/plain; charset=utf-8' } });
  }
};
export { tick };
