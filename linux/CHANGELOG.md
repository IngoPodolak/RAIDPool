# RAIDPool für Linux

## 0.2.4
- Paperless (ab RAIDPool 0.56.119) im Dateimanager der App: Dokumente nach Tags, Korrespondenten, Dokumenttypen und
  Jahren, Suche im Text, Scanverlauf mit Warteschlange und „Neu einlesen“.

## 0.2.3
- Mediatheken Plex und Siteloader (ab RAIDPool 0.56.106) jetzt auch im Dateimanager der App: Filme und Serien mit
  Covern und Staffeln, Darsteller und Zeitachse, mit Filtern und Suche; Ziehen auf Film, Serie oder Darsteller sortiert
  ein. Dateien direkt vom Gerät bitte zuerst auf den Server laden – die App sagt das dann auch.

## 0.2.2
- Übertragungen der Apps (Windows 0.11.91, Linux 0.2.2): Reste eines früher abgebrochenen Uploads werden beim
  nächsten Lauf verworfen und die Datei sauber von vorn übertragen (statt an einen alten Rest anzuhängen). Setzt
  nur die Verbindung kurz aus (z. B. Server-Neustart), geht es innerhalb desselben Laufs weiterhin ab dem letzten Stück weiter.
- Herunterladen auf den PC schreibt erst unter einem Zwischennamen und benennt erst um, wenn die Datei vollständig ist –
  eine halbe Datei steht so nie unter dem richtigen Namen.

## 0.2.1
- Übertragungen zwischen PC und Server (Windows-App 0.11.90, Linux-App 0.2.1): Dateien, die schon vollständig am Ziel
  liegen (gleicher Name, gleiche Größe – z. B. nach einem abgebrochenen Lauf), werden nicht noch einmal kopiert,
  sondern übersprungen. Beim Verschieben werden sie danach wie die übrigen auf der Quellseite entfernt.
  Unfertige Uploads zählen nicht (sie liegen auf dem Server unter einem Zwischennamen). Der Auftrag zeigt am Ende,
  wie viele übersprungen wurden.

## 0.2.0 – VLC und Autostart
- VLC als Unterbau des Players (wie in der Windows-App): MKV, AVI, HEVC, DTS, AC3 … spielen direkt – Dateien auf
  diesem PC, offline verfügbare Kopien und Videos vom Server, auch ohne dass der Server umwandeln muss. Die
  Bedienleiste bleibt die von RAIDPool; unter „Video-Unterbau“ im Player-Menü wählbar (Automatisch/VLC/Server).
- Startet beim Anmelden im Hintergrund (abschaltbar beim Einrichten): Offline-Ordner bleiben abgeglichen, auch wenn
  kein Fenster offen ist. Symbol oben rechts mit Dateimanager, Verwaltung, „Jetzt abgleichen“ und Beenden.
- Fenster schließen beendet das Programm nicht mehr, solange der Autostart an ist.

## 0.1.0 – Erste Version
- Dateimanager mit derselben Oberfläche wie die Windows-App: Orte dieses PCs (Persönlicher Ordner, Schreibtisch,
  Dokumente, Downloads, Bilder, Musik, Videos, USB-Laufwerke, ganzes System) und alle Orte des RAIDPool-Servers.
- Kann der Standard-Dateimanager werden: Ordner vom Schreibtisch, aus „Ordner öffnen“ in Programmen oder aus dem
  Browser öffnen sich dann in RAIDPool (beim Einrichten anhaken, jederzeit umschaltbar).
- Offline verfügbar machen: Rechtsklick → „Auf diesem PC offline verfügbar machen“. Die Kopie liegt in
  „RAIDPool offline“ im persönlichen Ordner; Änderungen gehen in beide Richtungen (Neues, Geändertes, Gelöschtes,
  bei gleichzeitigen Änderungen bleibt die Fassung dieses PCs als Konfliktkopie erhalten).
- Ohne Verbindung zum Server startet der Dateimanager trotzdem: Server-Orte zeigen dann die offline verfügbaren
  Ordner, Änderungen daran werden nachgereicht.
- Server-Dateien öffnen sich im passenden Linux-Programm; beim Speichern geht die neue Fassung zurück auf den Server.
- Papierkorb dieses PCs (wie Nautilus) im Papierkorb des Dateimanagers, Kopieren/Verschieben zwischen PC und Server.
- Koppeln wie bei der Windows-App (Code aus RAIDPool), RAIDPool wird im Heimnetz automatisch gefunden.
- Hell/Dunkel des Systems wird übernommen; neue Versionen werden angeboten und mit einem Klick installiert.
