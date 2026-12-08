"""Shows the pairing code on the PC. Started by the server; closed by it once the tablet is paired, or after 3 minutes."""
import sys, tkinter as tk

code, name = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'Tablet')
w = tk.Tk()
w.title('Sidedesk')
w.configure(bg='#0f1115', padx=36, pady=28)
w.resizable(False, False)
w.attributes('-topmost', True)
tk.Label(w, text=f'«{name}» quiere conectarse a este PC\n“{name}” wants to connect to this PC', font=('Segoe UI', 12),
         fg='#c9ced8', bg='#0f1115', justify='center').pack()
tk.Label(w, text=f'{code[:3]} {code[3:]}', font=('Segoe UI Semibold', 44), fg='#ffffff', bg='#0f1115').pack(pady=(14, 6))
tk.Label(w, text='Escribe este código en la tablet · Type this code on the tablet', font=('Segoe UI', 10),
         fg='#8a93a3', bg='#0f1115').pack()
tk.Button(w, text='Cancelar / Cancel', command=w.destroy, font=('Segoe UI', 10), relief='flat', bg='#1d2230',
          fg='#c9ced8', activebackground='#2a3142', padx=14, pady=4).pack(pady=(18, 0))
w.update_idletasks()
w.geometry(f'+{(w.winfo_screenwidth() - w.winfo_width()) // 2}+{(w.winfo_screenheight() - w.winfo_height()) // 3}')
w.after(180_000, w.destroy)
w.lift()
w.focus_force()
w.mainloop()
