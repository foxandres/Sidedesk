"""Makes sure Sidedesk runs as a normal Windows program, not inside another app's container.

Some Windows apps (the Claude desktop app, for one) are "packaged" apps. Whatever they start, a terminal included, runs
inside their container: its %APPDATA% and %LOCALAPPDATA% are a private copy, and Windows closes it when that app updates.
A Sidedesk started from there would keep its settings and paired tablets apart from the Sidedesk that starts with
Windows (so the tablet would be told "I do not know you" and unpair) and would close by itself out of the blue.

So, at start-up, before touching any setting: if we are inside a container, start again outside it and leave.
"""
import glob, os, subprocess, sys, time

FLAG = '--outside'                  # set on the copy started from here, so it never loops


def contained():
    """True if our AppData writes end up in a packaged app's private copy instead of the real folder."""
    local = os.environ.get('LOCALAPPDATA')
    if not local:
        return False
    d = os.path.join(local, 'Sidedesk')
    mark = f'.where-{os.getpid()}-{time.monotonic_ns()}'
    try:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, mark), 'w'):
            pass
    except OSError:
        return False
    try:
        return bool(glob.glob(os.path.join(local, 'Packages', '*', 'LocalCache', 'Local', 'Sidedesk', mark)))
    finally:
        try:
            os.remove(os.path.join(d, mark))
        except OSError:
            pass


def relaunch():
    """Starts this same Sidedesk through WMI: Windows creates it as a fresh process, outside any container."""
    exe = sys.executable.replace('python.exe', 'pythonw.exe')
    args = [a for a in sys.argv[1:] if a not in ('--boot', FLAG) and not a.startswith('--env=')] + [FLAG]
    # a process started through WMI gets a fresh environment: carry over Sidedesk's own variables (other ports...)
    args += [f'--env={k}={v}' for k, v in os.environ.items() if k.upper().startswith('SIDEDESK_')]
    cmd = subprocess.list2cmdline([exe, '-m', 'sidedesk'] + args)
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # the pc folder
    ps = ("$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{CommandLine=$env:SD_CMD; CurrentDirectory=$env:SD_DIR};"
          "exit $r.ReturnValue")
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, timeout=30,
                           creationflags=0x08000000, env=dict(os.environ, SD_CMD=cmd, SD_DIR=here))
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def ensure():
    """Call first thing. Leaves the process if a copy outside the container was started."""
    for a in sys.argv[1:]:
        if a.startswith('--env='):
            k, _, v = a[6:].partition('=')
            os.environ[k] = v
    if FLAG in sys.argv or os.environ.get('SIDEDESK_STAY'):
        return None
    if contained() and relaunch():
        sys.exit(0)
