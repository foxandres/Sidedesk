# Security / Seguridad

## Reporting a problem

If you find a security problem in Sidedesk (for example a way to use the panel without pairing, or to run something on the PC from the network), please **do not open a public issue**.
Report it privately from the **Security** tab of this repository → **Report a vulnerability**. You will get an answer as soon as possible.

Please include what you did, what happened and, if you can, the steps to repeat it.

## How Sidedesk is protected

- The PC only accepts tablets that were paired with the 6‑digit code shown on the PC's own screen.
- Each tablet gets its own key; the PC keeps only a fingerprint (hash) of it. *Forget* on the tablet removes it.
- Sidedesk listens on your local network only (port 8770, discovery on UDP 8771). Do not expose these ports to the internet.
- Calendar passwords stay in the Windows Credential Manager and are only sent to Apple.

---

## Informar de un problema

Si encuentras un fallo de seguridad en Sidedesk (por ejemplo, una forma de usar el panel sin emparejar, o de ejecutar algo en el PC desde la red), **no abras una incidencia pública**.
Avísalo en privado desde la pestaña **Security** de este repositorio → **Report a vulnerability**. Recibirás respuesta lo antes posible.

Incluye qué hiciste, qué pasó y, si puedes, los pasos para repetirlo.

## Cómo se protege Sidedesk

- El PC solo acepta tablets emparejadas con el código de 6 cifras que sale en la pantalla del propio PC.
- Cada tablet tiene su propia clave; el PC solo guarda una huella (hash). *Olvidar* en la tablet la elimina.
- Sidedesk solo escucha en tu red local (puerto 8770, búsqueda por UDP 8771). No abras esos puertos a internet.
- La contraseña del calendario se queda en el Administrador de credenciales de Windows y solo se envía a Apple.
