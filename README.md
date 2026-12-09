# Sidedesk

**Turn an old Android tablet into a practical side panel for your Windows PC.**
**Convierte una tablet Android vieja en un panel lateral práctico para tu PC con Windows.**

[![Latest release](https://img.shields.io/github/v/release/foxandres/Sidedesk?label=release)](https://github.com/foxandres/Sidedesk/releases/latest)
[![Android app](https://github.com/foxandres/Sidedesk/actions/workflows/android.yml/badge.svg)](https://github.com/foxandres/Sidedesk/actions/workflows/android.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Windows 10/11](https://img.shields.io/badge/PC-Windows%2010%2F11-0078D4)
![Android 8+](https://img.shields.io/badge/tablet-Android%208%2B-3DDC84)

[English](#english) · [Español](#español)

---

## English

Sidedesk shows what matters while you work or play, and turns the tablet into a touchpad for the PC.
It is deliberately simple: useful as it comes, few settings, and very light on the PC
(about 0.02 % CPU and 50 MB of memory while the panel is on screen).

### What it does

| | |
|---|---|
| **Panel** | Clock, weather, today's calendar (Apple iCloud or Google Calendar), the song that is playing with play/pause/next, volume, mute and microphone. |
| **Game tab** | CPU and GPU load and temperature, video memory, fans, FPS of the game in front. Opens by itself when a game starts. |
| **Processes** | What is using the PC, with a button to close or end it. |
| **Touchpad** | Move the mouse, click, scroll and type from the tablet. |
| **Shortcuts** | Browser, file explorer, screenshot, lock the PC, fans to 100 %. |
| **Alerts** | Windows notifications (and Claude's "finished / needs you") show on the tablet and make it vibrate. Choose which apps in Settings. |
| **Screen** | The tablet screen turns off when the PC locks or shuts down, and back on when you come back. |
| **Flights** | Flights in your calendar, and anybody else's flight you follow: take-off, where it is, landing time, when to leave for the airport (the tablet vibrates 15 min before) and when to leave to pick somebody up. It can be turned off in Settings. |
| **Charge limit** *(root)* | Stops charging at 80 % and resumes at 70 %, so a tablet that is always plugged in keeps its battery. |

Works **without root**. Root only adds the charge limit and a more reliable way to turn the screen off.

### What you need

- A Windows 10 or 11 PC.
- An Android tablet with Android 8 or newer.
- Both on the same Wi‑Fi, or joined by a USB cable.

### Install with an AI assistant (the easy way)

If you use an AI assistant that can work on your PC (for example Claude Code or Claude's desktop app), copy this text, paste it into the assistant and let it guide you. It does the PC part by itself and tells you what to tap on the tablet.

```text
Install Sidedesk (https://github.com/foxandres/Sidedesk) on this Windows PC and help me set up my Android tablet.
Follow the README of that repository. Explain every step in simple words, and ask me before
installing or downloading anything.

On the PC:
1. Check that Python 3.10 or newer is installed (py -3 --version). If it is not, tell me how to
   install it from python.org with "Add python.exe to PATH" ticked, and wait for me.
2. Download the repository as a ZIP from GitHub into Documents\Sidedesk and unzip it there.
3. Run pc\install.ps1 with PowerShell (powershell -ExecutionPolicy Bypass -File pc\install.ps1).
4. Check that Sidedesk is running: its icon should be next to the Windows clock.

On the tablet:
5. Tell me to download the app on the tablet from https://github.com/foxandres/Sidedesk/raw/main/apk/sidedesk.apk , install it and open it.
   If the tablet is plugged into the PC with USB debugging on and adb is available, you may
   install it with "adb install" instead, after asking me.
6. Tell me to tap my PC in the list and type the 6-digit code that the PC shows.
7. Then go through the tablet's Settings with me: the calendar (Apple or Google), turning the screen off with the PC, alerts,
   and the charge limit if the tablet has root.

Never type passwords for me. If something fails, read %LOCALAPPDATA%\Sidedesk\sidedesk.log
and tell me in simple words what is wrong.
```

If you prefer to do it by hand, follow the steps below.

### 1. On the PC

1. Install **Python 3.10 or newer** from [python.org](https://www.python.org/downloads/). In the installer, tick **Add python.exe to PATH**.
2. Download Sidedesk: the green **Code** button on this page → **Download ZIP**, and unzip it somewhere it can stay (for example `Documents\Sidedesk`).
3. Open the `pc` folder, right‑click **install.ps1** → **Run with PowerShell**.
4. If Windows asks whether Python may use private networks, choose **Allow**. The tablet connects through it.

Sidedesk now runs in the background and starts with Windows. It has no window: its **icon sits next to the Windows clock** (if you do not see it, click the small **^** arrow there). Right‑click it to open the settings folder, see the log, read this guide or close Sidedesk. Everything else is on the tablet.

### 2. On the tablet

1. On the tablet, download **[sidedesk.apk](https://github.com/foxandres/Sidedesk/raw/main/apk/sidedesk.apk)** (it is also in the `apk` folder of this repository) and open it. Android will ask to allow installing apps from that source: allow it.
2. Open **Sidedesk**. Your PC appears in the list: tap it.
3. The PC shows a **6‑digit code**. Type it on the tablet. Done: the panel appears.

Press and hold the clock on the panel to open the tablet's **Settings**.

### Wi‑Fi or cable?

- **Wi‑Fi** works on any tablet with nothing to prepare. If the PC's address changes, the app finds it again.
- **USB cable** (optional) is steadier and the touchpad responds faster. Turn on *Developer options → USB debugging* on the tablet and accept the prompt when you plug it in. The PC needs [adb](https://developer.android.com/tools/releases/platform-tools) (Sidedesk finds it by itself if it is installed). If you unplug the cable, it carries on over Wi‑Fi.

### Permissions the tablet asks for

- **Turn the screen off with the PC**: Settings → *Turn the screen off with the PC* → **Allow**. This Android permission only allows locking the screen. It cannot see or delete anything.
- **Root** *(optional)*: give Sidedesk root in your root app. In Magisk 31.1 or newer there is no pop‑up any more: open Magisk → **Superuser** tab → turn **Sidedesk** on. Older Magisk versions show a prompt the first time: accept it.
- **Start with the tablet**: on Android 10 or newer, apps cannot open themselves at start‑up. Choose Sidedesk as the home screen in Settings and the tablet starts straight into the panel.

### Optional extras on the PC

- **Calendar** (Apple iCloud, Google Calendar or both): on the tablet, Settings → *Calendar* → **Connect on the PC**; or right‑click the icon next to the Windows clock → *Connect the calendar*. A window opens on the PC, where you choose which one:
  - **Apple**: your Apple Account and an [app‑specific password](https://support.apple.com/102654) (never your normal password).
  - **Google**: in Google Calendar on a computer, *Settings → your calendar → Integrate calendar*, copy the **Secret address in iCal format** and paste it (one per line for several calendars). Any other iCal link (Outlook, Nextcloud…) works too. Google may take a few minutes to show changes in that address.

  Passwords and addresses are typed on the PC, never on the tablet, and stay in the Windows Credential Manager. Sidedesk only reads the calendar. *Disconnect* in the same place forgets them.
- **Weather**: set your town in `%APPDATA%\Sidedesk\config.json` (`"weather": {"lat": …, "lon": …, "name": "…"}`). A picker in Settings is coming.
- **CPU temperature on some motherboards** that Windows does not report: `pc\sensor\SensorCPU.cs` is a small helper based on [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) that needs administrator rights.
- **Flights**: they come from the calendar by themselves (events such as *Flight TK1860* or *TK1860 Madrid → Istanbul*). To follow somebody else's flight, type its number in *Follow a flight* on the Flights tab: the one on the ticket (*IB3166*) or the one the plane sends (*IBE3166*). You can add the day and a name (*Mum*): with a day, only that day's flight is followed, even if the number flies daily. Once it lands, it is no longer followed. If the route Sidedesk finds for a number does not match your calendar or where the plane really is, it says so and shows only what it is sure of. In the tablet's Settings you can turn the tab off (it is an extra, nothing to do with the PC) or show it only when a flight is close. The *when to leave* reminder uses the weather town as your home.
- **FPS** uses PresentMon. AMD's driver already includes it; otherwise put `PresentMon.exe` in a `tools` folder next to `pc`.

### Privacy and security

- Everything stays on your network. Sidedesk talks to no server, except Open‑Meteo for the weather and Apple or Google for your calendar if you turn them on, and, only while a flight is close, adsbdb.com and adsb.lol (they receive the flight number, nothing else).
- Only paired tablets can use the panel. Pairing needs the code shown on the PC's own screen. Each tablet gets its own key, and the PC keeps only a fingerprint of it.
- To remove a tablet, use *Forget* in the tablet's Settings.

### Files

- Settings: `%APPDATA%\Sidedesk\config.json`
- Log: `%LOCALAPPDATA%\Sidedesk\sidedesk.log`
- Uninstall: `pc\install.ps1 -Remove`, then delete the folder. On the tablet, uninstall the app as usual.

### For developers

```
pc/          Windows side, Python with no required packages (winrt only for media)
  sidedesk/  the server: panel, pairing, device channel, sensors, alerts
android/     the app: one WebView plus a background service, plain Java, no libraries
  build_apk.py   builds the APK with only the Android SDK tools, no Gradle
```

Build the app: `python android/build_apk.py --sdk <path to the Android SDK>` (JDK 11 or newer). The APK is in `android/build/`.
The first build creates `android/sidedesk.keystore`. Keep it: updates must be signed with the same key.
GitHub Actions builds the APK on every change. On `main`, signed with the project key, it is saved as `apk/sidedesk.apk` (the file people download) and attached to each release.
The key goes in two repository secrets: `SIDEDESK_KEYSTORE_B64` (the keystore in base64) and `SIDEDESK_STOREPASS`. Without them the APK is only a test build and is not published.

The protocol is plain HTTP on port 8770 (`SIDEDESK_PORT`), with UDP discovery on 8771.
The tablet keeps one long‑poll open (`/api/device/wait`) to receive orders such as screen, vibrate and alerts.

---

## Español

Sidedesk muestra lo importante mientras trabajas o juegas, y convierte la tablet en un ratón táctil para el PC.
Es sencillo a propósito: útil tal como viene, pocos ajustes y muy ligero para el PC
(sobre un 0,02 % de CPU y 50 MB de memoria con el panel en pantalla).

### Qué hace

| | |
|---|---|
| **Panel** | Hora, tiempo, la agenda de hoy (Apple iCloud o Google Calendar), la canción que suena con pausa/siguiente, volumen, silencio y micrófono. |
| **Pestaña de juego** | Uso y temperatura de CPU y gráfica, memoria de vídeo, ventiladores y FPS del juego que tienes delante. Se abre sola al empezar un juego. |
| **Procesos** | Qué está usando el PC, con un botón para cerrarlo o terminarlo. |
| **Ratón táctil** | Mueve el ratón, haz clic, desplázate y escribe desde la tablet. |
| **Atajos** | Navegador, explorador de archivos, recorte de pantalla, bloquear el PC y ventiladores al 100 %. |
| **Avisos** | Las notificaciones de Windows (y los avisos de Claude de "he terminado / te necesito") salen en la tablet y la hacen vibrar. Eliges qué apps en Ajustes. |
| **Pantalla** | La pantalla de la tablet se apaga cuando el PC se bloquea o se apaga, y se enciende cuando vuelves. |
| **Vuelos** | Los vuelos de tu calendario y el vuelo de otra persona que sigas: despegue, por dónde va, hora de llegada, cuándo salir hacia el aeropuerto (la tablet vibra 15 min antes) y cuándo salir a recoger a alguien. Se puede apagar en Ajustes. |
| **Límite de carga** *(root)* | Deja de cargar al 80 % y vuelve a cargar al 70 %, para que una tablet siempre enchufada conserve la batería. |

Funciona **sin root**. El root solo añade el límite de carga y una forma más fiable de apagar la pantalla.

### Qué necesitas

- Un PC con Windows 10 u 11.
- Una tablet con Android 8 o más nuevo.
- Los dos en la misma red Wi‑Fi, o unidos por un cable USB.

### Instalar con un asistente de IA (la forma fácil)

Si usas un asistente de IA que puede trabajar en tu PC (por ejemplo Claude Code o la app de escritorio de Claude), copia este texto, pégalo en el asistente y deja que te guíe. Hace él solo la parte del PC y te dice qué tocar en la tablet.

```text
Instala Sidedesk (https://github.com/foxandres/Sidedesk) en este PC con Windows y ayúdame a preparar
mi tablet Android. Sigue el README de ese repositorio. Explícame cada paso con palabras sencillas
y pregúntame antes de instalar o descargar nada.

En el PC:
1. Comprueba que está instalado Python 3.10 o más nuevo (py -3 --version). Si no lo está, dime cómo
   instalarlo desde python.org marcando "Add python.exe to PATH", y espérame.
2. Descarga el repositorio como ZIP desde GitHub en Documentos\Sidedesk y descomprímelo ahí.
3. Ejecuta pc\install.ps1 con PowerShell (powershell -ExecutionPolicy Bypass -File pc\install.ps1).
4. Comprueba que Sidedesk está funcionando: su icono debe salir junto al reloj de Windows.

En la tablet:
5. Dime que descargue la app en la tablet desde https://github.com/foxandres/Sidedesk/raw/main/apk/sidedesk.apk , la instale y la abra.
   Si la tablet está enchufada al PC con la depuración USB activada y hay adb, puedes instalarla
   con "adb install", preguntándome antes.
6. Dime que toque mi PC en la lista y escriba el código de 6 cifras que sale en el PC.
7. Después repasa conmigo los Ajustes de la tablet: el calendario (Apple o Google), apagar la pantalla con el PC, los avisos,
   y el límite de carga si la tablet tiene root.

No escribas nunca contraseñas por mí. Si algo falla, lee %LOCALAPPDATA%\Sidedesk\sidedesk.log
y explícame con palabras sencillas qué pasa.
```

Si prefieres hacerlo a mano, sigue los pasos de abajo.

### 1. En el PC

1. Instala **Python 3.10 o más nuevo** desde [python.org](https://www.python.org/downloads/). En el instalador, marca **Add python.exe to PATH**.
2. Descarga Sidedesk: botón verde **Code** de esta página → **Download ZIP**, y descomprímelo en un sitio donde pueda quedarse (por ejemplo `Documentos\Sidedesk`).
3. Abre la carpeta `pc`, clic derecho en **install.ps1** → **Ejecutar con PowerShell**.
4. Si Windows pregunta si Python puede usar redes privadas, elige **Permitir**. La tablet se conecta por ahí.

Sidedesk queda funcionando en segundo plano y arranca con Windows. No tiene ventana: su **icono está junto al reloj de Windows** (si no lo ves, pulsa la flechita **^** de esa zona). Con clic derecho puedes abrir la carpeta de ajustes, ver el registro, leer esta guía o cerrar Sidedesk. Todo lo demás está en la tablet.

### 2. En la tablet

1. En la tablet, descarga **[sidedesk.apk](https://github.com/foxandres/Sidedesk/raw/main/apk/sidedesk.apk)** (también está en la carpeta `apk` de este repositorio) y ábrelo. Android pedirá permiso para instalar apps de ese origen: permítelo.
2. Abre **Sidedesk**. Tu PC aparece en la lista: tócalo.
3. El PC muestra un **código de 6 cifras**. Escríbelo en la tablet. Listo: aparece el panel.

Mantén pulsado el reloj del panel para abrir los **Ajustes** de la tablet.

### ¿Wi‑Fi o cable?

- **Wi‑Fi** funciona en cualquier tablet sin preparar nada. Si cambia la dirección del PC, la app lo vuelve a encontrar.
- **Cable USB** (opcional): más estable y el ratón táctil responde más rápido. Activa *Opciones de desarrollador → Depuración USB* en la tablet y acepta el aviso al enchufarla. El PC necesita [adb](https://developer.android.com/tools/releases/platform-tools) (Sidedesk lo encuentra solo si está instalado). Si quitas el cable, sigue por Wi‑Fi.

### Permisos que pide la tablet

- **Apagar la pantalla con el PC**: Ajustes → *Apagar la pantalla con el PC* → **Permitir**. Este permiso de Android solo sirve para bloquear la pantalla. No puede ver ni borrar nada.
- **Root** *(opcional)*: dale root a Sidedesk en tu app de root. En Magisk 31.1 o más nuevo ya no sale ningún aviso: abre Magisk → pestaña **Superusuario** → activa **Sidedesk**. Las versiones anteriores de Magisk muestran un aviso la primera vez: acéptalo.
- **Arrancar con la tablet**: en Android 10 o más nuevo, las apps no pueden abrirse solas al encender. Elige Sidedesk como pantalla de inicio en Ajustes y la tablet arrancará directamente en el panel.

### Extras opcionales en el PC

- **Calendario** (Apple iCloud, Google Calendar o los dos): en la tablet, Ajustes → *Calendario* → **Conectar en el PC**; o clic derecho en el icono junto al reloj de Windows → *Conectar el calendario*. Se abre una ventana en el PC donde eliges cuál:
  - **Apple**: tu cuenta de Apple y una [contraseña específica de app](https://support.apple.com/es-es/102654) (nunca tu contraseña normal).
  - **Google**: en Google Calendar desde un ordenador, *Configuración → tu calendario → Integrar el calendario*, copia la **Dirección secreta en formato iCal** y pégala (una por línea si son varios calendarios). También sirve cualquier otro enlace iCal (Outlook, Nextcloud…). Google puede tardar unos minutos en reflejar los cambios en esa dirección.

  Las contraseñas y direcciones se escriben en el PC, nunca en la tablet, y se guardan en el Administrador de credenciales de Windows. Sidedesk solo lee el calendario. *Desconectar*, en el mismo sitio, las olvida.
- **Tiempo**: pon tu ciudad en `%APPDATA%\Sidedesk\config.json` (`"weather": {"lat": …, "lon": …, "name": "…"}`). Pronto podrás elegirla en Ajustes.
- **Temperatura de la CPU en placas** que Windows no informa: `pc\sensor\SensorCPU.cs` es un pequeño ayudante basado en [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor) que necesita permisos de administrador.
- **Vuelos**: salen solos del calendario (eventos como *Vuelo TK1860* o *TK1860 Madrid → Estambul*). Para seguir el vuelo de otra persona, escribe su número en *Seguir un vuelo*, en la propia pestaña Vuelos: el del billete (*IB3166*) o el que emite el avión (*IBE3166*). Puedes ponerle el día y un nombre (*Mamá*): con día, solo se sigue el vuelo de ese día aunque el número vuele a diario. Cuando aterriza, deja de seguirse solo. Si la ruta que encuentra para un número no cuadra con tu calendario o con dónde está de verdad el avión, lo dice y enseña solo lo que es seguro. En los Ajustes de la tablet puedes apagar la pestaña (es un añadido, no tiene que ver con el PC) o mostrarla solo cuando hay un vuelo cerca. El aviso de *cuándo salir* usa la ciudad del tiempo como tu casa.
- **FPS**: usa PresentMon. El driver de AMD ya lo trae; si no, pon `PresentMon.exe` en una carpeta `tools` junto a `pc`.

### Privacidad y seguridad

- Todo se queda en tu red. Sidedesk no habla con ningún servidor, salvo Open‑Meteo para el tiempo y Apple o Google para tu calendario si los activas y, solo cuando hay un vuelo cerca, adsbdb.com y adsb.lol (reciben el número del vuelo, nada más).
- Solo las tablets emparejadas pueden usar el panel. Emparejar exige el código que sale en la pantalla del propio PC. Cada tablet tiene su propia clave, y el PC solo guarda una huella de ella.
- Para quitar una tablet, usa *Olvidar* en los Ajustes de la tablet.

### Archivos

- Ajustes: `%APPDATA%\Sidedesk\config.json`
- Registro: `%LOCALAPPDATA%\Sidedesk\sidedesk.log`
- Desinstalar: `pc\install.ps1 -Remove` y borra la carpeta. En la tablet, desinstala la app como cualquier otra.

---

## Help, ideas and contributing / Ayuda, ideas y colaborar

- Something does not work, or an idea: [open an issue](https://github.com/foxandres/Sidedesk/issues/new/choose). / Algo no funciona, o una idea: [abre una incidencia](https://github.com/foxandres/Sidedesk/issues/new/choose).
- Security problems, privately: [SECURITY.md](SECURITY.md). / Problemas de seguridad, en privado: [SECURITY.md](SECURITY.md).
- Contributing: [CONTRIBUTING.md](CONTRIBUTING.md) · Changes: [CHANGELOG.md](CHANGELOG.md)

## License / Licencia

[MIT](LICENSE)
