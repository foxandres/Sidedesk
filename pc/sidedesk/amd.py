"""Lee FPS y sensores de la grafica con la libreria ADLX que instala el driver de AMD."""
import ctypes as C
P = C.c_void_p
class AMD:
    def __init__(self):
        d = C.CDLL('amdadlx64.dll'); self.dll = d
        v = C.c_uint64(); d.ADLXQueryFullVersion(C.byref(v)); self.version = v.value
        s = P()
        f = d.ADLXInitialize; f.argtypes = [C.c_uint64, C.POINTER(P)]
        r = f(v, C.byref(s))
        if r not in (0, 1, 2): raise OSError(f'ADLXInitialize {r}')
        self.sis = s; self.pm = self.obj(s, 9)
        gl = self.obj(s, 1); g = P(); self.call(gl, 11, (C.c_uint, P), 0, C.byref(g)); self.gpu = g
        self.call(self.pm, 4, (C.c_int,), 1000)
        self.ini = self.call(self.pm, 11, ())
    def call(self, o, i, t, *a):
        vt = C.cast(C.cast(o, C.POINTER(P))[0], C.POINTER(P))
        return C.CFUNCTYPE(C.c_int, P, *t)(vt[i])(o, *a)
    def obj(self, o, i, *extra):
        p = P(); r = self.call(o, i, (P,) * (len(extra) + 1), *extra, C.byref(p))
        if r or not p: raise OSError(f'ADLX {i}: {r}')
        return p
    def val(self, o, i, t):
        x = t(); r = self.call(o, i, (P,), C.byref(x)); return x.value if r == 0 else None
    def fps(self):
        try: o = self.obj(self.pm, 20)
        except OSError: return None
        try: return self.val(o, 4, C.c_int)
        finally: self.call(o, 1, ())
    def gpu_todo(self):
        o = self.obj(self.pm, 18, self.gpu)
        try: return {i: self.val(o, i, C.c_double if i in (4, 7, 8, 9, 10) else C.c_int) for i in range(4, 14)}
        finally: self.call(o, 1, ())
class _V(C.Structure): _fields_ = [(x, C.c_int) for x in ('size', 'tipo', 'val', 'flags')]
class Ventilador:
    """Ventilador de la grafica, con la libreria ADL del driver."""
    def __init__(self):
        ms = C.CDLL('msvcrt'); ms.malloc.restype = P; ms.malloc.argtypes = [C.c_size_t]
        self.d = C.CDLL('atiadlxx.dll'); self.cb = C.WINFUNCTYPE(P, C.c_int)(lambda n: ms.malloc(n))
        if self.d.ADL_Main_Control_Create(self.cb, 1) < 0: raise OSError('ADL')
    def lee(self):
        r = []
        for t in (1, 2):                   # 1 porcentaje, 2 vueltas
            v = _V(C.sizeof(_V), t); r.append(v.val if self.d.ADL_Overdrive5_FanSpeed_Get(0, 0, C.byref(v)) == 0 else None)
        return None if r == [None, None] else {'pct': r[0], 'rpm': r[1]}
if __name__ == '__main__':
    import time
    a = AMD(); print(hex(a.version), 'tracking', a.ini)
    for _ in range(6): time.sleep(1); print(a.fps(), a.gpu_todo())
