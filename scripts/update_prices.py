#!/usr/bin/env python3
"""Relevé des cours du CAC 40 pour le Simulateur PEA (exécuté par GitHub Actions).

    python3 scripts/update_prices.py daily
        Historique de 2 ans (clôtures ajustées des divisions) et ouverture / plus haut / plus bas
        des 40 dernières séances -> site/data/history.json

    python3 scripts/update_prices.py live [--force]
        Dernier cours de chaque valeur pendant la séance -> site/data/live.json
        Sans --force, ne fait rien hors séance.

Source : Yahoo Finance (cours différés d'environ 15 minutes). Bibliothèque standard uniquement.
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
UA = ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Version/18.0 Safari/605.1.15')
N_DAYS = 504          # environ 2 ans de séances
N_OHLC = 40           # séances avec ouverture / plus haut / plus bas (exécution des ordres en attente)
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


# ---------- Yahoo Finance ----------
def fetch(sym, rng):
    q = urllib.parse.quote(sym)
    err = None
    for attempt in range(4):
        host = 'query1' if attempt % 2 == 0 else 'query2'
        url = (f'https://{host}.finance.yahoo.com/v8/finance/chart/{q}'
               f'?range={rng}&interval=1d&includePrePost=false')
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json',
                                                       'Accept-Language': 'fr-FR,fr;q=0.9,en;q=0.8'})
            with urllib.request.urlopen(req, timeout=25) as r:
                j = json.loads(r.read().decode('utf-8'))
            res = (j.get('chart') or {}).get('result') or []
            if res:
                return res[0]
            err = (j.get('chart') or {}).get('error')
        except Exception as e:  # réseau, quota (429), JSON invalide
            err = e
        time.sleep(1.5 + 2 * attempt)
    raise RuntimeError(f'{sym} : {err}')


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
def daily():
    now = datetime.datetime.now(PARIS)
    today = now.date()
    in_session = is_trading_day(today) and now.hour * 60 + now.minute < close_minute(today) + 10
    try:
        idx_bars = daily_bars(fetch(UNIVERSE['index']['s'], '2y'))
    except RuntimeError as e:
        log(f'::warning::Historique non mis à jour : {e}')
        return
    dates = sorted(idx_bars)
    if in_session and dates and dates[-1] == today.isoformat():
        dates = dates[:-1]  # séance en cours : pas encore de clôture définitive
    dates = dates[-N_DAYS:]
    if len(dates) < 400:
        log(f'::warning::Historique trop court ({len(dates)} séances), fichier conservé')
        return
    odates = dates[-N_OHLC:]
    stocks, ohlc = [], {}
    for meta in UNIVERSE['stocks']:
        time.sleep(0.4)
        try:
            bars = daily_bars(fetch(meta['s'], '2y'))
        except RuntimeError as e:
            log(f'::warning::Historique non mis à jour ({e}), fichier conservé')
            return
        closes, prev = [], None
        for d in dates:
            if d in bars:
                prev = bars[d][3]
            closes.append(prev)
        missing = sum(x is None for x in closes)
        first = next((x for x in closes if x is not None), None)
        if first is None or missing > 30:
            log(f'::warning::{meta["s"]} : données incomplètes, fichier conservé')
            return
        closes = [first if x is None else x for x in closes]
        unit = tick_unit(closes)
        dec = 3 if unit < 0.01 else 2
        stocks.append({**meta, 'u': unit, 'c': [round(x, dec) for x in closes]})
        ohlc[meta['s']] = [[round(v, dec) for v in bars[d]] if d in bars else None for d in odates]
    data = {
        'v': 2,
        'source': 'Yahoo Finance (cours de clôture quotidiens, ajustés des divisions)',
        'generatedAt': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'asOf': dates[-1],
        'dates': dates,
        'index': {'s': UNIVERSE['index']['s'], 'n': UNIVERSE['index']['n'],
                  'c': [round(idx_bars[d][3], 2) for d in dates]},
        'stocks': stocks,
        'ohlc': {'dates': odates, 's': ohlc},
    }
    write_json('history.json', data)
    log(f'Historique : {len(dates)} séances, {dates[0]} -> {dates[-1]}, {len(stocks)} valeurs')


# ---------- cours de la séance ----------
def live(force):
    now = datetime.datetime.now(PARIS)
    today = now.date()
    minute = now.hour * 60 + now.minute
    window = is_trading_day(today) and 8 * 60 + 58 <= minute <= close_minute(today) + 25
    if not window and not force:
        log('Hors séance : rien à publier')
        output('publier', 'non')
        return
    quotes, errors, idx = {}, [], None
    for sym in [UNIVERSE['index']['s']] + [m['s'] for m in UNIVERSE['stocks']]:
        time.sleep(0.25)
        try:
            res = fetch(sym, '5d')
        except RuntimeError as e:
            errors.append(str(e))
            continue
        meta = res.get('meta') or {}
        bars = daily_bars(res)
        days = sorted(bars)
        price, ts = meta.get('regularMarketPrice'), meta.get('regularMarketTime')
        if not price or not ts or not days:
            errors.append(f'{sym} : réponse incomplète')
            continue
        session = datetime.datetime.fromtimestamp(ts, PARIS).date().isoformat()
        if days[-1] == session:
            o, h, l, _ = bars[days[-1]]
            prev = bars[days[-2]][3] if len(days) > 1 else meta.get('chartPreviousClose')
            rec = [round(price, 4), round(o, 4), round(max(h, price), 4), round(min(l, price), 4)]
        else:  # pas encore de barre pour cette séance
            prev = bars[days[-1]][3]
            rec = [round(price, 4), None, None, None]
        rec += [round(prev, 4) if prev else None, int(ts)]
        if sym == UNIVERSE['index']['s']:
            idx = rec
        else:
            quotes[sym] = rec
    if len(quotes) < 35 or idx is None:
        log(f'::warning::Relevé incomplet ({len(quotes)} valeurs) : {errors[:5]}')
        output('publier', 'oui' if force else 'non')
        return
    session = max(datetime.datetime.fromtimestamp(r[5], PARIS).date().isoformat() for r in quotes.values())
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
    write_json('live.json', data)
    if errors:
        log(f'::warning::Valeurs manquantes : {errors}')
    log(f'Cours : séance {session}, {"ouverte" if is_open else "fermée"}, CAC 40 {idx[0]}, {len(quotes)} valeurs')
    output('publier', 'oui')


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else ''
    if mode == 'daily':
        daily()
    elif mode == 'live':
        live('--force' in sys.argv)
    else:
        sys.exit('usage : update_prices.py daily | live [--force]')
