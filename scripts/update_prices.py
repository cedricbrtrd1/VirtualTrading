#!/usr/bin/env python3
"""Relevé des cours pour le Simulateur PEA (exécuté par GitHub Actions).

Valeurs suivies : scripts/universe.json (CAC 40, grandes valeurs européennes, ETF éligibles au PEA).

    python3 scripts/update_prices.py daily
        Historique de 2 ans (clôtures ajustées des divisions) et ouverture / plus haut / plus bas
        des 40 dernières séances -> site/data/history.json
        Une valeur momentanément indisponible garde ses anciennes données (ou est omise) au lieu
        de bloquer toute la mise à jour.

        Une fois par semaine (ou si le fichier manque) : clôtures quotidiennes sur 6 ans des actions et
        des indices -> site/data/long.json, utilisé par la simulation du robot de trading.

    python3 scripts/update_prices.py live [--force]
        Dernier cours de chaque valeur pendant la séance -> site/data/live.json
        Une requête groupée (v7/quote) pour toutes les valeurs, avec repli valeur par valeur.
        Sans --force, ne fait rien hors séance.

Source : Yahoo Finance (cours différés d'environ 15 minutes). Les serveurs de GitHub étant souvent
refusés par Yahoo, les requêtes passent par curl_cffi (empreinte de navigateur) avec cookie et
« crumb » quand la bibliothèque est installée, sinon par urllib.
Écrit « publier=oui|non » dans $GITHUB_OUTPUT pour décider de la publication du site.
"""
import datetime
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, 'site', 'data')
UNIVERSE = json.load(open(os.path.join(ROOT, 'scripts', 'universe.json'), encoding='utf-8'))
PARIS = ZoneInfo('Europe/Paris')
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
N_DAYS = 504          # environ 2 ans de séances
LONG_YEARS = 6        # historique long pour la simulation du robot (actions et indices)
LONG_EVERY = 6        # jours entre deux régénérations de long.json
INTRA_DAYS = 130      # séances de barres de 15 minutes gardées dans intraday.json (Yahoo n'en fournit que 60)
N_OHLC = 40           # séances avec ouverture / plus haut / plus bas (exécution des ordres en attente)
MAX_FAIL = 0.25       # au-delà de 25 % de valeurs en échec, l'ancien historique est conservé
MAX_LEAD = 240        # séances manquantes en début d'historique tolérées (valeur cotée depuis moins de 2 ans)
MIN_LIVE = 0.85       # relevé publié si au moins 85 % des valeurs ont un cours
QUOTE_FIELDS = ('symbol,regularMarketPrice,regularMarketOpen,regularMarketDayHigh,regularMarketDayLow,'
                'regularMarketPreviousClose,regularMarketTime')
VAL_FIELDS = 'symbol,trailingPE,forwardPE,priceToBook,dividendYield,trailingAnnualDividendYield,marketCap,currency'
UNITS = [1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.002, 0.001]


def log(*a):
    print(*a, flush=True)


def output(key, val):
    path = os.environ.get('GITHUB_OUTPUT')
    if path:
        with open(path, 'a', encoding='utf-8') as f:
            f.write(f'{key}={val}\n')
    log(f'{key}={val}')


# ---------- calendrier Euronext ----------
def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return datetime.date(y, month, day)


def holidays(y):
    e = easter(y)
    return {datetime.date(y, 1, 1), e - datetime.timedelta(days=2), e + datetime.timedelta(days=1),
            datetime.date(y, 5, 1), datetime.date(y, 12, 25), datetime.date(y, 12, 26)}


def is_trading_day(d):
    return d.weekday() < 5 and d not in holidays(d.year)


def close_minute(d):
    return 14 * 60 + 5 if (d.month == 12 and d.day in (24, 31)) else 17 * 60 + 30


# ---------- client HTTP Yahoo ----------
class Yahoo:
    def __init__(self):
        self.crumb = None
        self.kind = 'urllib'
        self.fails = 0
        try:
            from curl_cffi import requests as creq  # empreinte TLS d'un vrai navigateur
            self.s = creq.Session(impersonate='chrome')
            self.kind = 'curl_cffi'
        except Exception:
            import http.cookiejar
            self.s = None
            self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self._warm_up()
        log(f'Client : {self.kind}, crumb {"obtenu" if self.crumb else "absent"}')

    def _get(self, url, timeout=25):
        if self.s is not None:
            r = self.s.get(url, timeout=timeout, headers={'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8'})
            return r.status_code, r.text
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': '*/*', 'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8'})
        try:
            with self.opener.open(req, timeout=timeout) as r:
                return r.status, r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode('utf-8', 'replace')

    def _warm_up(self):
        for url in ('https://fc.yahoo.com', 'https://finance.yahoo.com/'):
            try:
                self._get(url, timeout=15)
            except Exception as e:
                log(f'Préchauffage {url} : {e}')
        for host in ('query1', 'query2'):
            try:
                code, text = self._get(f'https://{host}.finance.yahoo.com/v1/test/getcrumb', timeout=15)
                text = text.strip()
                if code == 200 and text and len(text) < 40 and '<' not in text and '{' not in text:
                    self.crumb = text
                    return
                log(f'Crumb {host} : HTTP {code} {text[:80]!r}')
            except Exception as e:
                log(f'Crumb {host} : {e}')

    def chart(self, sym, rng, interval='1d'):
        if self.fails >= 4:
            raise RuntimeError('Yahoo refuse les requêtes depuis ce serveur')
        if rng.endswith('y') and int(rng[:-1]) > 5:  # période sur mesure (Yahoo ne propose que 5y puis 10y)
            now = int(time.time())
            params = {'period1': now - int(int(rng[:-1]) * 365.25 * 86400), 'period2': now, 'interval': interval, 'includePrePost': 'false'}
        else:
            params = {'range': rng, 'interval': interval, 'includePrePost': 'false'}
        if self.crumb:
            params['crumb'] = self.crumb
        err = None
        for attempt in range(3):
            host = 'query1' if attempt % 2 == 0 else 'query2'
            url = f'https://{host}.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?{urllib.parse.urlencode(params)}'
            try:
                code, text = self._get(url)
                if code == 200:
                    j = json.loads(text)
                    res = (j.get('chart') or {}).get('result') or []
                    if res:
                        self.fails = 0
                        return res[0]
                    err = (j.get('chart') or {}).get('error')
                else:
                    err = f'HTTP {code} {text[:120]!r}'
            except Exception as e:
                err = e
            time.sleep(1 + 2 * attempt)
        self.fails += 1
        raise RuntimeError(f'{sym} : {err}')

    def quotes(self, syms, size=40, fields=QUOTE_FIELDS):
        """Derniers cours groupés (v7/finance/quote, crumb obligatoire) : {symbole: résultat}."""
        out = {}
        if not self.crumb:
            return out
        for i in range(0, len(syms), size):
            params = {'symbols': ','.join(syms[i:i + size]), 'formatted': 'false', 'lang': 'fr-FR',
                      'region': 'FR', 'fields': fields, 'crumb': self.crumb}
            for attempt in range(2):
                host = 'query1' if attempt == 0 else 'query2'
                try:
                    code, text = self._get(f'https://{host}.finance.yahoo.com/v7/finance/quote?{urllib.parse.urlencode(params)}')
                    if code == 200:
                        for r in (json.loads(text).get('quoteResponse') or {}).get('result') or []:
                            if r.get('symbol'):
                                out[r['symbol']] = r
                        break
                    log(f'Cours groupés {host} : HTTP {code} {text[:100]!r}')
                except Exception as e:
                    log(f'Cours groupés {host} : {e}')
                time.sleep(1.5)
            time.sleep(0.3)
        return out


def daily_bars(res):
    """Date de Paris -> (ouverture, plus haut, plus bas, clôture)."""
    ts = res.get('timestamp') or []
    quote = ((res.get('indicators') or {}).get('quote') or [{}])[0]
    col = lambda k: quote.get(k) or [None] * len(ts)
    o, h, l, c = col('open'), col('high'), col('low'), col('close')
    out = {}
    for i, t in enumerate(ts):
        if c[i] is None:
            continue
        d = datetime.datetime.fromtimestamp(t, PARIS).date().isoformat()
        out[d] = (o[i] or c[i], h[i] or c[i], l[i] or c[i], c[i])
    return out


def tick_unit(closes):
    rec = closes[-63:]
    for u in UNITS:
        if all(abs(x / u - round(x / u)) < 0.02 for x in rec):
            return u
    return 0.001


def write_json(name, data):
    tmp = os.path.join(DATA, name + '.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, os.path.join(DATA, name))


# ---------- historique ----------
def load_previous():
    try:
        with open(os.path.join(DATA, 'history.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def previous_series(old, sym, dates, odates):
    """Anciennes données d'une valeur, recalées sur le nouveau calendrier (dernier cours prolongé)."""
    if not old:
        return None
    st = next((x for x in old.get('stocks', []) if x.get('s') == sym), None)
    if not st or len(st.get('c', [])) != len(old.get('dates', [])):
        return None
    m = dict(zip(old['dates'], st['c']))
    closes, prev = [], None
    for d in dates:
        prev = m.get(d, prev)
        closes.append(prev)
    first = next((x for x in closes if x is not None), None)
    if first is None or sum(x is None for x in closes) > MAX_LEAD:
        return None
    closes = [first if x is None else x for x in closes]
    o = old.get('ohlc') or {}
    om = dict(zip(o.get('dates', []), (o.get('s') or {}).get(sym) or []))
    return closes, [om.get(d) for d in odates], st.get('u'), old.get('asOf')


def long_due():
    try:
        with open(os.path.join(DATA, 'long.json'), encoding='utf-8') as f:
            old = json.load(f)
        age = (datetime.date.today() - datetime.date.fromisoformat(old.get('asOf', ''))).days
        if age >= LONG_EVERY:
            return True
        # valeurs ajoutées pour les robots (ETF à levier, indices sous-jacents) : régénération sans attendre
        missing = [m['s'] for m in UNIVERSE['stocks'] if m.get('lev') and m['s'] not in (old.get('s') or {})]
        missing += [e['s'] for e in UNIVERSE.get('extra', []) if e['s'] not in (old.get('ix') or {})]
        if missing:
            log(f'Historique long à compléter : {", ".join(missing)}')
        return bool(missing)
    except Exception:
        return True


def load_long():
    try:
        with open(os.path.join(DATA, 'long.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return None


def long_series(bars, ldates):
    out, prev = [], None
    for d in ldates:
        if d in bars:
            prev = bars[d][3]
        out.append(prev)
    return out


def series(bars, dates):
    closes, prev = [], None
    for d in dates:
        if d in bars:
            prev = bars[d][3]
        closes.append(prev)
    first = next((x for x in closes if x is not None), None)
    if first is None or sum(x is None for x in closes) > MAX_LEAD:
        return None  # cotée trop récemment pour l'analyse (moins d'un an de cours)
    return [first if x is None else x for x in closes]


def valuations(yf, syms, old, today):
    """PER (12 mois et attendu), cours / actif net, rendement et capitalisation (Yahoo, v7/quote), une fois par jour.
    Indicatifs : Yahoo ne donne pas leur historique, ils ne servent donc pas aux simulations."""
    prev = (old or {}).get('val') or {}
    num = lambda v, lo, hi: v if isinstance(v, (int, float)) and lo < v < hi else None
    out = {}
    try:
        res = yf.quotes(syms, fields=VAL_FIELDS)
    except Exception as e:  # la valorisation ne doit jamais bloquer l'historique
        log(f'::warning::Valorisation indisponible : {e}')
        res = {}
    for sym, r in res.items():
        dy = _raw(r, 'dividendYield')
        dy = dy / 100 if isinstance(dy, (int, float)) and dy > 0 else _raw(r, 'trailingAnnualDividendYield')
        pe, fpe, pb, mc = (_raw(r, k) for k in ('trailingPE', 'forwardPE', 'priceToBook', 'marketCap'))
        rec = [num(pe, 0, 500), num(fpe, 0, 500), num(pb, 0, 100), num(dy, 0, 0.25), round(mc / 1e9, 1) if num(mc, 0, 1e14) else None]
        rec = [round(v, 4) if isinstance(v, float) and i == 3 else (round(v, 2) if isinstance(v, float) else v) for i, v in enumerate(rec)]
        if any(v is not None for v in rec[:4]):
            out[sym] = rec
    if len(out) < 0.5 * len(syms) and prev.get('q'):
        log(f'::warning::Valorisation incomplète ({len(out)}/{len(syms)}), données du {prev.get("asOf")} conservées')
        return prev
    n = lambda k: sum(1 for v in out.values() if v[k] is not None)
    log(f'Valorisation : PER {n(0)}/{len(syms)}, PER attendu {n(1)}, cours/actif net {n(2)}, rendement {n(3)}')
    return {'asOf': today.isoformat(), 'src': 'Yahoo Finance', 'q': out}


def daily(yf):
    now = datetime.datetime.now(PARIS)
    today = now.date()
    in_session = is_trading_day(today) and now.hour * 60 + now.minute < close_minute(today) + 10
    do_long = long_due() or '--long' in sys.argv
    rng = f'{LONG_YEARS}y' if do_long else '2y'
    try:
        idx_bars = daily_bars(yf.chart(UNIVERSE['index']['s'], rng))
    except RuntimeError as e:
        log(f'::warning::Historique non mis à jour : {e}')
        return
    dates = sorted(idx_bars)
    if in_session and dates and dates[-1] == today.isoformat():
        dates = dates[:-1]  # séance en cours : pas encore de clôture définitive
    ldates = dates
    dates = dates[-N_DAYS:]
    if len(dates) < 400:
        log(f'::warning::Historique trop court ({len(dates)} séances), fichier conservé')
        return
    odates = dates[-N_OHLC:]
    old = load_previous()
    old_long = load_long() if do_long else None
    stocks, ohlc, failed, reused = [], {}, [], []
    lser = {}
    for meta in UNIVERSE['stocks']:
        time.sleep(0.4)
        sym = meta['s']
        try:
            bars = daily_bars(yf.chart(sym, rng))
            closes = series(bars, dates)
            if closes is None:
                raise RuntimeError(f'{sym} : données incomplètes')
        except RuntimeError as e:
            failed.append(str(e))
            prev = previous_series(old, sym, dates, odates)
            if prev:
                closes, orows, unit, as_of = prev
                unit = unit or tick_unit(closes)
                dec = 3 if unit < 0.01 else 2
                stocks.append({**meta, 'u': unit, 'c': [round(x, dec) for x in closes], 'stale': as_of})
                ohlc[sym] = orows
                reused.append(sym)
                if do_long and old_long and sym in (old_long.get('s') or {}) and (meta.get('g') != 'etf' or meta.get('lev')):
                    m = dict(zip(old_long['dates'], old_long['s'][sym]))
                    prev_v, ls = None, []
                    for d in ldates:
                        prev_v = m.get(d, prev_v)
                        ls.append(prev_v)
                    lser[sym] = ls
            continue
        unit = tick_unit(closes)
        dec = 3 if unit < 0.01 else 2
        stocks.append({**meta, 'u': unit, 'c': [round(x, dec) for x in closes]})
        ohlc[sym] = [[round(v, dec) for v in bars[d]] if d in bars else None for d in odates]
        if do_long and (meta.get('g') != 'etf' or meta.get('lev')):
            lser[sym] = [None if v is None else round(v, dec) for v in long_series(bars, ldates)]
    if len(failed) > MAX_FAIL * len(UNIVERSE['stocks']):
        log(f'::warning::Historique non mis à jour : {len(failed)} valeurs en échec ({failed[:4]}), fichier conservé')
        return
    if failed:
        log(f'::warning::{len(failed)} valeur(s) en échec, anciennes données reprises pour {reused or "aucune"} : {failed[:6]}')
    data = {
        'v': 3,
        'source': 'Yahoo Finance (cours de clôture quotidiens, ajustés des divisions)',
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'asOf': dates[-1],
        'dates': dates,
        'index': {'s': UNIVERSE['index']['s'], 'n': UNIVERSE['index']['n'],
                  'c': [round(idx_bars[d][3], 2) for d in dates]},
        'stocks': stocks,
        'ohlc': {'dates': odates, 's': ohlc},
    }
    i2 = UNIVERSE.get('index2')
    l2 = None
    if i2:
        try:
            b2 = daily_bars(yf.chart(i2['s'], rng))
            c2 = series(b2, dates)
            if c2:
                data['index2'] = {'s': i2['s'], 'n': i2['n'], 'c': [round(x, 2) for x in c2]}
            if do_long:
                l2 = long_series(b2, ldates)
        except RuntimeError as e:
            log(f'::warning::{i2["n"]} indisponible : {e}')
    data['val'] = valuations(yf, [m['s'] for m in UNIVERSE['stocks'] if m.get('g') != 'etf'], old, today)
    write_json('history.json', data)
    log(f'Historique : {len(dates)} séances, {dates[0]} -> {dates[-1]}, {len(stocks)} valeurs')
    if do_long and len(ldates) > 1000 and len(lser) >= 0.75 * sum(m.get('g') != 'etf' or bool(m.get('lev')) for m in UNIVERSE['stocks']):
        long = {'v': 1, 'asOf': ldates[-1], 'dates': ldates,
                'index': {'s': UNIVERSE['index']['s'], 'c': [round(idx_bars[d][3], 2) for d in ldates]},
                's': lser}
        if l2 and any(v is not None for v in l2):
            first = next(v for v in l2 if v is not None)
            long['index2'] = {'s': i2['s'], 'c': [round(first if v is None else v, 2) for v in l2]}
        ix = {}
        for e in UNIVERSE.get('extra', []):  # indices sous-jacents des ETF à levier (signaux du robot 2)
            try:
                lx = long_series(daily_bars(yf.chart(e['s'], rng)), ldates)
                first = next((v for v in lx if v is not None), None)
                if first is not None:
                    ix[e['s']] = [round(first if v is None else v, 2) for v in lx]
            except RuntimeError as err:
                log(f'::warning::{e["n"]} indisponible : {err}')
        if ix:
            long['ix'] = ix
        write_json('long.json', long)
        log(f'Historique long : {len(ldates)} séances, {ldates[0]} -> {ldates[-1]}, {len(lser)} actions')
    elif do_long:
        log(f'::warning::Historique long non régénéré ({len(ldates)} séances, {len(lser)} actions)')


# ---------- barres de 15 minutes (robot intraday) ----------
def intraday(yf, rng):
    """Fusionne les barres de 15 minutes de Yahoo dans site/data/intraday.json (heure de Paris)."""
    syms = UNIVERSE.get('intraday') or []
    if not syms:
        return
    path = os.path.join(DATA, 'intraday.json')
    try:
        with open(path, encoding='utf-8') as f:
            old = json.load(f)
        days = old.get('days') or {}
    except Exception:
        days = {}
    fresh = {}
    for sym in syms:
        time.sleep(0.3)
        try:
            res = yf.chart(sym, rng, '15m')
        except RuntimeError as e:
            log(f'::warning::Barres 15 min {sym} : {e}')
            continue
        ts = res.get('timestamp') or []
        q = ((res.get('indicators') or {}).get('quote') or [{}])[0]
        col = lambda k: q.get(k) or [None] * len(ts)
        o, h, l, c = col('open'), col('high'), col('low'), col('close')
        dec = 2 if sym.startswith('^') else 4
        for i, t in enumerate(ts):
            if c[i] is None:
                continue
            dt = datetime.datetime.fromtimestamp(t, PARIS)
            m = dt.hour * 60 + dt.minute
            if m < 9 * 60 or m > 17 * 60 + 30:
                continue
            bar = [round(v if v is not None else c[i], dec) for v in (o[i], h[i], l[i], c[i])]
            fresh.setdefault(dt.date().isoformat(), {}).setdefault(sym, {})[m] = bar
    if not fresh:
        return
    for d, per in fresh.items():
        prev = days.get(d) or {}
        merged = {}
        for sym in syms:  # une valeur absente du nouveau relevé garde ses anciennes barres
            arr = prev.get(sym) or []
            kept = {m: arr[i] for i, m in enumerate(prev.get('m') or []) if i < len(arr) and arr[i] is not None}
            merged[sym] = {**kept, **(per.get(sym) or {})}
        mins = sorted({m for bars in merged.values() for m in bars})
        day = {'m': mins}
        for sym in syms:
            day[sym] = [merged[sym].get(m) for m in mins]
        days[d] = day
    keep = sorted(days)[-INTRA_DAYS:]
    data = {'v': 1, 't': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'step': 15, 'syms': syms,
            'days': {d: days[d] for d in keep}}
    write_json('intraday.json', data)
    log(f'Barres 15 min : {len(keep)} séances ({keep[0]} -> {keep[-1]}), {len(fresh)} mise(s) à jour')


def safe_intraday(yf, rng):
    try:
        intraday(yf, rng)
    except Exception as e:  # les barres de 15 minutes ne doivent jamais bloquer la publication des cours
        log(f'::warning::Barres 15 min non mises à jour : {e}')


# ---------- cours de la séance ----------
def _raw(r, k):
    v = r.get(k)
    return v.get('raw') if isinstance(v, dict) else v


def rec_from_quote(r):
    """[dernier, ouverture, plus haut, plus bas, clôture précédente, horodatage] depuis v7/quote."""
    p, ts = _raw(r, 'regularMarketPrice'), _raw(r, 'regularMarketTime')
    if not p or not ts:
        return None
    o, h, l, pc = (_raw(r, k) for k in ('regularMarketOpen', 'regularMarketDayHigh', 'regularMarketDayLow', 'regularMarketPreviousClose'))
    rec = [round(p, 4), round(o, 4), round(max(h, p), 4), round(min(l, p), 4)] if (o and h and l) else [round(p, 4), None, None, None]
    return rec + [round(pc, 4) if pc else None, int(ts)]


def rec_from_chart(res):
    meta = res.get('meta') or {}
    bars = daily_bars(res)
    days = sorted(bars)
    price, ts = meta.get('regularMarketPrice'), meta.get('regularMarketTime')
    if not price or not ts or not days:
        return None
    session = datetime.datetime.fromtimestamp(ts, PARIS).date().isoformat()
    if days[-1] == session:
        o, h, l, _ = bars[days[-1]]
        prev = bars[days[-2]][3] if len(days) > 1 else meta.get('chartPreviousClose')
        rec = [round(price, 4), round(o, 4), round(max(h, price), 4), round(min(l, price), 4)]
    else:  # pas encore de barre pour cette séance
        prev = bars[days[-1]][3]
        rec = [round(price, 4), None, None, None]
    return rec + [round(prev, 4) if prev else None, int(ts)]


def live(yf, force):
    now = datetime.datetime.now(PARIS)
    today = now.date()
    minute = now.hour * 60 + now.minute
    idx_sym = UNIVERSE['index']['s']
    i2 = (UNIVERSE.get('index2') or {}).get('s')
    stock_syms = [m['s'] for m in UNIVERSE['stocks']]
    syms = [idx_sym] + ([i2] if i2 else []) + stock_syms
    recs, errors = {}, []
    for sym, r in yf.quotes(syms).items():
        rec = rec_from_quote(r)
        if rec:
            recs[sym] = rec
    via_batch = sum(x in recs for x in stock_syms)
    missing = [x for x in syms if x not in recs]
    if len(missing) > 25 and via_batch:
        missing = [x for x in missing if x in (idx_sym, i2)] + [x for x in missing if x not in (idx_sym, i2)][:25]
    for sym in missing:
        time.sleep(0.25)
        try:
            rec = rec_from_chart(yf.chart(sym, '5d'))
        except RuntimeError as e:
            errors.append(str(e))
            if yf.fails >= 4:
                break
            continue
        if rec:
            recs[sym] = rec
        else:
            errors.append(f'{sym} : réponse incomplète')
    idx = recs.get(idx_sym)
    quotes = {x: recs[x] for x in stock_syms if x in recs}
    if len(quotes) < MIN_LIVE * len(stock_syms) or idx is None:
        log(f'::warning::Relevé incomplet ({len(quotes)}/{len(stock_syms)} valeurs) : {errors[:4]}')
        output('publier', 'oui' if force else 'non')
        return
    day = lambda r: datetime.datetime.fromtimestamp(r[5], PARIS).date().isoformat()
    session = max(day(r) for r in quotes.values())
    for r in list(quotes.values()) + [idx] + ([recs[i2]] if i2 in recs else []):
        if day(r) != session:  # place fermée ce jour-là (jour férié local) : pas de barre pour la séance
            r[1] = r[2] = r[3] = None
    is_open = is_trading_day(today) and 9 * 60 <= minute < close_minute(today) + 5 and session == today.isoformat()
    data = {
        'v': 1,
        't': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'session': session,
        'state': 'open' if is_open else 'closed',
        'ts': max(r[5] for r in quotes.values()),
        'idx': idx,
        'q': quotes,
        'src': 'Yahoo Finance',
    }
    if i2 in recs:
        data['idx2'] = recs[i2]
    write_json('live.json', data)
    if errors:
        log(f'::warning::Valeurs manquantes : {errors[:10]}')
    log(f'Cours : séance {session}, {"ouverte" if is_open else "fermée"}, CAC 40 {idx[0]}, '
        f'{len(quotes)}/{len(stock_syms)} valeurs ({via_batch} par requête groupée)')
    output('publier', 'oui')


def phase():
    """Relevé complet dû ? Une fois par jour de bourse, 15 minutes après la clôture, tant que l'historique n'a pas la séance du jour
    (sert aux déclenchements extérieurs, qui arrivent toutes les 15 minutes sans dire s'il faut aussi l'historique)."""
    now = datetime.datetime.now(PARIS)
    today = now.date()
    try:
        with open(os.path.join(DATA, 'history.json'), encoding='utf-8') as f:
            as_of = json.load(f).get('asOf', '')
    except Exception:
        as_of = ''
    due = is_trading_day(today) and now.hour * 60 + now.minute >= close_minute(today) + 15 and as_of < today.isoformat()
    log(f'Historique au {as_of or "?"} : relevé complet {"à faire" if due else "inutile"}')
    output('complet', 'oui' if due else 'non')


def in_window():
    now = datetime.datetime.now(PARIS)
    m = now.hour * 60 + now.minute
    return is_trading_day(now.date()) and 8 * 60 + 58 <= m <= close_minute(now.date()) + 25


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    force = '--force' in sys.argv
    if mode not in ('daily', 'live', 'phase'):
        sys.exit('usage : update_prices.py daily | live [--force] | phase')
    if mode == 'phase':
        phase()
        sys.exit(0)
    if mode == 'live' and not force and not in_window():
        log('Hors séance : rien à publier')
        output('publier', 'non')
        sys.exit(0)
    client = Yahoo()
    if mode == 'daily':
        daily(client)
        safe_intraday(client, '60d')
    else:
        live(client, force)
        safe_intraday(client, '1d')
