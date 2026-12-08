"""Ventiladores al 100 % mientras este programa viva; al acabar, todo vuelve a como estaba.
Lo abre Sidedesk. Termina cuando Sidedesk cierra su entrada, y tambien si Sidedesk se cuelga o se cierra de golpe.
  grafica: guarda su curva en ventiladores-antes.json, la pone al 100 % y al final la devuelve.
  placa:   deja una marca en memoria que SensorCPU.exe vigila; si la marca falta o se para, vuelve a automatico."""
import ctypes as C, json, logging, logging.handlers, mmap, os, struct, sys, threading, time
from amd import AMD
P, I = C.c_void_p, C.c_int
AQUI = os.path.join(os.environ.get('LOCALAPPDATA') or os.path.expanduser('~'), 'Sidedesk'); os.makedirs(AQUI, exist_ok=True)
ANTES = os.path.join(AQUI, 'fans-before.json')
log = logging.getLogger('max'); log.setLevel(logging.INFO)
_h = logging.handlers.RotatingFileHandler(os.path.join(AQUI, 'max_fans.log'), maxBytes=50_000, backupCount=0, encoding='utf-8')
_h.setFormatter(logging.Formatter('%(asctime)s %(message)s')); log.addHandler(_h)

class Gpu:
    def __init__(self):
        a = self.a = AMD(); self.t = a.obj(a.sis, 8); m = P()
        if a.call(a.obj(self.t, 16, a.gpu), 2, (C.c_wchar_p, P), 'IADLXManualFanTuning', C.byref(m)) or not m: raise OSError('sin control manual')
        self.m = m
    def fabrica(self): return bool(self.a_bool(self.t, 4, self.a.gpu))
    def a_bool(self, o, i, *g):
        b = C.c_bool(); r = self.a.call(o, i, (P,) * (len(g) + 1), *g, C.byref(b)); return b.value if r == 0 else None
    def puntos(self):
        l = self.a.obj(self.m, 4); n = C.CFUNCTYPE(C.c_uint, P)(C.cast(C.cast(l, C.POINTER(P))[0], C.POINTER(P))[3])(l); r = []
        for i in range(n):
            q = P()
            if self.a.call(l, 11, (C.c_uint, P), i, C.byref(q)) or not q: raise OSError('curva')
            r.append(q)
        return l, r
    def lee(self):
        _, p = self.puntos()
        return {'fabrica': self.fabrica(), 'parar_en_frio': self.a_bool(self.m, 9), 'curva': [[self.a.val(q, 3, I), self.a.val(q, 5, I)] for q in p]}
    def pon(self, curva, parar):
        l, p = self.puntos()
        for q, (v, t) in zip(p, curva): self.a.call(q, 4, (I,), v); self.a.call(q, 6, (I,), t)
        r = self.a.call(self.m, 7, (P,), l)
        if r: raise OSError(f'curva rechazada {r}')
        if parar is not None: self.a.call(self.m, 10, (C.c_bool,), parar)
    def tope(self):
        if not os.path.exists(ANTES):          # si ya existe es de una vez que no acabo bien: esa es la buena
            x = self.lee()
            with open(ANTES + '.tmp', 'w', encoding='utf-8') as f: json.dump(x, f)
            os.replace(ANTES + '.tmp', ANTES)
        with open(ANTES, encoding='utf-8') as f: x = json.load(f)
        self.pon([[100, t] for _, t in x['curva']], False if x['parar_en_frio'] is not None else None)
    def devuelve(self):
        if not os.path.exists(ANTES): return
        with open(ANTES, encoding='utf-8') as f: x = json.load(f)
        self.pon(x['curva'], x['parar_en_frio'])
        if x['fabrica'] and not self.fabrica(): self.a.call(self.t, 5, (P,), self.a.gpu)
        y = self.lee()
        if y['curva'] != x['curva'] or y['parar_en_frio'] != x['parar_en_frio']: raise OSError(f'no ha quedado igual: {y}')
        os.remove(ANTES); log.info('grafica como estaba: %s', y)

def devuelve_gpu():
    for _ in range(5):
        try: Gpu().devuelve(); return
        except Exception as e: log.info('devolver grafica: %s', e); time.sleep(2)

if __name__ == '__main__':
    k = C.windll.kernel32; k.CreateMutexW(None, False, 'Local\\SidedeskMaxFans')
    if k.GetLastError() == 183: sys.exit()
    if '--devuelve' in sys.argv: devuelve_gpu(); sys.exit()
    fin = threading.Event()
    def espera():
        try: os.read(0, 1)                     # se desbloquea cuando Sidedesk cierra o desaparece
        except OSError: pass
        fin.set()
    threading.Thread(target=espera, daemon=True).start()
    try:
        try: Gpu().tope(); log.info('grafica al 100%')
        except Exception as e: log.info('grafica: %s', e)
        # the mark the CPU sensor watches (old name kept for sensors built before the rename)
        with mmap.mmap(-1, 16, 'Local\\SidedeskMaxFans2') as m, mmap.mmap(-1, 16, 'Local\\PanelTabletMaxFans2') as m2:
            while True:
                m[:8] = m2[:8] = struct.pack('<q', int((time.time() + 62135596800) * 1e7))
                if fin.wait(1): break
            m[:8] = m2[:8] = bytes(8)
    finally: devuelve_gpu()
