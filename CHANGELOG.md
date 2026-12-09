# Changelog

## 0.2.2 — fixes / arreglos

- If the PC no longer knows the tablet (its list of paired tablets was lost), the app now asks for the code again instead of showing "Looking for your PC…" for ever. / Si el PC ya no conoce la tablet (se perdió su lista de tablets emparejadas), la app vuelve a pedir el código en vez de quedarse en "Buscando tu PC…" para siempre.
- The tablet no longer gets stuck "Looking for your PC…" after a night with the PC off: the app asks once to be left out of Android's battery saving, starts its connection again if the tablet killed it, and if the tablet is plugged in with USB debugging the PC wakes it and opens the app through the cable when it does not answer. / La tablet ya no se queda en "Buscando tu PC…" tras una noche con el PC apagado: la app pide una vez que Android no la duerma para ahorrar batería, vuelve a arrancar la conexión si la tablet la cerró, y si está enchufada con depuración USB el PC la despierta y abre la app por el cable cuando no responde.
- The PC's log says when a tablet comes with a pairing it no longer knows. / El registro del PC avisa cuando llega una tablet con un emparejamiento que ya no conoce.
- *Forget* (paired PC) and *Disconnect* (calendar) in the tablet's Settings did nothing: the confirmation was never shown. / *Olvidar* (PC emparejado) y *Desconectar* (calendario) en los Ajustes de la tablet no hacían nada: no salía la confirmación.

## 0.2.1 — weather city / ciudad del tiempo

- Choose the weather city in the tablet's Settings (search by name). The Flights tab uses the same city as home. / Elegir la ciudad del tiempo en los Ajustes de la tablet (buscando por nombre). La pestaña Vuelos usa esa misma ciudad como casa.

## 0.2.0 — calendar for everybody / calendario para todos

- Google Calendar, besides Apple iCloud (or both at once), through the calendar's secret iCal address. Repeating events, exceptions and moved events are worked out on the PC.
- Google Calendar, además de Apple iCloud (o los dos a la vez), con la dirección secreta iCal del calendario.
- Connect or disconnect the calendar from the tablet's Settings, from the icon next to the Windows clock, or by tapping *Connect on the PC* on the panel. The password is still typed only on the PC.
- Conectar o desconectar el calendario desde los Ajustes de la tablet, desde el icono junto al reloj o tocando *Conectar en el PC* en el panel.
- Flights: no more made-up flights or routes. Gates, terminals, seats and times are no longer read as flight numbers; a route that does not match the calendar or the plane's position is not shown; a plane waiting to take off is never "landed". Follow a flight with the ticket number (IB3166), the plane's (IBE3166) or pasted text.
- Vuelos: ya no se inventa vuelos ni rutas. Puertas, terminales, asientos y horas ya no se leen como vuelos; una ruta que no cuadra con el calendario o con la posición del avión no se muestra; un avión esperando para despegar nunca sale como "aterrizado". Se puede seguir un vuelo con el número del billete, el del avión o pegando un texto.
- Follow a flight with a day and a name: only that day's flight is followed, and it goes away by itself once it lands. / Seguir un vuelo con día y nombre: solo se sigue el de ese día y desaparece solo al aterrizar.
- The app is kept built in the repository: `apk/sidedesk.apk`. / La app compilada está en el repositorio: `apk/sidedesk.apk`.

## 0.1.0 — first public version / primera versión pública

- Panel: clock, weather, today's calendar (Apple iCloud), music, volume, microphone, shortcuts.
- Game tab: CPU/GPU load and temperature, fans, video memory, FPS; opens by itself when a game starts.
- PC tab: what is using the PC, with buttons to close it.
- Touchpad and keyboard from the tablet.
- Flights tab: flights from the calendar and flights you follow, live position, when to leave for the airport.
- Windows and Claude notifications on the tablet with vibration, chosen per app.
- Tablet screen turns off with the PC. Charge limit 80 % / 70 % with root.
- Wi‑Fi with code pairing, USB cable as an option. Icon next to the Windows clock.
