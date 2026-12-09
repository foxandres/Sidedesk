"""The Sidedesk icon next to the Windows clock: shows whether the tablet is connected, and a small menu.

Plain Win32 through ctypes: no libraries, and it only wakes up when you touch it (or every 10 s to refresh the tooltip).
"""
import ctypes as C, ctypes.wintypes as W, os, subprocess, threading

u32, sh32, k32 = C.windll.user32, C.windll.shell32, C.windll.kernel32
HERE = os.path.dirname(os.path.abspath(__file__))

WM_USER, WM_COMMAND, WM_TIMER, WM_DESTROY = 0x0400, 0x0111, 0x0113, 0x0002
CALLBACK = WM_USER + 20
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP = 1, 2, 4
WM_LBUTTONUP, WM_RBUTTONUP = 0x0202, 0x0205
MF_STRING, MF_GRAYED, MF_SEPARATOR = 0, 1, 0x800
TPM_RIGHTBUTTON, TPM_RETURNCMD = 2, 0x100
ID_SETTINGS, ID_LOG, ID_HELP, ID_QUIT, ID_CAL = 1, 2, 3, 4, 5

LRESULT = C.c_ssize_t
PROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
u32.DefWindowProcW.argtypes = [W.HWND, W.UINT, W.WPARAM, W.LPARAM]; u32.DefWindowProcW.restype = LRESULT
u32.CreateWindowExW.restype = W.HWND
u32.CreateWindowExW.argtypes = [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int, W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]
u32.LoadImageW.restype = W.HANDLE
u32.LoadImageW.argtypes = [W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT]
u32.CreatePopupMenu.restype = W.HMENU
u32.AppendMenuW.argtypes = [W.HMENU, W.UINT, C.c_size_t, W.LPCWSTR]
u32.TrackPopupMenu.argtypes = [W.HMENU, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, C.c_void_p]
u32.SetTimer.argtypes = [W.HWND, C.c_size_t, W.UINT, C.c_void_p]


class NOTIFYICONDATA(C.Structure):
    _fields_ = [('cbSize', W.DWORD), ('hWnd', W.HWND), ('uID', W.UINT), ('uFlags', W.UINT), ('uCallbackMessage', W.UINT),
                ('hIcon', W.HICON), ('szTip', W.WCHAR * 128), ('dwState', W.DWORD), ('dwStateMask', W.DWORD),
                ('szInfo', W.WCHAR * 256), ('uVersion', W.UINT), ('szInfoTitle', W.WCHAR * 64), ('dwInfoFlags', W.DWORD),
                ('guidItem', C.c_byte * 16), ('hBalloonIcon', W.HICON)]


class WNDCLASS(C.Structure):
    _fields_ = [('style', W.UINT), ('proc', PROC), ('a', C.c_int), ('b', C.c_int), ('inst', W.HINSTANCE), ('icon', W.HICON),
                ('cur', W.HANDLE), ('bg', W.HBRUSH), ('menu', W.LPCWSTR), ('name', W.LPCWSTR)]


def run(status, version, data_dir, log_file, quit, es=True, calendar=None):
    """status() -> text such as 'Tablet conectada por cable'. Blocks: run it in its own thread."""
    T = (lambda e, n: e if es else n)
    icon = u32.LoadImageW(None, os.path.join(HERE, 'sidedesk.ico'), 1, 0, 0, 0x10 | 0x40)   # from file, default size
    taskbar_created = u32.RegisterWindowMessageW('TaskbarCreated')
    nid = NOTIFYICONDATA(); nid.cbSize = C.sizeof(NOTIFYICONDATA); nid.uID = 1
    nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP; nid.uCallbackMessage = CALLBACK; nid.hIcon = icon

    def tip():
        nid.szTip = ('Sidedesk · ' + status())[:127]

    def menu(h):
        m = u32.CreatePopupMenu()
        u32.AppendMenuW(m, MF_STRING | MF_GRAYED, 0, 'Sidedesk ' + version)
        u32.AppendMenuW(m, MF_STRING | MF_GRAYED, 0, status())
        u32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        if calendar:
            u32.AppendMenuW(m, MF_STRING, ID_CAL, T('Conectar el calendario…', 'Connect the calendar…'))
        u32.AppendMenuW(m, MF_STRING, ID_SETTINGS, T('Abrir la carpeta de ajustes', 'Open the settings folder'))
        u32.AppendMenuW(m, MF_STRING, ID_LOG, T('Ver el registro', 'Show the log'))
        u32.AppendMenuW(m, MF_STRING, ID_HELP, T('Ayuda (GitHub)', 'Help (GitHub)'))
        u32.AppendMenuW(m, MF_SEPARATOR, 0, None)
        u32.AppendMenuW(m, MF_STRING, ID_QUIT, T('Cerrar Sidedesk', 'Quit Sidedesk'))
        pt = W.POINT(); u32.GetCursorPos(C.byref(pt)); u32.SetForegroundWindow(h)
        cmd = u32.TrackPopupMenu(m, TPM_RIGHTBUTTON | TPM_RETURNCMD, pt.x, pt.y, 0, h, None)
        u32.DestroyMenu(m)
        if cmd == ID_CAL:
            calendar()
        elif cmd == ID_SETTINGS:
            os.startfile(data_dir)
        elif cmd == ID_LOG:
            os.startfile(log_file)
        elif cmd == ID_HELP:
            os.startfile('https://github.com/foxandres/Sidedesk#readme')
        elif cmd == ID_QUIT:
            sh32.Shell_NotifyIconW(NIM_DELETE, C.byref(nid))
            quit()

    def wp(h, m, w, l):
        if m == CALLBACK and l in (WM_LBUTTONUP, WM_RBUTTONUP):
            menu(h); return 0
        if m == WM_TIMER:
            tip(); sh32.Shell_NotifyIconW(NIM_MODIFY, C.byref(nid)); return 0
        if m == taskbar_created:           # Explorer restarted: put the icon back
            sh32.Shell_NotifyIconW(NIM_ADD, C.byref(nid)); return 0
        return u32.DefWindowProcW(h, m, w, l)

    run.wp = f = PROC(wp)                  # keep a reference
    u32.RegisterClassW(C.byref(WNDCLASS(proc=f, name='SidedeskTray')))
    h = u32.CreateWindowExW(0, 'SidedeskTray', 'Sidedesk', 0, 0, 0, 0, 0, None, None, None, None)
    if not h:
        return
    nid.hWnd = h; tip()
    sh32.Shell_NotifyIconW(NIM_ADD, C.byref(nid))
    u32.SetTimer(h, 1, 10000, None)
    msg = W.MSG()
    while u32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
        u32.TranslateMessage(C.byref(msg)); u32.DispatchMessageW(C.byref(msg))
