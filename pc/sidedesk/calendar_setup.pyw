"""Ventana para conectar Apple Calendar. Lo que escribes va directo al Administrador de credenciales de Windows."""
import datetime, threading, tkinter as tk, urllib.error, urllib.request, webbrowser
import calendario as cal
v = tk.Tk(); v.title('Conectar Apple Calendar'); v.configure(padx=28, pady=24); v.resizable(False, False); F = ('Segoe UI', 11)
def txt(t, **k): l = tk.Label(v, text=t, font=F, justify='left', wraplength=430, **k); l.pack(anchor='w', pady=(0, 8)); return l
txt('1. Crea una clave solo para Sidedesk en la web de Apple: Inicio de sesión y seguridad, Contraseñas de apps. No uses tu contraseña normal.')
tk.Button(v, text='Abrir la web de Apple', font=F, command=lambda: webbrowser.open('https://account.apple.com/account/manage')).pack(anchor='w', pady=(0, 18))
txt('2. Tu cuenta de Apple (el correo)'); u = tk.Entry(v, font=F, width=44); u.pack(anchor='w', pady=(0, 14))
txt('3. La clave que te ha dado Apple (xxxx-xxxx-xxxx-xxxx)'); p = tk.Entry(v, font=F, width=44, show='•'); p.pack(anchor='w', pady=(0, 14))
est = txt('')
def prueba(us, cl):
    try:
        a = cal.Apple(us, cl); n = len(a.calendarios()); h = len(a.dias(datetime.date.today())[0]); cal.guarda(us, cl)
        try: urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8770/api/calendar-changed', method='POST', data=b''), timeout=5)
        except OSError: pass
        m = f'Conectado: {n} calendarios y {h} eventos hoy. Ya puedes cerrar esta ventana.'
    except urllib.error.HTTPError as e: m = 'Apple no acepta esos datos. Revisa el correo y que sea la clave de app.' if e.code in (401, 403) else f'Apple ha respondido con un error ({e.code}). Prueba otra vez.'
    except Exception as e: m = f'No se ha podido conectar: {type(e).__name__}. Prueba otra vez.'
    v.after(0, lambda: (est.config(text=m), b.config(state='normal')))
def va(*_):
    us, cl = u.get().strip(), p.get().strip()
    if not us or not cl: est.config(text='Faltan datos.'); return
    b.config(state='disabled'); est.config(text='Probando…'); threading.Thread(target=prueba, args=(us, cl), daemon=True).start()
b = tk.Button(v, text='Conectar', font=F, command=va); b.pack(anchor='e'); v.bind('<Return>', va); u.focus(); v.mainloop()
