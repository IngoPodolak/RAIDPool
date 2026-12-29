# RAIDPool Start

Startseite für den Browser: Suche, Dateien, Fotos, Medien, Speicher, Maschinen, Apps und Zuhause an einem Ort.
Du meldest dich mit deinem Konto von Home Assistant an. Die Seite darf danach genau das, was dein Konto darf.

> Testversion. Die Oberfläche gibt es bisher nur auf Deutsch.

## Voraussetzungen
- Eine eigene Adresse mit HTTPS, z. B. `https://start.example.com`
- **RAIDPool** für Dateien, Fotos, Medien, Speicher und Rückblick
- **Proxmox Manager** für Maschinen und Auslastung (ohne ihn bleiben diese Fenster leer)

## Einrichten
1. App installieren. In der Konfiguration eintragen:
   - `public_url`: Adresse der Startseite, z. B. `https://start.example.com`
   - `ha_url`: Adresse, unter der du Home Assistant öffnest, z. B. `https://ha.example.com`
2. Adresse auf die App leiten, WebSockets erlauben:
   - Cloudflare-Tunnel (App Cloudflared): Dienst `http://<Hostname der App>:8790`. Den Hostnamen zeigt die Infoseite der App.
   - Reverse-Proxy außerhalb von Home Assistant: Port 8790 in der Konfiguration freigeben. Den Original-`Host` weitergeben.
3. App starten, Adresse öffnen, anmelden.
4. Im Browser als Startseite eintragen.

**Zwei-Faktor-Anmeldung einschalten**, bevor die Seite aus dem Internet erreichbar ist (Home Assistant → Profil → Sicherheit).
Ein einziges Konto öffnet hier Dateien, Maschinen und das Haus.

## Bedienen
- `Strg K` oder `/` öffnet die Suche, `Esc` schließt.
- **Zuhause** öffnet ein Dashboard als Leiste rechts. Welches, stellst du unter Einstellungen → Zuhause ein. Auf dem Handy geht
  es auch mit einem Wisch vom rechten Rand.
- In **Dateien** führt das Werkzeug-Symbol zum vollen Dateimanager von RAIDPool.
- **Speicher einrichten** rechnet nur vor. Angelegt wird in RAIDPool mit dessen Nachfragen.

- **Zurück** (Knopf im Fensterkopf, Maustaste, Alt+Pfeil links, Rücktaste) gilt für das Fenster unter der Maus.

## Google-Konto
Jeder Benutzer meldet sich unter **Einstellungen → Google** oder im Fenster YouTube mit seinem eigenen Konto an. Die Anmeldung bleibt gespeichert.

Vorher richtet ein Administrator einmal den Zugang ein. Google verlangt ihn, er ist kostenlos. Die Schritte mit Links stehen unter Einstellungen → Google:
1. In der Google Cloud Console die „YouTube Data API v3“ einschalten.
2. In der Google Auth Platform die App anlegen (Zielgruppe „Extern“) und veröffentlichen, sonst endet jede Anmeldung nach 7 Tagen.
3. Einen Client vom Typ „Webanwendung“ erstellen, Weiterleitungs-URI `https://start.example.com/x/google/back`.
4. Die JSON-Datei des Clients herunterladen und ins Fenster ziehen.

Google zeigt beim ersten Anmelden „Diese App wurde nicht überprüft“, weil es der eigene Server ist. Den Verlauf und die Liste
„Später ansehen“ von YouTube selbst gibt Google nicht heraus. Beides führt die Startseite deshalb eigenständig.

## Sicherheit
- Zugangsschlüssel bleiben auf dem Server. Gespeichert sind sie verschlüsselt, der Schlüssel dazu liegt nur im Cookie deines Browsers.
- Ausnahme YouTube: Client-Daten und Google-Verbindung liegen unverschlüsselt im Datenordner der App, lesbar nur für die App. Sie sind auch in Sicherungen der App enthalten.
- Der Verlauf für die Suchvorschläge liegt je Benutzer unverschlüsselt im Datenordner der App und damit auch in ihren Sicherungen. Gespeichert werden Adresse ohne Anhänge, Titel und Häufigkeit. Löschen unter Einstellungen → Suche.
- Ändernde Anfragen und WebSockets nimmt der Server nur von der eigenen Seite an.
- Suchvorschläge holt der Server bei Google. Google sieht den Suchtext, aber weder Cookies noch dein Gerät. Abschaltbar.
- Hintergrundbilder sucht der Server bei Wikimedia Commons oder wallhaven.cc. Dort ist nur der Suchbegriff und die Adresse des Servers sichtbar.
- Abmelden widerruft den Zugang in Home Assistant.

## Ohne Verbindung
Die Seite selbst öffnet sich weiter, mit Uhr und Suche. Inhalte vom Server fehlen, bis er wieder erreichbar ist.

## Entwickeln
`pip install aiohttp cryptography pytest && python3 -m pytest raidpool_start/tests`

Enthalten: Material Design Icons (Apache 2.0), Schrift Roboto (Lizenz in `app/web/roboto-LICENSE.txt`).
