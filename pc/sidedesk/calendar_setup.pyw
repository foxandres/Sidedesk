"""Ventana para conectar el calendario: Apple iCloud o Google Calendar. Lo que escribes va directo al Administrador de credenciales de Windows.
Se abre desde el icono junto al reloj, desde los Ajustes de la tablet o a mano:  pythonw calendar_setup.pyw [es|en] [apple|google]"""
import ctypes, datetime, locale, sys, threading, tkinter as tk, urllib.error, urllib.request, webbrowser
import calendario as cal
try: LANG = sys.argv[1][:2] if len(sys.argv) > 1 and sys.argv[1] else locale.windows_locale[ctypes.windll.kernel32.GetUserDefaultUILanguage()][:2]
except Exception: LANG = 'es'
ES = LANG != 'en'
T = (lambda e, n: e if ES else n)
F = ('Segoe UI', 11); GRIS = '#666'
v = tk.Tk(); v.title(T('Conectar el calendario', 'Connect the calendar')); v.configure(padx=28, pady=24); v.resizable(False, False)
v.attributes('-topmost', True); v.after(800, lambda: v.attributes('-topmost', False))      # opened from the tablet: show it in front
def aviso():
    try: urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8770/api/calendar-changed', method='POST', data=b''), timeout=5)
    except OSError: pass
def lee(n):
    try: return cal.credencial(n)
    except Exception: return None

cual = tk.StringVar(value=sys.argv[2] if len(sys.argv) > 2 and sys.argv[2] in ('apple', 'google') else 'apple')
arriba = tk.Frame(v); arriba.pack(anchor='w', pady=(0, 16))
tk.Label(arriba, text=T('¿Qué calendario usas?', 'Which calendar do you use?'), font=F).pack(anchor='w')
for k, n in (('apple', 'Apple iCloud'), ('google', 'Google Calendar')):
    tk.Radiobutton(arriba, text=n, value=k, variable=cual, font=F, command=lambda: muestra()).pack(side='left', padx=(0, 18), pady=(6, 0))
caja = tk.Frame(v); caja.pack(anchor='w', fill='x')
est = tk.Label(v, text='', font=F, justify='left', wraplength=460); est.pack(anchor='w', pady=(10, 0))

def muestra():
    for w in caja.winfo_children(): w.destroy()
    est.config(text='')
    (apple if cual.get() == 'apple' else google)()

def txt(t, **k): l = tk.Label(caja, text=t, font=F, justify='left', wraplength=460, **k); l.pack(anchor='w', pady=(0, 8)); return l
def conectado(texto, quien):
    fila = tk.Frame(caja); fila.pack(anchor='w', fill='x', pady=(0, 16))
    tk.Label(fila, text=texto, font=F, justify='left', wraplength=320).pack(side='left')
    def olvida(): cal.borra(quien); aviso(); fila.destroy(); est.config(text=T('Calendario desconectado.', 'Calendar disconnected.'))
    tk.Button(fila, text=T('Desconectar', 'Disconnect'), font=F, command=olvida).pack(side='right')
def boton(leer, prueba, enter=True):
    """leer() runs here (tkinter is not thread safe); prueba(datos) talks to the internet in another thread."""
    b = tk.Button(caja, text=T('Conectar', 'Connect'), font=F)
    def va(*_):
        datos = leer(); b.config(state='disabled'); est.config(text=T('Probando…', 'Checking…'))
        def hilo():
            m = prueba(datos)
            v.after(0, lambda: (est.config(text=m), b.winfo_exists() and b.config(state='normal')))
        threading.Thread(target=hilo, daemon=True).start()
    b.config(command=va); b.pack(anchor='e')
    if enter: v.bind('<Return>', va)
    else: v.unbind('<Return>')

def apple():
    ya = lee(cal.NOMBRE)
    if ya: conectado(T('Conectado ahora con ', 'Connected now as ') + ya[0], 'apple')
    txt(T('1. Crea una clave solo para Sidedesk en la web de Apple: Inicio de sesión y seguridad, Contraseñas de apps. No uses tu contraseña normal.',
          '1. Make a password just for Sidedesk on Apple\'s website: Sign-In and Security, App-Specific Passwords. Do not use your normal password.'))
    tk.Button(caja, text=T('Abrir la web de Apple', 'Open Apple\'s website'), font=F, command=lambda: webbrowser.open('https://account.apple.com/account/manage')).pack(anchor='w', pady=(0, 18))
    txt(T('2. Tu cuenta de Apple (el correo)', '2. Your Apple Account (the email)')); u = tk.Entry(caja, font=F, width=46); u.pack(anchor='w', pady=(0, 14))
    txt(T('3. La clave que te ha dado Apple (xxxx-xxxx-xxxx-xxxx)', '3. The password Apple gave you (xxxx-xxxx-xxxx-xxxx)')); p = tk.Entry(caja, font=F, width=46, show='•'); p.pack(anchor='w', pady=(0, 14))
    txt(T('Sidedesk solo lee el calendario. La clave se guarda en el Administrador de credenciales de Windows y solo se envía a Apple.',
          'Sidedesk only reads the calendar. The password is kept in the Windows Credential Manager and only sent to Apple.'), fg=GRIS)
    def prueba(d):
        us, cl = d
        if not us or not cl: return T('Faltan datos.', 'Something is missing.')
        try:
            a = cal.Apple(us, cl); n = len(a.calendarios()); h = len(a.dias(datetime.date.today())[0]); cal.guarda(us, cl); aviso()
            return T(f'Conectado: {n} calendarios y {h} eventos hoy. Ya puedes cerrar esta ventana.', f'Connected: {n} calendars and {h} events today. You can close this window.')
        except urllib.error.HTTPError as e:
            return (T('Apple no acepta esos datos. Revisa el correo y que sea la clave de app.', 'Apple does not accept that. Check the email and that it is the app-specific password.') if e.code in (401, 403)
                    else T(f'Apple ha respondido con un error ({e.code}). Prueba otra vez.', f'Apple answered with an error ({e.code}). Try again.'))
        except Exception as e: return T(f'No se ha podido conectar: {type(e).__name__}. Prueba otra vez.', f'Could not connect: {type(e).__name__}. Try again.')
    boton(lambda: (u.get().strip(), p.get().strip()), prueba); u.focus_force()

def google():
    ya = lee(cal.GOOGLE)
    if ya:
        n = len(ya[1].split()); conectado(T(f'Conectado ahora: {n} calendario' + ('s' if n != 1 else ''), f'Connected now: {n} calendar' + ('s' if n != 1 else '')), 'google')
    txt(T('1. Abre Google Calendar en el ordenador: Configuración (la rueda) → en la izquierda, tu calendario → Integrar el calendario.',
          '1. Open Google Calendar on the computer: Settings (the gear) → on the left, your calendar → Integrate calendar.'))
    tk.Button(caja, text=T('Abrir Google Calendar', 'Open Google Calendar'), font=F, command=lambda: webbrowser.open('https://calendar.google.com/calendar/r/settings')).pack(anchor='w', pady=(0, 18))
    txt(T('2. Copia la «Dirección secreta en formato iCal» y pégala aquí. Para varios calendarios, una dirección por línea.',
          '2. Copy the "Secret address in iCal format" and paste it here. For several calendars, one address per line.'))
    t = tk.Text(caja, font=F, width=46, height=4, wrap='char'); t.pack(anchor='w', pady=(0, 14))
    if ya: t.insert('1.0', ya[1])
    txt(T('Esa dirección es como una contraseña: quien la tenga puede ver el calendario. Sidedesk solo la usa para leerlo, la guarda en el Administrador de credenciales de Windows y nunca la envía a la tablet. '
          'También sirve el enlace iCal de Outlook, Nextcloud u otros.',
          'That address works like a password: whoever has it can see the calendar. Sidedesk only uses it to read it, keeps it in the Windows Credential Manager and never sends it to the tablet. '
          'An iCal link from Outlook, Nextcloud and others works too.'), fg=GRIS)
    def prueba(urls):
        if not urls: return T('Falta la dirección.', 'The address is missing.')
        if len(urls) > 1200: return T('Son demasiadas direcciones.', 'Too many addresses.')
        if any(not x.startswith(('https://', 'webcal://')) for x in urls.split()): return T('La dirección debe empezar por https://', 'The address must start with https://')
        try:
            r = cal.Ics(urls); h = len(r.dias(datetime.date.today(), 1)[0]); cal.guarda('ical', '\n'.join(urls.split()), cal.GOOGLE); aviso()
            n = len(urls.split())
            return T(f'Conectado: {n} calendario{"s" if n != 1 else ""} y {h} eventos hoy. Ya puedes cerrar esta ventana.', f'Connected: {n} calendar{"s" if n != 1 else ""} and {h} events today. You can close this window.')
        except urllib.error.HTTPError as e:
            return (T('Google no reconoce esa dirección. Cópiala otra vez (si la restableciste, la vieja ya no vale).', 'Google does not know that address. Copy it again (if you reset it, the old one no longer works).') if e.code in (401, 403, 404)
                    else T(f'Ha respondido con un error ({e.code}). Prueba otra vez.', f'It answered with an error ({e.code}). Try again.'))
        except ValueError: return T('Eso no es un calendario iCal. Copia la «Dirección secreta en formato iCal».', 'That is not an iCal calendar. Copy the "Secret address in iCal format".')
        except Exception as e: return T(f'No se ha podido conectar: {type(e).__name__}. Prueba otra vez.', f'Could not connect: {type(e).__name__}. Try again.')
    boton(lambda: ' '.join(t.get('1.0', 'end').split()), prueba, enter=False); t.focus_force()

muestra(); v.mainloop()
