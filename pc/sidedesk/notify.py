"""Passes the PC's notifications (Windows and Claude) on to the tablet, which vibrates.

Windows keeps every notification in a small database. We look at it every two seconds,
but only open it when its files have changed, so it costs nothing while nothing happens.
"""
import html, os, re, sqlite3, time

from config import S, log

DB = os.path.expandvars(r'%LOCALAPPDATA%\Microsoft\Windows\Notifications\wpndatabase.db')
TEXT = re.compile(rb'<text[^>]*>(.*?)</text>', re.S)
QUERY = ("select n.Id, h.PrimaryId, n.Payload from Notification n join NotificationHandler h on h.RecordId = n.HandlerId "
         "where n.Type = 'toast' and n.Id > ? order by n.Id")


NICE = {'immersivecontrolpanel': 'Configuración de Windows', 'securityandmaintenance': 'Seguridad de Windows',
        'shellexperiencehost': 'Windows', 'powershell': 'PowerShell', 'explorer': 'Explorador'}


def app_name(aumid):
    """A readable name for the app that sent the notification."""
    raw = _raw_name(aumid)
    return NICE.get(raw.lower(), raw)


def _raw_name(aumid):
    """'Claude_xxx!Claude' -> 'Claude', 'com.squirrel.Discord.Discord' -> 'Discord', 'C:\\...\\app.exe' -> 'app'."""
    a = aumid.rsplit('\\', 1)[-1]
    pkg, _, entry = a.partition('!')
    if entry and entry.lower() != 'app':
        a = entry
    else:
        a = pkg.split('_')[0]
    if a.lower().endswith('.exe'):
        a = a[:-4]
    return (a.rsplit('.', 1)[-1] or a)[:40]


def is_claude(aumid):
    return aumid.lower().startswith(('claude_', 'anthropic'))


def stamp():
    t = 0
    for f in (DB, DB + '-wal'):
        try:
            t += os.stat(f).st_mtime_ns
        except OSError:
            pass
    return t


def run(ch):
    if not os.path.exists(DB):
        return
    last = None
    seen = 0
    while True:
        time.sleep(2)
        st = stamp()
        if st == seen:
            continue
        seen = st
        try:
            db = sqlite3.connect('file:' + DB + '?mode=ro', uri=True, timeout=1)
            try:
                if last is None:      # start from now: do not replay old ones
                    last = db.execute("select coalesce(max(Id), 0) from Notification").fetchone()[0]
                    continue
                rows = db.execute(QUERY, (last,)).fetchall()
            finally:
                db.close()
        except sqlite3.Error as e:
            log.info('notifications: %s', e)
            continue
        for nid, aumid, payload in rows:
            last = max(last, nid)
            handle(ch, aumid, payload or b'')


def handle(ch, aumid, payload):
    cfg = S['notifications']
    name = app_name(aumid)
    claude = is_claude(aumid)
    if not claude and name not in cfg['apps']:      # remember it, so it can be switched off in Settings
        cfg['apps'][name] = True
        S.save()
    if not cfg.get('enabled', True):
        return
    if claude and not cfg.get('claude', True):
        return
    if not claude and not cfg['apps'].get(name, True):
        return
    texts = [html.unescape(re.sub(r'<[^>]+>', '', t.decode('utf-8', 'replace'))).strip() for t in TEXT.findall(payload)]
    texts = [t for t in texts if t]
    if not texts or not ch.connected():
        return
    ch.send(notify={'app': name, 'title': texts[0][:120], 'body': ' '.join(texts[1:])[:240],
                    'vibrate': bool(cfg.get('vibrate', True))})
