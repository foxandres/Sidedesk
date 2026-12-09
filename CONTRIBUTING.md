# Contributing / Cómo colaborar

Thanks for wanting to help! / ¡Gracias por querer ayudar!

## The idea / La idea

Sidedesk is meant to be **simple, useful as it comes and very light on the PC**. Before adding a setting, ask whether it could just work well by default.
Sidedesk quiere ser **sencillo, útil tal como viene y muy ligero para el PC**. Antes de añadir un ajuste, piensa si podría funcionar bien sin él.

- No personal data in the code (names, addresses, keys, IPs). Personal settings live in `%APPDATA%\Sidedesk\config.json`, which is never committed.
- Nada personal en el código (nombres, direcciones, claves, IPs). Los ajustes personales van en `%APPDATA%\Sidedesk\config.json`, que nunca se sube.
- Everything must keep working **without root**; root only adds extras.
- Todo tiene que seguir funcionando **sin root**; el root solo añade extras.
- Texts for users in plain words, in Spanish and English.
- Textos para el usuario con palabras sencillas, en español e inglés.

## Reporting bugs and ideas / Fallos e ideas

Use the issue templates (**Issues → New issue**). For a bug, the log at `%LOCALAPPDATA%\Sidedesk\sidedesk.log` helps a lot (check it has nothing private before pasting it).
Usa las plantillas (**Issues → New issue**). Para un fallo, ayuda mucho el registro `%LOCALAPPDATA%\Sidedesk\sidedesk.log` (revisa que no tenga nada privado antes de pegarlo).

## Working on the code / Trabajar en el código

- **PC**: Python 3.10+, no required packages (`pip install -r pc/requirements.txt` only for the music controls). Run it with `cd pc` and `python -m sidedesk`.
- **Android**: `python android/build_apk.py --sdk <Android SDK>` (JDK 11+), no Gradle. Install with `adb install -r android/build/sidedesk.apk`.
- `apk/sidedesk.apk` is made by GitHub Actions on `main`, signed with the project key: do not commit it by hand. / `apk/sidedesk.apk` lo genera GitHub Actions en `main` con la clave del proyecto: no lo subas a mano.
- The panel is plain HTML in `pc/sidedesk/web/panel.html`; the tablet app's own screens are in `android/app/src/main/assets/setup.html`.
- El panel es HTML normal en `pc/sidedesk/web/panel.html`; las pantallas propias de la app están en `android/app/src/main/assets/setup.html`.

Keep pull requests small and explain *why* in the description. / Haz pull requests pequeñas y explica el *porqué*.
