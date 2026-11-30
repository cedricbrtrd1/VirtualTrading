#!/usr/bin/env node
/*
 * Notifications des robots (GitHub Actions, après chaque relevé des cours).
 *
 * Chaque fichier robots/<id>.json est créé depuis l'app (interrupteur « Notifications » d'un robot) :
 * il contient le sujet ntfy et l'état du robot au moment de l'activation. Le script exécute le code même
 * de l'app (site/index.html) dans une machine virtuelle Node, rejoue le robot avec les cours publiés
 * (history.json, live.json, intraday.json) et envoie sur ntfy les nouveaux ordres, les exécutions et,
 * pour les robots intraday, le plan du jour. Ce qui a déjà été envoyé est gardé dans .robots-state/
 * (cache GitHub Actions) ; sans cet état, le robot reçoit un message de bienvenue et rien d'ancien.
 *
 *   node scripts/robots.mjs          envoi réel (NTFY_URL pour un autre serveur que ntfy.sh)
 *   node scripts/robots.mjs --dry    affiche les messages sans les envoyer
 */
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import {fileURLToPath} from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SITE = path.join(ROOT, 'site');
const STATE_FILE = path.join(ROOT, '.robots-state', 'state.json');
const NTFY = (process.env.NTFY_URL || 'https://ntfy.sh').replace(/\/$/, '');
const APP_URL = process.env.APP_URL || 'https://cedricbrtrd1.github.io/VirtualTrading/';
const DRY = process.argv.includes('--dry');
const WINDOW_DAYS = 10; // seuls les événements récents sont notifiés : l'état reste petit
const wait = ms => new Promise(r => setTimeout(r, ms));
const parisDay = (t = new Date()) => new Intl.DateTimeFormat('en-CA', {timeZone: 'Europe/Paris'}).format(t);
const parisHm = ts => new Intl.DateTimeFormat('fr-FR', {timeZone: 'Europe/Paris', hour: '2-digit', minute: '2-digit'}).format(new Date(ts));

const r2 = x => Math.round(x * 100) / 100;
/* Fichier compact écrit par l'app (v2) -> portefeuille au format de l'app : un versement, les lignes reprises au prix de revient, les ordres en attente. */
function expand(p, at) {
  if (Array.isArray(p.tx)) return p;
  const ts = new Date(Date.parse(at)).toISOString(), d = parisDay(new Date(ts));
  const cost = p.pos.reduce((a, x) => a + x[2], 0);
  const tx = [{id: 'tx_depart', ts, d, type: 'dep', amt: r2(p.cash + cost)}];
  p.pos.forEach(([sym, qty, c], i) => tx.push({id: 'tx_r' + i, ts, d, type: 'buy', sym, qty, px: Math.round(c / qty * 1e4) / 1e4, gross: c, fee: 0, ttf: 0, rep: true}));
  const orders = p.ord.map(([sym, side, qty, session, exp, ots, slip, type, limit, stop, validity, bot], i) => ({
    id: 'or_r' + i, ts: ots, sym, side: side === 'b' ? 'buy' : 'sell', type: type || 'mkt', qty, status: 'open', session, validity: validity || 'date', exp: exp || null,
    bot: bot !== 0, ...(slip ? {slip} : {}), ...(limit ? {limit} : {}), ...(stop ? {stop} : {})}));
  return {id: p.id, v: 1, name: p.name || 'Robot', color: '#2f6fed', tier: p.tier || 'classic', promo: p.promo || {on: false}, openDate: p.openDate || d, createdAt: ts, rev: 0, tx, orders, bot: p.bot};
}

function loadConfigs() {
  const dir = path.join(ROOT, 'robots');
  if (!fs.existsSync(dir)) return [];
  const byPf = new Map();
  for (const f of fs.readdirSync(dir).filter(x => x.endsWith('.json')).sort()) {
    try {
      const c = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8'));
      const p = c && c.pf;
      const ok = c && c.app === 'pea-simulateur' && p && p.bot && /^pf_[\w-]+$/.test(p.id || '') && /^[\w-]{1,64}$/.test(c.topic || '') && !Number.isNaN(Date.parse(c.activatedAt))
        && ((Array.isArray(p.tx) && Array.isArray(p.orders)) || (Array.isArray(p.pos) && Array.isArray(p.ord) && Number.isFinite(p.cash)));
      if (!ok) { console.log(`::warning::${f} : configuration de robot invalide, ignorée`); continue; }
      const prev = byPf.get(p.id);
      if (!prev || c.activatedAt > prev.activatedAt) byPf.set(p.id, {...c, pf: expand(p, c.activatedAt), file: f});
    } catch (e) {
      console.log(`::warning::${f} illisible : ${e.message}`);
    }
  }
  return [...byPf.values()];
}

/* Exécute l'app pour un seul portefeuille, dans son propre contexte (réglages et état isolés). */
async function runApp(pf, method) {
  const html = fs.readFileSync(path.join(SITE, 'index.html'), 'utf8');
  const code = [...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].pop()[1];
  const ver = (code.match(/const APP_VERSION = '([^']*)'/) || [])[1] || 'robots';
  const store = new Map([
    ['peasim.v1.pfs', JSON.stringify({[pf.id]: pf})],
    ['peasim.v1.meta', JSON.stringify({ver, day: parisDay()})],
    ['peasim.v1.settings', JSON.stringify({cur: pf.id, ...(method ? {method} : {})})]
  ]);
  const noop = () => {};
  const elem = () => ({style: {}, dataset: {}, classList: {add: noop, remove: noop}, setAttribute: noop, appendChild: noop, addEventListener: noop, click: noop, remove: noop});
  const sandbox = {
    console: {log: noop, info: noop, warn: noop, error: (...a) => console.log('app :', ...a)},
    document: {querySelector: () => null, querySelectorAll: () => [], getElementById: () => null, addEventListener: noop, createElement: elem, body: elem(), documentElement: elem(), activeElement: null, hidden: false},
    navigator: {userAgent: 'node', standalone: false},
    location: {hostname: '127.0.0.1', hash: '', pathname: '/', origin: 'http://127.0.0.1', href: 'http://127.0.0.1/'},
    history: {replaceState: noop},
    localStorage: {getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k)},
    matchMedia: () => ({matches: false, addEventListener: noop, addListener: noop}),
    addEventListener: noop, removeEventListener: noop, scrollTo: noop, scrollY: 0, open: noop,
    requestAnimationFrame: fn => setTimeout(fn, 0).unref(),
    ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
    setTimeout: (fn, ms) => { const t = setTimeout(() => { try { fn(); } catch (e) { /* interface absente */ } }, Math.min(+ms || 0, 1000)); t.unref(); return t; },
    clearTimeout: t => clearTimeout(t), setInterval: () => 0, clearInterval: noop, queueMicrotask,
    performance: {now: () => Date.now()},
    crypto: {getRandomValues: a => { for (let i = 0; i < a.length; i++) a[i] = Math.floor(Math.random() * 256); return a; }},
    URL, Blob: class {}, File: class {},
    fetch: async url => {
      const rel = String(url).split('?')[0].replace(/^\.?\//, '');
      const file = path.resolve(SITE, rel);
      if (!file.startsWith(SITE + path.sep) || !fs.existsSync(file)) return {ok: false, status: 404, json: async () => null, text: async () => ''};
      const txt = fs.readFileSync(file, 'utf8');
      return {ok: true, status: 200, json: async () => JSON.parse(txt), text: async () => txt};
    }
  };
  sandbox.window = sandbox; sandbox.self = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, {filename: 'index.html'});
  const T = sandbox.__t;
  if (!T) throw new Error("crochet de l'app introuvable");
  for (let i = 0; i < 400 && !(T.S.remoteReady && T.S.mkt); i++) await wait(25);
  if (!T.S.mkt) throw new Error('cours non chargés');
  if ((T.LEV_KINDS[pf.bot.kind] || {}).type === 'i') await T.intraData(true);
  T.processAll();
  return T;
}

/* Événements notifiables du portefeuille rejoué (clé stable, date, groupe, texte). */
function events(T, pf) {
  const st = s => T.S.STK[s] || {s, t: s, n: s, u: 0.01};
  const intra = (T.LEV_KINDS[pf.bot.kind] || {}).type === 'i';
  const trades = pf.tx.filter(x => (x.type === 'buy' || x.type === 'sell') && !x.rep);
  const out = [];
  if (!intra) {
    for (const o of pf.orders.filter(x => x.bot)) {
      out.push({key: `o:${o.session}:${o.sym}:${o.side}:${o.qty}`, d: o.session, group: `Ordres pour l'ouverture du ${T.dS(o.session)}`,
        text: `${o.side === 'buy' ? 'achat' : 'vente'} de ${o.qty} ${st(o.sym).n}`});
    }
    for (const t of trades) {
      out.push({key: `f:${t.d}:${t.sym}:${t.type}:${t.qty}`, d: t.d, group: `Exécuté le ${T.dS(t.d)}`,
        text: `${t.type === 'buy' ? 'achat' : 'vente'} de ${t.qty} ${st(t.sym).n} à ${T.pxf(t.px, st(t.sym))}`});
    }
  } else {
    const byDay = new Map();
    for (const t of trades) { if (!byDay.has(t.d)) byDay.set(t.d, []); byDay.get(t.d).push(t); }
    for (const [d, l] of byDay) {
      const b = l.find(x => x.type === 'buy'), s = l.find(x => x.type === 'sell');
      if (!b || !s) continue;
      const net = (s.gross - s.fee) - (b.gross + b.fee);
      out.push({key: `i:${d}:${b.sym}:${b.qty}`, d, group: `Séance du ${T.dS(d)}`,
        text: `achat de ${b.qty} ${st(b.sym).t} à ${T.pxf(b.px, st(b.sym))} (${T.hmTxt(parisHm(b.ts))}), revente à ${T.pxf(s.px, st(s.sym))} (${T.hmTxt(parisHm(s.ts))}) : ${net >= 0 ? '+' : '−'}${T.eur(Math.abs(net))} frais compris`});
    }
    const ld = pf.bot.lastDecision; // le plan du matin annonce déjà « pas de position » pour la stratégie de fin de séance
    if (ld && !ld.trade && ld.d && !/pas de position/.test(ld.why || '')) out.push({key: `n:${ld.d}`, d: ld.d, group: `Séance du ${T.dS(ld.d)}`, text: `pas de position : ${ld.why}`});
    const td = pf.bot.today;
    if (td && td.d && td.plan && td.why) { // « en attente des cours de 9 h 30 » n'est pas une décision
      const text = pf.bot.kind === 'idorb'
        ? (td.side ? `${td.why} : achat de ${st(td.side).t} à la barre suivante, revente ${/stop/.test(td.why) ? 'au stop' : 'au plus tard à la clôture'}` : td.plan)
        : (td.why && td.why !== td.plan ? `${td.why} : ${td.plan}` : td.plan);
      out.push({key: `p:${td.d}:${td.plan}`, d: td.d, group: `Aujourd'hui (${T.dS(td.d)})`, text});
    }
  }
  return out;
}

async function send(topic, title, message) {
  if (DRY) { console.log(`[${topic}] ${title}\n  ${message.replace(/\n/g, '\n  ')}`); return true; }
  try {
    const r = await fetch(NTFY + '/', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({topic, title, message, tags: ['robot'], click: APP_URL + '#ordres'})});
    if (!r.ok) { console.log(`::warning::ntfy a répondu ${r.status} pour « ${title} »`); return false; }
    return true;
  } catch (e) {
    console.log(`::warning::ntfy injoignable : ${e.message}`);
    return false;
  }
}

async function main() {
  const cfgs = loadConfigs();
  if (!cfgs.length) { console.log('Aucun robot avec notifications'); return; }
  let state = {};
  try { state = JSON.parse(fs.readFileSync(STATE_FILE, 'utf8')) || {}; } catch (e) { state = {}; }
  const cutoff = parisDay(new Date(Date.now() - WINDOW_DAYS * 864e5));
  const next = {};
  let sent = 0;
  for (const c of cfgs) {
    const id = c.pf.id;
    try {
      const T = await runApp(JSON.parse(JSON.stringify(c.pf)), c.method);
      const pf = T.S.pfs[id];
      if (!pf || !pf.bot) throw new Error('robot absent après rejeu');
      if (process.env.ROBOTS_DUMP) { const v = T.compute(pf); console.log('DUMP ' + JSON.stringify({id, cash: r2(v.cash), pos: Object.fromEntries(Object.entries(v.pos).filter(([, q]) => q.qty > 0).map(([s, q]) => [s, q.qty]))})); }
      const evs = events(T, pf).filter(e => e.d >= cutoff);
      const prev = state[id];
      if (!prev || prev.activatedAt !== c.activatedAt) {
        const open = pf.orders.filter(o => o.bot && o.status === 'open');
        const st = s => T.S.STK[s] || {n: s};
        const td = pf.bot.today;
        const lines = ['Notifications activées : vous recevrez ici les ordres et les exécutions de ce robot.'];
        if (open.length) lines.push(`Ordres pour l'ouverture du ${T.dS(open[0].session)} : ${open.map(o => `${o.side === 'buy' ? 'achat' : 'vente'} de ${o.qty} ${st(o.sym).n}`).join(' · ')}`);
        if (td && td.plan && td.why) lines.push(`Aujourd'hui : ${td.plan}`);
        if (await send(c.topic, pf.name, lines.join('\n'))) { sent++; next[id] = {activatedAt: c.activatedAt, keys: evs.map(e => e.key)}; }
        else if (prev) next[id] = prev; // bienvenue retentée au prochain relevé
        continue;
      }
      const seen = new Set(prev.keys || []);
      const fresh = evs.filter(e => !seen.has(e.key));
      let delivered = true;
      if (fresh.length) {
        const groups = new Map();
        for (const e of fresh) { if (!groups.has(e.group)) groups.set(e.group, []); groups.get(e.group).push(e.text); }
        delivered = await send(c.topic, pf.name, [...groups].map(([g, l]) => `${g} : ${l.join(' · ')}`).join('\n'));
        if (delivered) sent++;
      }
      next[id] = {activatedAt: c.activatedAt, keys: evs.filter(e => delivered || seen.has(e.key)).map(e => e.key)};
    } catch (e) {
      console.log(`::warning::${c.file} : ${e.message}`);
      if (state[id]) next[id] = state[id];
    }
  }
  fs.mkdirSync(path.dirname(STATE_FILE), {recursive: true});
  fs.writeFileSync(STATE_FILE, JSON.stringify(next));
  console.log(`Robots suivis : ${cfgs.length} · notifications envoyées : ${sent}`);
}

main().catch(e => { console.log(`::warning::Notifications des robots : ${e.message}`); });
