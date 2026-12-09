"""How the PC and the tablet find and trust each other, and the channel the PC uses to give the tablet orders.

- Discovery: the app broadcasts "SIDEDESK?" on UDP 8771 and every PC running Sidedesk answers with its name and port.
- Pairing: the app asks to pair; the PC shows a 6-digit code on its screen; typing it on the tablet gives the app a
  token (a long random secret). Every later request carries it. Only a hash of the token is stored on the PC.
- Orders: the app keeps one request open (/api/device/wait). When the PC has something for it (turn the screen off,
  vibrate, change the charge limit...) the request returns at once with it. That also tells both sides the other is alive.
- Cable: if adb is installed and the tablet has USB debugging on, the PC maps the tablet's port 8770 to its own
  (adb reverse). The app then reaches the PC at 127.0.0.1 through the cable, which keeps working if the Wi-Fi fails.
"""
import hashlib, json, os, re, secrets, shutil, socket, subprocess, sys, threading, time

from config import DATA, DISCOVERY_PORT, PORT, log

HIDDEN = 0x08000000
DEVICES_FILE = os.path.join(DATA, 'devices.json')
VERSION = '0.2.3'


def _h(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Devices:
    """Paired tablets: {hash(token): {'name', 'added'}}."""

    def __init__(self):
        self.lock = threading.Lock()
        self.d, self.mtime = {}, None
        self.told = set()          # unknown tokens already reported in the log
        self._load()
        self.pending = {}          # pairing id -> {'code', 'name', 'until', 'tries', 'window'}

    def _load(self):
        """(Re)reads the file if it changed (e.g. a tablet was removed by hand)."""
        try:
            m = os.path.getmtime(DEVICES_FILE)
            if m != self.mtime:
                with open(DEVICES_FILE, encoding='utf-8') as f:
                    self.d = json.load(f)
                self.mtime = m
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            log.info('paired tablets: cannot read %s: %s', DEVICES_FILE, e)

    def _save(self):
        tmp = DEVICES_FILE + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, DEVICES_FILE)
        self.mtime = os.path.getmtime(DEVICES_FILE)

    def known(self, token):
        if not token:
            return False
        if _h(token) not in self.d:
            self._load()
        return _h(token) in self.d

    def name(self, token):
        return (self.d.get(_h(token or '')) or {}).get('name', '')

    def start(self, name):
        """A tablet wants to pair: show a code on the PC. Returns the pairing id."""
        name = re.sub(r'[^\w .\-]', '', str(name))[:40] or 'Tablet'
        with self.lock:
            for k in [k for k, v in self.pending.items() if v['until'] < time.time()]:
                self._close(k)
            if len(self.pending) >= 3:
                return None
            pid, code = secrets.token_urlsafe(12), f'{secrets.randbelow(10 ** 6):06d}'
            self.pending[pid] = {'code': code, 'name': name, 'until': time.time() + 180, 'tries': 0, 'window': None}
        self.pending[pid]['window'] = _show_code(code, name)
        log.info('pairing requested by %s', name)
        return pid

    def finish(self, pid, code):
        """Returns the new token, or None (wrong code; after 5 tries the request is cancelled)."""
        with self.lock:
            p = self.pending.get(pid)
            if not p or p['until'] < time.time():
                return None
            if not secrets.compare_digest(p['code'], str(code).strip()):
                p['tries'] += 1
                if p['tries'] >= 5:
                    self._close(pid)
                return None
            token = secrets.token_urlsafe(32)
            self.d[_h(token)] = {'name': p['name'], 'added': time.strftime('%Y-%m-%d %H:%M')}
            self._save()
            self._close(pid)
        log.info('tablet paired: %s', p['name'])
        return token

    def unknown(self, token):
        """A tablet came with a token this PC does not know: say so in the log once (it will be asked for the code)."""
        h = _h(token)
        if h not in self.told:
            self.told.add(h)
            log.info('a tablet came with a pairing this PC does not know (paired tablets here: %d, in %s): it must pair again',
                     len(self.d), DEVICES_FILE)

    def forget(self, token):
        with self.lock:
            if self.d.pop(_h(token), None):
                self._save()

    def _close(self, pid):
        p = self.pending.pop(pid, None)
        if p and p['window']:
            try:
                p['window'].kill()
            except OSError:
                pass


def _show_code(code, name):
    """Small always-on-top window with the code (separate process, so the server never blocks on it)."""
    w = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pair_window.pyw')
    exe = sys.executable.replace('python.exe', 'pythonw.exe')
    try:
        return subprocess.Popen([exe, w, code, name], creationflags=HIDDEN)
    except OSError as e:
        log.info('pair window: %s', e)
        return None


class Channel:
    """Orders for the tablet and what the tablet tells about itself."""

    def __init__(self):
        self.cv = threading.Condition()
        self.seq = 0
        self.orders = []           # [(seq, order)]
        self.seen = 0.0            # last time the tablet asked for orders (monotonic)
        self.status = {}           # battery, charging, via (wifi/usb), root features...

    def send(self, **order):
        with self.cv:
            self.seq += 1
            self.orders.append((self.seq, order))
            self.orders = self.orders[-30:]
            self.cv.notify_all()
        return self.seq

    def wait(self, after, timeout=20):
        """Orders newer than `after`, waiting up to `timeout` s for one."""
        self.seen = time.monotonic()
        end = time.monotonic() + timeout
        with self.cv:
            if after > self.seq:           # the PC restarted: start again from now
                after = self.seq
            self.picked = max(self.picked, after)
            while self.seq <= after and time.monotonic() < end:
                self.cv.wait(end - time.monotonic())
            self.seen = time.monotonic()
            return self.seq, [o for s, o in self.orders if s > after]

    def delivered(self, seq, within=3.0):
        """Waits until the tablet has picked up order `seq` (it asks again right after), or gives up."""
        end = time.monotonic() + within
        while time.monotonic() < end:
            if self.picked >= seq:
                return True
            time.sleep(0.05)
        return False

    picked = 0                     # newest order the tablet has confirmed (it sends it back with its next wait)

    def connected(self):
        return time.monotonic() - self.seen < 30


def discovery(stop=None):
    """Answers the app's broadcast so it can list the PCs on the network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('', DISCOVERY_PORT))
    me = json.dumps({'app': 'sidedesk', 'name': socket.gethostname(), 'port': PORT, 'version': VERSION}).encode()
    while not (stop and stop.is_set()):
        try:
            data, addr = s.recvfrom(256)
            if data.strip() == b'SIDEDESK?':
                s.sendto(me, addr)
        except OSError:
            time.sleep(1)


# ---------------------------------------------------------------- cable (optional, needs adb and USB debugging)
def find_adb():
    """adb from the settings folder, next to the app, or on PATH."""
    for p in (os.path.join(DATA, 'platform-tools', 'adb.exe'),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'platform-tools', 'adb.exe')):
        if os.path.exists(p):
            return os.path.abspath(p)
    return shutil.which('adb')


def adb_devices():
    """{serial: state}, asking the adb server directly (no process each time)."""
    try:
        with socket.create_connection(('127.0.0.1', 5037), 2) as c:
            c.settimeout(3)
            c.sendall(b'000chost:devices')
            b = b''
            while x := c.recv(4096):
                b += x
        return dict(re.findall(r'^(\S+)\t(\S+)\s*$', b[8:].decode(), re.M)) if b[:4] == b'OKAY' else {}
    except OSError:
        return None


class Cable:
    """Keeps 'adb reverse tcp:8770' on every tablet plugged in with USB debugging. Does nothing without adb."""

    def __init__(self):
        self.adb = find_adb()
        self.usb = []              # serials plugged in and authorised

    def run(self):
        if not self.adb:
            log.info('cable: adb not found, Wi-Fi only')
            return
        done = {}
        while True:
            try:
                ds = adb_devices()
                if ds is None:
                    subprocess.run([self.adb, 'start-server'], capture_output=True, timeout=20, creationflags=HIDDEN)
                    ds = adb_devices() or {}
                self.usb = [s for s, st in ds.items() if st == 'device' and ':' not in s]
                for s in self.usb:
                    if time.monotonic() - done.get(s, 0) > 30:
                        out = subprocess.run([self.adb, '-s', s, 'reverse', '--list'], capture_output=True, text=True,
                                             timeout=10, creationflags=HIDDEN).stdout
                        if f'tcp:{PORT} ' not in out:
                            subprocess.run([self.adb, '-s', s, 'reverse', f'tcp:{PORT}', f'tcp:{PORT}'],
                                           capture_output=True, timeout=10, creationflags=HIDDEN)
                            log.info('cable: %s connected through USB', s)
                        done[s] = time.monotonic()
                for s in list(done):
                    if s not in self.usb:
                        del done[s]
            except Exception as e:
                log.info('cable: %s', e)
            time.sleep(5)

    def wake(self):
        """Turns the tablet screen on and opens Sidedesk, through the cable (the app then looks for the PC again)."""
        self.shell('input keyevent 224')
        self.shell('am start -n app.sidedesk/.MainActivity')

    def shell(self, cmd):
        """Last-resort order through the cable (used at shutdown if the tablet is not listening)."""
        for s in self.usb:
            try:
                subprocess.run([self.adb, '-s', s, 'shell', cmd], capture_output=True, timeout=5, creationflags=HIDDEN)
            except Exception:
                pass
