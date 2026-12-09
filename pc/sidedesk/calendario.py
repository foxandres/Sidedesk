"""Lee (nunca escribe) los eventos de hoy y de los proximos dias de Apple Calendar (CalDAV) y de Google Calendar (direccion secreta iCal).
Las claves y direcciones viven en el Administrador de credenciales de Windows."""
import base64, ctypes as C, ctypes.wintypes as W, re, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone

NOMBRE = 'Sidedesk-AppleCalendar'
VIEJO = 'PanelTablet-AppleCalendar'   # name used before the rename: copied over once
GOOGLE = 'Sidedesk-GoogleCalendar'    # user 'ical', the secret iCal addresses one per line
class CRED(C.Structure):
    _fields_ = [('Flags', W.DWORD), ('Type', W.DWORD), ('TargetName', W.LPWSTR), ('Comment', W.LPWSTR), ('LastWritten', W.FILETIME), ('BlobSize', W.DWORD),
                ('Blob', C.c_void_p), ('Persist', W.DWORD), ('AttributeCount', W.DWORD), ('Attributes', C.c_void_p), ('TargetAlias', W.LPWSTR), ('UserName', W.LPWSTR)]
adv = C.WinDLL('advapi32', use_last_error=True); adv.CredFree.argtypes = [C.c_void_p]
def credencial(nombre=NOMBRE):
    p = C.POINTER(CRED)()
    if not adv.CredReadW(nombre, 1, 0, C.byref(p)):
        if nombre == NOMBRE and (v := credencial(VIEJO)): guarda(*v); return v
        return None
    try: return p.contents.UserName, C.string_at(p.contents.Blob, p.contents.BlobSize).decode('utf-16-le')
    finally: adv.CredFree(p)
def guarda(usuario, clave, nombre=NOMBRE):
    b = clave.encode('utf-16-le'); m = C.create_string_buffer(b, len(b))
    c = CRED(Type=1, TargetName=nombre, BlobSize=len(b), Blob=C.cast(m, C.c_void_p), Persist=2, UserName=usuario)
    if not adv.CredWriteW(C.byref(c), 0): raise C.WinError(C.get_last_error())
def borra(cual='apple'):
    """Olvida la cuenta de Apple (tambien la del nombre viejo) o las direcciones de Google."""
    for n in ((NOMBRE, VIEJO) if cual == 'apple' else (GOOGLE,)): adv.CredDeleteW(n, 1, 0)
def fuentes():
    """{'apple': (correo, clave), 'google': ('ical', direcciones)} con lo que este conectado."""
    return {k: c for k, c in (('apple', credencial()), ('google', credencial(GOOGLE))) if c}

NS = {'d': 'DAV:', 'c': 'urn:ietf:params:xml:ns:caldav'}
class SinSaltos(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a): return None      # la clave no viaja a ninguna otra direccion
WEB = urllib.request.build_opener(SinSaltos)
class Apple:
    BASE = 'https://caldav.icloud.com/'
    def __init__(self, usuario, clave):
        self.aut = 'Basic ' + base64.b64encode(f'{usuario}:{clave}'.encode()).decode(); self.cals = None
    def dav(self, metodo, url, cuerpo, prof):
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'https' or not (u.hostname or '').endswith('.icloud.com'): raise ValueError('direccion que no es de Apple')
        r = urllib.request.Request(url, data=cuerpo.encode(), method=metodo, headers={'Authorization': self.aut, 'Depth': prof, 'Content-Type': 'application/xml; charset=utf-8'})
        with WEB.open(r, timeout=20) as f: return ET.fromstring(f.read())
    def busca(self, url, prop):
        x = self.dav('PROPFIND', url, f'<d:propfind xmlns:d="DAV:" xmlns:c="{NS["c"]}"><d:prop><{prop}/></d:prop></d:propfind>', '0')
        return urllib.parse.urljoin(url, x.find(f'.//{prop}/d:href', NS).text.strip())
    def calendarios(self):
        if self.cals is None:
            casa = self.busca(self.busca(self.BASE, 'd:current-user-principal'), 'c:calendar-home-set')
            x = self.dav('PROPFIND', casa, f'<d:propfind xmlns:d="DAV:" xmlns:c="{NS["c"]}"><d:prop><d:resourcetype/><d:displayname/><c:supported-calendar-component-set/></d:prop></d:propfind>', '1')
            self.cals = [(urllib.parse.urljoin(casa, r.find('d:href', NS).text.strip()), r.findtext('.//d:displayname', '', NS)) for r in x.findall('d:response', NS)
                         if r.find('.//d:resourcetype/c:calendar', NS) is not None and any(k.get('name') == 'VEVENT' for k in r.iterfind('.//c:comp', NS))]
        return self.cals
    def dias(self, hoy, n=14):
        """(eventos de hoy, eventos que empiezan en los n dias siguientes). Apple ya entrega desplegados los que se repiten."""
        a, b = (datetime.combine(hoy + timedelta(n), time()).astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ') for n in (0, n + 1)); ics = []
        q = (f'<c:calendar-query xmlns:d="DAV:" xmlns:c="{NS["c"]}"><d:prop><c:calendar-data><c:expand start="{a}" end="{b}"/></c:calendar-data></d:prop>'
             f'<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"><c:time-range start="{a}" end="{b}"/></c:comp-filter></c:comp-filter></c:filter></c:calendar-query>')
        for url, _ in self.calendarios():
            for d in self.dav('REPORT', url, q, '1').iterfind('.//c:calendar-data', NS): ics.append(d.text or '')
        return reparte(lambda x: [e for t in ics for e in eventos(t, x)], hoy, n)

def ordena(ev):
    """Sin repetidos (el mismo evento en dos calendarios), y por dia: primero los de todo el dia."""
    return sorted({(e['ini'], e['fin'], e['titulo'], e['todo']): e for e in ev}.values(), key=lambda e: (datetime.fromtimestamp(e['ini']).date(), not e['todo'], e['ini']))
def reparte(del_dia, hoy, n):
    prox = []
    for k in range(1, n + 1):
        x = hoy + timedelta(k); prox += [e for e in ordena(del_dia(x)) if datetime.fromtimestamp(e['ini']).date() == x]
    return ordena(del_dia(hoy)), prox

class Ics:
    """Calendarios publicados como iCal: la direccion secreta de Google Calendar (o de Outlook, Nextcloud...)."""
    def __init__(self, direcciones): self.urls = direcciones.split()
    @staticmethod
    def bajar(url):
        if url.startswith('webcal://'): url = 'https://' + url[9:]
        if urllib.parse.urlsplit(url).scheme != 'https': raise ValueError('solo https')
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Sidedesk'}), timeout=30) as f: t = f.read(30_000_000)
        t = t.decode('utf-8', 'replace')
        if 'BEGIN:VCALENDAR' not in t[:2000]: raise ValueError('no es un calendario')
        return t
    def calendarios(self): return [(u, '') for u in self.urls]
    def dias(self, hoy, n=14):
        ev = [e for u in self.urls for e in vevents(self.bajar(u))]       # se baja una vez y se reparte por dias
        return reparte(lambda x: eventos_ics(ev, x), hoy, n)

def de_zona(t, zona):
    """Pasa una hora de otra zona (Europe/Istanbul...) a la de este PC con las zonas que trae Windows (icu.dll)."""
    icu = C.CDLL('icu'); e = C.c_int(0); z = (C.c_uint16 * len(zona))(*map(ord, zona))
    icu.ucal_open.restype = C.c_void_p; icu.ucal_open.argtypes = [C.c_void_p, C.c_int32, C.c_char_p, C.c_int, C.POINTER(C.c_int)]
    icu.ucal_clear.argtypes = icu.ucal_close.argtypes = [C.c_void_p]; icu.ucal_setDateTime.argtypes = [C.c_void_p] + [C.c_int32] * 6 + [C.POINTER(C.c_int)]
    icu.ucal_getMillis.restype = C.c_double; icu.ucal_getMillis.argtypes = [C.c_void_p, C.POINTER(C.c_int)]
    k = icu.ucal_open(z, len(zona), b'en', 1, C.byref(e))
    if not k or e.value > 0: raise ValueError(zona)
    try:
        icu.ucal_clear(k); icu.ucal_setDateTime(k, t.year, t.month - 1, t.day, t.hour, t.minute, t.second, C.byref(e)); ms = icu.ucal_getMillis(k, C.byref(e))
        if e.value > 0: raise ValueError(zona)
        return datetime.fromtimestamp(ms / 1000)
    finally: icu.ucal_close(k)
def momento(par, v):
    """Hora local sin zona; un dia entero llega como date."""
    if len(v) == 8: return datetime.strptime(v, '%Y%m%d').date()
    if v.endswith('Z'): return datetime.strptime(v, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    t = datetime.strptime(v, '%Y%m%dT%H%M%S'); z = re.search(r'TZID="?([^";:]+)', par)
    if z:
        try: return de_zona(t, z[1])
        except Exception: pass                # zona desconocida: se toma como hora de aqui
    return t
def dura(v):
    m = re.fullmatch(r'P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', v)
    s, d, h, mi, se = (int(x or 0) for x in m.groups()) if m else (0,) * 5
    return timedelta(weeks=s, days=d, hours=h, minutes=mi, seconds=se)
def eventos(ics, hoy):
    ev, dentro, hondo = [], None, 0
    for l in re.sub(r'\r?\n[ \t]', '', ics).splitlines():
        m = re.match(r'([A-Z-]+)((?:;[^=:;]+=(?:"[^"]*"|[^;:]*))*):(.*)', l)
        if not m: continue
        k, par, v = m.groups()
        if k == 'BEGIN':
            if v == 'VEVENT': dentro, hondo = {}, 0
            elif dentro is not None: hondo += 1        # avisos dentro del evento
        elif k == 'END':
            if v == 'VEVENT': ev.append(dentro); dentro = None
            elif dentro is not None: hondo -= 1
        elif dentro is not None and not hondo: dentro.setdefault(k, (par, v))
    dia0 = datetime.combine(hoy, time()); dia1 = dia0 + timedelta(1); r = []
    como = lambda x: x if isinstance(x, datetime) else datetime.combine(x, time())
    cambiado = any('RECURRENCE-ID' in e and hoy in (como(momento(*e['RECURRENCE-ID'])).date(), como(momento(*e['DTSTART'])).date()) for e in ev if 'DTSTART' in e)
    for e in ev:
        if 'DTSTART' not in e or e.get('STATUS', ('', ''))[1] == 'CANCELLED': continue
        x = momento(*e['DTSTART']); todo = not isinstance(x, datetime); ini = como(x)
        fin = como(momento(*e['DTEND'])) if 'DTEND' in e else ini + (dura(e['DURATION'][1]) if 'DURATION' in e else timedelta(days=1 if todo else 0))
        if 'RRULE' in e and fin <= dia0:               # repeticion sin desplegar: Apple ya ha dicho que hoy toca
            if cambiado: continue
            fin += dia0 - datetime.combine(ini.date(), time()); ini += dia0 - datetime.combine(ini.date(), time())
        if ini >= dia1 or (fin <= dia0 and ini < dia0): continue
        t = re.sub(r'\\([\;,nN])', lambda m: ' ' if m[1] in 'nN' else m[1], e.get('SUMMARY', ('', ''))[1]).strip()
        lugar = re.sub(r'\\([\;,nN])', lambda m: ' ' if m[1] in 'nN' else m[1], e.get('LOCATION', ('', ''))[1]).strip()
        r.append({'titulo': t or 'Sin título', 'todo': todo or (ini <= dia0 and fin >= dia1), 'ini': int(ini.timestamp()), 'fin': int(fin.timestamp()), 'lugar': lugar[:120]})
    return r

# ---------------------------------------------------------------- iCal sin desplegar (Google): las repeticiones se calculan aqui
SEMANA = ('MO', 'TU', 'WE', 'TH', 'FR', 'SA', 'SU')
def vevents(ics):
    """Los VEVENT de un iCal: {propiedad: (parametros, valor)}; EXDATE puede venir varias veces y es una lista."""
    ev, dentro, hondo = [], None, 0
    for l in re.sub(r'\r?\n[ \t]', '', ics).splitlines():
        m = re.match(r'([A-Z-]+)((?:;[^=:;]+=(?:"[^"]*"|[^;:]*))*):(.*)', l)
        if not m: continue
        k, par, v = m.groups()
        if k == 'BEGIN':
            if v == 'VEVENT': dentro, hondo = {}, 0
            elif dentro is not None: hondo += 1
        elif k == 'END':
            if v == 'VEVENT' and dentro is not None: ev.append(dentro); dentro = None
            elif dentro is not None: hondo -= 1
        elif dentro is not None and not hondo:
            if k == 'EXDATE': dentro.setdefault(k, []).append((par, v))
            else: dentro.setdefault(k, (par, v))
    return ev
def hora(par, v, dia=None):
    """Como momento(), pero puede poner otro dia (el de una repeticion) antes de pasar la hora de su zona a la de este PC."""
    v = v.strip()
    if len(v) == 8: return dia or datetime.strptime(v, '%Y%m%d').date()
    t = datetime.strptime(v[:15], '%Y%m%dT%H%M%S')
    if dia: t = datetime.combine(dia, t.time())
    if v.endswith('Z'): return t.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    z = re.search(r'TZID="?([^";:]+)', par)
    if z:
        try: return de_zona(t, z[1])
        except Exception: pass
    return t
def toca(r, s, d):
    """La regla r (RRULE) que empieza el dia s, cae el dia d? (dias de la zona del evento)"""
    if d < s or ('UNTIL' in r and d > datetime.strptime(r['UNTIL'][:8], '%Y%m%d').date()): return False
    if 'COUNT' in r:
        n, x = int(r['COUNT']), s
        if (d - s).days > 4000: return False
        while x < d:
            n -= cae(r, s, x); x += timedelta(1)
            if n <= 0: return False
    return cae(r, s, d)
def cae(r, s, d):
    f, n = r.get('FREQ'), max(1, int(r.get('INTERVAL') or 1))
    mes = [int(x) for x in r['BYMONTH'].split(',')] if r.get('BYMONTH') else None
    dmes = [int(x) for x in r['BYMONTHDAY'].split(',')] if r.get('BYMONTHDAY') else None
    dsem = r['BYDAY'].split(',') if r.get('BYDAY') else None
    if mes and d.month not in mes: return False
    ult = (date(d.year + d.month // 12, d.month % 12 + 1, 1) - timedelta(1)).day
    def en_dmes(): return d.day in [x if x > 0 else ult + 1 + x for x in dmes]
    def en_dsem():
        for b in dsem:
            m = re.fullmatch(r'([+-]?\d*)(MO|TU|WE|TH|FR|SA|SU)', b.strip())
            if not m or SEMANA.index(m[2]) != d.weekday(): continue
            if not m[1] or f in ('DAILY', 'WEEKLY'): return True
            k = int(m[1])
            if (k > 0 and (d.day - 1) // 7 + 1 == k) or (k < 0 and (ult - d.day) // 7 + 1 == -k): return True
        return False
    if f == 'DAILY':
        return not (d - s).days % n and (not dsem or en_dsem()) and (not dmes or en_dmes())
    if f == 'WEEKLY':
        ws = SEMANA.index(r['WKST']) if r.get('WKST') in SEMANA else 0
        lunes = lambda x: x - timedelta((x.weekday() - ws) % 7)
        return not (lunes(d) - lunes(s)).days // 7 % n and (en_dsem() if dsem else d.weekday() == s.weekday())
    if f == 'MONTHLY':
        if ((d.year - s.year) * 12 + d.month - s.month) % n: return False
        if dsem: return en_dsem() and (not dmes or en_dmes())
        return en_dmes() if dmes else d.day == s.day
    if f == 'YEARLY':
        if (d.year - s.year) % n or (not mes and d.month != s.month): return False
        if dsem: return en_dsem()
        return en_dmes() if dmes else d.day == s.day
    return False
def eventos_ics(ev, hoy):
    """Lo mismo que eventos(), para un iCal con las repeticiones sin desplegar (RRULE, EXDATE y cambios sueltos con RECURRENCE-ID)."""
    dia0 = datetime.combine(hoy, time()); dia1 = dia0 + timedelta(1); r = []
    como = lambda x: x if isinstance(x, datetime) else datetime.combine(x, time())
    movidos = {}                                   # uid -> repeticiones que tienen su propio evento (cambiadas o anuladas)
    for e in ev:
        if 'RECURRENCE-ID' in e:
            try: movidos.setdefault(e.get('UID', ('', ''))[1], set()).add(como(hora(*e['RECURRENCE-ID'])))
            except ValueError: pass
    for e in ev:
        if 'DTSTART' not in e or e.get('STATUS', ('', ''))[1] == 'CANCELLED': continue
        try:
            par, v = e['DTSTART']; x = hora(par, v); todo = not isinstance(x, datetime); ini = como(x)
            fin = como(hora(*e['DTEND'])) if 'DTEND' in e else ini + (dura(e['DURATION'][1]) if 'DURATION' in e else timedelta(days=1 if todo else 0))
            largo = max(fin - ini, timedelta(0))
            if 'RRULE' not in e or 'RECURRENCE-ID' in e: veces = [ini]
            else:
                regla = dict(p.split('=', 1) for p in e['RRULE'][1].upper().split(';') if '=' in p); s = datetime.strptime(v.strip()[:8], '%Y%m%d').date()
                fuera = movidos.get(e.get('UID', ('', ''))[1], set()) | {como(hora(p, y)) for p, vs in e.get('EXDATE', []) for y in vs.split(',') if y.strip()}
                veces = [o for k in range(-min(largo.days + 2, 60), 2) if toca(regla, s, hoy + timedelta(k)) for o in [como(hora(par, v, hoy + timedelta(k)))] if o not in fuera]
        except (ValueError, KeyError): continue
        t = re.sub(r'\\([\;,nN])', lambda m: ' ' if m[1] in 'nN' else m[1], e.get('SUMMARY', ('', ''))[1]).strip()
        lugar = re.sub(r'\\([\;,nN])', lambda m: ' ' if m[1] in 'nN' else m[1], e.get('LOCATION', ('', ''))[1]).strip()
        for o in veces:
            f = o + largo
            if o >= dia1 or (f <= dia0 and o < dia0): continue
            r.append({'titulo': t or 'Sin título', 'todo': todo or (o <= dia0 and f >= dia1), 'ini': int(o.timestamp()), 'fin': int(f.timestamp()), 'lugar': lugar[:120]})
    return r
