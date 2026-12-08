"""CPU load, RAM and a few shell actions (browser, file explorer, lock), with plain Windows calls."""
import ctypes as C
import ctypes.wintypes as W
import os
import shlex
import subprocess
import winreg

k32, u32 = C.windll.kernel32, C.windll.user32


class _Mem(C.Structure):
    _fields_ = [('len', W.DWORD), ('load', W.DWORD), ('total', C.c_uint64), ('avail', C.c_uint64),
                ('pf_total', C.c_uint64), ('pf_avail', C.c_uint64), ('v_total', C.c_uint64),
                ('v_avail', C.c_uint64), ('ext', C.c_uint64)]


def ram():
    """[used GB, total GB]"""
    m = _Mem()
    m.len = C.sizeof(_Mem)
    k32.GlobalMemoryStatusEx(C.byref(m))
    g = 1024 ** 3
    return [round((m.total - m.avail) / g, 1), round(m.total / g, 1)]


class Cpu:
    """Total CPU load in %, like Task Manager, measured between two calls."""

    def __init__(self):
        self.last = self._times()

    @staticmethod
    def _times():
        i, k, u = W.FILETIME(), W.FILETIME(), W.FILETIME()
        k32.GetSystemTimes(C.byref(i), C.byref(k), C.byref(u))
        v = lambda f: f.dwHighDateTime << 32 | f.dwLowDateTime
        return v(i), v(k) + v(u)              # kernel time already includes idle

    def read(self):
        idle, total = self._times()
        di, dt = idle - self.last[0], total - self.last[1]
        self.last = idle, total
        return round(max(0.0, min(100.0, 100 * (1 - di / dt))), 1) if dt > 0 else None


def vram_total():
    """GB of video memory of the biggest graphics card, from the driver's entry in the registry."""
    best = 0
    k = r'SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}'
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, k) as h:
        for i in range(64):
            try:
                sub = winreg.EnumKey(h, i)
            except OSError:
                break
            try:
                with winreg.OpenKey(h, sub) as s:
                    v = winreg.QueryValueEx(s, 'HardwareInformation.qwMemorySize')[0]
                    best = max(best, int.from_bytes(v, 'little') if isinstance(v, bytes) else int(v))
            except OSError:
                pass
    return round(best / 1024 ** 3, 2) or None


class GpuCounters:
    """Any graphics card (NVIDIA, Intel, AMD): load and used video memory from Windows' own counters.
    No temperature here: that needs the sensor helper."""

    def __init__(self):
        pdh = C.windll.pdh
        self.pdh, self.q = pdh, W.HANDLE()
        pdh.PdhOpenQueryW(None, None, C.byref(self.q))
        self.c = {}
        for k, path in (('load', r'\GPU Engine(*engtype_3D)\Utilization Percentage'),
                        ('mem', r'\GPU Adapter Memory(*)\Dedicated Usage')):
            h = W.HANDLE()
            if pdh.PdhAddEnglishCounterW(self.q, path, None, C.byref(h)):
                raise OSError('GPU counters not available')
            self.c[k] = h
        pdh.PdhCollectQueryData(self.q)

    def _sum(self, h, fmt):
        class V(C.Structure): _fields_ = [('status', W.DWORD), ('v', C.c_double)]
        class I(C.Structure): _fields_ = [('name', W.LPWSTR), ('v', V)]
        t, n = W.DWORD(0), W.DWORD(0)
        self.pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(t), C.byref(n), None)
        if not t.value:
            return None
        b = C.create_string_buffer(t.value)
        if self.pdh.PdhGetFormattedCounterArrayW(h, fmt, C.byref(t), C.byref(n), b):
            return None
        vals = [x.v.v for x in C.cast(b, C.POINTER(I))[:n.value] if x.v.status in (0, 1)]
        return vals

    def read(self):
        """(load %, used GB)"""
        self.pdh.PdhCollectQueryData(self.q)
        load = self._sum(self.c['load'], 0x8200)
        mem = self._sum(self.c['mem'], 0x200)
        return (round(min(100.0, sum(load)), 1) if load else None,
                round(max(mem) / 1024 ** 3, 2) if mem else None)


def _browser_exe():
    """Program of the default web browser, from the user's http choice."""
    k = r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, k) as h:
        prog = winreg.QueryValueEx(h, 'ProgId')[0]
    with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r'\shell\open\command') as h:
        cmd = winreg.QueryValueEx(h, '')[0]
    return shlex.split(cmd, posix=False)[0].strip('"')


def run(what):
    if what == 'browser':
        try:
            subprocess.Popen([_browser_exe()], close_fds=True)
        except OSError:
            os.startfile('https://')
    elif what == 'explorer':
        subprocess.Popen(['explorer.exe'], close_fds=True)
    elif what == 'lock':
        return bool(u32.LockWorkStation())
    elif what == 'snip':
        os.startfile('ms-screenclip:')
    else:
        return False
    return True


if __name__ == '__main__':
    import time
    c = Cpu()
    time.sleep(1)
    print('cpu', c.read(), 'ram', ram(), 'browser', _browser_exe())
