"""Volume and microphones through Windows Core Audio (plain ctypes, no extra packages)."""
import ctypes as C
import ctypes.wintypes as W

ole = C.OleDLL('ole32')
ole.CoTaskMemFree.argtypes = [C.c_void_p]
P = C.c_void_p
RENDER, CAPTURE = 0, 1
CONSOLE, COMMUNICATIONS = 0, 2
ACTIVE = 1


class GUID(C.Structure):
    _fields_ = [('a', C.c_uint32), ('b', C.c_uint16), ('c', C.c_uint16), ('d', C.c_ubyte * 8)]

    def __init__(self, s):
        super().__init__()
        ole.CLSIDFromString(C.c_wchar_p(s), C.byref(self))


CLSID_ENUM = GUID('{BCDE0395-E52F-467C-8E3D-C4579291692E}')
IID_ENUM = GUID('{A95664D2-9614-4F35-A746-DE8DB63617E6}')
IID_VOLUME = GUID('{5CDF2C82-841E-4546-9722-0CF74078229A}')


def _call(obj, index, types, *args):
    vt = C.cast(C.cast(obj, C.POINTER(P))[0], C.POINTER(P))
    return C.WINFUNCTYPE(C.HRESULT, P, *types)(vt[index])(obj, *args)


def _release(obj):
    if obj:
        vt = C.cast(C.cast(obj, C.POINTER(P))[0], C.POINTER(P))
        C.WINFUNCTYPE(C.c_ulong, P)(vt[2])(obj)


class _Endpoint:
    def __init__(self, dev):
        self.dev = dev
        s = C.c_wchar_p()
        _call(dev, 5, (C.POINTER(C.c_wchar_p),), C.byref(s))
        self.id = s.value
        ole.CoTaskMemFree(C.cast(s, P))
        v = P()
        _call(dev, 3, (C.POINTER(GUID), W.DWORD, P, C.POINTER(P)), C.byref(IID_VOLUME), 23, None, C.byref(v))
        self.vol = v

    def level(self):
        f = C.c_float()
        _call(self.vol, 9, (C.POINTER(C.c_float),), C.byref(f))
        return round(f.value * 100)

    def set_level(self, pct):
        _call(self.vol, 7, (C.c_float, P), C.c_float(max(0, min(100, pct)) / 100), None)

    def muted(self):
        b = W.BOOL()
        _call(self.vol, 15, (C.POINTER(W.BOOL),), C.byref(b))
        return bool(b.value)

    def set_muted(self, on):
        _call(self.vol, 14, (W.BOOL, P), bool(on), None)

    def close(self):
        _release(self.vol)
        _release(self.dev)


class _Devices:
    """Opens the endpoints it needs and releases them on exit."""

    def __enter__(self):
        ole.CoInitializeEx(None, 0)          # works from any thread; repeated calls are harmless
        self.e = P()
        ole.CoCreateInstance(C.byref(CLSID_ENUM), None, 23, C.byref(IID_ENUM), C.byref(self.e))
        self.open = []
        return self

    def _keep(self, dev):
        x = _Endpoint(dev)
        self.open.append(x)
        return x

    def default(self, flow, role=CONSOLE):
        d = P()
        try:
            _call(self.e, 4, (C.c_int, C.c_int, C.POINTER(P)), flow, role, C.byref(d))
        except OSError:
            return None                      # no device of that kind
        return self._keep(d)

    def all(self, flow):
        c, n, r = P(), C.c_uint(), []
        _call(self.e, 3, (C.c_int, W.DWORD, C.POINTER(P)), flow, ACTIVE, C.byref(c))
        try:
            _call(c, 3, (C.POINTER(C.c_uint),), C.byref(n))
            for i in range(n.value):
                d = P()
                _call(c, 4, (C.c_uint, C.POINTER(P)), i, C.byref(d))
                r.append(self._keep(d))
        finally:
            _release(c)
        return r

    def outputs(self):
        """Default output and default communications output (some headsets are two devices: game and chat)."""
        r = {}
        for role in (CONSOLE, COMMUNICATIONS):
            x = self.default(RENDER, role)
            if x and x.id not in r:
                r[x.id] = x
        return list(r.values())

    def __exit__(self, *a):
        for x in self.open:
            x.close()
        _release(self.e)


def volume():
    """{'v': 0-100, 'mudo': bool} of the default output, or None without output."""
    with _Devices() as d:
        x = d.default(RENDER)
        return x and {'v': x.level(), 'mudo': x.muted()}


def set_volume(pct):
    with _Devices() as d:
        outs = d.outputs()
        for x in outs:
            x.set_level(pct)
        return bool(outs)


def toggle_mute():
    with _Devices() as d:
        outs = d.outputs()
        if not outs:
            return False
        on = not outs[0].muted()
        for x in outs:
            x.set_muted(on)
        return True


_SILENCED = set()   # microphones muted by the button: pressing again only reopens those


def mic_open():
    """True if any microphone is listening, None if there is none."""
    with _Devices() as d:
        m = d.all(CAPTURE)
        return any(not x.muted() for x in m) if m else None


def toggle_mic():
    with _Devices() as d:
        m = d.all(CAPTURE)
        if not m:
            return False
        open_ = [x for x in m if not x.muted()]
        if open_:
            _SILENCED.clear()
            _SILENCED.update(x.id for x in open_)
            for x in open_:
                x.set_muted(True)
        else:
            back = [x for x in m if x.id in _SILENCED]
            if not back:
                df = d.default(CAPTURE)
                back = [df] if df else []
            for x in back:
                x.set_muted(False)
        return True


if __name__ == '__main__':
    print('volume', volume(), 'mic open', mic_open())
    with _Devices() as d:
        print('outputs', [(x.id[-12:], x.level(), x.muted()) for x in d.outputs()])
        print('mics', [(x.id[-12:], x.muted()) for x in d.all(CAPTURE)])
