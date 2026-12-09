"""Flights tab.

Flights come from two places: calendar events that carry a flight number ("Vuelo TK1860", "Flight to Istanbul (TK 1860)",
"IB3166 MAD-LHR"...), and flights the user follows by hand (somebody else's flight; IB3166 or the plane's own IBE3166). For each one:
  - the route (airports) comes from adsbdb.com, once a day per flight;
  - the live position comes from adsb.lol, once a minute, only from a little before take-off until it lands.
Both are free and need no account. Nothing goes on the network while no flight is close, so the PC does no extra work.
Only the flight number is ever sent; never the calendar event itself.
Nothing is made up: a route that does not match the calendar or the plane's position is not shown, and a plane is
only "landed" once it has been seen flying (or is at its destination after its departure time).
"""
import json, math, re, threading, time, urllib.error, urllib.parse, urllib.request
from config import S, log

UA = {'User-Agent': 'Sidedesk (https://github.com/foxandres/Sidedesk)'}
NUM = re.compile(r'(?<![A-Z0-9])([A-Z][A-Z0-9]|[0-9][A-Z])[ -]?(\d{1,4})(?![0-9])')
HINT = re.compile(r'vuelo|flight|\bvol\b|flug|volo|✈|→|->|avi[oó]n|aeropuerto|airport|embarque|boarding', re.I)
FIRST = re.compile(r'^\W*([A-Z][A-Z0-9]|[0-9][A-Z])[ -]?(\d{1,4})\b')   # 'TK1860 Madrid → Estambul'
PAIR = re.compile(r'\b([A-Z]{3})\s*(?:-|–|→|->|>|\bto\b|\ba\b)\s*([A-Z]{3})\b')
IATA = re.compile(r'([A-Z][A-Z0-9]|[0-9][A-Z])0*(\d{1,4})([A-Z]?)')        # what is on the ticket: IB3166, U2 1234, FR 1234
ICAO = re.compile(r'([A-Z]{3})(\d{1,4}[A-Z]{0,2})')                     # what the plane sends: IBE3166, RYR5LK
NOT_A_FLIGHT_BEFORE = re.compile(r'(puerta|gate|terminal|asiento|seat|fila|row|sala|planta|piso|hab\.?|habitaci[oó]n|room|mostrador|counter|'
                                 r'cinta|belt|carrusel|parking|plaza|n[ºo°]\.?|#)\s*$', re.I)
NOT_A_FLIGHT_AFTER = re.compile(r'\s?(?:[:.,h]\s?\d|h\b|hrs?\b|min|kg|km|%|€|\$)', re.I)
# The plane sends the ICAO code of the airline, the ticket shows the IATA one. adsbdb usually knows the pair;
# this short list is only for when it does not.
AIRLINES = {'IB': 'IBE', 'I2': 'IBS', 'VY': 'VLG', 'UX': 'AEA', 'FR': 'RYR', 'U2': 'EZY', 'V7': 'VOE', 'NT': 'IBB', 'YW': 'ANE', 'LH': 'DLH',
            'BA': 'BAW', 'AF': 'AFR', 'KL': 'KLM', 'TK': 'THY', 'LX': 'SWR', 'OS': 'AUA', 'SN': 'BEL', 'AZ': 'ITY', 'TP': 'TAP', 'EI': 'EIN',
            'SK': 'SAS', 'AY': 'FIN', 'LO': 'LOT', 'W6': 'WZZ', 'DY': 'NOZ', 'D8': 'IBK', 'EW': 'EWG', 'EK': 'UAE', 'QR': 'QTR', 'EY': 'ETD',
            'AA': 'AAL', 'UA': 'UAL', 'DL': 'DAL', 'AC': 'ACA', 'AR': 'ARG', 'AM': 'AMX', 'AV': 'AVA', 'CM': 'CMP', 'HV': 'TRA', 'TO': 'TVF',
            'LS': 'EXS', 'A3': 'AEE', 'MS': 'MSR', 'AT': 'RAM', 'ET': 'ETH', 'SQ': 'SIA', 'CX': 'CPA', 'JL': 'JAL', 'NH': 'ANA', 'QF': 'QFA',
            'VS': 'VIR', 'B6': 'JBU', 'WN': 'SWA', 'LG': 'LGL', 'BT': 'BTI', 'RO': 'ROT', 'PC': 'PGT', 'SU': 'AFL', 'LA': 'LAN', 'G3': 'GLO'}
AHEAD = 14 * 86400           # a calendar flight shows up 2 weeks before (as far as the calendar is read)
FOLLOW = 36 * 3600           # a followed flight is dropped after 36 h
NEAR = 100                   # km: an airport this close to home is "your" airport


def km(a, b):
    """Great-circle distance between two {'lat', 'lon'}."""
    if not a or not b or a.get('lat') is None or b.get('lat') is None:
        return None
    p1, p2 = math.radians(a['lat']), math.radians(b['lat'])
    d = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(b['lon'] - a['lon']) / 2) ** 2
    return 12742 * math.asin(math.sqrt(d))


def car(d):
    """Rough minutes by car for d km (no traffic data: a fair average)."""
    return None if d is None else int(round((d * 1.3 / 55 * 60 + 10) / 5) * 5)


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return json.loads(r.read().decode('utf-8'))


def clean(n):
    """A flight number typed by hand, as Sidedesk keeps it: 'IB3166' from 'ib 3166' or 'IB03166', 'RYR5LK' as it is.
    Also finds it inside pasted text ('Vuelo IB3166 a Londres'). None if there is none."""
    t = re.sub(r'\s+', ' ', (n or '').upper()).strip()
    x = t.replace(' ', '').replace('-', '')
    m = IATA.fullmatch(x)
    if m and not (any(c.isdigit() for c in m[1]) and len(m[2]) < 3):   # 'B12' is a gate, 'T4' a terminal
        return m[1] + str(int(m[2])) + m[3]
    m = ICAO.fullmatch(x)
    if m:
        return x
    found = candidates(t)
    return found[0] if found else None


def candidates(text):
    """Flight numbers in a text, leaving out what only looks like one: gates (B12), terminals (T4), seats, times (T4 12:30)..."""
    out = []
    for m in NUM.finditer(text):
        desig, digits = m[1], m[2]
        if NOT_A_FLIGHT_BEFORE.search(text[max(0, m.start() - 14):m.start()]) or NOT_A_FLIGHT_AFTER.match(text[m.end():m.end() + 4]):
            continue
        if any(c.isdigit() for c in desig) and len(digits) < 3:   # 'B12', 'T4 12', 'A3 1': gates and terminals, not flights
            continue
        out.append(desig + str(int(digits)))
    return list(dict.fromkeys(out))


def numbers(ev):
    """Flight numbers in a calendar event (only if it looks like a flight)."""
    title = ev.get('titulo', '')
    text = (title + ' · ' + ev.get('lugar', '')).strip()
    x = re.sub(r'[\s-]', '', title.upper())
    if IATA.fullmatch(x) and (len(x) > 3 or HINT.search(text)):   # the title is only the number
        return [clean(x)]
    m = FIRST.match(title)
    if m and re.search('[-–→>]', title) and candidates(title[:m.end()]):
        return [m[1] + str(int(m[2]))]
    if not (HINT.search(text) or PAIR.search(text)):
        return []
    return candidates(text)


def fid(f):
    """A followed flight's id: the number, plus the day if it has one (the same number flies every day)."""
    return f['n'] + ('@' + f['dia'] if f.get('dia') else '')


def window(f):
    """(from, until) for a followed flight: on its day (until noon the next day, for night flights), or 36 h from when it was added."""
    if f.get('dia'):
        try:
            a = time.mktime(time.strptime(f['dia'], '%Y-%m-%d'))
            return a, a + 36 * 3600
        except ValueError:
            pass
    return 0, f.get('t', 0) + FOLLOW


def callsign(n, r=None):
    """What the plane sends for flight n: from adsbdb if it knows it, otherwise IB3166 → IBE3166."""
    if r and r.get('cs'):
        return r['cs']
    m = IATA.fullmatch(n)
    if m and m[1] in AIRLINES:
        return AIRLINES[m[1]] + m[2] + m[3]
    return n


def fits(r, text):
    """False when the calendar names its airports (MAD-LHR) and the route adsbdb has for that number is somewhere else:
    the numbers are reused and adsbdb's routes are sent in by volunteers, so they can be old."""
    codes = {c for p in PAIR.findall(text) for c in p}
    if not codes or not r.get('de') or not r.get('a'):
        return True
    return bool(codes & {r['de'].get('iata'), r['a'].get('iata')})


def track(p, a, b):
    """(km off the great circle a→b, km along it) for the point p."""
    R = 6371.0
    rad = math.radians
    def bearing(x, y):
        f1, f2, dl = rad(x['lat']), rad(y['lat']), rad(y['lon'] - x['lon'])
        return math.atan2(math.sin(dl) * math.cos(f2), math.cos(f1) * math.sin(f2) - math.sin(f1) * math.cos(f2) * math.cos(dl))
    d = km(a, p) / R
    t = bearing(a, p) - bearing(a, b)
    xt = math.asin(max(-1.0, min(1.0, math.sin(d) * math.sin(t))))
    at = math.acos(max(-1.0, min(1.0, math.cos(d) / max(1e-9, math.cos(xt))))) * (1 if math.cos(t) >= 0 else -1)
    return abs(xt) * R, at * R


def plausible(p, r):
    """Is a plane at p flying the route r? None if there is no way to tell."""
    if not r or not r.get('de') or not r.get('a') or None in (r['de'].get('lat'), r['a'].get('lat')):
        return None
    total = km(r['de'], r['a'])
    if not total:
        return None
    off, along = track(p, r['de'], r['a'])
    return off < max(200, total * 0.2) and -150 < along < total + 150


class Flights:
    def __init__(self):
        self.routes = {}         # 'TK1860' -> (when, route or None)
        self.live = {}           # 'TK1860' -> state kept between looks (took off, last position...)
        self.told = set()        # reminders already sent
        self.list = []
        self.ev = threading.Event()
        self.send = None

    def wake(self):
        self.ev.set()

    # ------------------------------------------------------------ data
    def route(self, n):
        t, r = self.routes.get(n, (0, None))
        if time.time() - t < (86400 if r else 3 * 3600):
            return r
        try:
            j = get('https://api.adsbdb.com/v0/callsign/' + urllib.parse.quote(n)).get('response')
            f = j.get('flightroute') if isinstance(j, dict) else None
            if f:
                ap = lambda x: {'iata': x.get('iata_code') or x.get('icao_code'), 'ciudad': (x.get('municipality') or '').split(',')[-1].strip(),
                                'nombre': x.get('name') or '', 'pais': x.get('country_iso_name'), 'lat': x.get('latitude'), 'lon': x.get('longitude')}
                r = {'cs': f.get('callsign_icao') or n, 'linea': (f.get('airline') or {}).get('name') or '', 'de': ap(f['origin']), 'a': ap(f['destination'])}
            else:
                r = None
        except urllib.error.HTTPError as e:
            if e.code != 404:              # 404: adsbdb does not know that flight number, an answer like any other
                return self._failed(n, r, e)
            r = None
        except Exception as e:
            return self._failed(n, r, e)
        self.routes[n] = (time.time(), r)
        return r

    def _failed(self, n, r, e):
        """adsbdb did not answer: keep what we had and ask again in 10 minutes, not on every look."""
        log.info('flight route %s: %s', n, type(e).__name__)
        self.routes[n] = (time.time() - (86400 if r else 3 * 3600) + 600, r)
        return r

    def position(self, cs, r=None):
        """Live state of the plane, {} if it is not flying (or not seen), None if nobody answered.
        If several planes send that callsign, the one on the route; otherwise the most recently heard."""
        m = re.fullmatch(r'([A-Z]{3})(\d{1,4})([A-Z]{0,2})', cs)
        names = list(dict.fromkeys([cs] + ([m[1] + m[2].zfill(4) + m[3], m[1] + str(int(m[2])) + m[3]] if m else [])))  # IBE0539 / IBE539
        for base in ('https://api.adsb.lol/v2/callsign/', 'https://opendata.adsb.fi/api/v2/callsign/'):
            try:
                for c in names:
                    ac = [a for a in get(base + urllib.parse.quote(c)).get('ac') or [] if a.get('lat') is not None
                          and (a.get('flight') or c).strip().upper() == c]      # exactly that callsign, not one that starts the same
                    if ac:
                        on = [a for a in ac if plausible({'lat': a['lat'], 'lon': a['lon']}, r)]
                        return min(on or ac, key=lambda a: a.get('seen_pos', a.get('seen', 99)) or 0)
                return {}
            except Exception as e:
                log.info('flight position: %s', type(e).__name__)
        return None              # no answer at all: keep what we knew

    # ------------------------------------------------------------ one look
    def look(self, events):
        now = time.time(); home = S['weather']; out = []
        found = {}
        for e in events or []:
            if e.get('todo'):
                continue
            for n in numbers(e):
                if n and n not in found and e['fin'] > now - 3600 and e['ini'] < now + AHEAD:
                    found[n] = {'n': n, 'sal': e['ini'], 'lle': e['fin'] if e['fin'] > e['ini'] else None, 'propio': True,
                                'texto': e.get('titulo', '') + ' · ' + e.get('lugar', '')}
        follow = [f for f in S['followed_flights'] if now < window(f)[1]]
        if len(follow) != len(S['followed_flights']):
            S.set(followed_flights=follow)
        for f in follow:
            k = fid(f)
            if k not in found:
                found[k] = {'n': f['n'], 'sal': None, 'lle': None, 'propio': False, 'nombre': f.get('nombre') or '',
                            'fecha': window(f)[0] if f.get('dia') else None, 'ventana': window(f)}
        busy = False
        done = []
        for k, f in found.items():
            n = f['n']
            r = self.route(n)
            aviso = None
            if not r:
                if f['propio']:
                    continue     # a number that is not a flight
                r = {'cs': None, 'linea': '', 'de': None, 'a': None}
                aviso = 'No encuentro la ruta de este número. Si es correcto, aparecerá en cuanto el avión emita su posición.'
            elif f['propio'] and not fits(r, f['texto']):
                r = dict(r, de=None, a=None)
                aviso = 'La ruta publicada para este número no coincide con tu calendario: se muestran las horas del calendario.'
            f.pop('texto', None)
            st = self.live.setdefault(k, {})
            if st.get('dudosa'):
                r = dict(r, de=None, a=None)
                aviso = 'El avión no va por la ruta publicada para este número: se muestra solo lo que emite el avión.'
            f.update(id=k, linea=r['linea'], de=r['de'], a=r['a'], aviso=aviso)
            if f['propio']:
                watch = f['sal'] - 45 * 60 <= now <= (f['lle'] or f['sal'] + 12 * 3600) + 3600
            else:                # a followed flight with a date is only looked for on that day
                watch = f.pop('ventana')[0] <= now
            f.setdefault('nombre', ''); f.setdefault('fecha', None)
            if watch and not st.get('fin'):
                busy = True
                p = self.position(callsign(n, r), r)
                if p is not None:
                    self.state(f, st, p, now, r)
            f.update(estado=st.get('estado', 'pronto'), despego=st.get('despego'), eta=st.get('eta'), prog=st.get('prog'),
                     alt=st.get('alt'), vel=st.get('vel'))
            if f['estado'] == 'pronto' and f['lle'] and now > f['lle'] + 1800:
                f['estado'] = 'fin'
            dh, ah = km(home, f['de']), km(home, f['a'])
            f['casa_de'] = dh is not None and dh < NEAR
            f['casa_a'] = ah is not None and ah < NEAR
            f['coche'] = car(dh if f['casa_de'] else ah if f['casa_a'] else None)
            if f['propio'] and f['casa_de'] and f['sal'] and f['estado'] == 'pronto':
                far = f['de'] and f['a'] and f['de'].get('pais') != f['a'].get('pais')
                f['salir'] = f['sal'] - (150 if far else 120) * 60 - f['coche'] * 60
            self.remind(f, now)
            if f['estado'] != 'fin':
                out.append(f)
            elif not f['propio']:
                done.append(k)   # followed once: it has landed, stop following it
        if done:
            S.set(followed_flights=[f for f in S['followed_flights'] if fid(f) not in done])
        out.sort(key=lambda f: f['sal'] or f.get('eta') or f.get('fecha') or now + AHEAD)
        self.list = out
        return busy

    def state(self, f, st, p, now, r=None):
        alt = p.get('alt_baro') if p else None
        if alt == 'ground':
            ground = True
        elif isinstance(alt, (int, float)) and alt > 1500:      # ft: some planes send no speed
            ground = False
        else:
            ground = (p.get('gs') or 0) < 50 if p else True
        if p:
            pos = {'lat': p['lat'], 'lon': p['lon']}
            st['pos'] = pos
            if not ground:
                ok = plausible(pos, r)
                if ok is False:
                    st['lejos'] = st.get('lejos', 0) + 1
                    if st['lejos'] >= 2:              # twice in a row: the published route is not this plane's
                        st['dudosa'] = True; f['de'] = f['a'] = None
                        f['aviso'] = 'El avión no va por la ruta publicada para este número: se muestra solo lo que emite el avión.'
                elif ok:
                    st['lejos'] = 0
                st['estado'] = 'aire'; st.setdefault('despego', int(now))
                st['alt'] = int(alt * 0.3048) if isinstance(alt, (int, float)) else None
                st['vel'] = int((p.get('gs') or 0) * 1.852)
                total, rest = km(f['de'], f['a']), km(pos, f['a'])
                if total and rest is not None and not st.get('dudosa'):
                    st['prog'] = max(0.0, min(1.0, 1 - rest / total))
                    if st['vel'] > 100:
                        st['eta'] = int(now + rest / st['vel'] * 3600 + 8 * 60)
                else:
                    st['prog'] = st['eta'] = None
            elif st.get('estado') == 'aire' or ((km(pos, f['a']) or 999) < 15 and f.get('sal') and now > f['sal'] + 30 * 60):
                # landed: seen flying before, or on the ground at the destination after its departure time.
                # A plane waiting at an airport before take-off is never called "landed".
                st['estado'] = 'aterrizado'; st['prog'] = 1; st.setdefault('llego', int(now))
            else:
                st['estado'] = 'tierra'
        elif st.get('estado') == 'aire' and (km(st.get('pos'), f['a']) or 999) < 80:
            st['estado'] = 'aterrizado'; st['prog'] = 1; st.setdefault('llego', int(now))
        if st.get('llego') and now - st['llego'] > 3600:
            st['fin'] = True; st['estado'] = 'fin'

    # ------------------------------------------------------------ reminders on the tablet
    def tell(self, key, title, body):
        if key in self.told or not self.send:
            return
        self.told.add(key)
        self.send(notify={'app': 'Sidedesk', 'title': title, 'body': body, 'vibrate': True})

    def remind(self, f, now):
        hm = lambda t: time.strftime('%H:%M', time.localtime(t))
        es = S['language'] != 'en'
        k, lab = f.get('id', f['n']), (f"{f['nombre']} ({f['n']})" if f.get('nombre') else f['n'])
        s = f.get('salir')
        if s and s - 15 * 60 <= now < s + 15 * 60:
            if now < s:
                self.tell(k + 'go15', 'Sal hacia el aeropuerto en 15 min' if es else 'Leave for the airport in 15 min',
                          (f"{f['n']} despega a las {hm(f['sal'])}" if es else f"{f['n']} takes off at {hm(f['sal'])}"))
            else:
                self.tell(k + 'go', 'Hora de salir hacia el aeropuerto' if es else 'Time to leave for the airport',
                          (f"{f['n']} despega a las {hm(f['sal'])}" if es else f"{f['n']} takes off at {hm(f['sal'])}"))
        if f['estado'] == 'aire' and f['casa_a'] and f.get('eta') and f['coche']:
            go = f['eta'] - (f['coche'] + 15) * 60
            if go <= now:
                city = (f['a'] or {}).get('ciudad') or (f['a'] or {}).get('iata') or ''
                self.tell(k + 'pick', f"{lab} aterriza a las {hm(f['eta'])}" if es else f"{lab} lands at {hm(f['eta'])}",
                          (f'Si vas a recoger a alguien, es hora de salir hacia {city}.' if es else f'If you are picking someone up, time to leave for {city}.'))
        if f['estado'] == 'aterrizado':
            self.tell(k + 'land', f"{lab} ha aterrizado" if es else f"{lab} has landed", '')

    # ------------------------------------------------------------ followed by hand
    def follow(self, x, on=True):
        """Follow: x is the number, or JSON {'n': number, 'dia': 'YYYY-MM-DD' (optional), 'nombre': who (optional)}.
        Stop following: x is the flight's id (as in the list) or its number."""
        if not on:
            lst = [f for f in S['followed_flights'] if x not in (fid(f), f['n'])]
            S.set(followed_flights=lst); self.wake()
            return True
        d = {'n': x}
        if x.lstrip().startswith('{'):
            try:
                d = json.loads(x)
            except ValueError:
                return False
        n = clean(str(d.get('n') or ''))
        if not n:
            return False
        f = {'n': n, 't': int(time.time())}
        dia = str(d.get('dia') or '').strip()
        if dia:
            try:
                day = time.mktime(time.strptime(dia, '%Y-%m-%d'))
            except ValueError:
                return False
            if not (time.time() - 86400 * 1.5 < day < time.time() + 330 * 86400):
                return False
            f['dia'] = dia
        nombre = re.sub(r'\s+', ' ', str(d.get('nombre') or '')).strip()[:30]
        if nombre:
            f['nombre'] = nombre
        lst = [g for g in S['followed_flights'] if fid(g) != fid(f)]
        S.set(followed_flights=(lst + [f])[-8:])
        self.live.pop(fid(f), None)
        self.wake()
        return True

    def run(self, events, send):
        self.send = send
        while True:
            try:
                if not S['flights_on']:
                    self.list, busy = [], False
                    self.ev.wait(); self.ev.clear(); continue
                busy = self.look(events())
            except Exception as e:
                log.info('flights: %s', e); busy = False
            self.ev.wait(60 if busy else 600); self.ev.clear()


VUELOS = Flights()
