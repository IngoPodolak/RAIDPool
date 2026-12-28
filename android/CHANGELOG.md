# RAIDPool für Android

## 0.5.19
- Paperless (ab RAIDPool 0.56.119) im Dateimanager der App: Dokumente nach Tags, Korrespondenten, Dokumenttypen und
  Jahren, Suche im Text, Scanverlauf mit Warteschlange und „Neu einlesen“.

## 0.5.18
- Mediatheken Plex und Siteloader (ab RAIDPool 0.56.106) jetzt auch im Dateimanager der App: Filme und Serien mit
  Covern und Staffeln, Darsteller und Zeitachse, mit Filtern und Suche; Ziehen auf Film, Serie oder Darsteller sortiert
  ein. Dateien direkt vom Gerät bitte zuerst auf den Server laden – die App sagt das dann auch.

## 0.5.17
- Server: Reste abgebrochener Uploads werden beim nächsten Lauf verworfen.


## 0.5.16
- Übertragungen zwischen PC und Server (Windows-App 0.11.90, Linux-App 0.2.1): Dateien, die schon vollständig am Ziel
  liegen (gleicher Name, gleiche Größe – z. B. nach einem abgebrochenen Lauf), werden nicht noch einmal kopiert,
  sondern übersprungen. Beim Verschieben werden sie danach wie die übrigen auf der Quellseite entfernt.
  Unfertige Uploads zählen nicht (sie liegen auf dem Server unter einem Zwischennamen). Der Auftrag zeigt am Ende,
  wie viele übersprungen wurden.

## 0.5.15
- Anzeige pausierter Übertragungen der Apps (Pause/Fortsetzen, Hinweis bei nicht erreichbarem Server).

## 0.5.14 – Download-Eingang
- Neu: **Download-Eingang** (Reiter „Sortieren“). Neue Dateien und Ordner im Download-Ordner werden erkannt, sobald
  der Download fertig ist (Größe ändert sich nicht mehr, keine .part/.crdownload), und einsortiert:
  - Filme → „Filme/Titel (Jahr)/Titel (Jahr).mkv“, Edition oder Schnittfassung im Dateinamen
    (z. B. {edition-Director's Cut}, wird von Plex erkannt), Untertitel werden mit umbenannt.
  - Serien → in den Serienordner ohne Staffelordner: „Serie S01E02 - Folgentitel.mkv“; neue Serien bekommen einen Ordner.
  - Musik → „Musik/Interpret/Album“ (aus den Tags oder dem Ordnernamen), XXX und Dokumente in ihre
    „Noch sortieren“-Ordner, alles andere nach „Downloads/Noch sortieren“.
  - Reste (NFO, Beispielvideos, Links …) in den Papierkorb, Archive werden auf Wunsch entpackt.
  - „Herkunft.txt“ in jedem Film- und Serienordner: Original-Dateiname, Release, Gruppe und Quelle je Datei.
  - Erst Vorschläge zum Freigeben (Art und Name änderbar), später auf Wunsch automatisch. Protokoll mit
    Rückgängig und CSV-Export. Was beim Einschalten schon im Download-Ordner liegt, bleibt unberührt.
  - Optional mit TMDB-Schlüssel: deutsche Titel, Jahr und Folgentitel.

## 0.5.13 – Immich im Dateimanager
- Neuer Bereich „Fotos (Immich)“ in der Seitenleiste: Alben (mit Titelbild und Anzahl), Personen (runde Gesichter),
  Orte (Land › Stadt), Zeitachse (Jahre, nach Monaten gruppiert), Favoriten und Papierkorb erscheinen als Ordner.
  Die Fotos bleiben, wo sie liegen – RAIDPool zeigt die echten Dateien aus dem Pool.
- Infobereich bei Fotos aus der Immich-Bibliothek: Personen, Ort mit kleiner Karte, Schlagwörter, Bewertung, Alben und
  Favorit (per Klick umschaltbar); Personen, Orte und Alben führen direkt zum passenden Ordner.
- Suche nach Bildinhalt: In der Immich-Bibliothek findet die Suche auch Fotos über das, was darauf zu sehen ist
  (z. B. „Hund am Strand“), markiert mit „Bildinhalt (Immich)“.
- Schutz der Immich-Bibliothek: Löschen legt Fotos in den Papierkorb von Immich (dort zurückholbar), ein Albumordner
  umbenennen benennt das Album in Immich um, Verschieben in einen anderen Albumordner ändert das Album in Immich
  (wahlweise auch im bisherigen Album lassen) – Immich legt die Dateien danach selbst um. Einzelne Fotos dort
  umbenennen ist gesperrt, damit Immichs Datenbank stimmig bleibt.
- Läuft Immich als App in Home Assistant, findet RAIDPool es samt API-Schlüssel selbst; sonst Adresse und Schlüssel im
  Reiter „Home Assistant“ unter „Fotos mit Immich“ eintragen.

## 0.5.12 – Ordnergrößen
- Spalte „Größe“ zeigt in Pools und Freigaben auch die Größe von Ordnern – aus dem Datei-Index, ohne die Platten jedes
  Mal zu durchsuchen (Stand des letzten Abgleichs; Anzahl der Dateien im Tooltip). Nach Größe sortieren berücksichtigt
  die Ordnergröße.

## 0.5.11 – Markierfelder
- Markierfelder in Ansichten mit Vorschaubildern (Symbole, Fotos): nur am Eintrag unter der Maus und an bereits
  markierten Einträgen; alle zusammen nur in Liste/Details beim Fahren über die Markierfeld-Spalte.

## 0.5.10 – Markierfelder
- Markierfelder: ausgeblendet, nur markierte Einträge zeigen ihr Feld; fährt die Maus über die Spalte der
  Markierfelder, erscheinen alle (wie im Explorer). Der Schalter im Ansichts-Menü heißt jetzt „Markierfelder immer
  zeigen“ und ist für alle zurückgesetzt.

## 0.5.9 – Dokument-Vorschau
- Vorschaubilder für Dokumente: PDF zeigt die erste Seite, Office- und OpenDocument-Dateien (PowerPoint, Word, Excel,
  LibreOffice) das in der Datei mitgespeicherte Vorschaubild – in „Symbole“, der Handy-Liste und in der Fotos-Ansicht
  bei „andere Dateien“.
- Windows-App: für Dateien auf dem PC liefert Windows die Vorschau (wie im Explorer), auch für weitere Formate.

## 0.5.8 – Registerkarten
- Registerkarten an drei Stellen wählbar (Layout anpassen): „Ganz oben“, „Eigene Zeile“ (in jeder Spalte, die Suche
  steht dann mittig oben wie bei Arke) oder „Seitenleiste“.
- Gleicher Aufbau bei einer und mehreren Spalten: Registerkarten, Befehlsleiste, dann je Spalte die Bereichsleiste –
  beim Umschalten springt nichts mehr.
- „Ganz oben“ mit mehreren Spalten: die Registerkarten sind je Spalte gruppiert, die Gruppe der aktiven Spalte ist
  hervorgehoben; Registerkarten lassen sich zwischen den Gruppen ziehen.

## 0.5.7 – Layout
- Layout anpassen: Schaltflächen lassen sich zwischen Befehlsleiste und Bereichsleiste verschieben (z. B. „Hochladen“
  in die Adresszeile oder die Suche nach oben).
- Vorschau der Leisten wie bei Arke: „Alle Schaltflächen“, „Nichts ausgewählt“, „Dateien ausgewählt“.
- Neuer Schalter „Nicht verfügbare Schaltflächen ausblenden“: statt ausgegraut erscheinen Schaltflächen nur, wenn sie
  gerade nutzbar sind (z. B. Kopieren erst mit Auswahl).

## 0.5.6 – Layout anpassen
- „Layout anpassen“ umfasst jetzt alles wie bei Arke: Befehlsleiste, Bereichsleiste (Zurück/Vor, Pfad, Einfügen,
  Neuer Ordner, Sortieren, Ansicht, Suche) und die Bereiche der Seitenleiste (Start, Favoriten, Papierkorb, Cloud,
  Pools … , Registerkarten, Ansicht) lassen sich per Ziehen umsortieren und ausblenden; beschriftete Zonen zeigen, was
  sich anpassen lässt.
- Registerkarten oben oder in der Seitenleiste, Werkzeuge der Bereichsleiste wahlweise auch bei einer Spalte.
- Die Ansichts-Schnellwahl ist dunkler hinterlegt und wirkt als zusammengehörige Gruppe.

## 0.5.5 – Aktive Spalte
- Mehrere Spalten: die aktive Spalte ist farbig hinterlegt und umrandet (wie die aktive Registerkarte).
- Registerkarten verschieben: die ganze Zielspalte färbt sich mit gestrichelter Umrandung (wie bei Arke), passend zur
  jeweiligen Optik.
- Schmale Spalten: das Suchfeld ragt nicht mehr in die Nachbarspalte.

## 0.5.4 – Fotos-Ansicht und Diashow
- Fotos-Ansicht: neuer Schalter „andere Dateien“ zeigt auch Ordner und alle übrigen Dateien als Kacheln (mit
  Markierfeld, Doppelklick öffnet); standardmäßig nicht mehr gruppiert („Keine Gruppen“).
- Fotos-Ansicht: Sortier-Knopf in der Befehlsleiste (Neueste/Älteste/Name, Gruppierung).
- Bildbetrachter und Diashow: Einpassen, Füllen, Strecken und Original jetzt auch für Bilder; „Strecken“ neu für Videos.
- Registerkarten verschieben: Einfügestrich vor der Zielkarte wie in Windows statt gestricheltem Rahmen.

## 0.5.3 – Markierfelder
- Markierfelder im Dateimanager wieder nur an ausgewählten Einträgen bzw. unter dem Zeiger.

## 0.5.2 – Dateimanager wie Arke
- Aktuelle Oberfläche des Dateimanagers: Start mit Favoriten und „Zuletzt verwendet“, Papierkorb, neue Ansichten
  (Spalten, Fotos im echten Bildformat, Symbole mit Ordnervorschau), Schnellsprung, Layout anpassen.

## 0.5.1 – Diagnose
- Der Player meldet Start, Puffern und Fehler ins Diagnose-Protokoll des eigenen Servers.

## 0.5.0 – Neue App-Kennung
- Die App hat eine neue interne Kennung. Bitte die bisherige RAIDPool-App einmal deinstallieren, diese installieren und neu koppeln. Danach laufen Updates wie gewohnt.

## 0.4.2 – Aufgeräumt
- Beispiel-Adressen in der Einrichtung neutral gehalten.

## 0.4.1 – Zurück-Taste bleibt
- Im Player-Vollbild bleiben die Navigationstasten (Zurück, Start, Übersicht) sichtbar – nur die Statusleiste oben wird ausgeblendet.

## 0.4.0 – Player spielt alles, sieht aus wie immer
- VLC arbeitet unsichtbar unter der RAIDPool-Bedienleiste: MKV, AVI, HEVC/4K, DTS, AC3 … laufen direkt – offline vom Handy, von SD-Karte/USB und vom Server, ohne Umwandeln.
- Gleiche Bedienung wie im Browser und unter Windows: Tonspur, Untertitel, Tempo, Bild (Einpassen/Füllen/Original), doppelt tippen = ±10 s, Vollbild ohne Systemleisten.
- Offline verfügbar machen fragt nicht mehr nach „umwandeln“.
- Wieder je Prozessor eine eigene APK (Updates holen automatisch die passende).

## 0.3.1 – Gewohnter Player
- Videos laufen wieder im gewohnten RAIDPool-Player – gleiche Optik wie im Browser und unter Windows, für alle Formate.
- Kann das Handy HEVC/H.265, VP9 oder AV1 selbst abspielen, verpackt der Server nur um statt umzuwandeln.
- VLC-Teil entfernt: wieder eine einzige, deutlich kleinere APK für alle Handys.

## 0.3.0 – Eingebauter Player (VLC)
- Videos laufen im eingebauten Player (libVLC): MKV, AVI, HEVC/4K, DTS, AC3, TrueHD … direkt – vom Server ohne Umwandeln, offline und von Handy/Karte.
- Tonspur und Untertitel wählbar, Tempo 0,5–2×, Einpassen/Füllen/Original, doppelt tippen links/rechts = 10 s zurück/vor, nächstes/voriges Video im Ordner.
- Die App gibt es jetzt je Prozessor als eigene Datei (kleiner); Updates holen automatisch die passende.

## 0.2.0 – Handy als Dateimanager
- Interner Speicher, SD-Karte, USB-Stick und SSD erscheinen als eigene Orte („Dieses Gerät“), dazu Kamera, Bilder, Downloads, Dokumente, Videos, Musik.
- Ansehen, Abspielen, Öffnen in anderen Apps, Teilen, Umbenennen, Löschen, neuer Ordner – und Kopieren/Verschieben zwischen Handy, Karte und Server (mit Fortschritt unter „Übertragungen“, abbrechbar).
- Vorschaubilder für Fotos (auch RAW) und Videos auf dem Gerät.
- Beim ersten Öffnen fragt die App nach „Zugriff auf alle Dateien“.
- **Kartensicherung** (neuer Reiter „Sicherung“): Beim Einstecken einer Kamerakarte (SD oder USB mit DCIM, PRIVATE, DJI …) fragt die App, ob gesichert werden soll – aufs Handy, auf eine angeschlossene SSD und/oder zum Server. Jede Kopie wird per Prüfsumme kontrolliert.
- Für jede Karte gibt es einen Index: beim nächsten Einstecken werden nur fehlende Dateien ergänzt. Pro Sicherung zeigen drei Symbole, ob sie auf Handy, Server und SSD liegt (grün = ja, gelb = wartet/teilweise).
- Zum Server geht es automatisch im WLAN; über mobile Daten nur von Hand – mit Warnung und „Nicht mehr nachfragen“.
- „Kopie auf dem Handy löschen“ warnt, wenn noch nicht alles auf dem Server ist. „Karte leeren“ geht nur, wenn alles auf Server oder SSD gesichert ist, und nach Eingabe von LEEREN (echtes Formatieren erlaubt Android Apps nicht – das macht die Kamera).
- Die Sicherung läuft auch im Hintergrund weiter (Hinweis in der Statusleiste).

## 0.1.5 – Umwandeln nur auf Wunsch
- Beim „Offline verfügbar machen“ fragt die App, wenn Videos dabei sind, die das Handy ohne Verbindung nicht selbst abspielt: umwandeln lassen oder nur das Original herunterladen. Ganze Ordner merken sich die Wahl für später hinzukommende Videos.

## 0.1.4 – Alles offline abspielen
- Videos, die das Handy nicht selbst abspielen kann (MKV, AVI, HEVC, AC3-/DTS-Ton …), wandelt der Server beim Offline-Speichern einmal in MP4 um – die Kopie auf dem Gerät läuft dann ohne Verbindung. Fortschritt „Wird auf dem Server umgewandelt … %“ unter Übertragungen.
- Offline-Kopien werden immer direkt vom Gerät abgespielt (auch wenn der Server erreichbar ist).
- Vorschaubilder offline gespeicherter Dateien bleiben auf dem Gerät – Fotos und Videos sind auch ohne Verbindung zu sehen.

## 0.1.3 – Videos
- Kein graues Platzhalterbild mehr vor dem Start: stattdessen das Vorschaubild des Videos und „Wird geladen …“ bzw. „Wird gepuffert …“.
- Videos, die das Handy nicht selbst abspielen kann (z. B. manche MOV/HEVC), wandelt der Server jetzt automatisch um, wenn sie nach 15 Sekunden nicht starten.
- Vollbild-Knopf im Video funktioniert (Zurück-Taste beendet das Vollbild).

## 0.1.2 – Übertragungen sichtbar und abbrechbar
- Öffnen, Teilen, Herunterladen und Offline-Speichern erscheinen wie am PC unter „Übertragungen“ (Fortschritt, Tempo, Restzeit, Dateien) – jede mit ✕ abbrechbar.
- Handy: Chip mit Prozent oben, Tippen öffnet die Liste; Tablet/Desktop: Bereich rechts.
- Hinweise erscheinen oben statt über der Aktionsleiste.

## 0.1.1 – Offline verfügbar
- **Offline verfügbar machen** (Menü einer Datei oder eines Ordners): lädt sie aufs Gerät; ganze Ordner bleiben aktuell (neue und geänderte Dateien kommen von selbst nach).
- Geräte-Symbol in der Statusspalte und in der Handy-Liste überall dort, wo eine Datei offline auf dem Gerät liegt.
- Öffnen, Ansehen und Abspielen nehmen die Kopie auf dem Gerät (schneller, auch ohne Verbindung); ohne Verbindung zeigt die App die offline verfügbaren Dateien.
- „Nicht mehr offline“ gibt den Platz wieder frei.

## 0.1.0 – erste Version
- Dateien von RAIDPool auf Handy, Tablet und im Desktop-Modus (Samsung DeX, Pixel, Motorola): Ordner, Fotos, Videos, Musik, Suche.
- Optik umschaltbar: Android (Material You, Farben vom Hintergrundbild) oder RAIDPool.
- Handy: Suche oben, Pfad als Chips, Leiste unten (Dateien, Fotos, RAIDPool), Plus-Knopf, langes Drücken markiert.
- Tablet: Leiste links, Ordnerbaum, Liste und Infobereich. Desktop-Modus: wie am PC mit Fenstern, Tabs und Rechtsklick.
- Koppeln im Heimnetz mit Code oder unterwegs mit dem Home-Assistant-Konto; Verbindung wählt die App selbst (zu Hause direkt, unterwegs über Home Assistant).
- In anderer App öffnen, Teilen über Android, Herunterladen nach „Downloads/RAIDPool“, Hochladen vom Handy.
- Updates direkt aus GitHub (Play-Store-Ausgabe ohne eigene Updates).
