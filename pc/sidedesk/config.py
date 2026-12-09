"""Where Sidedesk keeps its things, and the user's settings. Nothing personal lives in the code: it all goes here."""
import json, logging, logging.handlers, os, threading

APP = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'Sidedesk')       # settings, paired tablets
LOGS = os.path.join(os.environ.get('LOCALAPPDATA') or DATA, 'Sidedesk')                     # logs and temporary state
os.makedirs(DATA, exist_ok=True)
os.makedirs(LOGS, exist_ok=True)

PORT = int(os.environ.get('SIDEDESK_PORT', 8770))                     # panel and data (HTTP + WebSocket)
DISCOVERY_PORT = int(os.environ.get('SIDEDESK_DISCOVERY_PORT', 8771))  # UDP: the tablet asks "is there a Sidedesk here?"

DEFAULTS = {
    'language': 'es',
    'cpu_temp_limit': 85, 'gpu_temp_limit': 85,
    'auto_game_tab': True,
    'not_games': ['brave.exe', 'chrome.exe', 'msedge.exe', 'firefox.exe', 'opera.exe', 'claude.exe', 'explorer.exe', 'dwm.exe',
                  'zoom.exe', 'teams.exe', 'ms-teams.exe', 'discord.exe', 'steam.exe', 'steamwebhelper.exe', 'code.exe',
                  'spotify.exe', 'vlc.exe', 'obs64.exe', 'radeonsoftware.exe', 'windowsterminal.exe', 'eadesktop.exe',
                  'epicgameslauncher.exe', 'lghub.exe', 'applicationframehost.exe', 'searchapp.exe', 'searchhost.exe',
                  'shellexperiencehost.exe', 'startmenuexperiencehost.exe', 'lockapp.exe', 'taskmgr.exe'],
    'weather': None,             # {'lat', 'lon', 'name'}; None = no weather until the user picks a place
    'disk_types': None,          # remembered after the first look: {'0': 'HDD', '1': 'SSD'}
    'cpu_fan': None,             # name of the motherboard fan that cools the CPU (from the sensor), e.g. 'Fan #1'
    'cpu_fan_max_rpm': None,     # learnt: highest speed seen, to show the fan in %
    'notifications': {'enabled': True, 'vibrate': True, 'claude': True, 'apps': {}},   # apps: {'Discord': True, ...}
    'flights_on': True,          # Flights tab (an extra: it has nothing to do with the PC, so it can be turned off)
    'flights_always': True,      # show the tab even with no flight close
    'followed_flights': [],      # flights of other people the user follows: [{'n': 'TK1860', 't': added (epoch), 'dia': 'YYYY-MM-DD'?, 'nombre': '...'?}]
}

log = logging.getLogger('sidedesk')
log.setLevel(logging.INFO)
_h = logging.handlers.RotatingFileHandler(os.path.join(LOGS, 'sidedesk.log'), maxBytes=300_000, backupCount=1, encoding='utf-8')
_h.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
log.addHandler(_h)


class Settings(dict):
    """config.json in DATA. Saved atomically on every change."""
    FILE = os.path.join(DATA, 'config.json')

    def __init__(self):
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        self.lock = threading.Lock()
        try:
            with open(self.FILE, encoding='utf-8') as f:
                for k, v in json.load(f).items():
                    if isinstance(v, dict) and isinstance(self.get(k), dict):
                        self[k].update(v)
                    else:
                        self[k] = v
        except FileNotFoundError:
            self.save()
        except ValueError as e:
            log.info('config.json unreadable, using defaults: %s', e)

    def save(self):
        with self.lock:
            tmp = self.FILE + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self, f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.FILE)

    def set(self, **kv):
        self.update(kv)
        self.save()


S = Settings()
