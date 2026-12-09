"""Sidedesk for Windows: gathers what the panel shows (temperatures, fans, FPS, disks, media, volume, weather, calendar,
processes) and serves it to the paired tablet on port 8770. Run with:  pythonw -m sidedesk   (from the pc folder)."""
import sys, time
if '--boot' in sys.argv:
    time.sleep(40)                         # at power-on, let Windows finish starting before loading anything
import base64, collections, csv, hashlib, http.server, json, os, re, socket, struct, subprocess, threading, urllib.parse, urllib.request
import ctypes as C, ctypes.wintypes as W

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import outside
outside.ensure()                           # started from inside another app's container (e.g. Claude's terminal)? run outside it

import config
from config import APP, LOGS, PORT, S, log
import link, system, winaudio
from amd import AMD, Ventilador
from procesos import Procesos
from vuelos import VUELOS

N = 120                                    # seconds of history in the charts
k32, u32, pdh = C.windll.kernel32, C.windll.user32, C.windll.pdh
k32.OpenProcess.restype = W.HANDLE; k32.CreateJobObjectW.restype = W.HANDLE
u32.GetForegroundWindow.restype = W.HWND; u32.MonitorFromWindow.restype = W.HANDLE
HIDDEN = 0x08000000                        # CREATE_NO_WINDOW
k32.GetCurrentProcess.restype = W.HANDLE; k32.SetPriorityClass(W.HANDLE(k32.GetCurrentProcess()), 0x4000)  # below games
NOT_GAMES = {x.lower() for x in S['not_games']}

DEVICES, CH, CABLE = link.Devices(), link.Channel(), link.Cable()

# ---------------------------------------------------------------- CPU temperature and motherboard fans (optional sensor)
k32.OpenFileMappingW.restype = W.HANDLE; k32.MapViewOfFile.restype = C.c_void_p; k32.UnmapViewOfFile.argtypes = [C.c_void_p]
k32.MapViewOfFile.argtypes = [W.HANDLE, W.DWORD, W.DWORD, W.DWORD, C.c_size_t]; k32.CloseHandle.argtypes = [W.HANDLE]
SENSOR_MAPS = ('Local\\SidedeskCPU', 'Local\\PanelTabletCPU')     # the second one: sensor built before the rename


def board():
    """(CPU temperature, {fan name: rpm}) written by the SensorCPU helper; (None, {}) if it is not running."""
    for name in SENSOR_MAPS:
        h = k32.OpenFileMappingW(4, False, name)
        if h:
            break
    else:
        return None, {}
    p = k32.MapViewOfFile(h, 4, 0, 0, 2048)
    try:
        if not p:
            return None, {}
        v, t, n = struct.unpack('<dqi', C.string_at(p, 20))
        if abs(time.time() - (t / 1e7 - 62135596800)) > 15:
            return None, {}
        fans = {}
        for l in C.string_at(p + 20, max(0, min(n, 2028))).decode('utf-8', 'replace').splitlines():
            c = l.split('|')
            if len(c) > 1 and c[1].isdigit():
                fans[c[0]] = int(c[1])
        return (v if v > 0 else None), fans
    finally:
        if p:
            k32.UnmapViewOfFile(p)
        k32.CloseHandle(h)


def cpu_fan(fans):
    """{'rpm', 'pct'} of the CPU fan. Which fan: the one in the settings, else the first one spinning.
    The % is against the highest speed ever seen (learnt, so it works on any board)."""
    name = S.get('cpu_fan') or next((k for k, v in fans.items() if v > 0), None)
    rpm = fans.get(name) if name else None
    if rpm is None:
        return None
    top = S.get('cpu_fan_max_rpm') or 0
    if rpm > top * 1.02 and rpm > 300:
        S.set(cpu_fan_max_rpm=rpm)
        top = rpm
    return {'rpm': rpm, 'pct': min(100, round(rpm * 100 / top)) if top else None}


# ---------------------------------------------------------------- physical disks
class Disks:
    class Value(C.Structure): _fields_ = [('status', W.DWORD), ('v', C.c_double)]
    class Item(C.Structure): pass
    Item._fields_ = [('name', W.LPWSTR), ('v', Value)]

    def __init__(self):
        self.q = W.HANDLE(); pdh.PdhOpenQueryW(None, None, C.byref(self.q)); self.c = {}
        for k, n in (('idle', '% Idle Time'), ('read', 'Disk Read Bytes/sec'), ('write', 'Disk Write Bytes/sec')):
            h = W.HANDLE(); r = pdh.PdhAddEnglishCounterW(self.q, f'\\PhysicalDisk(*)\\{n}', None, C.byref(h))
            if r:
                raise OSError(f'counter {n}: {r & 0xffffffff:#x}')
            self.c[k] = h
        pdh.PdhCollectQueryData(self.q)
        self.kind = S.get('disk_types')
        if self.kind is None:              # only the first time; then remembered in the settings
            o = subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-PhysicalDisk | ForEach-Object { "$($_.DeviceId)=$($_.MediaType)" }'],
                               capture_output=True, text=True, timeout=40, creationflags=HIDDEN).stdout
            self.kind = dict(l.strip().split('=') for l in o.splitlines() if '=' in l)
            S.set(disk_types=self.kind)

    def read(self):
        pdh.PdhCollectQueryData(self.q); d = {}
        for k, h in self.c.items():
            t, n = W.DWORD(0), W.DWORD(0)
            pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(t), C.byref(n), None)
            if not t.value:
                continue
            b = C.create_string_buffer(t.value)
            if pdh.PdhGetFormattedCounterArrayW(h, 0x200, C.byref(t), C.byref(n), b):
                continue
            for x in C.cast(b, C.POINTER(Disks.Item))[:n.value]:
                if x.name != '_Total' and x.v.status in (0, 1):
                    d.setdefault(x.name, {})[k] = x.v.v
        r = []
        for n, v in sorted(d.items(), key=lambda p: p[0].split(' ', 1)[-1]):
            num, _, let = n.partition(' ')
            r.append({'nombre': {'SSD': 'SSD', 'HDD': 'HDD'}.get(self.kind.get(num), let or 'Disco ' + num),
                      'uso': round(max(0, min(100, 100 - v.get('idle', 100)))), 'lee': v.get('read', 0), 'esc': v.get('write', 0)})
        return r


class Clock:
    """CPU frequency in MHz, like Task Manager."""

    def __init__(self):
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            self.base = winreg.QueryValueEx(k, '~MHz')[0]
        self.q, self.h = W.HANDLE(), W.HANDLE(); pdh.PdhOpenQueryW(None, None, C.byref(self.q))
        r = pdh.PdhAddEnglishCounterW(self.q, r'\Processor Information(_Total)\% Processor Performance', None, C.byref(self.h))
        if r:
            raise OSError(f'frequency: {r & 0xffffffff:#x}')
        pdh.PdhCollectQueryData(self.q)

    def read(self):
        pdh.PdhCollectQueryData(self.q); v = Disks.Value()
        if pdh.PdhGetFormattedCounterValue(self.h, 0x8200, None, C.byref(v)) or v.status not in (0, 1):
            return None
        return round(self.base * v.v / 100)


# ---------------------------------------------------------------- FPS (PresentMon; AMD's driver installs a copy)
def presentmon():
    for p in (os.path.join(APP, '..', 'tools', 'PresentMon.exe'), r'C:\Program Files\AMD\CNext\CNext\PresentMon-x64.exe'):
        if os.path.exists(p):
            return os.path.abspath(p)
    return None


class Fps:
    def __init__(self):
        self.exe = presentmon()
        self.t = collections.defaultdict(lambda: collections.deque(maxlen=1500)); self.l = threading.Lock()
        # if Sidedesk closes, Windows closes PresentMon too
        self.job = k32.CreateJobObjectW(None, None); info = (C.c_byte * 144)(); C.cast(info, C.POINTER(W.DWORD))[4] = 0x2000
        k32.SetInformationJobObject(W.HANDLE(self.job), 9, info, 144)
        self.p, self.pid = None, 0

    def follow(self, pid):
        """Measures only that program; 0 stops measuring and closes PresentMon."""
        if pid == self.pid and (not pid or self.p and self.p.poll() is None):
            return
        if self.p:
            try:
                self.p.kill(); self.p.wait(3)
            except Exception:
                pass
        self.p, self.pid = None, pid
        with self.l:
            self.t.clear()
        if not pid or not self.exe:
            return
        self.p = subprocess.Popen([self.exe, '-session_name', 'Sidedesk', '-stop_existing_session', '-output_stdout', '-no_track_display', '-process_id', str(pid)],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors='replace', creationflags=HIDDEN)
        k32.AssignProcessToJobObject(W.HANDLE(self.job), W.HANDLE(int(self.p._handle)))
        threading.Thread(target=self._read, args=(self.p,), daemon=True).start()

    def _read(self, p):
        head = None
        for f in csv.reader(p.stdout):
            if head is None:
                if f and f[0] == 'Application':
                    head = {n: i for i, n in enumerate(f)}
                continue
            try:
                pid, sc, ms = int(f[head['ProcessID']]), f[head['SwapChainAddress']], float(f[head['msBetweenPresents']])
            except (ValueError, IndexError, KeyError):
                continue
            with self.l:
                self.t[pid, sc].append((time.monotonic(), ms))

    def of(self, pid):
        """FPS of a process over the last second: those of its window that draws the most frames."""
        a, best = time.monotonic() - 1.2, 0
        with self.l:
            for k in [k for k, v in self.t.items() if not v or v[-1][0] < a - 10]:
                del self.t[k]
            for (p, _), v in self.t.items():
                if p != pid:
                    continue
                ms = [m for t, m in v if t >= a and m > 0]
                if len(ms) > 2:
                    best = max(best, 1000 * len(ms) / sum(ms))
        return round(best)


def foreground():
    """(pid, program, covers the whole screen) of the window in front."""
    h = u32.GetForegroundWindow()
    if not h:
        return 0, '', False
    pid = W.DWORD(); u32.GetWindowThreadProcessId(W.HWND(h), C.byref(pid)); nom = ''
    p = k32.OpenProcess(0x1000, False, pid)
    if p:
        b, n = C.create_unicode_buffer(520), W.DWORD(520)
        if k32.QueryFullProcessImageNameW(W.HANDLE(p), 0, b, C.byref(n)):
            nom = os.path.basename(b.value)
        k32.CloseHandle(W.HANDLE(p))

    class MI(C.Structure): _fields_ = [('n', W.DWORD), ('m', W.RECT), ('w', W.RECT), ('f', W.DWORD)]
    r, m = W.RECT(), MI(); m.n = C.sizeof(MI); u32.GetWindowRect(W.HWND(h), C.byref(r))
    u32.GetMonitorInfoW(W.HANDLE(u32.MonitorFromWindow(W.HWND(h), 2)), C.byref(m))
    return pid.value, nom, r.left <= m.m.left and r.top <= m.m.top and r.right >= m.m.right and r.bottom >= m.m.bottom


# ---------------------------------------------------------------- weather (Open-Meteo: free, no key)
SKY = {0: 'despejado', 1: 'casi despejado', 2: 'algo nublado', 3: 'nublado', 45: 'niebla', 48: 'niebla', 51: 'llovizna', 53: 'llovizna', 55: 'llovizna',
       56: 'llovizna helada', 57: 'llovizna helada', 61: 'lluvia débil', 63: 'lluvia', 65: 'lluvia fuerte', 66: 'lluvia helada', 67: 'lluvia helada',
       71: 'nieve débil', 73: 'nieve', 75: 'nieve fuerte', 77: 'nieve', 80: 'chubascos', 81: 'chubascos', 82: 'chubascos fuertes',
       85: 'nieve', 86: 'nieve', 95: 'tormenta', 96: 'tormenta con granizo', 99: 'tormenta con granizo'}
E = {'tiempo': None}
WEATHER_NOW = threading.Event()            # a new place was chosen


def weather():
    while True:
        w = S.get('weather')
        if not w:
            E['tiempo'] = None; WEATHER_NOW.wait(3600); WEATHER_NOW.clear(); continue
        try:
            u = 'https://api.open-meteo.com/v1/forecast?' + urllib.parse.urlencode({'latitude': w['lat'], 'longitude': w['lon'], 'current': 'temperature_2m,weather_code', 'timezone': 'auto',
                'hourly': 'temperature_2m,precipitation_probability,weather_code,is_day', 'daily': 'temperature_2m_max,temperature_2m_min', 'forecast_days': 2, 'timeformat': 'unixtime'})
            with urllib.request.urlopen(u, timeout=15) as r:
                j = json.load(r)
            c, h, d = j['current'], j['hourly'], j['daily']
            E['tiempo'] = {'t': round(c['temperature_2m']), 'cielo': SKY.get(c['weather_code'], ''), 'max': round(d['temperature_2m_max'][0]), 'min': round(d['temperature_2m_min'][0]),
                           'lugar': w.get('name', ''),
                           'horas': [dict(h=a, t=round(b), agua=x, c=k, dia=z) for a, b, x, k, z in zip(h['time'], h['temperature_2m'], h['precipitation_probability'], h['weather_code'], h['is_day']) if b is not None]}
            wait = 1200
        except Exception as e:
            log.info('weather: %s', e); wait = 120
        if WEATHER_NOW.wait(wait):
            WEATHER_NOW.clear()


def place(w):
    """A chosen place as stored in the settings, None to clear it, or False if it makes no sense."""
    if w is None:
        return None
    try:
        lat, lon = float(w['lat']), float(w['lon'])
    except (TypeError, KeyError, ValueError):
        return False
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return False
    return {'lat': lat, 'lon': lon, 'name': str(w.get('name') or '').strip()[:60]}


def find_place(q):
    """Places matching a name, for the settings screen (Open-Meteo geocoding)."""
    u = 'https://geocoding-api.open-meteo.com/v1/search?' + urllib.parse.urlencode({'name': q, 'count': 6, 'language': S['language'], 'format': 'json'})
    with urllib.request.urlopen(u, timeout=10) as r:
        j = json.load(r)
    return [{'name': x['name'], 'detail': ', '.join(y for y in (x.get('admin1'), x.get('country')) if y), 'lat': x['latitude'], 'lon': x['longitude']}
            for x in j.get('results') or []]


# ---------------------------------------------------------------- calendar (Apple iCloud and Google Calendar, read only)
CAL = threading.Event()                    # the Connect window tells something changed
CAL_WIN = [None]                           # the Connect window, while it is open


def calendar_window(provider=''):
    """Opens the Connect window on the PC's screen (passwords and addresses are typed there, never on the tablet)."""
    w = CAL_WIN[0]
    if w and w.poll() is None:
        if not provider:
            return True
        w.kill()                           # opened for the other calendar: open it again on the right one
    try:
        CAL_WIN[0] = subprocess.Popen([sys.executable.replace('python.exe', 'pythonw.exe'), os.path.join(APP, 'calendar_setup.pyw'), S['language'][:2],
                                       provider if provider in ('apple', 'google') else ''], cwd=APP, creationflags=HIDDEN)
        return True
    except OSError as e:
        log.info('calendar window: %s', e); return False


def calendar_state():
    """What the tablet's Settings show. Never the password or the secret addresses."""
    import calendario
    try:
        src = calendario.fuentes()
    except Exception:
        src = {}
    err = E.get('cal_err', {})
    out = {k: {'connected': k in src, 'error': k in src and err.get(k, False)} for k in ('apple', 'google')}
    out['apple']['account'] = src['apple'][0] if 'apple' in src else ''
    out['google']['count'] = len(src['google'][1].split()) if 'google' in src else 0
    out['window'] = bool(CAL_WIN[0] and CAL_WIN[0].poll() is None)
    return out


def calendar_forget(which):
    import calendario
    calendario.borra(which); CAL.set()


def agenda():
    import calendario                      # loaded here so it does not slow down the start
    readers = {}                           # 'apple' / 'google' -> (credential, reader)
    while True:
        wait = 600
        try:
            src = calendario.fuentes()
            if not src:
                E['agenda'] = None; E['agenda_mal'] = False; E['cal_err'] = {}; E['eventos'] = []; readers = {}; wait = 3600; VUELOS.wake()
            elif not CH.connected():
                wait = 30
            else:
                today = calendario.date.today(); ev, nxt, err = [], [], {}
                for k, c in src.items():
                    try:
                        if k not in readers or readers[k][0] != c:
                            readers[k] = (c, calendario.Apple(*c) if k == 'apple' else calendario.Ics(c[1]))
                        a, b = readers[k][1].dias(today); ev += a; nxt += b
                    except Exception as e:
                        log.info('calendar %s: %s %s', k, type(e).__name__, getattr(e, 'code', '')); err[k] = True; readers.pop(k, None)
                E['cal_err'] = err
                if len(err) == len(src):
                    E['agenda_mal'] = True; wait = 300
                else:
                    ev, nxt = calendario.ordena(ev), calendario.ordena(nxt)
                    E['agenda'] = {'dia': today.isoformat(), 'ev': ev, 'prox': nxt[:8]}; E['agenda_mal'] = False; E['eventos'] = ev + nxt; VUELOS.wake()
                    if err:
                        wait = 300
        except Exception as e:
            log.info('calendar: %s %s', type(e).__name__, getattr(e, 'code', '')); E['agenda_mal'] = True; readers = {}; wait = 300
        # also right after midnight
        CAL.wait(min(wait, 86410 - (time.time() - time.mktime(time.localtime()[:3] + (0,) * 5 + (-1,))))); CAL.clear()


# ---------------------------------------------------------------- tablet screen follows the PC
wts = C.windll.wtsapi32; wts.WTSFreeMemory.argtypes = [C.c_void_p]


def locked():
    """True if the PC is on the lock screen (admin prompts do not count)."""
    p, n = C.c_void_p(), W.DWORD()
    if not wts.WTSQuerySessionInformationW(None, 0xffffffff, 25, C.byref(p), C.byref(n)):
        return False
    try:
        return n.value >= 20 and struct.unpack_from('<I', C.string_at(p, 20), 16)[0] == 0
    finally:
        wts.WTSFreeMemory(p)


def screen():
    """Turns the tablet screen off when the PC locks and on when it unlocks (and when Sidedesk starts)."""
    was, times, conn = None, 0, False
    wake_until = 0.0                       # after an "on": if the tablet does not answer, wake it through the cable
    while True:
        try:
            now_conn = CH.connected()
            if now_conn and not conn and was is False:
                was = None                 # the tablet just came back: tell it again
            conn = now_conn
            b = locked(); times = times + 1 if b != was else 0
            if times >= (3 if b else 1):
                CH.send(screen='off' if b else 'on'); was, times = b, 0; E['dormida'] = b
                log.info('tablet screen %s', 'off: PC locked' if b else 'on')
                wake_until = 0.0 if b else time.monotonic() + 120
            if wake_until and conn:
                wake_until = 0.0
            elif wake_until and time.monotonic() > wake_until - 105 and CABLE.usb:
                # 15 s and still no tablet: Android may have put the app to sleep (battery saving).
                # Through the cable, turn its screen on and open the app, which looks for the PC again.
                wake_until = 0.0
                CABLE.wake()
                log.info('tablet not answering: woken through the cable')
            elif wake_until and time.monotonic() > wake_until:
                wake_until = 0.0
                log.info('tablet not answering (no cable to wake it)')
        except Exception as e:
            log.info('screen: %s', e)
        time.sleep(3)


def shutdown_watch():
    """Invisible window only to learn that Windows is shutting down: then the tablet screen goes off."""
    PROC = C.WINFUNCTYPE(C.c_ssize_t, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
    u32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; u32.DefWindowProcW.restype = C.c_ssize_t

    def wp(h, m, w, l):
        if m == 0x11:                      # WM_QUERYENDSESSION: no objection
            return 1
        if m == 0x16 and w:                # WM_ENDSESSION: it is really happening
            try:
                s = CH.send(screen='off', reason='pc-off')
                if not CH.delivered(s, 2.5):
                    CABLE.shell('input keyevent 223')
                log.info('tablet screen off: PC shutting down')
            except Exception as e:
                log.info('shutdown: %s', e)
            return 0
        return u32.DefWindowProcW(h, m, w, l)
    shutdown_watch.wp = f = PROC(wp)       # keep a reference
    class WC(C.Structure): _fields_ = [('style', W.UINT), ('proc', PROC), ('a', C.c_int), ('b', C.c_int), ('inst', W.HINSTANCE), ('icon', W.HICON),
                                       ('cur', W.HANDLE), ('bg', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]
    u32.RegisterClassW(C.byref(WC(proc=f, name='SidedeskShutdown')))
    u32.CreateWindowExW.restype = W.HWND
    u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
    if not u32.CreateWindowExW(0, 'SidedeskShutdown', 'Sidedesk', 0, 0, 0, 0, 0, None, None, None, None):
        return
    k32.SetProcessShutdownParameters(0x3FF, 0)     # among the first to know
    m = W.MSG()
    while u32.GetMessageW(C.byref(m), None, 0, 0) > 0:
        u32.TranslateMessage(C.byref(m)); u32.DispatchMessageW(C.byref(m))


# ---------------------------------------------------------------- one sample per second
H = {k: collections.deque([None] * N, maxlen=N) for k in ('fps', 'cpu', 'gpu')}
D, DL = {}, threading.Lock()


class Alert:
    """Fires after 3 seconds at the limit and clears 3 degrees below it."""

    def __init__(self, lim): self.lim, self.n, self.on = lim, 0, False

    def see(self, t):
        if t is None:
            self.n, self.on = 0, False
        elif t >= self.lim:
            self.n += 1
            if self.n >= 3:
                self.on = True
        else:
            self.n = 0
            if t < self.lim - 3:
                self.on = False
        return self.on


MEDIA = [None]


def media_now():
    try:
        if MEDIA[0] is None:
            import media
            MEDIA[0] = media.Media()
        m = MEDIA[0].now()
        return m and {'titulo': m['title'], 'artista': m['artist'], 'suena': m['playing']}
    except Exception as e:
        log.info('media: %s', e)
        return None


def measure():
    amd, disks, fps = None, None, Fps(); ac, ag = Alert(S['cpu_temp_limit']), Alert(S['gpu_temp_limit'])
    game, away, t_amd, nxt = 0, 0, 0, time.monotonic(); cpus = collections.deque(maxlen=300); uses = collections.deque(maxlen=3)
    cpu = system.Cpu()
    try:
        disks = Disks()
    except Exception as e:
        log.info('disks: %s', e)
    maybe, times, idle, gfan, clk, generic = 0, 0, 0, None, None, None
    try:
        vtotal = system.vram_total()
    except OSError:
        vtotal = None
    try:
        clk = Clock()
    except Exception as e:
        log.info('%s', e)
    while True:
        if not CH.connected() and not game:      # nobody is looking: measure nothing
            fps.follow(0); idle += 1; time.sleep(2)
            if idle % 5:
                continue
        nxt = max(nxt + 1, time.monotonic()); time.sleep(max(0, nxt - time.monotonic()))
        gu = gt = gv = gvt = gf = None
        try:
            if amd is None and time.monotonic() > t_amd:
                t_amd = time.monotonic() + 60; amd = AMD()
            if amd:
                x = amd.gpu_todo(); gu, gt, gv, gf = x[4], x[7], (x[12] or 0) / 1024, x[5]
        except Exception as e:
            if amd is not None:
                log.info('gpu: %s', e)
            amd = None
        if amd is None:                          # not AMD: Windows' own counters (load and memory, no temperature)
            try:
                generic = generic or system.GpuCounters(); gu, gv = generic.read()
            except Exception:
                generic = None
        gvt = vtotal
        c = cpu.read()
        if c is not None:
            cpus.append(c)
        if gu is not None:
            uses.append(gu); gu = sum(uses) / len(uses)
        f = None
        try:
            pid, nom, full = foreground(); looks = bool(nom or full) and nom.lower() not in NOT_GAMES and (full or (gu or 0) >= 50)
            if game:
                pass
            elif looks and pid == maybe:
                times += 1
            else:
                maybe, times = pid, 0
            # three seconds looking like a game: start measuring; if it draws no frames, give up
            if game or (looks and 3 <= times < 13):
                fps.follow(game or pid)
            else:
                fps.follow(0)
            v = fps.of(fps.pid) if fps.pid else 0
            if v >= 10 and pid == fps.pid:
                f, game, away = v, pid, 0
            elif game:
                away += 1
                if away > 10:
                    game, away, maybe = 0, 0, 0
        except Exception as e:
            log.info('foreground: %s', e)
        d = []
        try:
            d = disks.read() if disks else []
        except Exception as e:
            log.info('disks: %s', e)
        ct, fans = board(); gv2 = None
        try:
            gfan = gfan or Ventilador(); gv2 = gfan.lee()
        except Exception:
            pass
        try:
            MAXF.check()
        except Exception as e:
            log.info('fans: %s', e)
        try:
            vol = winaudio.volume()
        except Exception as e:
            vol = None; log.info('volume: %s', e)
        st = CH.status
        for k, v in (('fps', f), ('cpu', ct), ('gpu', gt)):
            H[k].append(None if v is None else round(v, 1))
        with DL:
            D.clear(); D.update(
                pc=True, cpu=c, gpu=gu, cpuT=ct, gpuT=gt, cpuV=cpu_fan(fans), gpuV=gv2, maxf=MAXF.on(),
                cpuM=round(sum(cpus) / len(cpus), 1) if cpus else None, cpuF=clk and clk.read(), gpuF=gf, vram=[gv, gvt], ram=system.ram(),
                discos=d, fps=f, jugando=bool(game), auto=S['auto_game_tab'], hist={k: list(v) for k, v in H.items()}, limites=[ac.lim, ag.lim],
                alertas=[n for n, on in (('cpu', ac.see(ct)), ('gpu', ag.see(gt))) if on], tiempo=E['tiempo'], micro=E.get('micro'),
                bat=st.get('battery'), via=st.get('via'), wifi=st.get('via') == 'wifi' and not st.get('plugged'), lim=st.get('charge_limit'),
                agenda=E.get('agenda'), agendaMal=E.get('agenda_mal', False),
                vol=vol and {'v': vol['v'], 'mudo': vol['mudo']}, musica=media_now(), vuelos=VUELOS.list if S['flights_on'] else None, vuelosSiempre=S['flights_always'])


def mic_watch():
    while True:
        if not CH.connected():
            time.sleep(3); continue
        try:
            E['micro'] = winaudio.mic_open()
        except Exception:
            E['micro'] = None
        time.sleep(5)


class MaxFans:
    """MAX FANS button: max_fans.py keeps every fan at 100 % while it lives and puts everything back when it ends."""

    def __init__(self): self.p, self.l, self.t = None, threading.Lock(), 0

    def open(self, *a):
        return subprocess.Popen([sys.executable, os.path.join(APP, 'max_fans.py'), *a], stdin=subprocess.PIPE, creationflags=HIDDEN)

    def on(self):
        return bool(self.p and self.p.poll() is None and not self.p.stdin.closed)

    def toggle(self):
        with self.l:
            if self.on():
                self.p.stdin.close()
            else:
                if self.p:
                    try:
                        self.p.wait(15)    # let it finish putting things back
                    except subprocess.TimeoutExpired:
                        return False
                self.p = self.open()
            return True

    def check(self):
        """If the last time did not end well, put the graphics card back as it was."""
        import max_fans
        if os.path.exists(max_fans.ANTES) and (not self.p or self.p.poll() is not None) and time.monotonic() > self.t:
            self.t = time.monotonic() + 60; self.open('--devuelve'); log.info('fans: putting the previous curve back')


MAXF = MaxFans()

# ---------------------------------------------------------------- touchpad and keyboard
class INPUT(C.Structure): _fields_ = [('type', W.DWORD), ('_', W.DWORD), ('dx', C.c_long), ('dy', C.c_long), ('data', W.DWORD), ('f', W.DWORD), ('t', W.DWORD), ('x', C.c_size_t)]
BUTTON = {'l': (2, 4), 'r': (8, 16)}
KEYS = {'intro': 13, 'borra': 8, 'esc': 27, 'tab': 9, 'supr': 46, 'izq': 0x125, 'arr': 0x126, 'der': 0x127, 'aba': 0x128}   # 0x100: extended key
u32.VkKeyScanW.argtypes = [C.c_wchar]; u32.VkKeyScanW.restype = C.c_short


def key(vk, *mods):
    """Press and release a key, with the modifiers (16 shift, 17 control) around it."""
    k = lambda v, f: (1, (v & 255) | u32.MapVirtualKeyW(v & 255, 0) << 16, (1 if v & 256 else 0) | f, 0, 0)
    return [k(m, 0) for m in mods] + [k(vk, 0), k(vk, 2)] + [k(m, 2) for m in reversed(mods)]


def char(c):
    s = u32.VkKeyScanW(c)
    if s != -1 and s >> 8 in (0, 1):
        return key(s & 255, *([16] if s >> 8 else []))
    return [(1, C.c_int32(u << 16).value, 4 | f, 0, 0) for u in struct.unpack(f'<{len(c.encode("utf-16-le")) // 2}H', c.encode('utf-16-le')) for f in (0, 2)]


DOWN = set()


def pointer(t):
    """Touchpad orders: m,dx,dy move; w,n wheel; c,l click; d,l and u,l press and release (l left, r right).
    Keyboard: t,code types a character; k,name a special key."""
    v = []
    for o in t.split(';')[:40]:
        p = o.split(',')
        if p[0] == 'm' and len(p) == 3:
            v.append((0, max(-2000, min(2000, int(p[1]))), max(-2000, min(2000, int(p[2]))), 0, 1))
        elif p[0] == 'w' and len(p) == 2:
            v.append((0, 0, 0, max(-2400, min(2400, int(p[1]))) & 0xffffffff, 0x800))
        elif p[0] in ('c', 'd', 'u') and len(p) == 2 and p[1] in BUTTON:
            (DOWN.add if p[0] == 'd' else DOWN.discard)(p[1]); v += [(0, 0, 0, 0, f) for f, k in zip(BUTTON[p[1]], 'du') if p[0] in ('c', k)]
        elif p[0] == 't' and len(p) == 2 and 32 <= int(p[1]) < 0xD800:
            v += char(chr(int(p[1])))
        elif p[0] == 'k' and len(p) == 2 and p[1] in KEYS:
            v += key(KEYS[p[1]])
        else:
            return False
    e = (INPUT * len(v))(*[INPUT(x[0], 0, *x[1:], 0, 0) for x in v])
    return u32.SendInput(len(v), e, C.sizeof(INPUT)) == len(v)


def release():
    """If the connection drops in the middle of a drag, do not leave the mouse button pressed."""
    if DOWN:
        pointer(';'.join('u,' + b for b in list(DOWN)))


PROC, PL = Procesos(), threading.Lock()


def do(a):
    if a in ('playpause', 'next', 'prev'):
        media_now()
        return MEDIA[0].do(a) if MEDIA[0] else False
    if a in ('browser', 'explorer', 'lock'):
        return system.run(a)
    if a == 'recorte':
        return system.run('snip')
    if a == 'micro':
        ok = winaudio.toggle_mic(); E['micro'] = winaudio.mic_open(); return ok
    if a == 'limite':
        CH.send(charge_limit='toggle'); return True
    if a.startswith(('cierra/', 'mata/')):
        return PROC.cierra(urllib.parse.unquote(a.split('/', 1)[1]), a[0] == 'm')
    if a == 'maxfans':
        return MAXF.toggle()
    if a == 'mudo':
        return winaudio.toggle_mute()
    if re.fullmatch(r'vol/(100|\d{1,2})', a):
        return winaudio.set_volume(int(a[4:]))
    if a == 'calendario':
        CAL.set(); return True
    if a == 'calendario/conectar':
        return calendar_window()
    if a.startswith(('sigue/', 'olvida/')):
        return VUELOS.follow(urllib.parse.unquote(a.split('/', 1)[1]), a[0] == 's')
    return False


# ---------------------------------------------------------------- web server
class Web(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'; disable_nagle_algorithm = True
    TYPES = {'.html': 'text/html; charset=utf-8', '.woff2': 'font/woff2', '.svg': 'image/svg+xml', '.png': 'image/png', '.js': 'text/javascript', '.css': 'text/css'}
    WEB = os.path.join(APP, 'web')

    def log_message(self, *a): pass

    def send(self, c, b=b'', t='application/json'):
        if isinstance(b, (dict, list)):
            b = json.dumps(b, ensure_ascii=False).encode()
        self.send_response(c); self.send_header('Content-Type', t); self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store'); self.end_headers(); self.wfile.write(b)

    def token(self):
        a = self.headers.get('Authorization') or ''
        if a.startswith('Bearer '):
            return a[7:].strip()
        m = re.search(r'(?:^|;\s*)sd=([\w\-]+)', self.headers.get('Cookie') or '')
        return m and m[1]

    def ok(self):
        return DEVICES.known(self.token())

    def body(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 65536:
            raise ValueError('too big')
        return json.loads(self.rfile.read(n) or b'{}') if n else {}

    def do_GET(self):
        p, _, q = self.path.partition('?')
        if p == '/api/hello':              # open: lets the app check it found a Sidedesk PC
            ok = self.ok()
            if not ok and self.token():
                DEVICES.unknown(self.token())
            return self.send(200, {'app': 'sidedesk', 'name': socket.gethostname(), 'version': link.VERSION, 'paired': ok})
        if not self.ok():
            return self.send(401, {'error': 'not paired'})
        if p == '/datos':
            with DL:
                b = json.dumps(D, ensure_ascii=False).encode()
            return self.send(200, b)
        if p == '/raton':
            return self.ws()
        if p == '/procesos':
            with PL:
                return self.send(200, PROC.lista(q))
        if p == '/api/device/wait':
            after = int((urllib.parse.parse_qs(q).get('after') or ['0'])[0])
            seq, orders = CH.wait(after)
            return self.send(200, {'seq': seq, 'orders': orders, 'status': bool(CH.status)})   # status False: tell me about yourself
        if p == '/api/settings':
            out = {k: S[k] for k in ('language', 'weather', 'notifications', 'cpu_temp_limit', 'gpu_temp_limit', 'auto_game_tab')}
            try:
                import notify
                out['notify_apps'] = notify.APPS.senders()
            except Exception as e:
                log.info('notify apps: %s', e); out['notify_apps'] = []
            out['flights'] = {'on': S['flights_on'], 'always': S['flights_always']}
            out['calendar'] = calendar_state()
            return self.send(200, out)
        if p == '/api/places':
            try:
                return self.send(200, find_place((urllib.parse.parse_qs(q).get('q') or [''])[0][:80]))
            except Exception as e:
                return self.send(502, {'error': type(e).__name__})
        f = {'/': 'panel.html'}.get(p, p[1:])
        path = os.path.normpath(os.path.join(self.WEB, f))
        if not path.startswith(os.path.normpath(self.WEB) + os.sep) or not os.path.isfile(path) or os.path.splitext(f)[1] not in self.TYPES:
            return self.send(404)
        with open(path, 'rb') as h:
            self.send(200, h.read(), self.TYPES[os.path.splitext(f)[1]])

    def ws(self):
        """Touchpad over one always-open connection (WebSocket): each order travels alone, no waiting for the previous one."""
        k = self.headers.get('Sec-WebSocket-Key'); self.close_connection = True
        # only the panel itself may open it, not some other page
        if not k or self.headers.get('Origin') != 'http://' + (self.headers.get('Host') or ''):
            return self.send(403)
        self.send_response(101); self.send_header('Upgrade', 'websocket'); self.send_header('Connection', 'Upgrade')
        self.send_header('Sec-WebSocket-Accept', base64.b64encode(hashlib.sha1((k + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()); self.end_headers()
        k32.SetThreadPriority(W.HANDLE(-2), 2)      # a game at full load must not slow the mouse
        rd = self.rfile.read
        try:
            while len(c := rd(2)) == 2:
                op, n = c[0], c[1] & 127
                if not c[1] & 128 or n == 127:
                    break                  # browsers always mask; nothing here is long
                if n == 126:
                    n = struct.unpack('>H', rd(2))[0]
                m = rd(4); d = bytes(x ^ m[i & 3] for i, x in enumerate(rd(n)))
                if op == 0x81:
                    try:
                        pointer(d.decode())
                    except ValueError:
                        pass
                elif op == 0x89 and n < 126:
                    self.wfile.write(bytes((0x8A, n)) + d)
                elif op != 0x8A:
                    break
        except OSError:
            pass
        finally:
            release()

    def do_POST(self):
        p = self.path
        try:
            if p == '/api/calendar-changed' and self.client_address[0] == '127.0.0.1':   # from the Connect window on this PC
                CAL.set(); return self.send(200, {})
            if p == '/api/pair/start':
                pid = DEVICES.start(self.body().get('name', ''))
                return self.send(200 if pid else 429, {'id': pid})
            if p == '/api/pair/finish':
                b = self.body(); t = DEVICES.finish(b.get('id', ''), b.get('code', ''))
                return self.send(200 if t else 403, {'token': t})
            if not self.ok():
                return self.send(401, {'error': 'not paired'})
            if p == '/api/device/status':
                CH.status = {k: v for k, v in self.body().items() if k in ('battery', 'charging', 'plugged', 'via', 'root', 'charge_limit', 'charge_limit_supported', 'model', 'android', 'app_version', 'screen_admin')}
                return self.send(200, {})
            if p == '/api/settings':
                b = self.body()
                if 'weather' in b:                                   # the weather city, also "home" for Flights; null = none
                    w = place(b['weather'])
                    if w is not False:
                        S.set(weather=w); WEATHER_NOW.set(); VUELOS.wake()
                if isinstance(b.get('notifications'), dict):
                    n, cfg = b['notifications'], S['notifications']
                    for k in ('enabled', 'vibrate', 'claude'):
                        if isinstance(n.get(k), bool):
                            cfg[k] = n[k]
                    if isinstance(n.get('apps'), dict):
                        cfg['apps'].update({str(a)[:40]: v for a, v in n['apps'].items() if isinstance(v, bool)})
                    S.save()
                if isinstance(b.get('flights'), dict):
                    for k, c in (('on', 'flights_on'), ('always', 'flights_always')):
                        if isinstance(b['flights'].get(k), bool):
                            S.set(**{c: b['flights'][k]})
                    VUELOS.wake()
                if isinstance(b.get('calendar'), str):          # 'connect:apple', 'forget:google'...
                    do_, _, which = b['calendar'].partition(':')
                    if do_ == 'connect':
                        calendar_window(which)
                    elif do_ == 'forget' and which in ('apple', 'google'):
                        calendar_forget(which)
                for k in ('language',):
                    if isinstance(b.get(k), str):
                        S.set(**{k: b[k][:5]})
                return self.send(200, {})
            if p == '/api/forget':
                DEVICES.forget(self.token()); return self.send(200, {})
            if self.headers.get('X-Panel') != '1':
                return self.send(403)
            ok = pointer(p[7:]) if p.startswith('/raton/') else p.startswith('/haz/') and do(p[5:])
        except Exception as e:
            log.info('request %s: %s', p.split('/')[1:3], type(e).__name__); ok = False
        self.send(200 if ok else 502)


def main():
    class Server(http.server.ThreadingHTTPServer):
        daemon_threads = True; allow_reuse_address = False
    try:
        s = Server(('0.0.0.0', PORT), Web)
    except OSError:
        sys.exit('Sidedesk is already running')
    for f in (measure, mic_watch, weather, agenda, screen, shutdown_watch, link.discovery, CABLE.run):
        threading.Thread(target=f, daemon=True, name=f.__name__).start()
    threading.Thread(target=VUELOS.run, args=(lambda: E.get('eventos'), lambda **o: CH.connected() and CH.send(**o)), daemon=True, name='flights').start()
    try:
        import notify
        threading.Thread(target=notify.run, args=(CH,), daemon=True, name='notify').start()
    except ImportError:
        pass
    try:
        import tray
        es = S['language'].startswith('es')
        def status():
            if not CH.connected():
                return 'Tablet sin conectar' if es else 'Tablet not connected'
            via = CH.status.get('via')
            if es:
                return 'Tablet conectada por ' + ('cable' if via == 'usb' else 'Wi-Fi')
            return 'Tablet connected by ' + ('cable' if via == 'usb' else 'Wi-Fi')
        threading.Thread(target=tray.run, args=(status, link.VERSION, config.DATA, os.path.join(LOGS, 'sidedesk.log'), lambda: os._exit(0), es, calendar_window),
                         daemon=True, name='tray').start()
    except Exception as e:
        log.info('tray: %s', e)
    log.info('Sidedesk %s started on port %s', link.VERSION, PORT)
    s.serve_forever()


if __name__ == '__main__':
    main()
