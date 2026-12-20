# RAIDPool für Linux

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
