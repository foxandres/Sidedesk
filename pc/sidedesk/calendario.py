"""Lee (nunca escribe) los eventos de hoy y de los proximos dias de Apple Calendar. La clave vive en el Administrador de credenciales de Windows."""
import base64, ctypes as C, ctypes.wintypes as W, re, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, time, timedelta, timezone

NOMBRE = 'Sidedesk-AppleCalendar'
VIEJO = 'PanelTablet-AppleCalendar'   # name used before the rename: copied over once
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
def guarda(usuario, clave):
    b = clave.encode('utf-16-le'); m = C.create_string_buffer(b, len(b))
    c = CRED(Type=1, TargetName=NOMBRE, BlobSize=len(b), Blob=C.cast(m, C.c_void_p), Persist=2, UserName=usuario)
    if not adv.CredWriteW(C.byref(c), 0): raise C.WinError(C.get_last_error())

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
        def de(x): return sorted({(e['ini'], e['fin'], e['titulo'], e['todo']): e for t in ics for e in eventos(t, x)}.values(), key=lambda e: (not e['todo'], e['ini']))
        prox = []
        for k in range(1, n + 1):
            x = hoy + timedelta(k); prox += [e for e in de(x) if datetime.fromtimestamp(e['ini']).date() == x]
        return de(hoy), prox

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
