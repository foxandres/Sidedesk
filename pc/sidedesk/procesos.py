"""Que programas usan el PC, con una sola llamada a Windows (la misma del Administrador de tareas), y cerrarlos."""
import ctypes as C, ctypes.wintypes as W, os, struct, subprocess, time
nt, k32, ver, u32 = C.WinDLL('ntdll'), C.WinDLL('kernel32', use_last_error=True), C.WinDLL('version'), C.WinDLL('user32')
k32.OpenProcess.restype = W.HANDLE; k32.CloseHandle.argtypes = [W.HANDLE]
NUCLEOS = os.cpu_count() or 1
# nunca se cierran desde la tablet: son de Windows o de Sidedesk
FIJOS = {'explorer.exe', 'dwm.exe', 'csrss.exe', 'winlogon.exe', 'sihost.exe', 'fontdrvhost.exe', 'taskhostw.exe', 'svchost.exe', 'ctfmon.exe', 'conhost.exe',
         'runtimebroker.exe', 'shellexperiencehost.exe', 'startmenuexperiencehost.exe', 'searchapp.exe', 'textinputhost.exe', 'applicationframehost.exe',
         'logonui.exe', 'lsass.exe', 'services.exe', 'smss.exe', 'wininit.exe', 'system', 'registry', 'memory compression', 'securityhealthsystray.exe', 'dllhost.exe',
         'pythonw.exe', 'sensorcpu.exe', 'adb.exe', 'presentmon-x64.exe', 'presentmon.exe'}
NOMBRES = {'msmpeng.exe': 'Antivirus de Windows', 'system': 'Windows (sistema)', 'svchost.exe': 'Servicios de Windows', 'dwm.exe': 'Ventanas de Windows', 'explorer.exe': 'Escritorio de Windows',
           'searchindexer.exe': 'Buscador de Windows', 'tiworker.exe': 'Actualizaciones de Windows', 'trustedinstaller.exe': 'Actualizaciones de Windows', 'wmiprvse.exe': 'Consultas de Windows',
           'audiodg.exe': 'Sonido de Windows', 'memory compression': 'Memoria comprimida', 'csrss.exe': 'Windows (pantalla)', 'nissrv.exe': 'Antivirus (red)', 'mpdefendercoreservice.exe': 'Antivirus de Windows',
           'pythonw.exe': 'Sidedesk', 'sensorcpu.exe': 'Sidedesk (sensores)', 'adb.exe': 'Cable de la tablet', 'compattelrunner.exe': 'Telemetría de Windows',
           'registry': 'Registro de Windows', 'lsass.exe': 'Seguridad de Windows', 'spoolsv.exe': 'Impresión', 'taskmgr.exe': 'Administrador de tareas'}

def foto():
    """{pid: (programa, sesion, tiempo de procesador, bytes leidos+escritos, memoria, nacimiento)}"""
    n = C.c_ulong(1 << 20)
    while True:
        b = C.create_string_buffer(n.value); r = nt.NtQuerySystemInformation(5, b, n.value, C.byref(n)) & 0xffffffff
        if r == 0: break
        if r != 0xC0000004: raise OSError(hex(r))
        n.value += 1 << 17
    base, o, d = C.addressof(b), 0, {}; raw = memoryview(b)
    while True:
        sig, = struct.unpack_from('<I', raw, o); priv, = struct.unpack_from('<q', raw, o + 8); nac, us, ke = struct.unpack_from('<3q', raw, o + 32)
        ln, = struct.unpack_from('<H', raw, o + 56); pn, = struct.unpack_from('<Q', raw, o + 64); pid, = struct.unpack_from('<Q', raw, o + 80); ses, = struct.unpack_from('<I', raw, o + 100)
        le, es = struct.unpack_from('<2q', raw, o + 232)
        if pid: d[pid] = (bytes(raw[pn - base:pn - base + ln]).decode('utf-16-le', 'replace') if pn else 'System', ses, us + ke, le + es, priv, nac)
        if not sig: return d
        o += sig

def ruta(pid):
    p = k32.OpenProcess(0x1000, False, pid)
    if not p: return ''
    try:
        b, n = C.create_unicode_buffer(1024), W.DWORD(1024)
        return b.value if k32.QueryFullProcessImageNameW(W.HANDLE(p), 0, b, C.byref(n)) else ''
    finally: k32.CloseHandle(p)
def descripcion(f):
    """El nombre que el fabricante puso dentro del programa («Brave Browser»)."""
    n = ver.GetFileVersionInfoSizeW(f, None)
    if not n: return ''
    b = C.create_string_buffer(n); p, l = C.c_void_p(), C.c_uint()
    if not ver.GetFileVersionInfoW(f, 0, n, b) or not ver.VerQueryValueW(b, '\\VarFileInfo\\Translation', C.byref(p), C.byref(l)) or l.value < 4: return ''
    a, c = struct.unpack('<HH', C.string_at(p, 4))
    return C.wstring_at(p).strip() if ver.VerQueryValueW(b, f'\\StringFileInfo\\{a:04x}{c:04x}\\FileDescription', C.byref(p), C.byref(l)) and l.value else ''

class Procesos:
    def __init__(self):
        self.a, self.t, self.n = None, 0, {}
        s = W.DWORD(); k32.ProcessIdToSessionId(os.getpid(), C.byref(s)); self.ses = s.value
    def nombre(self, exe, pid):
        k = exe.lower()
        if k not in self.n:
            x = NOMBRES.get(k, '')
            if not x:
                try: x = descripcion(ruta(pid))
                except Exception: pass
            self.n[k] = (x if 1 < len(x) <= 44 else '') or exe.removesuffix('.exe')
        return self.n[k]
    def lee(self):
        """Programas (juntando los procesos de cada uno) con % de procesador, bytes por segundo y memoria. None la primera vez."""
        d, t = foto(), time.monotonic(); a, ta = self.a, self.t; self.a, self.t = d, t
        if a is None or t - ta > 30 or t <= ta: return None
        g = {}
        for pid, (exe, ses, cpu, io, mem, nac) in d.items():
            x = g.setdefault(exe.lower(), {'exe': exe, 'pid': pid, 'n': 0, 'cpu': 0, 'io': 0, 'mem': 0, 'mio': True}); v = a.get(pid)
            x['n'] += 1; x['mem'] += mem; x['mio'] &= ses == self.ses
            if v and v[5] == nac: x['cpu'] += max(0, cpu - v[2]); x['io'] += max(0, io - v[3])
        for x in g.values(): x['cpu'] = x['cpu'] / 1e5 / (t - ta) / NUCLEOS; x['io'] /= t - ta
        return g
    def lista(self, por, cuantos=7):
        g = self.lee()
        if g is None: time.sleep(.6); g = self.lee() or {}
        k = por if por in ('cpu', 'io', 'mem') else 'cpu'
        top = sorted(g.values(), key=lambda x: (-x[k], -x['mem']))[:cuantos]
        return {'n': sum(x['n'] for x in g.values()), 'l': [{'exe': x['exe'], 'nombre': self.nombre(x['exe'], x['pid']), 'n': x['n'], 'cpu': round(x['cpu'], 1), 'io': round(x['io']),
                 'mem': x['mem'], 'cierra': x['mio'] and x['exe'].lower() not in FIJOS} for x in top]}
    def cierra(self, exe, fuerza):
        """Pide al programa que se cierre (como pulsar la X); con fuerza, lo corta."""
        k = exe.lower(); p = [(pid, x) for pid, x in foto().items() if x[0].lower() == k]
        if not p or k in FIJOS or any(x[1] != self.ses for _, x in p): return False
        if fuerza:
            ok = 0
            for pid, _ in p:
                h = k32.OpenProcess(1, False, pid)
                if h: ok += bool(k32.TerminateProcess(W.HANDLE(h), 1)); k32.CloseHandle(h)
            return ok > 0
        pids, n = {pid for pid, _ in p}, [0]
        @C.WINFUNCTYPE(C.c_bool, W.HWND, W.LPARAM)
        def cada(h, _):
            q = W.DWORD(); u32.GetWindowThreadProcessId(W.HWND(h), C.byref(q))
            if q.value in pids and u32.IsWindowVisible(W.HWND(h)) and not u32.GetWindow(W.HWND(h), 4): n[0] += bool(u32.PostMessageW(W.HWND(h), 0x10, 0, 0))
            return True
        u32.EnumWindows(cada, 0)
        return n[0] > 0
