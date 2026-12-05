/* Cafe Compass - front-end logic (hash-routed pages: discover, cafe profile, leaderboards, offers, my diary) */
const D = DATA;
const $ = s => document.querySelector(s), C = new Map(D.cafes.map(c => [c.id, c]));
const ls = (k, v) => { try { if (v === undefined) return JSON.parse(localStorage.getItem(k)); localStorage.setItem(k, JSON.stringify(v)); } catch (e) { return null; } };
let uid = ls('cc_uid') || D.users[0].id;
const US = () => D.users.find(u => u.id == uid) || D.users[0];
const L = () => Object.assign({ fav: null, pf: null, rv: [], vis: [] }, ls('cc_u' + uid) || {});
const favs = () => L().fav || US().fav, prefs = () => L().pf || US().pref;
const today = () => new Date().toISOString().slice(0, 10);

/* ---------- scoring helpers ---------- */
const has = (c, n) => { const f = c.ft.find(x => x[0] == n); return f ? f[1] / 10 : 0; };
const cat = (c, ...n) => n.some(x => c.ca.includes(x)) ? 1 : 0;
const av = (...a) => a.reduce((x, y) => x + y, 0) / a.length;
const NEEDS = {
  wifi: ['Good Wi-Fi', c => av(has(c, 'Free WiFi'), c.sub[3] / 5)],
  quiet: ['Quiet', c => has(c, 'Quiet Zone')],
  cheap: ['Affordable', c => (5 - c.pl) / 4],
  power: ['Charging points', c => has(c, 'Power Outlets')],
  outdoor: ['Outdoor seating', c => Math.max(has(c, 'Outdoor Seating'), has(c, 'Garden Seating'), has(c, 'Rooftop View'))],
  coffee: ['Good coffee', c => c.sub[0] / 5],
  study: ['Study-friendly', c => av(has(c, 'Laptop Friendly'), has(c, 'Quiet Zone'), cat(c, 'Study Cafe', 'Campus Cafe'))],
  pets: ['Pet friendly', c => has(c, 'Pet Friendly')],
  music: ['Live music', c => has(c, 'Live Music')],
  photo: ['Photo spots', c => has(c, 'Photography Spots')],
  park: ['Parking', c => Math.max(has(c, 'Free Parking'), has(c, 'Valet Parking'))],
  late: ['Open late', c => has(c, 'Open Late')],
  games: ['Board games', c => has(c, 'Board Games')]
};
const match = (c, S) => Math.round(100 * av(...[...S].map(k => NEEDS[k][1](c))));
const prefMatch = c => { const p = prefs(); return p.length ? Math.round(100 * av(...p.map(n => has(c, n)))) : null; };
const VIBES = {
  study: ['Study', ['Study Cafe', 'Campus Cafe', 'Bookstore Cafe'], ['Quiet Zone']],
  work: ['Work', ['Co-working Cafe'], ['Laptop Friendly', 'Power Outlets']],
  meet: ['Meetings', ['Co-working Cafe', 'Hotel Lobby Cafe', 'Fine Dining Cafe'], ['Private Dining Room', 'Table Reservations']],
  date: ['Date', ['Couples Cafe', 'Rooftop Cafe', 'Lakeside Cafe'], ['Rooftop View', 'Lake View']],
  pets: ['Pet-friendly', ['Pet-Friendly Cafe', 'Cat Cafe'], ['Pet Friendly']],
  family: ['Family', ['Family Cafe', 'Kids Play Cafe'], ['Kids Friendly']],
  outdoor: ['Outdoor', ['Garden Cafe', 'Rooftop Cafe'], ['Outdoor Seating', 'Garden Seating']],
  late: ['Late-night', ['Late-Night Cafe'], ['Open Late']],
  budget: ['Budget', ['Chai Tapri', 'Quick Bites Counter'], []]
};
const vibeOk = (c, k) => { const v = VIBES[k]; return v[1].some(x => c.ca.includes(x)) || v[2].some(f => has(c, f) > 0) || (k == 'budget' && c.pl <= 1); };

/* ---------- availability (Open / Closed / Opening soon / Closing soon) ---------- */
const cl = (o, e) => e <= o ? e + 1440 : e;
function status(c, now = new Date()) {
  const d = now.getDay(), m = now.getHours() * 60 + now.getMinutes(), t = c.h[d], y = c.h[(d + 6) % 7];
  if (y) { const e = cl(...y); if (e > 1440 && m < e - 1440) return e - 1440 - m <= 60 ? ['closing', 'Closing soon'] : ['open', 'Open now']; }
  if (t) {
    const e = cl(...t);
    if (m >= t[0] && m < e) return e - m <= 60 ? ['closing', 'Closing soon'] : ['open', 'Open now'];
    if (m < t[0] && t[0] - m <= 60) return ['soon', 'Opening soon'];
  }
  return ['closed', 'Closed'];
}
const tm = x => { x %= 1440; let h = Math.floor(x / 60), m = x % 60, s = h < 12 ? 'am' : 'pm'; h = h % 12 || 12; return h + (m ? ':' + String(m).padStart(2, '0') : '') + s; };
const pr = p => `<b>${'₹'.repeat(p)}</b><i>${'₹'.repeat(4 - p)}</i>`;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const pop = c => c.vc + 3 * c.rc + 2 * c.fv, RANK = [...D.cafes].sort((a, b) => pop(b) - pop(a)).map(c => c.id);
const km = c => { if (!F.near) return 0; const R = Math.PI / 180, [a, b] = F.near, x = (c.lng - b) * R * Math.cos((c.lat + a) * R / 2), y = (c.lat - a) * R; return (Math.hypot(x, y) * 6371).toFixed(1); };
const toast = m => { const t = document.createElement('div'); t.className = 'toast'; t.textContent = m; document.body.append(t); setTimeout(() => t.remove(), 2600); };
function toggleFav(id) { const l = L(), f = [...favs()], i = f.indexOf(id); i < 0 ? f.push(id) : f.splice(i, 1); l.fav = f; ls('cc_u' + uid, l); toast(i < 0 ? 'Saved to favourites' : 'Removed from favourites'); route(true); }

/* ---------- discover page ---------- */
const F = { q: '', area: '', pr: new Set(), minR: 0, cu: '', ca: '', fac: new Set(), vibe: '', st: '', eco: 0, sort: 'rating', needs: new Set(), near: null, n: 24, facOpen: false };
let SHOWN = [];
function filt() {
  const q = F.q.toLowerCase();
  const r = D.cafes.filter(c => {
    if (q && !(c.n + c.ar + c.ad + c.d + c.cu + c.ca).toLowerCase().includes(q)) return false;
    if (F.area && c.ar != F.area) return false;
    if (F.pr.size && !F.pr.has(c.pl)) return false;
    if (c.r < F.minR) return false;
    if (F.cu && !c.cu.includes(F.cu)) return false;
    if (F.ca && !c.ca.includes(F.ca)) return false;
    for (const f of F.fac) if (!has(c, f)) return false;
    if (F.vibe && !vibeOk(c, F.vibe)) return false;
    if (c.eco < F.eco) return false;
    if (F.st) { const s = status(c)[0]; if (F.st == 'open' ? !(s == 'open' || s == 'closing') : s != F.st) return false; }
    return true;
  });
  const k = F.needs.size && F.sort == 'match' ? 'match' : F.sort;
  const sc = { match: c => -match(c, F.needs), rating: c => -c.r, price: c => c.pl * 1e4 + c.cost, dist: c => +km(c), eco: c => -c.eco, popular: c => -pop(c) }[k] || (c => -c.r);
  return r.sort((a, b) => sc(a) - sc(b));
}
function card(c, mo, rm) {
  const s = status(c), m = mo ?? (F.needs.size ? match(c, F.needs) : null), f = favs().includes(c.id);
  return `<article class="card"><a class="tile t${c.id % 5}" href="#/cafe/${c.id}">${esc(c.n[0])}${m != null ? `<em class="mt">${m}% match</em>` : ''}<span class="st ${s[0]}">${s[1]}</span></a>
<div class="cb"><h3><a href="#/cafe/${c.id}">${esc(c.n)}</a></h3><p class="sub">${esc(c.ar)}${F.near ? ` · ${km(c)} km` : ''} · ${pr(c.pl)}</p>
<p><b>${c.r.toFixed(1)}/5</b> <small>(${c.rc} reviews)</small> · Eco ${c.eco}</p><p class="tags">${c.ca.slice(0, 2).map(x => `<span>${esc(x)}</span>`).join('')}</p>
<button class="chip ${rm ? 'rm' : f ? 'on' : ''}" data-a="fav" data-v="${c.id}">${rm ? 'Remove from saved' : f ? 'Saved' : 'Save'}</button></div></article>`;
}
const chip = (a, v, l, on) => `<span class="chip ${on ? 'on' : ''}" data-a="${a}" data-v="${esc(v)}" role="button" tabindex="0">${l}</span>`;
const opts = (a, sel, all) => `<option value="">${all}</option>` + a.map(x => `<option ${x == sel ? 'selected' : ''}>${esc(x)}</option>`).join('');
const sel = (i, list) => `<select data-i="${i}">${list.map(([v, l]) => `<option value="${v}" ${F[i] == v ? 'selected' : ''}>${l}</option>`).join('')}</select>`;
function home() {
  $('#v').innerHTML = `<section><h2>Find your cafe</h2><p class="lead">${D.cafes.length} cafes around Pune. Search, filter, and let the match score do the choosing.</p>
<div class="grid2"><div><label class="lbl">Search</label><input id="q" placeholder="name, area, cuisine, vibe" value="${esc(F.q)}"></div>
<div><label class="lbl">Location / area</label><select data-i="area">${opts(D.areas, F.area, 'All areas')}</select></div>
<div><label class="lbl">&nbsp;</label><button class="ghost" data-a="near" style="width:100%">${F.near ? 'Near me: on' : 'Cafes near me'}</button></div></div>
<label class="lbl">Good for</label><div class="chips">${Object.entries(VIBES).map(([k, v]) => chip('vibe', k, v[0], F.vibe == k)).join('')}</div>
<label class="lbl">Match score: pick what matters to you</label><div class="chips">${Object.entries(NEEDS).map(([k, v]) => chip('need', k, v[0], F.needs.has(k))).join('')}</div>
<div class="grid2"><div><label class="lbl">Price</label><div class="chips">${[1, 2, 3, 4].map(p => chip('pr', p, '₹'.repeat(p), F.pr.has(p))).join('')}</div></div>
<div><label class="lbl">Minimum rating</label>${sel('minR', [[0, 'Any rating'], [3, '3 and up'], [3.5, '3.5 and up'], [4, '4 and up'], [4.5, '4.5 and up']])}</div>
<div><label class="lbl">Cuisine</label><select data-i="cu">${opts(D.cuis, F.cu, 'Any cuisine')}</select></div>
<div><label class="lbl">Cafe type / category</label><select data-i="ca">${opts(D.cats, F.ca, 'Any type')}</select></div>
<div><label class="lbl">Opening hours (right now)</label>${sel('st', [['', 'Any time'], ['open', 'Open now'], ['soon', 'Opening soon'], ['closing', 'Closing soon'], ['closed', 'Closed']])}</div>
<div><label class="lbl">Sustainability score</label>${sel('eco', [[0, 'Any'], [25, '25 and up'], [50, '50 and up'], [75, '75 and up']])}</div></div>
<label class="lbl">Facilities</label><div id="facbox">${facBox()}</div>
<div class="grid2"><div><label class="lbl">Sort by</label>${sel('sort', [['rating', 'Top rated'], ['match', 'Best match'], ['popular', 'Most popular'], ['price', 'Price: low to high'], ['eco', 'Greenest'], ['dist', 'Nearest']])}</div>
<div><label class="lbl">&nbsp;</label><button class="ghost" data-a="reset">Reset filters</button></div></div>
<div class="showrow"><button class="big" id="showbtn" data-a="show">Show ${filt().length} cafes</button><small>Pick your filters, then show your cafes.</small></div></section><div id="res"></div>`;
  SHOWN = filt(); res();
}
const facBox = () => `<div class="chips">${[...F.fac].map(f => chip('fac', f, esc(f) + ' &times;', true)).join('')}<button class="ghost plus" data-a="facopen">${F.facOpen ? '&minus; Hide facilities' : '+ Add facilities'}</button></div>${F.facOpen ? `<div class="chips fac">${D.feats.map(f => chip('fac', f, esc(f), F.fac.has(f))).join('')}</div>` : ''}`;
function upd() { const b = $('#showbtn'), n = filt().length; if (b) b.textContent = `Show ${n} ${n == 1 ? 'cafe' : 'cafes'}`; }
function apply() { SHOWN = filt(); F.n = 24; res(); }
function res() {
  const r = SHOWN;
  $('#res').innerHTML = `<section><h2>${r.length} cafes${F.needs.size ? ', sorted by match' : ''}</h2>${r.length ? `<div class="cards">${r.slice(0, F.n).map(c => card(c)).join('')}</div>` : '<div class="empty">No cafes match. Try loosening a filter.</div>'}${r.length > F.n ? '<p style="text-align:center;margin-top:24px"><button data-a="more">Show more</button></p>' : ''}</section>`;
}

/* ---------- cafe profile ---------- */
function offer(o, c, showCafe) {
  const t = today(), on = o[4] <= t && o[5] >= t, left = Math.ceil((new Date(o[5]) - new Date(t)) / 864e5);
  return `<div class="off ${on ? '' : 'old'}">${o[3] ? `<span class="pc">${o[3]}% off</span>` : ''}${showCafe ? `<a href="#/cafe/${c.id}">${esc(c.n)}</a> · ` : ''}<b>${esc(o[0])}</b> <small>· ${esc(o[2] || '')}</small><br>${esc(o[1] || '')}<br><small>${on ? `Valid till ${o[5]} (${left} days left)` : o[4] > t ? `Starts ${o[4]}` : `Ended ${o[5]}`}${o[6] ? ' · ' + esc(o[6]) : ''}</small></div>`;
}
function cafePage(id) {
  const c = C.get(id);
  if (!c) return $('#v').innerHTML = '<section><div class="empty">Cafe not found.</div></section>';
  const s = status(c), l = L(), mine = l.rv.filter(x => x.c == id), n = c.rc + mine.length, r = n ? (c.r * c.rc + mine.reduce((a, x) => a + x.r, 0)) / n : 0;
  const f = favs().includes(id), ms = F.needs.size ? match(c, F.needs) : prefMatch(c), td = new Date().getDay(), t = today();
  const DAY = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], peak = Math.max(...c.vt), hrs = [...Array(16)].map((_, i) => i + 8);
  const rvs = [...mine.map(x => ({ u: 'You', r: x.r, t: x.t, d: x.d, me: 1 })), ...c.rv.map(x => ({ u: x[0], r: x[1], t: x[2], d: x[3] }))].sort((a, b) => b.d.localeCompare(a.d));
  const bars = [['Coffee', c.sub[0]], ['Ambience', c.sub[1]], ['Value', c.sub[2]], ['Wi-Fi', c.sub[3]]].map(([k, v]) => `<div class="bar"><span>${k}</span><i><u style="width:${v * 20}%"></u></i><b>${v.toFixed(1)}</b></div>`).join('');
  const live = c.of.some(o => o[4] <= t && o[5] >= t);
  $('#v').innerHTML = `<p style="margin-top:26px"><a class="chip" href="#/">Back to search</a></p>
<section><div class="top"><div class="tile t${id % 5}">${esc(c.n[0])}</div>
<div style="flex:1;min-width:230px"><h2>${esc(c.n)}</h2><p class="sub">${esc(c.ar)}, ${esc(c.ci)} · ${pr(c.pl)} · ₹${c.cost} for two · <b>${s[1]}</b></p>
<p class="tags">${c.ca.map(x => `<span>${esc(x)}</span>`).join('')}${c.cu.map(x => `<span>${esc(x)}</span>`).join('')}</p></div>
${ms != null ? `<div class="ring"><div><b>${ms}%</b><br><small>match score</small></div></div>` : ''}
<button data-a="fav" data-v="${id}">${f ? 'Remove from saved' : 'Save to favourites'}</button></div>
<p class="lead" style="margin-top:18px">${esc(c.d)}</p></section>
<div class="prof"><div>
<section><h2>Overview &amp; analytics</h2><div class="stats"><div class="stat"><b>${r.toFixed(2)}</b><small>Average rating</small></div><div class="stat"><b>${n}</b><small>Reviews</small></div><div class="stat"><b>#${RANK.indexOf(id) + 1}</b><small>Popularity of ${D.cafes.length}</small></div><div class="stat"><b>${c.fv}</b><small>Saved by guests</small></div><div class="stat"><b>${c.eco}</b><small>Sustainability</small></div></div>
<label class="lbl">What guests rate</label>${bars}
<label class="lbl" style="margin-top:16px">Popular visiting times (busiest around ${tm(c.vt.indexOf(peak) * 60)})</label>
<div class="times">${hrs.map(h => `<div class="${c.vt[h] == peak ? 'pk' : ''}" style="height:${peak ? c.vt[h] / peak * 100 : 0}%" title="${tm(h * 60)}: ${c.vt[h]} visits"></div>`).join('')}</div>
<div class="tl">${hrs.map(h => `<span>${h % 3 ? '' : tm(h * 60)}</span>`).join('')}</div></section>
<section><h2>Reviews</h2>${rvs.map(x => `<div class="rev"><b>${esc(x.u)}</b> <span class="rate">${x.r}/5</span> <small>${x.d}${x.me ? ' · your review' : ''}</small><q>${esc(x.t)}</q></div>`).join('') || '<div class="empty">No reviews yet.</div>'}
<h3 style="margin-top:18px">Write a review</h3><div class="grid2"><div><label class="lbl">Overall rating</label><select id="rr">${[5, 4, 3, 2, 1].map(x => `<option value="${x}">${x} / 5</option>`).join('')}</select></div>
${['coffee', 'ambience', 'value', 'wifi'].map(k => `<div><label class="lbl">${k}</label><select data-rk="${k}">${[5, 4, 3, 2, 1].map(x => `<option>${x}</option>`).join('')}</select></div>`).join('')}</div>
<label class="lbl">Your review</label><textarea id="rt" rows="3" placeholder="How was your visit?"></textarea><p style="margin-top:12px"><button data-a="review" data-v="${id}">Post review</button></p></section></div>
<div><section><h2>Info &amp; hours</h2><dl class="kv"><dt>Address</dt><dd>${esc(c.ad)}</dd><dt>Phone</dt><dd>${esc(c.ph || '-')}</dd><dt>Website</dt><dd>${c.web ? `<a href="${esc(c.web)}" target="_blank" rel="noopener">${esc(c.web)}</a>` : '-'}</dd><dt>Map</dt><dd><a href="https://www.google.com/maps?q=${c.lat},${c.lng}" target="_blank" rel="noopener">Open location</a></dd></dl>
<table>${DAY.map((d, i) => `<tr class="${i == td ? 'today' : ''}"><td>${d}</td><td>${c.h[i] ? tm(c.h[i][0]) + ' to ' + tm(c.h[i][1]) : 'Closed'}</td></tr>`).join('')}</table></section>
<section><h2>Facilities</h2><div class="chips">${[...c.ft].sort((a, b) => b[1] - a[1]).map(x => `<span class="chip on" title="score ${x[1]}">${esc(x[0])}</span>`).join('')}</div></section>
<section><h2>Menu highlights</h2>${c.m.slice(0, 6).map(x => `<p style="margin:6px 0"><b>${esc(x[0])}</b> <span class="sub">· ${esc(x[2] || '')}</span> <b style="float:right">₹${x[3]}</b></p>`).join('')}</section>
<section><h2>Offers</h2>${c.of.length ? c.of.map(o => offer(o, c, 0)).join('') : '<p class="sub">No offers listed.</p>'}${c.of.length && !live ? '<small>None valid today.</small>' : ''}</section>
<section><h2>Sustainability: ${c.eco}/100</h2><div class="bar"><i><u style="width:${c.eco}%"></u></i></div><div class="chips">${c.sp.map(p => `<span class="chip ${p[2] ? 'on' : ''}">${esc(p[0])}${p[2] ? ' (verified)' : ''}</span>`).join('') || '<p class="sub">No practices listed.</p>'}</div></section></div></div>`;
}

/* ---------- leaderboards ---------- */
const late = c => Math.max(0, ...c.h.filter(Boolean).map(x => cl(...x))) / 60;
const BO = [
  ['Best Rated', c => c.rc >= 4 ? c.r + c.rc / 200 : 0, c => `${c.r.toFixed(1)}/5 · ${c.rc} reviews`],
  ['Best Budget', c => (c.pl <= 2 ? 10 : 0) + c.sub[2] + c.r / 2 - c.cost / 1000, c => `₹${c.cost} for two · value ${c.sub[2].toFixed(1)}/5`],
  ['Best Study Cafe', c => has(c, 'Quiet Zone') + has(c, 'Laptop Friendly') + has(c, 'Free WiFi') + has(c, 'Power Outlets') + c.sub[3] / 5 + cat(c, 'Study Cafe', 'Campus Cafe', 'Co-working Cafe'), c => `Wi-Fi ${c.sub[3].toFixed(1)}/5 · ${c.ft.filter(f => ['Quiet Zone', 'Laptop Friendly', 'Power Outlets'].includes(f[0])).length}/3 study perks`],
  ['Best Coffee', c => c.rc >= 3 ? c.sub[0] + c.r / 10 : 0, c => `Coffee ${c.sub[0].toFixed(1)}/5`],
  ['Best Ambience', c => c.rc >= 3 ? c.sub[1] + c.r / 10 : 0, c => `Ambience ${c.sub[1].toFixed(1)}/5`],
  ['Best Late-Night Cafe', c => late(c) + has(c, 'Open Late') + cat(c, 'Late-Night Cafe') + c.r / 5, c => `Open till ${tm(Math.round(late(c) * 60))}`],
  ['Most Popular', pop, c => `${c.vc} visits · ${c.fv} saves`],
  ['Most Recommended', c => c.rec * Math.log(2 + c.rc) + c.r / 5, c => `${Math.round(c.rec * 100)}% of guests recommend`],
  ['Greenest Cafe', c => c.eco + c.r / 10, c => `Sustainability ${c.eco}/100`]
];
function boards() {
  $('#v').innerHTML = `<div class="boards">${BO.map(([t, f, sub]) => `<section class="board"><h2>${t}</h2><ol>${[...D.cafes].sort((a, b) => f(b) - f(a)).slice(0, 5).map((c, i) => `<li><span class="rk">${i + 1}</span><div><a href="#/cafe/${c.id}">${esc(c.n)}</a><br><small>${esc(c.ar)} · ${sub(c)}</small></div></li>`).join('')}</ol></section>`).join('')}</div>`;
}

/* ---------- offers ---------- */
const OF = [['All', () => 1], ['Student', o => o[2] == 'Student' || /student/i.test(o[0])], ['Buy 1 Get 1', o => /buy ?1|b1g1|1\+1/i.test(o[0] + o[1])], ['Weekend', o => /weekend/i.test(o[0] + o[1])], ['Combos', o => o[2] == 'Combo' || /combo/i.test(o[0])], ['Seasonal', o => /Seasonal|Festival/.test(o[2] || '')], ['Happy hour', o => o[2] == 'Happy Hour'], ['Eco', o => o[2] == 'Sustainability']];
const OFS = { f: 0, now: 1, n: 20 };
function offers() {
  const t = today(), a = D.cafes.flatMap(c => c.of.map(o => [o, c])).filter(([o]) => OF[OFS.f][1](o) && (!OFS.now || o[4] <= t && o[5] >= t)).sort((x, y) => x[0][5].localeCompare(y[0][5]));
  $('#v').innerHTML = `<section><h2>Offers &amp; deals</h2><div class="chips">${OF.map((o, i) => chip('of', i, o[0], OFS.f == i)).join('')}${chip('now', 1, 'Valid today only', OFS.now)}</div><p class="sub">${a.length} offers</p>${a.slice(0, OFS.n).map(([o, c]) => offer(o, c, 1)).join('') || '<div class="empty">Nothing here right now.</div>'}${a.length > OFS.n ? '<p style="text-align:center"><button data-a="moreo">Show more</button></p>' : ''}</section>`;
}

/* ---------- my diary (user profile) ---------- */
function me() {
  const u = US(), l = L(), fv = favs().map(i => C.get(i)).filter(Boolean), pf = prefs(), cnt = {};
  fv.forEach(c => c.ft.forEach(f => cnt[f[0]] = (cnt[f[0]] || 0) + 1));
  const common = Object.entries(cnt).sort((a, b) => b[1] - a[1]).slice(0, 8), rv = [...l.rv.map(x => [x.c, x.r, x.t, x.d]), ...u.rv];
  const avr = rv.length ? (rv.reduce((a, x) => a + x[1], 0) / rv.length).toFixed(1) : '-';
  const rec = D.cafes.filter(c => c.pl <= u.mp && !favs().includes(c.id) && c.r >= 3.5).sort((a, b) => (prefMatch(b) || 0) - (prefMatch(a) || 0) || b.r - a.r).slice(0, 6);
  const vis = [...l.vis.map(i => [i, 'recently']), ...u.vis];
  $('#v').innerHTML = `<section><h2>Hi, ${esc(u.n.split(' ')[0])}</h2><p class="lead">Your cafe diary. Budget up to ${pr(u.mp)}.</p><label class="lbl">Switch profile</label><select data-i="user">${D.users.map(x => `<option value="${x.id}" ${x.id == uid ? 'selected' : ''}>${esc(x.n)}</option>`).join('')}</select></section>
<section><h2>Favourite cafes (${fv.length})</h2>${fv.length ? `<div class="cards">${fv.map(c => card(c, null, 1)).join('')}</div>` : '<div class="empty">No favourites yet. Save a cafe from the search page.</div>'}
${common.length ? `<h3 style="margin-top:22px">What your favourites have in common</h3><div class="chips" style="margin-top:10px">${common.map(([n, k]) => `<span class="chip on">${esc(n)} · ${k}/${fv.length}</span>`).join('')}</div>` : ''}</section>
<section><h2>My preferences</h2><div class="chips">${pf.map(p => `<span class="chip on">${esc(p)}</span>`).join('') || '<span class="sub">None picked.</span>'}</div><details><summary>Edit preferences</summary><div class="chips fac" style="max-height:170px">${D.feats.map(f => chip('pref', f, f, pf.includes(f))).join('')}</div></details></section>
<section><h2>Recommended for you</h2><div class="cards">${rec.map(c => card(c, prefMatch(c))).join('')}</div></section>
<section><h2>My reviews &amp; ratings (avg ${avr})</h2>${rv.slice(0, 10).map(x => { const c = C.get(x[0]); return c ? `<div class="rev"><a href="#/cafe/${c.id}"><b>${esc(c.n)}</b></a> <span class="rate">${x[1]}/5</span> <small>${x[3]}</small><q>${esc(x[2])}</q></div>` : ''; }).join('') || '<div class="empty">No reviews yet.</div>'}</section>
<section><h2>Previously visited</h2><div class="chips">${vis.map(([i, d]) => C.get(i) ? `<a class="chip" href="#/cafe/${i}">${esc(C.get(i).n)} <small>${d}</small></a>` : '').join('') || '<span class="sub">Nothing yet.</span>'}</div></section>`;
}

/* ---------- router & events ---------- */
function route(keep) {
  const h = location.hash || '#/', m = h.match(/^#\/cafe\/(\d+)/);
  const key = m ? 'home' : h == '#/leaderboards' ? 'boards' : h == '#/offers' ? 'offers' : h == '#/me' ? 'me' : 'home';
  document.querySelectorAll('#nav a').forEach(a => a.classList.toggle('on', a.dataset.r == key));
  if (m) cafePage(+m[1]); else if (key == 'boards') boards(); else if (key == 'offers') offers(); else if (key == 'me') me(); else home();
  if (!keep) scrollTo(0, 0);
}
const tog = (S, v) => S.has(v) ? S.delete(v) : S.add(v);
document.addEventListener('click', e => {
  const t = e.target.closest('[data-a]'); if (!t) return;
  const a = t.dataset.a, v = t.dataset.v;
  if (a == 'fav') { e.preventDefault(); return toggleFav(+v); }
  if (a == 'need' || a == 'pr' || a == 'fac') {
    tog(F[a == 'need' ? 'needs' : a], a == 'pr' ? +v : v);
    if (a == 'fac') $('#facbox').innerHTML = facBox(); else t.classList.toggle('on');
    if (a == 'need' && F.needs.size && F.sort != 'match' && !F.userSort) { F.sort = 'match'; $('[data-i=sort]').value = 'match'; }
    return upd();
  }
  if (a == 'vibe') { F.vibe = F.vibe == v ? '' : v; document.querySelectorAll('[data-a=vibe]').forEach(x => x.classList.toggle('on', x.dataset.v == F.vibe)); return upd(); }
  if (a == 'show') { apply(); return $('#res').scrollIntoView({ behavior: 'smooth' }); }
  if (a == 'facopen') { F.facOpen = !F.facOpen; return $('#facbox').innerHTML = facBox(); }
  if (a == 'more') { F.n += 24; return res(); }
  if (a == 'moreo') { OFS.n += 20; return offers(); }
  if (a == 'reset') { Object.assign(F, { q: '', area: '', pr: new Set(), minR: 0, cu: '', ca: '', fac: new Set(), vibe: '', st: '', eco: 0, sort: 'rating', needs: new Set(), near: null, n: 24, userSort: 0, facOpen: false }); return home(); }
  if (a == 'near') {
    if (F.near) { F.near = null; return home(); }
    return navigator.geolocation ? navigator.geolocation.getCurrentPosition(p => { F.near = [p.coords.latitude, p.coords.longitude]; F.sort = 'dist'; home(); }, () => toast('Location blocked. Pick an area instead.')) : toast('Location not supported');
  }
  if (a == 'of') { OFS.f = +v; return offers(); }
  if (a == 'now') { OFS.now = OFS.now ? 0 : 1; return offers(); }
  if (a == 'pref') { const l = L(), p = [...prefs()], i = p.indexOf(v); i < 0 ? p.push(v) : p.splice(i, 1); l.pf = p; ls('cc_u' + uid, l); t.classList.toggle('on'); return; }
  if (a == 'review') {
    const x = $('#rt').value.trim(); if (!x) return toast('Write a few words first');
    const g = k => +document.querySelector(`[data-rk=${k}]`).value, l = L();
    l.rv.push({ c: +v, r: +$('#rr').value, t: x, d: today(), co: g('coffee'), am: g('ambience'), va: g('value'), wi: g('wifi') });
    ls('cc_u' + uid, l); toast('Review posted'); route(true);
  }
});
document.addEventListener('input', e => { if (e.target.id == 'q') { F.q = e.target.value; upd(); } });
document.addEventListener('keydown', e => { if (e.key == 'Enter' && e.target.id == 'q') { apply(); $('#res').scrollIntoView({ behavior: 'smooth' }); } });
document.addEventListener('change', e => {
  const i = e.target.dataset.i; if (!i) return; const v = e.target.value;
  if (i == 'user') { uid = +v; ls('cc_uid', uid); return route(true); }
  if (i == 'sort') F.userSort = 1;
  F[i] = ['minR', 'eco'].includes(i) ? +v : v; upd();
});
addEventListener('hashchange', () => route());
route();
