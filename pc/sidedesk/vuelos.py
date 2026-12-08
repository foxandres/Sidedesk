"""Flights tab.

Flights come from two places: calendar events that carry a flight number ("Vuelo TK1860", "Flight to Istanbul (TK 1860)",
"IB3166 MAD-LHR"...), and flights the user follows by hand (somebody else's flight). For each one:
  - the route (airports) comes from adsbdb.com, once a day per flight;
  - the live position comes from adsb.lol, once a minute, only from a little before take-off until it lands.
Both are free and need no account. Nothing goes on the network while no flight is close, so the PC does no extra work.
Only the flight number is ever sent; never the calendar event itself.
"""
import json, math, re, threading, time, urllib.parse, urllib.request
from config import S, log

UA = {'User-Agent': 'Sidedesk (https://github.com/foxandres/Sidedesk)'}
NUM = re.compile(r'(?<![A-Z0-9])([A-Z][A-Z0-9]|[0-9][A-Z])\s?(\d{1,4})(?![0-9])')
HINT = re.compile(r'vuelo|flight|\bvol\b|flug|volo|✈|→|->|avi[oó]n|aeropuerto|airport|embarque|boarding', re.I)
FIRST = re.compile(r'^\W*([A-Z][A-Z0-9]|[0-9][A-Z])\s?(\d{1,4})\b')     # 'TK1860 Madrid → Estambul'
PAIR = re.compile(r'\b([A-Z]{3})\s*(?:-|–|→|->|>|\bto\b|\ba\b)\s*([A-Z]{3})\b')
ONLY = re.compile(r'^\W*([A-Z][A-Z0-9]|[0-9][A-Z])\s?(\d{1,4})\W*$')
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
    m = ONLY.match((n or '').upper().replace('-', ''))
    return m and m[1] + str(int(m[2]))


def numbers(ev):
    """Flight numbers in a calendar event (only if it looks like a flight)."""
    text = (ev.get('titulo', '') + ' · ' + ev.get('lugar', '')).strip()
    if ONLY.match(ev.get('titulo', '')):
        return [clean(ev['titulo'])]
    m = FIRST.match(ev.get('titulo', ''))
    if m and re.search('[-–→>]', ev['titulo']):
        return [m[1] + str(int(m[2]))]
    if not (HINT.search(text) or PAIR.search(text)):
        return []
    return list(dict.fromkeys(m[1] + str(int(m[2])) for m in NUM.finditer(text)))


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
        except Exception as e:
            log.info('flight route %s: %s', n, type(e).__name__)
            return r
        self.routes[n] = (time.time(), r)
        return r

    def position(self, cs):
        """Live state of the plane, {} if it is not flying (or not seen), None if nobody answered."""
        m = re.fullmatch(r'([A-Z]{3})(\d{1,4})([A-Z]{0,2})', cs)
        names = list(dict.fromkeys([cs] + ([m[1] + m[2].zfill(4) + m[3]] if m else [])))   # some airlines send IBE0539, others IBE539
        for base in ('https://api.adsb.lol/v2/callsign/', 'https://opendata.adsb.fi/api/v2/callsign/'):
            try:
                for c in names:
                    ac = [a for a in get(base + urllib.parse.quote(c)).get('ac') or [] if a.get('lat') is not None]
                    if ac:
                        return ac[0]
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
                    found[n] = {'sal': e['ini'], 'lle': e['fin'] if e['fin'] > e['ini'] else None, 'propio': True}
        follow = [f for f in S['followed_flights'] if now - f.get('t', 0) < FOLLOW]
        if len(follow) != len(S['followed_flights']):
            S.set(followed_flights=follow)
        for f in follow:
            found.setdefault(f['n'], {'sal': None, 'lle': None, 'propio': False})
        busy = False
        for n, f in found.items():
            r = self.route(n)
            if not r:
                if f['propio']:
                    continue     # a number that is not a flight
                r = {'cs': n, 'linea': '', 'de': None, 'a': None}
            f.update(n=n, linea=r['linea'], de=r['de'], a=r['a'])
            st = self.live.setdefault(n, {})
            watch = not f['propio'] or (f['sal'] - 45 * 60 <= now <= (f['lle'] or f['sal'] + 12 * 3600) + 3600)
            if watch and not st.get('fin'):
                busy = True
                p = self.position(r['cs'])
                if p is not None:
                    self.state(f, st, p, now)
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
        out.sort(key=lambda f: f['sal'] or f.get('eta') or now + AHEAD)
        self.list = out
        return busy

    def state(self, f, st, p, now):
        ground = p.get('alt_baro') == 'ground' or (p.get('gs') or 0) < 50
        if p:
            pos = {'lat': p['lat'], 'lon': p['lon']}
            st['pos'] = pos
            if not ground:
                st['estado'] = 'aire'; st.setdefault('despego', int(now))
                st['alt'] = int(p['alt_baro'] * 0.3048) if isinstance(p.get('alt_baro'), (int, float)) else None
                st['vel'] = int((p.get('gs') or 0) * 1.852)
                total, rest = km(f['de'], f['a']), km(pos, f['a'])
                if total and rest is not None:
                    st['prog'] = max(0.0, min(1.0, 1 - rest / total))
                    if st['vel'] > 100:
                        st['eta'] = int(now + rest / st['vel'] * 3600 + 8 * 60)
            elif st.get('estado') == 'aire' or (km(pos, f['a']) or 999) < 15:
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
        s = f.get('salir')
        if s and s - 15 * 60 <= now < s + 15 * 60:
            if now < s:
                self.tell(f['n'] + 'go15', 'Sal hacia el aeropuerto en 15 min' if es else 'Leave for the airport in 15 min',
                          (f"{f['n']} despega a las {hm(f['sal'])}" if es else f"{f['n']} takes off at {hm(f['sal'])}"))
            else:
                self.tell(f['n'] + 'go', 'Hora de salir hacia el aeropuerto' if es else 'Time to leave for the airport',
                          (f"{f['n']} despega a las {hm(f['sal'])}" if es else f"{f['n']} takes off at {hm(f['sal'])}"))
        if f['estado'] == 'aire' and f['casa_a'] and f.get('eta') and f['coche']:
            go = f['eta'] - (f['coche'] + 15) * 60
            if go <= now:
                city = (f['a'] or {}).get('ciudad') or (f['a'] or {}).get('iata') or ''
                self.tell(f['n'] + 'pick', f"{f['n']} aterriza a las {hm(f['eta'])}" if es else f"{f['n']} lands at {hm(f['eta'])}",
                          (f'Si vas a recoger a alguien, es hora de salir hacia {city}.' if es else f'If you are picking someone up, time to leave for {city}.'))
        if f['estado'] == 'aterrizado':
            self.tell(f['n'] + 'land', f"{f['n']} ha aterrizado" if es else f"{f['n']} has landed", '')

    # ------------------------------------------------------------ followed by hand
    def follow(self, n, on=True):
        n = clean(n)
        if not n:
            return False
        lst = [f for f in S['followed_flights'] if f['n'] != n]
        if on:
            lst = (lst + [{'n': n, 't': int(time.time())}])[-6:]
            self.live.pop(n, None)
        S.set(followed_flights=lst)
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
