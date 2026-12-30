# Changelog

## 0.56.130
- Paperless nimmt Dateien direkt vom Computer oder Handy an, auch in einen Tag, Korrespondenten oder Dokumenttyp hinein (genutzt von „RAIDPool Start“)
- Gerade eingelesene Dokumente erscheinen im Scanverlauf sofort mit Titel

## 0.56.129
- Darsteller-Seiten erkennen, welche Titel in der Mediathek liegen

## 0.56.128
- Plex in „RAIDPool Start“: Anmelden mit E-Mail und Passwort oder mit dem Handy (QR-Code) direkt in der Oberfläche. Das Passwort geht nur an Plex und wird nicht gespeichert
- Seiten für Darsteller mit Lebenslauf und allen Filmen und Serien, auch denen außerhalb der Mediathek
- Bewertungen von IMDb, wenn ein Administrator sie einschaltet (Datenpaket von IMDb, nur für private Nutzung)

## 0.56.127
- Plex in „RAIDPool Start“ je Benutzer: Jeder Benutzer von Home Assistant verbindet einmal sein Plex-Konto und sieht dann nur die Mediatheken, die für ihn freigegeben sind, mit eigenem Verlauf
- Administratoren können Benutzern Profile aus Plex Home zuordnen, dann entfällt die Anmeldung
- Benutzer ohne Administratorrechte können Plex jetzt nutzen. Abspielen lässt sich nur, was ihr Plex-Konto sehen darf

## 0.56.126
- Plex bearbeiten: Die Suche nach dem richtigen Film liefert Titel und Kurztexte auf Deutsch

## 0.56.125
- Plex bearbeiten: Vorschläge für Plakat, Hintergrund, Logo und bei der Filmsuche zeigen ihre Bilder

## 0.56.124
- Plex in „RAIDPool Start“ bearbeiten (nur Administratoren): Angaben, Schlagwörter, Plakat, Hintergrund, Logo und Quadrat-Bild ändern, zu Sammlungen und Wiedergabelisten hinzufügen, Sichtbarkeit festlegen und einen falsch erkannten Film oder eine Serie neu zuordnen

## 0.56.123
- In RAIDPool Start eingebettet öffnen Immich, Plex und Siteloader in der Seitenleiste die passende Ansicht der Startseite. Mit gedrückter Strg-Taste bleibt es beim Dateimanager

## 0.56.122
- In RAIDPool Start eingebettet öffnen sich Word-, Excel- und PowerPoint-Dateien direkt zum Bearbeiten

## 0.56.121
- Orte der Fotos aus Immich für die Karte der Startseite „RAIDPool Start“, dazu Datum und Ort eines einzelnen Fotos.

## 0.56.120
- Plex für die Startseite „RAIDPool Start“: Mediatheken mit Filtern und Sortierung, Sammlungen, Wiedergabelisten,
  Detailseiten mit Besetzung und Bewertungen, Suche und Fortschritt. Der Zugangsschlüssel von Plex bleibt auf dem Server.
- Videos, die beim Abspielen nur umverpackt werden: RAIDPool kann jetzt die Stelle nennen, an der das Bild nach einem
  Sprung wirklich beginnt. Damit passen Untertitel und Zeitanzeige.

## 0.56.119
- Neu: Paperless im Dateimanager, unter „Mediatheken“ neben Plex und Siteloader. Dokumente nach Tags, Korrespondenten,
  Dokumenttypen und Jahren, mit Vorschau, farbigen Tags und Filtern. Die Suche findet auch Wörter im erkannten Text und
  zeigt die Fundstelle.
- Scanverlauf: zeigt laufend, was gerade verarbeitet wird, was wartet und was fertig oder fehlgeschlagen ist – von
  Paperless und, falls verbunden, auch von Paperless-AI.
- „Neu einlesen“ (Rechtsklick, Infobereich oder Scanverlauf): Text neu erkennen oder Titel und Tags von Paperless-AI neu
  vergeben lassen.
- Dateien oder Ordner auf Paperless, einen Tag, Korrespondenten oder Dokumenttyp ziehen übergibt eine Kopie mit dieser
  Zuordnung. Die Originale bleiben liegen; Dokumente in Paperless kann RAIDPool nicht ändern oder löschen.
- Einrichten unter Home Assistant → „Paperless im Dateimanager“: Die Adresse wird gefunden, wenn Paperless als App in
  Home Assistant läuft; der API-Schlüssel wird einmal eingetragen.

## 0.56.118
- SSD-Cache: Bei vielen tausend wartenden Dateien leerte sich die SSD nur noch sehr langsam, obwohl die Platten nichts
  zu tun hatten. RAIDPool durchsuchte für jede Datei immer wieder die ganze Liste. Jetzt sieht es nur noch die nächsten
  Dateien an.

## 0.56.117
- Duplizierung: Dateien, die noch auf ihre zweite Kopie warten, sind nach einem Neustart oder Update nicht mehr
  vergessen. RAIDPool merkt sich die Warteliste und macht danach dort weiter. Bisher holte das erst der nächste
  vollständige Abgleich nach.
- Beim ersten Start mit dieser Version läuft dieser Abgleich im nächsten Nacht-Zeitfenster einmal vorab.

## 0.56.116
- Andere Apps können abfragen, welche Freigaben ein Home-Assistant-Benutzer lesen oder beschreiben darf, und
  bieten ihm dann nur diese Ordner an. Nur auf Anfrage der App, ohne Netzwerkzugang und ohne Passwörter.

## 0.56.115
- Dateien: Ein leerer Ordner zeigt jetzt ein großes Ablagefeld mit gestricheltem Rand. Dateien hineinziehen oder
  antippen und auswählen. Der Rand ist in jedem Design zu sehen.

## 0.56.114 – Gemeinsame Designs
- Neun neue Designs, gemeinsam mit den Dashboard-Karten: Standard, Dunkel, Hell, OLED, Smart Mirror, Frosted Glass,
  Frosted Hell, Liquid Glass und Window Glow. „Wie im Dashboard“ übernimmt automatisch das Design und das
  Hintergrundbild, das in Rondo oder im Stil-Umschalter gewählt ist, und wechselt sofort mit.
- OLED rot, Mushroom, HA Standard und „Folgt HA-Theme“ bleiben. Ohne Rondo wird das Design wie bisher in der App gewählt.
- Bernstein-Glas entfällt. Wer es nutzt, sieht jetzt Frosted Glass.

## 0.56.113
- SSD-Cache: Eine eigene Cache-SSD mit ext4 oder XFS wird beim Start jetzt automatisch eingehängt. Bisher geschah das
  nur bei NTFS – nach einem Neustart lief der Pool sonst ohne Cache, und Dateien, die nur auf der SSD lagen, fehlten.

## 0.56.112 – Neue Platten formatieren
- Unter „Platten“ gibt es bei freien Platten jetzt „Formatieren …“: legt eine Partition über die ganze Platte (GPT)
  und ein Dateisystem an – NTFS (empfohlen, bleibt an Windows lesbar und passt zu DrivePool), ext4, XFS oder exFAT –,
  hängt die Platte ein und fügt sie auf Wunsch gleich einem Pool hinzu (danach startet der Abgleich der Duplizierung).
- Sicherheit wie beim RAID: Angeboten werden nur Platten, die nicht zum System, zu keinem Pool oder RAID gehören,
  nicht eingehängt sind und keinen DrivePool-Ordner enthalten. Zur Bestätigung werden die letzten vier Zeichen der
  Seriennummer eingetippt.

## 0.56.111 – Apps
- Windows-App 0.11.92, Android-App 0.5.18, Linux-App 0.2.3: Die Mediatheken Plex und Siteloader erscheinen jetzt
  auch im Dateimanager der Apps (deren Oberfläche ist in die App eingebaut und kam bisher ohne sie).
- Ziehen von Dateien direkt vom PC/Gerät auf Plex oder Siteloader: klarer Hinweis, sie zuerst auf den Server zu laden.

## 0.56.110
- Dateimanager: Liegt die Immich-Bibliothek in einem größeren Ordner (z. B. „Bilder“), gelten nur noch die Unterordner
  mit Immich-Fotos als Immich-Bibliothek. Daneben liegende Ordner (alte Originale, Unsortiertes) werden wieder ganz
  normal gelöscht – in den Papierkorb des Pools, ohne den Hinweis „gehören zu Immich“.
- Pool: Ordnerlisten werden nicht mehr zwischengespeichert. Nach dem Aus- und Wieder-Einhängen einer Platte (z. B. bei
  einer Dateisystem-Prüfung) zeigten Ordner sonst unvollständige Inhalte, bis sich in ihnen etwas änderte.

## 0.56.109
- Ein selbst eingegebenes, passendes Archiv-Passwort wird zusätzlich in die Passwortliste von JDownloader eingetragen
  (wenn dessen App-Ordner beschreibbar ist). JDownloader liest die Liste beim nächsten Start ein.

## 0.56.108 – Archive mit Passwort
- Geschützte ZIP-, RAR- und 7z-Archive: RAIDPool probiert zuerst die Passwortliste von JDownloader (wenn dessen
  App-Ordner lesbar ist) und früher eingegebene Passwörter – geprüft an der kleinsten Datei im Archiv, damit es schnell
  geht. Passt keins, fragt RAIDPool nach dem Passwort: beim Ziehen auf Plex oder Siteloader in einem Fenster, im
  Download-Eingang mit einem Passwortfeld am Vorschlag. Ein passendes Passwort wird für später gemerkt (nur in den
  Einstellungen von RAIDPool auf dem Server).
- Vorher wird nichts verschoben oder entpackt; im automatischen Modus bleibt ein solches Archiv als Vorschlag stehen.
- Auch beim Ziehen auf einen Darsteller werden Archive jetzt entpackt; die Archive kommen danach in den Papierkorb.

## 0.56.107 – Ordnernamen und Archive beim Einsortieren
- Ist eine Datei selbst nicht erkennbar (z. B. Zufallsname oder nur „05 Titel.mkv“), wird es mit dem Ordnernamen
  versucht: „Serie Staffel 2/05 Titel.mkv“ wird zu „Serie S02E05 - Titel“, ein Film in „Titel 2021/xyz.mkv“ zu
  „Titel (2021)“. Beim Ziehen auf eine Staffel gilt diese Staffel, wenn der Name keine nennt. Gilt auch im
  Download-Eingang.
- ZIP-, RAR- und 7z-Dateien werden beim Einsortieren von Filmen, Serien und Musik vorher entpackt – auch einzelne
  Archive (in einen eigenen Ordner), das Archiv kommt danach in den Papierkorb.

## 0.56.106 – Plex und Siteloader im Dateimanager
- Neu unter „Mediatheken“ im Dateimanager: **Plex** und **Siteloader**, aufgebaut wie die Immich-Anbindung. RAIDPool
  findet beide Apps in Home Assistant selbst (Plex-Zugang aus dessen Einstellungen, Siteloader-Schlüssel aus dem
  App-Ordner); eigene Adresse und Schlüssel lassen sich unter Home Assistant → Einstellungen eintragen.
- **Plex:** Filme mit Plakat, Jahr, Laufzeit und Gesehen-Haken; Serien mit Plakat, Staffeln (mit eigenem Bild und
  Gesehen-Stand) und Folgen mit Szenenbild. Filter nach Status, Genre und Jahrzehnt, Suche über Titel und Folgentitel.
  Film und Serie zeigen oben Inhalt, Genres und Bewertung.
- **Siteloader:** Darsteller mit Profilbild, Zeitachse nach Jahren, Neu hinzugefügt, Videos und Bilder. Filter nach Art,
  Jahr, Monat, Herkunft und Darsteller, Suche über Namen, Pseudonyme und Dateinamen.
- **Ziehen und Ablegen:** Dateien auf einen Film oder eine Serie (bzw. Staffel oder den Bereich „Filme“/„Serien“)
  ziehen sortiert sie wie der Download-Eingang ein – passender Name mit Edition bzw. SxxEyy und Folgentitel,
  „Herkunft.txt“, Reste in den Papierkorb, Eintrag im Protokoll des Download-Eingangs (dort rückgängig). Plex liest den
  Ordner danach neu ein. Dateien auf einen Darsteller ziehen übergibt sie an Siteloader (ab Siteloader 0.8.0): Prüfung
  auf Doppelte, Umbenennen, Einsortieren.
- Die Dateien bleiben, wo sie liegen; RAIDPool lernt die Zuordnung der App-Pfade zum Pool selbst über den Datei-Index.

## 0.56.105 – Schneller NTFS-Treiber wählbar
- Neu unter Laufwerke → Sicherheit & Strom: **NTFS-Treiber** – „ntfs-3g“ (bewährt, Standard) oder „ntfs3“
  (Treiber im Linux-Kernel, deutlich schneller und mit viel weniger CPU-Last). Am Dateisystem ändert sich nichts,
  die Platten bleiben unter Windows lesbar; der Wechsel wirkt beim nächsten Einhängen und lässt sich jederzeit
  zurückstellen. Klappt das Einhängen mit ntfs3 nicht, wird automatisch ntfs-3g verwendet.
- Für einzelne Platten kann ein abweichender Treiber gesetzt werden (z. B. erst eine Platte testen) –
  über die KI-Schnittstelle (`set_ntfs_driver`). `nas_status` zeigt, mit welchem Treiber jede Platte eingehängt ist.

## 0.56.104 – Duplizierung senken ohne Warten, Abgleich ohne Neueinlesen
- Duplizierung eines Ordners gesenkt (z. B. 2× → 1×): überzählige Kopien werden **sofort** entfernt – anhand der
  Dateiliste, ohne den Pool neu einzulesen. Jede Datei wird vorher auf den Platten geprüft; entfernt wird nur, wenn
  alle Kopien gleich groß sind. Fortschritt erscheint unter Duplizierung („Überzählige Kopien entfernen“).
  Gilt jetzt auch, wenn die Duplizierung über die KI-Schnittstelle geändert wird.
- „Jetzt abgleichen“ liest die Platten nicht mehr neu ein, solange die Echtzeit-Erkennung läuft – der Abgleich startet
  sofort mit dem Herstellen der Soll-Kopien. Neu: „Vollständig abgleichen“ liest alle Platten neu ein.
- Vollständiges Neueinlesen nur noch manuell, im Zeitfenster bei Leerlauf, nach unsauberem Ende, bei sehr vielen
  Änderungen auf einmal und wenn eine Platte ausfällt, zurückkommt oder hinzukommt.

## 0.56.103
- Download-Eingang/KI: geduldiger mit langsamen Rechnern ohne Grafikkarte – bis zu 15 Minuten Wartezeit pro Antwort statt 4, damit abgebrochene Anfragen sich nicht im KI-Server stauen.
- Download-Eingang/KI: kürzere Anfrage (die 20 größten Dateien), Modell bleibt 30 Minuten geladen.
- Download-Eingang/KI: Einträge werden nach einem Fehler bis zu zweimal erneut versucht statt übersprungen.

## 0.56.102
- Download-Eingang: neue Option „KI prüft alle Vorschläge“ – die lokale KI sortiert dann nicht nur Unklares, sondern alles; eigene Korrekturen bleiben unangetastet.
- Download-Eingang: „KI-Ergebnisse verwerfen und neu prüfen“ setzt bisherige KI-Antworten zurück und lässt alle offenen Vorschläge neu prüfen.
- Download-Eingang: Fortschritt der KI-Warteschlange wird angezeigt.

## 0.56.101 – Lokale KI im Download-Eingang
- Download-Eingang: **lokale KI** (Ollama im Heimnetz, nichts geht ins Internet) für das, was die Regeln nicht sicher
  einordnen – Rest und Musik ohne Interpret. Die KI bekommt nur Namen, Dateiliste, Größen und Laufzeit und
  schlägt Art, Titel/Serie/Interpret/Album mit einer Sicherheit vor. Übernommen wird ihr Vorschlag nur, wenn er
  zu den Dateien passt (z. B. Film nur bei einem langen Video, Serie nur mit Folgennummern im Dateinamen, Bilder nur
  von Kamera/Handy) und sie sich zu mindestens 70 % sicher ist; der Grund steht am Vorschlag.
  Einstellungen unter „Ordner und Erkennung“: Adresse des Ollama-Servers, Modell (Standard qwen2.5:3b), Modell laden.
  Im Automatik-Modus wartet Unklares, bis die KI es geprüft hat.

## 0.56.100
- Download-Eingang: „Bilder“ nur noch an Ordner- bzw. Dateinamen von Kamera/Handy erkennen (DCIM, Camera, SD-Karte,
  WhatsApp, IMG_/VID_/DSC …). Kamera-Angaben in den Bilddaten allein reichen nicht mehr – die haben auch viele Bilder
  aus dem Netz (Wallpaper, Cover).

## 0.56.99
- Download-Eingang, Filme und Serien strenger:
  - Film nur bei einem Video (oder wenigen Teilen mit „Teil/CD/Part“) von mindestens 45 Minuten Laufzeit. Ordner mit
    vielen Videos sind Sammlungen und kommen nach „Noch sortieren“ – vorher wurden daraus „Filme“ mit Teil 1 … 500.
  - Ohne typischen Release-Namen nur noch, wenn TMDB genau diesen Titel kennt und das Video mindestens eine Stunde läuft;
    TMDB-Titel werden nur übernommen, wenn Jahr oder Titel passen.
  - Serie nur, wenn alle Videos eine Folgennummer (S01E02) derselben Serie haben und keine kurzen Clips sind
    (unter 8 Minuten). Ein einzelnes Video mit Folgennummer in einem gemischten Ordner macht ihn nicht zur Serie.

## 0.56.98
- Download-Eingang:
  - „Bilder“ nur noch für Fotos und Videos von Kamera oder Handy (Ordner wie DCIM, Kamera-Dateinamen wie IMG_/VID_/
    DSC/PXL_/DJI_/GOPR, oder Kamera-Hersteller in den Bilddaten). Sonstige Bilder aus dem Netz bleiben in „Noch sortieren“.
  - Programmordner (z. B. mit .exe, .dll, .pak), Platinen-Projekte (KiCad) sowie HTML-, Text- und Link-Container-Dateien
    (.dlc/.ccf) gehen zu Dokumente; reine ZIP-Archive werden nach ihrem Inhalt eingeordnet.
  - 3D-Ordner mit Vorschaubildern werden als 3D-Modell erkannt.

## 0.56.97
- Download-Eingang: Erkennung großer Ordner (Tausende Dateien, viele Archive) viel schneller – das Neu-Erkennen der
  offenen Vorschläge blieb an solchen Ordnern minutenlang hängen.

## 0.56.96 – Bilder und 3D-Modelle
- Download-Eingang: eigene Ziele für Bilder („Bilder/Noch sortieren“) und 3D-Modelle („3D-Modelle/Noch sortieren“ –
  STL, 3MF, STEP, OBJ, F3D, G-Code, DXF … auch ZIPs mit 3D-Dateien darin). Beide Ordner sind unter „Ordner und
  Erkennung“ änderbar; offene Vorschläge werden nach dem Update neu erkannt.

## 0.56.95 – Download-Eingang: bessere Erkennung
- Download-Eingang, bessere Erkennung:
  - XXX nur noch bei Videos/Bildern und nur über ganze Wörter bzw. bekannte Namen (Unterordner der Sammlung,
    zwei Ebenen tief). Vorher wurden versehentlich alle Freigabe-Ordner als Namen benutzt – dadurch landeten z. B.
    Protokolle, Erweiterungen, Profile oder Musik fälschlich bei XXX.
  - Programme, Firmware und Projektdateien (exe, msi, bat, dll, apk, iso, bin, knxprod, knxproj, etsapp, yaml,
    json, log …) gehen zu „Dokumente/Noch sortieren“; Ordner mit überwiegend solchen Dateien ebenso.
  - Bilderordner mit einem PDF sind keine Dokumente mehr.
  - Film nur noch bei typischem Release-Namen (Jahr + Sprache/Auflösung/Quelle) oder wenn TMDB den Film kennt;
    Mixe, Mitschnitte und Aufzeichnungen sind keine Filme.
  - Musik ohne Interpret: Sampler (bei Vol./Hits/Charts/Lounge/Mix … oder mehreren Interpreten); „Various Artists“
    heißt jetzt einheitlich „Sampler“; ein Ordnername, der schon als Interpret existiert, wird genutzt.
  - Leere Ordner und Release-Ordner ohne Video/Archiv (Download läuft noch, nur Container/Link) werden nicht
    vorgeschlagen.
  - Offene Vorschläge werden nach dem Update einmal mit der neuen Erkennung neu erstellt.

## 0.56.94 – Abgebrochenes sauber neu übertragen
- Übertragungen der Apps (Windows 0.11.91, Linux 0.2.2): Reste eines früher abgebrochenen Uploads werden beim
  nächsten Lauf verworfen und die Datei sauber von vorn übertragen (statt an einen alten Rest anzuhängen). Setzt
  nur die Verbindung kurz aus (z. B. Server-Neustart), geht es innerhalb desselben Laufs weiterhin ab dem letzten Stück weiter.
- Herunterladen auf den PC schreibt erst unter einem Zwischennamen und benennt erst um, wenn die Datei vollständig ist –
  eine halbe Datei steht so nie unter dem richtigen Namen.

## 0.56.93 – Schon Übertragenes überspringen
- Übertragungen zwischen PC und Server (Windows-App 0.11.90, Linux-App 0.2.1): Dateien, die schon vollständig am Ziel
  liegen (gleicher Name, gleiche Größe – z. B. nach einem abgebrochenen Lauf), werden nicht noch einmal kopiert,
  sondern übersprungen. Beim Verschieben werden sie danach wie die übrigen auf der Quellseite entfernt.
  Unfertige Uploads zählen nicht (sie liegen auf dem Server unter einem Zwischennamen). Der Auftrag zeigt am Ende,
  wie viele übersprungen wurden.

## 0.56.92 – Übertragungen pausieren, Warten auf den Server
- Windows-App 0.11.89: Übertragungen zwischen PC und Server lassen sich pausieren und fortsetzen (je Auftrag und
  „Alle pausieren“), Abbrechen greift sofort – auch während Ordner angelegt werden.
- Ist der Server während einer Übertragung nicht erreichbar (z. B. Neustart), pausiert der Auftrag mit dem Hinweis
  „Server nicht erreichbar – warte, bis er wieder erreichbar ist“, prüft alle 5 Sekunden und macht danach an derselben
  Stelle weiter (beim Hochladen ab dem letzten Stück, beim Herunterladen ab Anfang der Datei).
- Android-App 0.5.15.

## 0.56.91 – Download-Eingang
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
- Windows-App 0.11.88, Android-App 0.5.14.

## 0.56.90 – Immich im Dateimanager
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
- Windows-App 0.11.87, Android-App 0.5.13.

## 0.56.89 – Ordnergrößen
- Spalte „Größe“ zeigt in Pools und Freigaben auch die Größe von Ordnern – aus dem Datei-Index, ohne die Platten jedes
  Mal zu durchsuchen (Stand des letzten Abgleichs; Anzahl der Dateien im Tooltip). Nach Größe sortieren berücksichtigt
  die Ordnergröße.
- Windows-App 0.11.86, Android-App 0.5.12.

## 0.56.88 – Vorschaubilder werden erneut versucht
- Konnte für eine Datei einmal keine Vorschau erzeugt werden (z. B. weil der Speicher kurz nicht erreichbar war oder
  eine ältere Version das Format noch nicht kannte), blieb sie bisher für immer ohne Vorschau. Jetzt wird es nach einem
  Tag bzw. nach jedem Update erneut versucht – betrifft vor allem RAW-Fotos (CR2 usw.).

## 0.56.87 – Markierfelder bei Vorschaubildern
- Markierfelder in Ansichten mit Vorschaubildern (Symbole, Fotos): nur am Eintrag unter der Maus und an bereits
  markierten Einträgen; alle zusammen nur in Liste/Details beim Fahren über die Markierfeld-Spalte.
- Windows-App 0.11.85, Android-App 0.5.11.

## 0.56.86 – Markierfelder
- Markierfelder: ausgeblendet, nur markierte Einträge zeigen ihr Feld; fährt die Maus über die Spalte der
  Markierfelder, erscheinen alle (wie im Explorer). Der Schalter im Ansichts-Menü heißt jetzt „Markierfelder immer
  zeigen“ und ist für alle zurückgesetzt.
- Windows-App 0.11.84, Android-App 0.5.10.

## 0.56.85 – Vorschaubilder für Dokumente
- Vorschaubilder für Dokumente: PDF zeigt die erste Seite, Office- und OpenDocument-Dateien (PowerPoint, Word, Excel,
  LibreOffice) das in der Datei mitgespeicherte Vorschaubild – in „Symbole“, der Handy-Liste und in der Fotos-Ansicht
  bei „andere Dateien“.
- Windows-App: für Dateien auf dem PC liefert Windows die Vorschau (wie im Explorer), auch für weitere Formate.
- Windows-App 0.11.83, Android-App 0.5.9.

## 0.56.84 – Registerkarten oben, in der Spalte oder seitlich
- Registerkarten an drei Stellen wählbar (Layout anpassen): „Ganz oben“, „Eigene Zeile“ (in jeder Spalte, die Suche
  steht dann mittig oben wie bei Arke) oder „Seitenleiste“.
- Gleicher Aufbau bei einer und mehreren Spalten: Registerkarten, Befehlsleiste, dann je Spalte die Bereichsleiste –
  beim Umschalten springt nichts mehr.
- „Ganz oben“ mit mehreren Spalten: die Registerkarten sind je Spalte gruppiert, die Gruppe der aktiven Spalte ist
  hervorgehoben; Registerkarten lassen sich zwischen den Gruppen ziehen.
- Windows-App 0.11.82, Android-App 0.5.8.

## 0.56.83 – Layout: zwischen Leisten verschieben, Vorschau
- Layout anpassen: Schaltflächen lassen sich zwischen Befehlsleiste und Bereichsleiste verschieben (z. B. „Hochladen“
  in die Adresszeile oder die Suche nach oben).
- Vorschau der Leisten wie bei Arke: „Alle Schaltflächen“, „Nichts ausgewählt“, „Dateien ausgewählt“.
- Neuer Schalter „Nicht verfügbare Schaltflächen ausblenden“: statt ausgegraut erscheinen Schaltflächen nur, wenn sie
  gerade nutzbar sind (z. B. Kopieren erst mit Auswahl).
- Windows-App 0.11.81, Android-App 0.5.7.

## 0.56.82 – Layout anpassen für alle Leisten
- „Layout anpassen“ umfasst jetzt alles wie bei Arke: Befehlsleiste, Bereichsleiste (Zurück/Vor, Pfad, Einfügen,
  Neuer Ordner, Sortieren, Ansicht, Suche) und die Bereiche der Seitenleiste (Start, Favoriten, Papierkorb, Cloud,
  Pools … , Registerkarten, Ansicht) lassen sich per Ziehen umsortieren und ausblenden; beschriftete Zonen zeigen, was
  sich anpassen lässt.
- Registerkarten oben oder in der Seitenleiste, Werkzeuge der Bereichsleiste wahlweise auch bei einer Spalte.
- Die Ansichts-Schnellwahl ist dunkler hinterlegt und wirkt als zusammengehörige Gruppe.
- Windows-App 0.11.80, Android-App 0.5.6.

## 0.56.81 – Aktive Spalte, Registerkarten ziehen
- Mehrere Spalten: die aktive Spalte ist farbig hinterlegt und umrandet (wie die aktive Registerkarte).
- Registerkarten verschieben: die ganze Zielspalte färbt sich mit gestrichelter Umrandung (wie bei Arke), passend zur
  jeweiligen Optik.
- Schmale Spalten: das Suchfeld ragt nicht mehr in die Nachbarspalte.
- Windows-App 0.11.79, Android-App 0.5.5.

## 0.56.80 – Fotos-Ansicht, Diashow-Bildgröße, Registerkarten ziehen
- Fotos-Ansicht: neuer Schalter „andere Dateien“ zeigt auch Ordner und alle übrigen Dateien als Kacheln (mit
  Markierfeld, Doppelklick öffnet); standardmäßig nicht mehr gruppiert („Keine Gruppen“).
- Fotos-Ansicht: Sortier-Knopf in der Befehlsleiste (Neueste/Älteste/Name, Gruppierung).
- Bildbetrachter und Diashow: Einpassen, Füllen, Strecken und Original jetzt auch für Bilder; „Strecken“ neu für Videos.
- Registerkarten verschieben: Einfügestrich vor der Zielkarte wie in Windows statt gestricheltem Rahmen.
- Windows-App 0.11.78, Android-App 0.5.4.

## 0.56.79 – Markierfelder nur beim Darüberfahren
- Die Markierfelder erscheinen wieder nur an der Zeile unter dem Zeiger und an ausgewählten Einträgen – nicht mehr an
  allen Zeilen, sobald irgendetwas ausgewählt ist (Windows-App 0.11.77, Android-App 0.5.3).

## 0.56.78 – Layout anpassen
- Neu im Dateimanager unter „⋯ → Layout anpassen …“ (wie bei Arke): Schaltflächen der Befehlsleiste per Ziehen
  umsortieren oder auf „Zum Ausblenden hier ablegen“ ziehen; ausgeblendete per Klick zurückholen.
- Registerkarten oben oder links, Teile der Seitenleiste (Start, Favoriten, Papierkorb, Füllstand, Ansicht) ein-/ausblenden.
- „Fertig“ speichert, „Abbrechen“/Esc verwirft, „Alles zurücksetzen“ stellt den Standard her (Windows-App 0.11.76).

## 0.56.77 – Symbole mit Ordnervorschau, Werkzeuge je Bereich
- Ansicht „Symbole“: mit Vorschaubild ein kleines Typ-Symbol oben rechts (Markierfeld bleibt frei), ohne Vorschau ein
  großes Symbol mittig; Ordner mit Bildern oder Videos zeigen kleine Vorschaubilder auf dem Ordner (wie bei Arke).
- Mehrere Bereiche: jeder Bereich hat eigene Werkzeuge in seiner Adresszeile – Einfügen, neuer Ordner, Sortieren,
  Ansicht (Windows-App 0.11.75).

## 0.56.76 – Feinschliff wie Arke: Symbole, Fotos, Befehlsleiste
- Befehlsleiste: Sortieren als ⇅ mit Richtung, daneben Schnellwahl für Details, Symbole, Spalten und Fotos; ▾ öffnet
  das Ansichts-Menü.
- Ansicht „Symbole“: alle Symbole mittig, große Windows-Symbole, Vorschaubilder im echten Seitenverhältnis, Namen
  auf zwei Zeilen; Symbolgröße per Regler und Dichte wählbar.
- Ansicht „Fotos“: Bilder und Videos in Zeilen im echten Seitenverhältnis mit minimalem Abstand (Dichte und Bildgröße
  wählbar).
- Mehrere Bereiche: der aktive Bereich ist dezent markiert (feine Linie am Tab, Rahmen der Adresszeile).
- Ordner aus Favoriten, Adresszeile oder Schnellsprung öffnen den Ordnerbaum links bis dorthin (Windows-App 0.11.74).

## 0.56.75 – Papierkorb: dieser PC und Server getrennt
- Die Papierkorb-Ansicht zeigt in der Windows-App zwei Bereiche: „Dieser PC“ (Windows-Papierkorb aller Laufwerke)
  und „Server“ – jeweils mit Anzahl, Größe und eigenem „Leeren“, aufklappbar. Wiederherstellen und endgültig löschen
  funktionieren gemischt über beide Bereiche; die Größe in der Seitenleiste zählt beide zusammen (Windows-App 0.11.73).

## 0.56.74 – Dateimanager: Schnellsprung und Registerkarten links (Teil 3 der neuen Optik)
- Schnellsprung mit Strg+P (oder Strg+L): Ordner, Pfad oder Datei eintippen – Favoriten, zuletzt besuchte Ordner, Orte und
  Treffer aus dem aktuellen Ort; Enter öffnet, Strg+Enter in neuem Tab, Umschalt+Enter im Bereich daneben;
  mit „>“ Befehle (Start, Papierkorb, Bereiche, neuer Tab, ausgeblendete Elemente).
- Registerkarten wahlweise links in der Seitenleiste statt oben (Schalter im Ansichts-Menü, nach Bereichen getrennt)
  (Windows-App 0.11.72).

## 0.56.73 – Dateimanager: Ansichts-Menü, Spaltenansicht, Adresszeile (Teil 2 der neuen Optik)
- „Anzeigen“ öffnet ein Ansichts-Menü wie bei Arke: Layout als Kacheln (Details, Liste, Symbole, Spalten, Fotos, Medien),
  Dichte (Kompakt/Normal/Groß), Bildgröße per Regler, Schalter für Auswahlkästchen, ausgeblendete Elemente,
  Dateiendungen und Status. Das Menü bleibt beim Umschalten offen.
- Neue Ansicht „Spalten“: Ordner nebeneinander aufklappen, markierter Ordner zeigt seinen Inhalt daneben, markierte
  Datei eine Vorschau.
- Adresszeile: jeder Pfeil › klappt die Unterordner auf und springt mit einem Klick dorthin (Windows-App 0.11.71).

## 0.56.72 – Dateimanager: Seitenleiste, Startseite und Papierkorb (Teil 1 der neuen Optik)
- Seitenleiste: oben „Start“, Favoriten als kleine Kacheln, Eintrag „Papierkorb“ mit Größe, Füllstandsbalken unter
  Pools und Laufwerken.
- Startseite (Klick auf „Start“): Favoriten als Kacheln, Laufwerke und Pools mit Füllstand, zuletzt geöffnete Dateien.
- Neue Papierkorb-Ansicht für die Server-Pools: Name, ursprünglicher Ort, Löschzeitpunkt, Größe; einzelne oder alle
  Elemente wiederherstellen, endgültig löschen, Papierkorb leeren. Neu Gelöschtes merkt sich den Ursprungsort genau
  (Windows-App 0.11.70).

## 0.56.71 – Offline verfügbar: Rückfall, wenn der Explorer-Ordner streikt
- Windows-App: Lässt sich eine Datei im Explorer-Ordner nicht anheften (z. B. Windows-Fehler 363), landet sie stattdessen
  als normale Kopie im Ordner „RAIDPool offline“ und ist trotzdem offline verfügbar; sie wird beim Abgleich aktuell gehalten
  und lässt sich wie gewohnt wieder freigeben (Windows-App 0.11.69).

## 0.56.70 – Explorer-Einbindung: neue Server-Einträge kommen an
- Windows-App: Ordner, die im Explorer schon einmal geöffnet waren, bekamen nach einem Neustart der App keine neuen Einträge
  vom Server mehr (neue Unterordner und Dateien fehlten). Jetzt gleicht der Explorer-Dienst alle angelegten Ordner alle
  5 Minuten ab; ein Fehler in einem Ordner hält die anderen nicht mehr auf.
- „Offline verfügbar machen“ lässt den betroffenen Ordner bei Bedarf sofort abgleichen – auch für gerade erst auf dem
  Server angelegte Dateien (Windows-App 0.11.68).

## 0.56.69 – „Offline verfügbar machen“ in der Windows-App
- Mit Explorer-Einbindung meldete „Auf diesem PC offline verfügbar machen“ teils „0 Dateien“: die Zuordnung der Speicherorte
  wurde auf der Oberfläche abgewartet und lief ins Leere. Behoben; außerdem legt die App fehlende Platzhalter selbst an
  (Ordner, die im Explorer noch nie geöffnet wurden).
- Schlägt es fehl, kommt eine klare Meldung statt „0 Dateien“, und der Grund steht im Diagnose-Protokoll
  (Windows-App 0.11.66).
- Windows-App 0.11.67: fehlt der Platzhalter, steht im Diagnose-Protokoll, auf welcher Ebene und ob der Explorer-Dienst läuft.

## 0.56.68 – Entpacken in der Windows-App
- Windows-App: ZIP und RAR auf diesem PC werden mit wahlfreiem Zugriff entpackt – das klappt auch bei ZIPs, an denen der
  bisherige Weg scheiterte (nachgestellte Größenangaben, AES) (Windows-App 0.11.65).
- Entpacken schreibt Start und Fehler ins Diagnose-Protokoll (Ort, Dateiart, Fehlermeldung – ohne Dateinamen).

## 0.56.67 – Übertragungen zeigen, wohin der Server schreibt
- Solange etwas zum Server übertragen wird, zeigt die Übertragungsanzeige den SSD-Zwischenspeicher (Füllstand, noch freier
  Platz), ob er gerade auf die Platten verschiebt und ob neue Dateien wegen vollem Zwischenspeicher direkt auf die
  Platten gehen; dazu eine Warnung bei fast vollen Platten.
- KI-Schnittstelle: `nas_status` enthält je Pool den Zustand des SSD-Zwischenspeichers (Windows-App 0.11.64).

## 0.56.66 – Schnelleres Hochladen aus der Windows-App
- Windows-App: beim Übertragen vom PC auf den Server laufen bis zu drei Dateien gleichzeitig statt einer nach der
  anderen (Windows-App 0.11.63).
- Server: ein wiederholter Upload-Abschnitt wird sauber abgenommen und stört die Verbindung nicht mehr.

## 0.56.65 – Aktionsleiste über der Statuszeile, klare Symbole
- Die Aktionsleiste bei einer Auswahl sitzt in der Windows-Optik über der Statuszeile und verdeckt sie nicht mehr.
- Windows-App: Ausschneiden (Schere) und Einfügen (Klemmbrett) in der Befehlsleiste mit den Windows-Symbolen
  (Windows-App 0.11.62).

## 0.56.64 – Hochladen übersteht Verbindungsabbrüche
- Windows-App: reißt beim Hochladen die Verbindung ab („Error while copying content to a stream“), wird der Abschnitt
  bis zu viermal neu gesendet und die Übertragung läuft weiter (Windows-App 0.11.61).

## 0.56.63 – Windows-App: Warteschlange für PC ↔ Server
- Kopieren und Verschieben zwischen diesem PC und dem Server läuft als Auftrag in der Übertragungs-Warteschlange des
  Dateimanagers (Fortschritt, Restzeit, Abbrechen, „Fertige entfernen“) – wie im Browser. Keine Benachrichtigung und
  kein eigenes Fenster mehr je Datei.
- Der Dateimanager hängt beim Start einer solchen Übertragung nicht mehr (keine Wartezeit auf die Windows-Freigabe).
- Meldung „Liegt schon dort“ erschien fälschlich bei Übertragungen über Windows (Windows-App 0.11.60).

## 0.56.62 – Diagnose für Kopieren/Verschieben
- Fehler beim Kopieren oder Verschieben zwischen diesem PC und dem Server landen im Diagnose-Protokoll
  (Art des Ziels, Weg über Freigabe oder Schnittstelle, Fehlermeldung – ohne Datei- oder Ordnernamen) (Windows-App 0.11.59).

## 0.56.61 – Aktionsleiste verdeckt nichts mehr
- Ist bei einer Auswahl die Aktionsleiste unten eingeblendet, lassen sich die letzten Einträge der Liste darüber
  hochscrollen (Windows-App 0.11.58).

## 0.56.60 – Keine Bildlaufleiste in der Tab-Zeile
- Neben den Fensterknöpfen erschien eine überflüssige Bildlaufleiste der Tab-Zeile; sie ist weg (Windows-App 0.11.57).

## 0.56.59 – Auswahlfelder nur beim Darüberfahren
- Die Felder „Alle auswählen“ im Spaltenkopf und an den Gruppen erscheinen wie die Felder der Zeilen erst beim
  Darüberfahren oder wenn schon etwas ausgewählt ist; auf Touch-Geräten bleiben sie sichtbar (Windows-App 0.11.56).

## 0.56.58 – Mehrere Bereiche in Windows-Optik
- Tabs der Bereiche sehen jetzt aus wie bei einem Bereich (abgerundete Reiter, die in die Adresszeile übergehen).
- Befehlsleiste eckig, ohne Linie an der Oberkante.
- App-Fenster: eigene Titelzeile oben zum Festhalten und Verschieben, Doppelklick maximiert (Windows-App 0.11.55).

## 0.56.57 – Diagnose für Vollbild
- Diagnose-Protokoll vermerkt, welcher Vollbild-Knopf gedrückt wurde und ob der ganze Bildschirm geklappt hat,
  dazu die Version der Windows-App (Windows-App 0.11.54).

## 0.56.56 – Zwei Vollbild-Knöpfe
- Knopf oben: **Vollbild im Fenster** (Taste F). Knopf in der Bedienleiste und Doppelklick ins Bild: **Vollbild auf dem
  ganzen Bildschirm** (Esc beendet). Im Browser und in der Windows-App gleich (Windows-App 0.11.52).

## 0.56.55 – Player: schnelles Spulen, VLC ohne Hänger
- Schnelles Springen/Spulen bei umgewandelten Videos: Es wird erst geladen, wenn kurz nicht weiter gesprungen wird;
  bei einem Stolperer setzt der Player zweimal neu an, statt „kann nicht abspielen“ zu zeigen.
- **Windows-App 0.11.51**: VLC wird kurz nach dem Start im Hintergrund vorbereitet und nie mehr auf dem
  Fenster-Faden (das erste Laden dauerte bis zu 25 s und ließ die App hängen). MP4/MOV – auch vom PC – spielt immer
  der Browser direkt; VLC nur für Formate, die er nicht kann.

## 0.56.54 – Windows-App: Server-Videos ohne Stocken
- **Windows-App 0.11.50**: Videos, Bilder und Vorschaubilder vom Server laufen über den Zwischenserver der App
  (eigener Hintergrund-Faden) statt über die Anfragebehandlung der Oberfläche. Diese las die Daten auf dem
  Fenster-Faden – dadurch starteten Server-Videos langsam, stockten und die ganze App hing zeitweise.

## 0.56.53 – Windows-Symbole für Orte auf dem PC
- **Windows-App 0.11.49**: Desktop, Downloads, Dokumente, Bilder, Musik, Videos und Laufwerke zeigen in der
  Seitenleiste, bei den Favoriten und unter „Dieser PC“ genau die Symbole, die auch der Windows-Explorer verwendet.

## 0.56.52 – Duplikate: Papierkorb mit Vergleich
- Der Papierkorb der Duplikatsuche wurde nach dem Laden nicht angezeigt (falscher Reiter beim Nachzeichnen) – behoben.
  Zusätzlich gibt es oben einen Knopf „🗑 Papierkorb“, der direkt dorthin springt.
- **Vergleichen:** je Löschvorgang lässt sich anzeigen, welche Datei gelöscht wurde und welche mit gleichem Inhalt
  geblieben ist (durchsuchbar, seitenweise); einzelne Dateien lassen sich direkt zurückholen. Ab dieser Version wird
  die behaltene Datei beim Löschen gespeichert, für ältere Löschvorgänge über Größe und Ordner ermittelt.
- Ein Löschauftrag ergibt einen Eintrag im Papierkorb statt einen je Datei; frühere, dicht aufeinanderfolgende
  Einträge werden zu einem Löschvorgang zusammengefasst.

## 0.56.51 – Player-Protokoll abrufbar
- Diagnose-Protokoll des Players zusätzlich für Administratoren über die Schnittstelle abrufbar.

## 0.56.50 – Windows: Videos vom Server wie im Browser
- **Windows-App 0.11.48** („Automatisch“): Videos vom Server spielt die App wieder genau wie der Browser (der Server
  verpackt/wandelt bei Bedarf um). VLC spielt nur noch Dateien auf dem PC und offline verfügbare Kopien – und alles,
  wenn der Server nicht erreichbar ist.

## 0.56.49 – Player-Diagnose, Windows-App hängt nicht mehr
- **Diagnose-Protokoll des Players**: Browser, Windows- und Android-App melden Öffnen, gewählte Technik, Puffern,
  Fehler und Hänger an den eigenen Server (bleibt dort, `/data/diag`). Abrufbar über die KI-Schnittstelle
  (Werkzeug „app_logs“), damit Probleme ohne Rätselraten nachvollziehbar sind.
- **Windows-App 0.11.47**: Alle VLC-Aufrufe (Öffnen, Anhalten, Spulen …) laufen im Hintergrund – Zurückgehen oder
  Schließen des Players kann die App nicht mehr einfrieren. Ein Wächter notiert, falls die Oberfläche doch einmal hängt.
- **Android-App 0.5.1**: meldet VLC-Start und Fehler ebenfalls ins Diagnose-Protokoll.

## 0.56.48 – Sammlung sortieren: gemeinsamer Ordner für Zusatznamen
- Sind mehrere Namen als Zusatznamen eines Hauptnamens eingetragen, werden ihre Ordner beim Aufräumen in einen
  gemeinsamen Ordner mit dem Hauptnamen zusammengeführt – auch wenn es den noch nicht gibt.
- Ordner, die überwiegend Bilder enthalten, werden nie als Film einsortiert.

## 0.56.47 – Duplikate: bessere Namenswahl
- Beim automatischen Auswählen zählen UUIDs, lange Hex-Ketten und Auflösungen („1920x1080“) nicht mehr als
  aussagekräftiger Name; eine angehängte Zufallskennung wird erkannt und abgewertet.

## 0.56.46 – Duplikate automatisch auswählen
- Neues KI-Werkzeug dupes_auto: wählt für einen Ordner je Gruppe die Datei zum Behalten – bevorzugt außerhalb von
  „Zu entscheiden“/Ablage-Ordnern, mit dem aussagekräftigsten Namen (ohne Kopie-Endung, ohne Zufallskennung).
  Liegen sortierte Kopien bei verschiedenen Besitzern (z. B. zwei Personen-Ordnern), bleibt die Gruppe unberührt und
  wird als Konflikt gemeldet. Ohne apply nur Vorschau; Löschen nur mit Bestätigung, in den Papierkorb.
- Dieselbe Auswahl auch über die Programmschnittstelle (dupes/smart, dupes/smart_delete).

## 0.56.45 – KI-Schnittstelle: Duplikate
- Neue Werkzeuge: dupes_status und dupes_groups (Ergebnisse lesen, auch gefiltert nach Ordner); mit „Aktionen
  erlauben“ zusätzlich dupes_scan (gezielte Suche in Ordnern) und dupes_delete (in den Papierkorb, nur mit
  Bestätigung; je Gruppe bleibt immer eine Datei, Inhalt wird vorher byteweise verglichen).

## 0.56.44 – Sammlung sortieren: Bilderordner und Filmtitel
- Ein Filmordner zählt als Bilderordner, wenn er mehr als dreimal so viele Bilder wie Videos enthält (vorher nach
  Größe) – er kommt dann als Ganzes nach „Zu entscheiden/Unklar“ statt Datei für Datei aufgelöst zu werden.
- Filmtitel dürfen aus Allerweltswörtern der eigenen Wortlisten bestehen; nur technische Kennungen zählen nicht.
- Ordner unter „Zu entscheiden/Neue Darsteller“, die nur aus Allerweltswörtern, Nummern am Ende oder Kennungen ohne
  Vokale bestehen, gelten nicht mehr als Name.
- Serienfolgen: trägt die Datei selbst Datum und Titel, wird dieser Name verwendet; ein „com“/„net“ nach dem
  Seitennamen fällt beim Umbenennen weg.

## 0.56.43 – Sammlung sortieren: Filme nur mit echtem Titel
- Ein Film wird nur noch angelegt, wenn der Name als Titel taugt – nicht aus Nummern, Auflösungs-/Bitraten-Kennungen
  oder Zufallszeichen. Lange Videos ohne brauchbaren Namen kommen nach „Zu entscheiden/Langes Video ohne Titel“;
  früher so angelegte Filmordner werden dorthin aufgelöst.
- Vorhandene Filme werden nur noch über den vollständigen Titel (mit Zahlen, mind. 5 Zeichen) erkannt und nur für
  Videos – Bilder landen nie unter Filme.
- Teile „Titel_1“, „Titel_2“ … gehören zu einem Film; Release-Gruppen am Ende des Namens gelten nicht als Darsteller.
- Wörter, die überwiegend aus Ziffern bestehen, gelten nicht mehr als aussagekräftig.
- Filmordner, in denen überwiegend Bilder liegen, kommen nach „Zu entscheiden/Unklar“.

## 0.56.41 – Sortieren: Korrekturen merken
- In der Vorschau einer Sammlung hat jeder Eintrag **„Merken als …“ Darsteller / Serie / Film**: Kennwort aus dem Namen
  (vorgeschlagen, änderbar) und Ziel-Name angeben – die Korrektur gilt ab sofort für alle Einträge mit diesem Kennwort,
  die Vorschau wird gleich neu erstellt. Darsteller werden als Zusatzname gespeichert, Serien und Filme unter
  „Gemerkt“ im Profil (dort auch löschbar). Gemerktes geht allen anderen Hinweisen vor.
- Auch über die KI-Schnittstelle (`sorter_learn`).

## 0.56.40 – Sortieren: neue Profilart „Sammlung sortieren“
- Neben den Regel-Profilen gibt es **„+ Sammlung sortieren“**: feste Einteilung in **Darsteller** (Videos/Bilder),
  **Serien** (Folgen direkt im Serienordner, ohne Unterordner), **Filme** (alle Teile eines Films in einem Ordner) und
  **Zu entscheiden** mit Grund („Mehrere Darsteller“, „Neue Darsteller“, „Serie oder Film“, „Unklar“).
- Statt „erste passende Regel gewinnt“ wird jeder Eintrag erst verstanden: bekannte Namen und Zusatznamen,
  Seiten/Studios, Datum, Release-Angaben, Teile (CD1/CD2, Szene, „(1)/(2)“), Folgennummern, die über den ganzen Bestand
  wiederkehren, und – nur wenn sonst nichts hilft – die Länge eines Videos (ab einstellbarer Minutenzahl ein Film).
- Die vorhandenen Ordner sind das Gedächtnis: Was in Darsteller, Serien und Filme liegt, gilt beim nächsten Lauf als
  bekannt. „Zu entscheiden“ wird bei jeder Vorschau nochmal geprüft.
- Serienfolgen können einheitlich benannt werden („2014-03-27 Titel.mp4“); frühere Folgen-Ordner werden aufgelöst,
  Kürzel-Ordner bekannter Seiten zusammengeführt, Darsteller- und Filmordner aufgeräumt. Beiwerk wie `.nfo` und
  Samples bleibt liegen und fällt mit „Leere Ordner entfernen“ weg. Alles lässt sich rückgängig machen.

## 0.56.39 – Sortieren: leere Ordner entfernen
- Neue Profil-Option **„Leere Ordner entfernen“**: Nach dem Verschieben werden in Quelle, „Zu entscheiden“, Serien-,
  Namens- und Aufräum-Ordnern alle leeren Unterordner entfernt – auch solche, die schon vorher leer waren. Die Ordner
  selbst bleiben. Liegen nur noch Dateien wie `Thumbs.db` darin, kommen sie in den Papierkorb des Pools. Die Vorschau
  nennt die betroffenen Ordner, der Lauf meldet die Anzahl; Rückgängig stellt alles wieder her.

## 0.56.38 – Sortieren: bekannte Seiten direkt als Serie
- Folgen von Seiten aus der Liste „Seiten/Studios“ kommen direkt in den Serienordner (z. B. `Serien/SeiteA`) statt
  unter „Zu entscheiden“; unbekannte Serien landen weiter dort.
- Ordner bekannter Seiten, die noch unter „Zu entscheiden“ oder unter einem Kürzel liegen („sa“, „SeiteA“), werden in
  den Serienordner zusammengeführt.

## 0.56.37 – Sortieren: nicht Erkanntes nochmal prüfen
- Ein Profil prüft bei jeder Vorschau auch den Rest-Ordner und „Zu entscheiden“ der Serien nochmal mit den aktuellen
  Regeln und Listen; was jetzt passt, wird mit einsortiert, der Rest bleibt liegen. Fertige Serienordner (mit
  Folgen-Ordnern) bleiben unberührt. Abschaltbar je Profil – ein zweites Profil zum Nachsortieren ist nicht mehr nötig.
- Neuer Knopf **„Nicht Erkannte nochmal prüfen“**: Vorschau nur für diese Ordner, z. B. nach dem Ergänzen der Listen.

## 0.56.36 – Sortieren: Seitenliste immer aktuell
- Profile übernehmen die Liste „Seiten/Studios“ nicht mehr fest beim Speichern: Ist im Profil keine eigene Liste
  eingetragen, gilt immer die aktuelle Liste aus den eigenen Wortlisten.
- Releases werden auch ohne technische Angabe erkannt, wenn zwei Kennwörter vorkommen; eine laufende Nummer vorne im
  Titel („424 Titel …“) gehört nicht zum Seriennamen.

## 0.56.35 – Sortieren: Serien zuverlässiger, eigene Listen in der Oberfläche
- **Eigene Wortlisten** lassen sich im Reiter „Sortieren“ ansehen, bearbeiten, importieren und exportieren (Karte
  „Eigene Wortlisten“, auch über die KI-Schnittstelle). Sie liegen weiterhin nur auf dem Server.
- Ordner, die gerade sortiert werden, gelten nicht mehr als vorhandene Serie oder bekannter Name – „Serien/Zu
  entscheiden“ lässt sich damit selbst als Quelle nachsortieren.
- Neu erkannte Namen führen nicht mehr zu „mehrere Namen“; nur vorhandene Ordner zählen dafür.
- Serien besser erkannt: „Titel (1)“/„Titel (2)“ nebeneinander, „Titel #4“, Seitennamen aus bis zu drei Wörtern vor
  einem Datum. Ordner einer Folge werden – wie Releases – direkt in den Folgen-Ordner geleert.

## Windows-App 0.11.46
- „Update installieren“ prüft immer frisch, welche Version es gibt – eine früher gemerkte, inzwischen nicht mehr
  vorhandene Version führt nicht mehr ins Leere.

## 0.56.34 – Sortieren: neutrale Grundeinstellung
- Das Programm bringt nur noch neutrale Wortlisten mit; eigene Listen und Seiten liest das Sortieren aus
  `/data/sorter-lists.json` auf dem Server. Beispiele in Oberfläche, Doku und Tests neutral.

## 0.56.33 – Sortieren: eigene Listen auf dem Server
- Wortlisten und Seitenliste des Sortierens werden einmalig auf dem Server abgelegt (`/data/sorter-lists.json`) und
  von dort gelesen. Sie bleiben bei allen Updates erhalten; das Sortieren arbeitet unverändert.
- **Android-App 0.5.0**: neue interne App-Kennung – die alte App einmal deinstallieren, die neue installieren und neu koppeln.

## 0.56.32 – Aufgeräumt
- Beispiele und Testdaten in Oberfläche und Dokumentation neutral gehalten (example.com, 192.168.1.x).

## 0.56.31 – Sortieren: Seiten mit Datum und Kürzeln
- Namen im Stil „seite.JJ.MM.TT.darsteller.titel“ werden auch ohne Kennwort/Release-Angaben als Folge der Seite erkannt
  („sb.14.03.27.max.muster.der.gaertner“ → Serie, Folge „2014-03-27 max muster der gaertner“).
- Seitenliste mit Kürzeln: „SeiteB|sb“ – alle Schreibweisen landen in derselben Serie. Mehrere Seiten lassen sich so
  auch zu einer Serie zusammenfassen („SeiteB|sb|SeiteC|sc“).

## 0.56.30 – Sortieren: Release-Teile als Folgen
- Releases mit mehreren Teilen werden auf Folgen verteilt: Unterordner `CD1`/`CD2` (auch Disc/Part), Dateinamen mit
  „…cd2“ oder Buchstaben am Ende („…a“, „…b“ bei sonst gleichem Namen) → Folge 01, Folge 02 … Beiwerk wie `.nfo`
  kommt in die erste Folge.

## 0.56.29 – Sortieren: Vorschau mit Fortschritt
- Die Vorschau wird im Hintergrund erstellt. Solange sie läuft, zeigt der Reiter eine Karte mit Drehsymbol, der
  aktuellen Phase (Ordner einlesen, neue Namen suchen, Einträge zuordnen, Aufräumen …), Fortschritt und Laufzeit;
  der Knopf zeigt „Vorschau wird erstellt …“. Die Seite darf währenddessen verlassen werden, danach springt die
  Ansicht zur fertigen Vorschau. Lange Vorschauen brechen nicht mehr an Zeitlimits ab.

## 0.56.28 – Sortieren: Unterordner auflösen, Releases, Seiten
- **Aufräumen löst Unterordner auf:** In Darsteller- bzw. Personenordnern bleiben nur die Typ-Ordner (Bilder,
  Videos, Dokumente …); Dateien aus anderen Unterordnern – auch tiefer und innerhalb der Typ-Ordner – kommen nach Typ
  dorthin, falsch abgelegte (Bild im Videos-Ordner) ebenso. Reine Bildordner bleiben als Bilderserie unter `Bilder`
  (abschaltbar). Bleiben nur Dateien wie `Thumbs.db` übrig, kommen sie in den Papierkorb des Pools
  (`.nas-recycle/Sortieren/…`) und der Ordner fällt weg – Rückgängig holt alles zurück.
- **Releases erkennen** (Regel „Mehrteilige“): „Kleiner.Held.Kennwort.DVDRip.XviD-Gruppe“ → Serie „Kleiner Held“, Folge 01
  (DiSC2/CD2 → Folge 02); „Seite.14.04.04.Darsteller.Titel.1080p.MP4-Gruppe“ → Serie „Seite“, Folge
  „2014-04-04 Darsteller Titel“. Der Inhalt eines Release-Ordners kommt direkt in den Folgen-Ordner.
- **Seiten/Studios als Serie:** Titel, die mit einer bekannten Seite oder einem vorhandenen Serienordner beginnen
  („seite-a blaue stunde-lrg“), werden zur Folge dieser Serie („Seite-A/blaue stunde“). Liste anpassbar.
- **Benutzernamen** vorne im Titel („NutzerBeispiel - …“) bekommen schon beim ersten Vorkommen einen eigenen Ordner.

## 0.56.27 – Sortieren: Namen überall und in jeder Schreibweise
- Bekannte Namen werden irgendwo im Titel gefunden – auch mit anderer Schreibweise: Groß/klein, mit oder ohne
  Leer- und Sonderzeichen dazwischen („Klara.Sonne“, „klara_sonne“), doppelte Buchstaben („Marinaa“) und
  längere Namen auch mitten im Wort („xxKlaraSonneVideo“).
- Neue Namen werden nicht mehr nur vorne erkannt: Ein Name, der in mehreren Titeln wiederkehrt (meist vorne oder
  hinten, z. B. „… KlaraSonne 720p“), bekommt einen eigenen Ordner – alle Schreibweisen landen im selben.
  Allerweltswörter aus Titeln zählen nicht.

## 0.56.26 – Sortieren: Ordnernamen und neue Namen
- **Ordnernamen nutzen:** Sagt ein Dateiname nichts aus (Nummern, Zufallszeichen wie `0gmmqg19…_source`, `IMG_0104`)
  oder passt keine Regel, zählt der Name des Ordners darüber.
- **Ordner öffnen:** Passt ein Ordner als Ganzes nirgends hin, wird sein Inhalt einzeln einsortiert (Tiefe einstellbar,
  Standard 2). Was dann noch übrig ist, bleibt im Ordner und geht mit ihm in den Rest; ganz geleerte Ordner werden
  entfernt (Rückgängig stellt sie wieder her).
- **Neue Namen anlegen** (Regel „Bekannte Namen“): wiederkehrende Namen vorne im Titel („NutzerBeispiel - …“), Namen mit
  Datum („kanal-2020-09-30 …“) und Ordner, die wie ein Name heißen, bekommen einen eigenen Ordner, z. B. unter
  `Zu entscheiden`. Ab wie vielen Treffern, ist einstellbar; beim nächsten Lauf zählen die angelegten Ordner als bekannt.
  In der Vorschau mit dem Hinweis „neuer Name“.

## 0.56.25 – Sortieren: Export/Import und KI-Schnittstelle
- Sortier-Profile lassen sich als Datei **exportieren** und wieder **importieren** (Knöpfe neben „+ Neues Profil“),
  z. B. zum Sichern oder für einen anderen RAIDPool. Import legt ein neues Profil an; gibt es den Pool aus der Datei
  nicht, wird der aktuelle genommen.
- **KI-Schnittstelle:** neue Werkzeuge `sorter_status`, `sorter_profile`, `sorter_items`, `sorter_export_profile`
  (nur lesen) sowie mit „Aktionen erlauben“ `sorter_save_profile`, `sorter_import_profile`, `sorter_preview`,
  `sorter_adjust`, `sorter_apply`, `sorter_cancel` und `sorter_undo`. Verschieben und Rückgängig nur mit
  ausdrücklicher Bestätigung, Löschen weiterhin nie; jeder Aufruf steht unter „Letzte Aufrufe“.

## 0.56.24 – Sortieren
- Neuer Reiter **Sortieren**: Ordner nach Regeln aufräumen – bekannte Namen (vorhandene Unterordner,
  Schreibweise egal, mit Zusatznamen), mehrteilige Titel (Teil/Part/Folge/S01E02 …), Muster und Dateityp,
  Sammelordner für den Rest. Auf Wunsch Typ-Ordner (Bilder/Videos …) und Aufräumen bestehender Ordner
  inklusive Zusammenführen doppelt benannter Ordner.
- Vorschau aus dem Datei-Index ohne Plattenzugriff: Zusammenfassung, vollständige Liste alt → neu (CSV),
  einzelne Einträge abwählen oder umleiten, Vorschläge für ähnliche Ordnernamen und häufige Namensteile.
- Verschoben wird erst nach Freigabe, ohne Überschreiben; jeder Lauf ist protokolliert und lässt sich
  rückgängig machen.

## 0.56.23 – Player-Feinschliff
- Bedienleiste sitzt bei „Füllen“ und „Original“ wieder genau auf dem Bild (auch nach dem Umschalten während der
  Wiedergabe); eckige statt runder Ecken, passend zum Video.
- Spul-Vorschau: Gibt es für eine Stelle kein Bild, steht nur die Zeit da statt eines falschen Bildes.
- **Windows-App 0.11.43**: VLC wird jetzt tatsächlich mitgeliefert (fehlte im Installer) – Videos vom PC und offline
  starten.

## 0.56.22 – Windows: Videos starten wieder
- **Windows-App 0.11.42**: VLC findet seine Programmteile im installierten Paket; MP4/MOV (auch vom PC) spielt bei
  „Automatisch“ wieder der Browser direkt. Meldet sich VLC nicht, übernimmt nach wenigen Sekunden der Browser statt
  endlos „Video wird geladen“.
- Bedienleiste war bei „Original“-Größe winzig, solange die Videogröße noch unbekannt war – behoben.
- Vorschaubild beim Laden nicht mehr abgedunkelt/unscharf.

## 0.56.21 – Bilder wischen
- Bilder auf Handy und Tablet: nach links/rechts wischen = nächstes/voriges Bild (nicht, solange hineingezoomt ist).

## 0.56.20 – Android: Zurück im Player
- **Android-App 0.4.1**: Im Player-Vollbild bleiben die Navigationstasten sichtbar. Zurück schließt erst das
  Player-Menü, dann das Vollbild, dann den Player; die Statusleiste kommt danach zuverlässig wieder.

## 0.56.19 – Player: schneller Start, kein Hängen mehr
- Behoben: Videos, die das Gerät angeblich selbst kann (HEVC), aber dann doch nicht abspielt, ließen Browser bzw.
  Windows-App hängen (Endlosschleife) oder blieben bei „Video wird vorbereitet“. Jetzt merkt der Player das und lässt
  den Server für den Rest der Sitzung sicher umwandeln.
- Vorschaubilder beim Spulen bremsen den Server nicht mehr aus (nur wenn die Maus kurz ruht, immer nur eins, nur
  Schlüsselbilder).
- **Windows-App 0.11.39**: MP4/MOV starten bei „Automatisch“ wieder sofort ohne vorherige Analyse; Fehler im
  VLC-Unterbau bringen die App nicht mehr zum Absturz.

## 0.56.18 – Neuer Player: überall gleich, spielt alles
- Eigene RAIDPool-Bedienleiste statt der des Browsers – im Browser, in der Windows-App und in der Android-App gleich:
  Zeitleiste mit Vorschaubild beim Spulen, Vor/Zurück, Tempo, Lautstärke, Bild im Bild, Vollbild. Blendet sich beim
  Abspielen aus. Handy: doppelt tippen links/rechts = 10 s zurück/vor, Einstellungen als Blatt von unten.
- Tonspur und Untertitel wählbar (z. B. Deutsch AC3 / Englisch DTS, SRT-Untertitel) – auch im Browser.
- Beim Laden erscheint das Vorschaubild statt einer grauen Fläche.
- **Android-App 0.4.0**: VLC spielt unsichtbar unter der Bedienleiste – jedes Format, offline vom Handy, von SD-Karte/USB
  und vom Server, ohne Umwandeln. Die Frage „umwandeln?“ beim Offline-Speichern entfällt.
- **Windows-App 0.11.38**: Video-Unterbau umschaltbar (Dateimanager → ⋯ → Wiedergabe): Automatisch, VLC oder ffmpeg.
  Mit VLC sitzt die Leiste fest unter dem Bild; offline und Dateien auf dem PC spielt immer VLC.

## 0.56.17 – Ein Player überall
- Videos laufen wieder überall im gewohnten RAIDPool-Player – im Browser, in der Windows-App und in der Android-App
  gleich, egal ob MP4, MKV, AVI oder HEVC. Der eingebaute VLC-Player der Apps ist wieder entfernt.
- Weniger Umwandeln: Das Gerät meldet, was es selbst abspielen kann (HEVC/H.265, VP9, AV1). Dann verpackt der Server
  das Video nur um (fast keine Last, volle Qualität, sofortiger Start) statt es neu zu berechnen. HEVC-MP4 von
  Handy/Kamera läuft auf passenden Geräten sogar direkt.
- **Windows-App 0.11.37**: ohne VLC-Player (wieder normal gebaut). **Android-App 0.3.1**: ohne VLC-Player, wieder eine
  einzige, kleinere APK.

## 0.56.16 – Windows: eingebauter Player
- **Windows-App 0.11.36**: Videos laufen im eingebauten Player (libVLC) – MKV, AVI, HEVC, DTS, AC3 … direkt, ohne
  Umwandeln auf dem Server. Zu Hause über die Freigabe, unterwegs über die App, offline und vom PC direkt. Tonspur,
  Untertitel, Tempo, Warteschlange, Vollbild (F / Doppelklick), Leertaste, Pfeiltasten ±10 s.

## 0.56.15 – Android: eingebauter Player
- Android-App 0.3.0 spielt Videos im eingebauten Player (VLC) – ohne Umwandeln auf dem Server. Der QR-Code lädt die
  passende Datei für das Handy (arm64).

## 0.56.14 – Android: Dateimanager und Kartensicherung
- **Android-App 0.2.0**: Handy, SD-Karte, USB-Stick und SSD als Orte „Dieses Gerät“ (Kopieren/Verschieben auch zum
  Server); neue **Kartensicherung** für Kamerakarten mit Index je Karte, Status Handy/Server/SSD, Server-Übertragung im
  WLAN (mobil nur von Hand mit Warnung), „Kopie auf dem Handy löschen“ und „Karte leeren“ mit Sicherheitsabfragen.

## 0.56.13 – Android: Umwandeln nur auf Wunsch
- Android-App 0.1.5: Beim Offline-Speichern wird gefragt, ob nicht abspielbare Videos umgewandelt oder nur
  heruntergeladen werden sollen. Gestreamt wird weiterhin automatisch umgewandelt.

## 0.56.12 – Offline-Kopien von Videos für Handys
- Neu: RAIDPool wandelt Videos für Offline-Kopien (Android-App 0.1.4) auf Wunsch einmal in MP4 (H.264/AAC) um –
  so laufen MKV, AVI, HEVC usw. auf dem Handy auch ohne Verbindung. Die umgewandelte Datei bleibt drei Tage für
  weitere Geräte liegen (unter /data/video-offline), dann wird sie gelöscht.

## 0.56.11 – Videos starten zuverlässiger
- Während ein Video lädt, zeigt der Betrachter das Vorschaubild und „Wird geladen …“ bzw. „Wird gepuffert …“.
- Startet ein Video nicht (Format, das das Gerät nicht kann), wandelt der Server es nach 15 Sekunden automatisch um.
- Android-App 0.1.3: kein graues Platzhalterbild mehr, Video-Vollbild.

## 0.56.10 – Android: Übertragungen
- **Android-App 0.1.2**: Übertragungen aufs Gerät (Öffnen, Teilen, Herunterladen, Offline) erscheinen wie am PC unter
  „Übertragungen“ mit Fortschritt und lassen sich abbrechen; Hinweise überdecken die Aktionsleiste nicht mehr.

## 0.56.9 – Android: offline verfügbar
- **Android-App 0.1.1**: „Offline verfügbar machen“ und „Nicht mehr offline“ im Menü von Dateien und Ordnern; das
  Geräte-Symbol zeigt in Liste und Statusspalte, was auf dem Handy liegt.

## 0.56.8 – Android-App per QR-Code
- **QR-Code zum Installieren der Android-App** unter Freigaben → Weitere Zugriffsarten → Windows-App, Android-App und
  Handy: mit der Handy-Kamera scannen, die neueste App wird direkt heruntergeladen.

## 0.56.7 – Vorbereitung für die Android-App
- **Android-App (neu, erste Version 0.1.0)**: Handy-Oberfläche mit Suche, Pfad-Chips, zweizeiliger Liste, Plus-Knopf und
  Leiste unten; Tablet mit Leiste links; Desktop-Modus (DeX, Pixel, Motorola) wie am PC. Optik „Android (Material You)“
  oder RAIDPool. Download unter Freigaben → Weitere Zugriffsarten → Windows-App, Android-App und Handy.
- Begleitdateien: Handy-Liste zeigt sie eingerückt wie am PC.

## 0.56.6 – Umbenennen von Gruppen
- **Ein Rückgängig für alles**: Wurden beim Umbenennen die Begleitdateien mit umbenannt, macht ein Rückgängig alle
  zusammen rückgängig.
- **Ausgeklappt nur die eine Datei**: Ist eine Gruppe aufgeklappt, wird nur die angeklickte Datei umbenannt;
  zugeklappt wandern die Begleitdateien mit.

## 0.56.5 – Begleitdateien unter Bildern und Videos
- **Zusammengehörige Dateien wie bei RAW**: Info-, Index- und Vorschaudateien hängen eingerückt (↳) unter ihrem Bild
  oder Video – z. B. DJI-LRF/SRT, GoPro-LRV/THM, XMP, AAE, Google-JSON, Untertitel, Poster/Fanart, Live-Fotos (HEIC + MOV).
- **Umschalter „Nur Hauptdateien / Alle Dateien“** in der Befehlsleiste. Jede Gruppe lässt sich zusätzlich einzeln über
  das Schildchen (› +2) auf- und zuklappen.
- Eingeklappte Begleitdateien gehen beim Kopieren, Verschieben, Löschen, Herunterladen und Ziehen mit; Umbenennen der
  Hauptdatei benennt sie mit um.

## 0.56.4 – Archive wie Ordner öffnen
- **ZIP, 7z, RAR, TAR per Doppelklick öffnen** – wie in Windows: das Archiv wird wie ein Ordner angezeigt, nichts wird
  entpackt. Dateien darin lassen sich ansehen, abspielen oder mit dem Windows-Programm öffnen (schreibgeschützt).
  Funktioniert auf dem Server und in der Windows-App (0.11.24) auch für Archive auf dem PC.
- **„RAIDPool auf diesem PC“ entfällt ganz** – ohne Verbindung zeigen die normalen Server-Orte, was offline auf dem PC
  verfügbar ist (wie OneDrive ohne Netz).

## 0.56.3 – Seitenleiste zeigt keine gelöschten Ordner mehr
- **Ordnerbaum bleibt aktuell**: Ordner, die gelöscht oder verschoben wurden – auch von außen (Windows-Freigabe,
  Import-Dienste, anderes Fenster) –, verschwinden aus der Seitenleiste. Aufgeklappte Zweige werden alle 30 s und beim
  Zurückkehren ins Fenster mit dem Server abgeglichen; neue Ordner erscheinen ebenso.
- **Kein „Nicht gefunden“ mehr**: Wird ein Ordner geöffnet, den es nicht mehr gibt, öffnet sich der nächste vorhandene
  übergeordnete Ordner mit einem kurzen Hinweis; Favoriten auf nicht mehr vorhandene Ordner werden entfernt.
  Windows-App 0.11.23.

## 0.56.2 – Umbenennen in der Seitenleiste, Fehlerbehebung
- **Behebt einen Fehler aus 0.56.1**, durch den der Dateimanager nicht starten konnte.
- „RAIDPool auf diesem PC“ erscheint unter „Dieser PC“ nur noch, wenn der Server nicht erreichbar ist (sonst doppelt; Windows-App 0.11.22).
- **Umbenennen in der Seitenleiste**: geöffneten Ordner im Ordnerbaum kurz darauf noch einmal anklicken – der Name wird
  zum Eingabefeld (Eingabe = übernehmen, Esc = abbrechen). Bei Favoriten ändert das nur den angezeigten Namen.
  Windows-App 0.11.21.

## 0.56.1 – Ordnerbaum startet eingeklappt
- Jedes neue Fenster startet mit komplett eingeklapptem Ordnerbaum (wie der Explorer); Ordner klappen sich beim
  Navigieren nicht mehr von selbst auf – nur der Pfeil klappt auf und zu. Windows-App 0.11.20.

## 0.56.0 – Aktionsleiste wirklich ohne Bildlaufleiste
- Die Windows-Optik hat die Bildlaufleisten der Aktionsleiste und der Tab-Zeilen wieder eingeschaltet – jetzt sind sie
  dort in jeder Optik aus. Windows-App 0.11.19.

## 0.55.9 – Aktionsleiste ohne Bildlaufleisten
- Die Leiste unten bei markierten Dateien (Öffnen, Herunterladen, Kopieren …) zeigt keine Bildlaufleisten mehr; passt
  sie nicht ganz, lässt sie sich mit dem Mausrad seitlich schieben. Windows-App 0.11.18.

## 0.55.8 – Mehrere Bereiche: Fenster greifen, Bildlaufleisten
- App-Fenster: In der Befehlsleiste bleibt immer eine freie Stelle zum Greifen und Verschieben des Fensters – auch mit
  zwei/drei Bereichen.
- Überflüssige Bildlaufleisten weg: in der Tab-Zeile der Bereiche und waagerecht unten in der Liste.
  Windows-App 0.11.17.

## 0.55.7 – Mehrere Bereiche: Breite ziehen, Kopfzeile
- **Schieber zwischen den Bereichen** (zwei/drei nebeneinander): Breite ziehen, Doppelklick = gleich breit.
- App-Fenster mit mehreren Bereichen: Befehlsleiste endet vor den Fensterknöpfen („Löschen“ wird nicht mehr verdeckt).
- Schmale Bereiche: Adresszeile zeigt nur den aktuellen Ordner statt abgeschnittener Teile; Ziehen/Zoom stehen nur
  einmal (im letzten Bereich), die Anzahl der Elemente bleibt lesbar.
- Ordnersymbole mit Typ-Abzeichen stehen in der Windows-Optik bündig. Windows-App 0.11.16.

## 0.55.6 – Player: Vollbild richtig
- Windows-App 0.11.15:
  - Vollbild-Taste oben (⤢, F): **Vollbild im Fenster** – nur Bild/Video mit dessen Bedienung; fährt der Zeiger
    nach oben, erscheinen Leiste und Fensterknöpfe wieder. Esc beendet.
  - Vollbild-Taste im Video unten: **ganzer Bildschirm** (vorher nur das Fenster).

## 0.55.5 – Bildlaufleiste bedienbar
- Windows-Optik: Der Griff zum Ändern der Breite lag über der Bildlaufleiste der Liste – jetzt liegt er daneben.
  Windows-App 0.11.14.

## 0.55.4 – Ordnertypen, Favoriten sortieren
- **Ordnertypen** (wie „Ordner anpassen“ im Explorer): Bilder und Fotos, Videos und Filme, Musik und Hörbücher,
  Dokumente, Downloads, Projekte und Code, Arbeit, Backups, Archiv, Spiele, Programme, Geteilt, Smart Home, Allgemein.
  Werden am Namen automatisch erkannt und lassen sich per Rechtsklick → „Ordnertyp …“ festlegen. Das Ordnersymbol
  bekommt ein passendes Abzeichen (in Liste, Ordnerbaum und Favoriten); bei Bildern/Videos öffnet ein ausdrücklich so
  eingestellter Ordner gleich als Kacheln.
- **Favoriten**: Symbol richtet sich nach dem Ordnertyp; Reihenfolge per Ziehen (mit Einfügestrich) oder Rechtsklick
  „Favorit nach oben/unten“. Windows-App 0.11.13.

## 0.55.3 – Kopfleiste und Plattenkarten
- Die obere Leiste ist wieder undurchsichtig – beim Scrollen schiebt sich der Inhalt nicht mehr sichtbar dahinter
  (bei Glas-Optik milchig unscharf).
- Plattenkarten: lange Namen werden nicht mehr zeichenweise umbrochen; Abzeichen (System, SMART, schläft) rutschen bei
  wenig Platz in die nächste Zeile.

## 0.55.2 – Windows-Symbole im App-Dateimanager
- Windows-App 0.11.11: Datei- und Ordnersymbole aus Windows wurden im App-Dateimanager nicht ausgeliefert (kaputte
  Bilder) – behoben. Klappt ein Windows-Symbol einmal nicht, erscheint das eigene Symbol statt eines kaputten Bildes.

## 0.55.1 – Markierungsfelder
- Ist etwas markiert, bleiben die Markierungsfelder sichtbar, solange der Zeiger über der Liste ist (zum Weitermarkieren);
  verlässt er die Liste, bleiben nur die der markierten Einträge. Windows-App 0.11.6.

## 0.55.0 – Markierungsfelder wie im Explorer
- Markierungsfelder erscheinen nur noch bei markierten Einträgen und beim Darüberfahren – auch wenn schon etwas
  markiert ist (vorher wurden dann alle eingeblendet). Windows-App 0.11.5.

## 0.54.9 – App-Fenster ohne Seiten-Bildlaufleiste
- Windows-App (0.11.4): Die Bildlaufleiste der ganzen Seite oben rechts neben den Fensterknöpfen ist weg.

## 0.54.8 – Lokale Videos sofort
- Windows-App (0.11.3): Videos, Musik und Bilder auf diesem PC lädt der Player direkt aus dem Ordner statt über den
  Umweg durch die App – sie starten sofort, Spulen geht ohne Wartezeit.

## 0.54.7 – Player im App-Fenster
- Windows-App (0.11.2): Player/Betrachter, Editor und Terminal lassen oben rechts Platz für Minimieren/Maximieren/
  Schließen – keine Überlagerung mehr; ihre Kopfzeile dient zugleich zum Verschieben des Fensters.

## 0.54.6 – Dateiendungen, RAIDPool im Explorer (Vorschau)
- **Dateiendungen ein/aus** (Zahnrad im Spaltenkopf bzw. „Anzeigen“): ausgeblendet wie im Explorer; beim Umbenennen
  steht der volle Name da, markiert ist nur der Teil vor der Endung (Markierung lässt sich erweitern).
- **Windows-App 0.11.0 – RAIDPool im Explorer (Vorschau, im Tray einschaltbar)**: wie OneDrive erscheint „RAIDPool“
  links im Explorer, mit allen Orten des Servers als Platzhalter. Dateien laden beim Öffnen von selbst (Videos auch
  stückweise), Status-Symbole und „Immer auf diesem Gerät behalten“ / „Speicherplatz freigeben“ kommen von Windows.
  Neue, geänderte, umbenannte und gelöschte Dateien gehen an den Server (Gelöschtes dort in den Papierkorb).
  Der Ordner ist zugleich der Offline-Ordner der App – „Offline verfügbar machen“ im RAIDPool-Dateimanager heftet dort
  an; bisherige Offline-Dateien werden übernommen.

## 0.54.5 – „Dieser PC“
- **„Dieser PC“ / Übersicht** wie im Explorer: Klick auf „Dieser PC“ in der Seitenleiste (im Browser auf die erste
  Überschrift), „Nach oben“ aus einem Laufwerk oder der erste Teil der Adresszeile öffnet eine Übersicht aller Orte –
  Ordner, Geräte und Laufwerke mit Füllstandsbalken (rot, wenn fast voll), Cloud, Freigaben und Netzwerk.
- Windows-App 0.10.2 bringt das auch in den App-Dateimanager.

## 0.54.4 – Umbenennen wie im Explorer, unterer Bereich
- Windows-App 0.10.1 bringt beides auch in den App-Dateimanager.
- **Umbenennen direkt in der Liste**: markierte Datei kurz darauf noch einmal anklicken (oder F2) – der Name wird zum
  Eingabefeld, die Endung bleibt unmarkiert. Eingabe = übernehmen, Esc = abbrechen, Klick daneben = übernehmen.
- Windows-Optik: durchgehende Statusleiste – Navigationsbereich, Liste und Infobereich enden auf einer Linie;
  schmale Bildlaufleisten ohne Pfeile wie in Windows 11; im App-Fenster kein Rand mehr unten.

## 0.54.3 – Windows-App 0.10.0: eigene Oberfläche, später koppeln
- **Windows-App 0.10.0**:
  - Der Dateimanager nutzt immer die Oberfläche aus der App – unabhängig von der Server-Version und auch ganz ohne
    Server. Server-Anfragen laufen durch die App (Videos und große Dateien als Datenstrom mit Spulen).
  - **„Später koppeln“** im Einrichtungsassistenten: der Dateimanager funktioniert sofort für diesen PC, gekoppelt
    wird später über das Tray-Symbol („Server-Verbindung …“).
- Terminal aus dem App-Dateimanager verweist auf die RAIDPool-Verwaltung.

## 0.54.2 – Windows-Optik: Feinschliff
- „Löschen“ sitzt in der Windows-Optik und im App-Fenster neben „Infobereich“ (RAIDPool-Optik im Browser: weiter oben
  rechts).
- Mehrere Bereiche: Tabs und Adresszeile je Bereich im Windows-Stil, Trennlinie zwischen den Bereichen; im App-Fenster
  ist die Befehlsleiste zugleich die Titelleiste (keine leere Zeile mehr); in schmalen Bereichen klappt die Suche zum
  Symbol zusammen, damit der Pfad lesbar bleibt.
- Spaltenbreiten: selbst eingestellte Namensbreite wird beim Ausblenden überzähliger Spalten berücksichtigt – kein
  waagerechtes Scrollen und keine abgeschnittenen Spaltenköpfe mehr; Status-Spalte schmaler.

## 0.54.1 – Dateimanager ohne Titelleiste
- **Windows-App 0.9.2**: Der Dateimanager hat wie der Explorer keine eigene Titelleiste mehr – die Tabs sitzen ganz
  oben, die Tab-Zeile dient zum Verschieben (Doppelklick maximiert, Andocken an den Rand wie gewohnt), Minimieren/
  Maximieren/Schließen sitzen oben rechts im Windows-Stil. Die RAIDPool-Verwaltung behält ihre Titelleiste.

## 0.54.0 – Windows-Optik wie der Explorer
- Die Optik „Windows“ ändert jetzt nicht nur Farben, sondern sieht aus wie der Windows-11-Explorer: Tabs mit
  Übergangsrundung, flache Flächen mit Trennlinien, 30-px-Zeilen, Auswahl mit Akzentstrich, Befehlsleiste,
  Navigationsbereich, Statusleiste, Rechtsklick-Menü mit Symbolreihe (Ausschneiden, Kopieren, Umbenennen, Teilen,
  Löschen), Dialoge im Windows-Stil.
- In der Windows-App zusätzlich mit Windows-eigenen Ressourcen: Befehlssymbole aus „Segoe Fluent Icons“, Datei- und
  Ordnersymbole direkt aus Windows (wie im Explorer), Akzentfarbe und hell/dunkel vom System.
- **Windows-App 0.9.1**: liefert die Windows-Symbole für Dateitypen und Ordner.

## 0.53.9 – Windows-App 0.9.0: Dateimanager ohne Server
- Kleine Korrektur beim Start des Dateimanagers (Optik wurde vor dem Aufbau angewendet).
- **Windows-App 0.9.0**:
  - **Dateimanager funktioniert ohne Server**: die Oberfläche liegt der App bei. Ohne Verbindung öffnet er mit den
    Orten auf diesem PC, Cloud-Ordnern und „RAIDPool offline“ – mit Packen/Entpacken, Mediaplayer, Editor,
    Vorschaubildern. Server-Orte stehen ausgegraut da und kommen von selbst zurück, sobald der Server erreichbar ist.
  - **Offline-Änderungen werden nachgeholt**: Abgleich in beide Richtungen mit gemerktem Stand. Nur am PC geändert →
    hochladen, nur auf dem Server → herunterladen, beides → beide Fassungen behalten („(Konflikt PC …)“).
    Am PC neu angelegte Dateien gehen auf den Server, auf dem Server gelöschte wandern am PC in den Papierkorb.
    Auch „Nur diesmal geöffnete“ Dateien werden nachgeholt. Abgleich sofort, wenn der Server wieder da ist.

## 0.53.8 – Status-Spalte bündig
- Status-Symbole stehen auf festen Plätzen (Gerät · Server · Clouds) – fehlt eines, bleibt die Lücke, alles steht
  untereinander bündig.

## 0.53.7 – Status-Spalte, Tabs, Dateimanager als eigenes Programm
- **Status-Spalte** (wie bei OneDrive) erscheint jetzt in allen Server-Ordnern, nicht nur in gespiegelten.
- Tabs: im Windows-Design bündig mit der Leiste und einheitlichem Radius, im RAIDPool-Design als Pillen.
- In der Windows-App: Dateimanager mit dezentem Knopf „RAIDPool“; in der Verwaltung öffnet „Dateien ↗“ den
  Dateimanager.
- **Windows-App 0.8.0**:
  - **Dateimanager und RAIDPool sind zwei Programme**: eigene Verknüpfungen („RAIDPool Dateimanager“ mit
    Ordner-Symbol, „RAIDPool“), getrennte Taskleisten-Einträge, beide einzeln anheftbar.
  - Unterwegs in ein anderes Programm ziehen: Meldung mit „Offline verfügbar machen“ / „Nur diesmal“, danach liegt
    alles in der Zwischenablage (Strg+V).

## 0.53.6 – Dateimanager in voller Breite, Windows-App 0.7.1
- Der Dateimanager nutzt jetzt die ganze Fensterbreite (Ultrawide-Monitore).
- Windows-Pfad (\\SERVER\Freigabe\…) auch für Benutzer, die nur ihre Freigaben sehen.
- **Windows-App 0.7.1**:
  - „In Windows-Programm öffnen“ öffnet im Heimnetz direkt über die Freigabe wie der Explorer – nichts wird geladen.
    Fehlt die Anmeldung an der Freigabe, fragt Windows danach (oder es wird die IP verwendet).
  - Unterwegs kommt eine Meldung „Direktverbindung nicht möglich“ mit der Wahl: offline verfügbar machen oder nur
    diesmal öffnen.
  - Übertragungen vom/zum Server erscheinen in einem Fortschrittsfenster mit „Abbrechen“.
  - Ordner, die im Explorer (Fenster, Desktop, Taskleiste) geöffnet werden, bleiben im Explorer; nur Links aus anderen
    Programmen öffnen in RAIDPool.
  - Aus RAIDPool in andere Programme ziehen legt echte Dateien ab (wie aus dem Explorer), nicht nur den Namen.
  - OneDrive Privat und Geschäftlich werden unterschieden („OneDrive – Privat“, „OneDrive – Firma“).
  - **Selbst-Update**: neue Versionen werden erkannt und still installiert (Tray: „Nach Updates suchen“,
    „Updates automatisch installieren“) – das Setup muss nicht mehr von Hand laufen.

## 0.53.5 – Unterwegs über Home Assistant, Rechte pro Benutzer
- **Gekoppelte Geräte haben die Rechte des HA-Benutzers, der sie gekoppelt hat**: Nicht-Admins sehen nur ihre
  Freigaben (wie im Dateimanager). In der Geräteliste steht, zu wem ein Gerät gehört. Früher gekoppelte Geräte behalten
  alle Rechte – für Benutzerrechte einfach neu koppeln.
- RAIDPool meldet der App die Home-Assistant-Adresse für unterwegs (externe URL, sonst Nabu-Casa-Adresse) und die eigene
  RAIDPool-Adresse – die App übernimmt sie von selbst.
- Koppeln über die Home-Assistant-Anmeldung (ohne Code, auch unterwegs).
- **Windows-App 0.7.0**: unterwegs wahlweise über Home Assistant (Anmeldung im Browser wie bei der HA-Handy-App,
  inklusive Zwei-Faktor; Cloudflare, Nabu Casa, eigene Domain) und/oder eine eigene RAIDPool-Adresse – beides darf
  eingerichtet sein, die App wechselt selbst. Anmeldedaten werden mit Windows verschlüsselt gespeichert.

## 0.53.4 – Suche im Heimnetz robuster
- Antwort auf die Suche der Windows-App enthält die Adresse, über die der Fragende den Server erreicht (wichtig bei
  mehreren Netzen/VLANs).
- **Windows-App 0.6.1**: sucht zusätzlich über bekannte Namen (homeassistant.local …) und das eigene Netz auf Port 5010 –
  findet RAIDPool auch, wenn die Windows-Firewall die Antwort auf den Rundruf blockt.

## 0.53.3 – Koppeln ohne KI-Schnittstelle
- Neuer Bereich **Freigaben → „Windows-App und Handy“**: „Gerät koppeln“ schaltet den Zugang selbst ein – die
  KI-Schnittstelle muss dafür nicht mehr an sein. Danach findet die Windows-App RAIDPool im Heimnetz, und der QR-Code
  zum Koppeln des Handys erscheint. Die KI-Schnittstelle (/mcp) bleibt aus, solange sie nicht eingeschaltet ist.
- **Windows-App 0.5.1**: IP ohne Port (z. B. 192.168.1.5) wird automatisch zu :5010 ergänzt; klare Meldung, wenn unter
  der Adresse kein RAIDPool antwortet; Koppel-Fenster wird bei 125/150 % Skalierung nicht mehr abgeschnitten.

## 0.53.2 – Papierkorb wieder oben rechts
- Papierkorb als rote „Löschen“-Pille ganz rechts in der Tab-Zeile (bei mehreren Bereichen rechts in der Befehlsleiste);
  beim Ziehen groß, kräftig rot mit Leuchtrand: „Hierher ziehen = löschen“. Klick löscht wie bisher das Markierte.

## 0.53.1 – Papierkorb-Ablage, Explorer-Vorschaubilder
- Papierkorb in der Befehlsleiste: beim Ziehen groß und rot („Hierher ziehen = löschen“), auch ohne Auswahl als Ablageziel.
- **Windows-App 0.5.0**: Der Windows-Explorer zeigt für Fotos und Videos auf \\SERVER (oder verbundenen Laufwerken)
  die Vorschaubilder von RAIDPool – Windows muss große Dateien dafür nicht mehr übers Netz lesen. Lokale Dateien und
  andere Server bekommen weiter die Windows-Vorschau. Abschaltbar im Tray-Menü („Vorschaubilder im Explorer vom Server“);
  beim Deinstallieren wird alles zurückgesetzt.

## 0.53.0 – Dateimanager wie der Windows-Explorer aufgebaut
- **Mehr Platz für die Liste**: Tabs über die volle Breite, eine Zeile für Zurück/Vor/Hoch/Aktualisieren, Adresse und
  Suche, darunter eine Befehlsleiste (Neu, Hochladen, Ausschneiden, Kopieren, Einfügen, Umbenennen, Teilen, Löschen,
  Sortieren, Anzeigen, ⋯, Rückgängig, Bereiche, Infobereich). Die Ansichten (Liste, Details, Kacheln, Fotos, Medien)
  stehen unter „Anzeigen ▾“ zusammen mit versteckten Dateien, Status und Spalten.
- Spiegelung als kleiner Chip in der Befehlsleiste (mit „Alle auf den Server holen“, „Jetzt abgleichen“) statt Kasten.
- Ziehen-Modus und Zoom in der Statuszeile. Bei zwei/drei Bereichen: gemeinsame Befehlsleiste, Tabs und Adresse je Bereich.
- Schmale Fenster: Infobereich blendet sich aus; die Hauptleiste zeigt, was passt – der Rest steht unter „Mehr ▾“.

## 0.52.0 – Speicherorte: Server, Clouds, Gerät
- **Statusspalte im Dateimanager** (wie OneDrive im Explorer): je Datei, wo sie liegt – Server, OneDrive, Google Drive,
  Dropbox, pCloud, Box, dieser PC. Umriss = nur online, ausgefüllt = vorhanden, Abzeichen = wird übertragen, wartet,
  Abweichung, Problem, teilweise. Erklärung beim Darüberfahren und im Infobereich. Spalte im Zahnrad-Menü abschaltbar.
- **Ordner mit Clouds spiegeln** (Rechtsklick → „Mit Cloud spiegeln …“ oder Freigaben → Cloud): mehrere Clouds je Ordner,
  je Cloud beidseitig, nur zur Cloud oder nur von der Cloud. Abgleich alle 5 Minuten, aber nur wenn sich etwas geändert
  hat – schlafende Platten werden für die Prüfung nicht geweckt. „Jetzt abgleichen“ startet sofort.
  Bei Änderungen an zwei Orten: beide behalten (Standard), neueste gewinnt oder Server gewinnt.
- **Nur online**: Dateien können den Server verlassen und nur in der Cloud bleiben (Platz sparen). Sie stehen weiter im
  Dateimanager, sind aber für Plex, Immich und die Suche unsichtbar. „Auf den Server holen“ jederzeit, auch für einen
  ganzen Ordner. „Immer auf dem Server behalten“ schützt einzelne Dateien.
- **Eigene Symbole je Dienst** (Freigaben → Cloud → Symbole …), z. B. das offizielle Icon des Anbieters.
- **Windows-App 0.4.0**: „Auf diesem PC offline verfügbar machen“ / „Immer auf diesem PC behalten“ / „Platz freigeben“
  für Server-Dateien – Kopie im Ordner „RAIDPool offline“, Änderungen gehen von selbst zurück, unterwegs ohne Netz
  wird die Kopie geöffnet. OneDrive und Google Drive auf dem PC zeigen ihren Status mit denselben Symbolen.

## 0.51.0 – Cloud-Konten auf dem Server
- **OneDrive, Google Drive, Dropbox, pCloud, Box direkt auf dem Server** (Freigaben → Cloud): Konto verbinden, dann
  erscheint es im Dateimanager unter „Cloud“ wie ein Ordner – es wird nur geladen, was geöffnet wird; zuletzt Geöffnetes
  bleibt im Zwischenspeicher (einstellbar, Standard 5 GB). Funktioniert daheim und unterwegs, ohne dass ein PC läuft.
- **Aufträge**: Cloud → RAIDPool oder RAIDPool → Cloud, „Kopieren“ (löscht nie) oder „Spiegeln“ (Gelöschtes landet im
  versteckten Ordner `.raidpool-cloud-alt`), von Hand, stündlich, täglich oder wöchentlich zur gewünschten Uhrzeit.
  Fortschritt live, Fehler als Meldung.
- **Anmeldung**: in der Windows-App (0.3.0) vollautomatisch – Anmeldeseite öffnet sich im Browser, danach geht es von
  selbst weiter. Im Browser: Adresse der Rückleitungsseite einfügen. RAIDPool sieht nie das Passwort.
- Abgelaufene Anmeldung wird erkannt („Neu anmelden“ behält Name und Aufträge).
- Aktuelles rclone im Add-on.

## 0.50.0 – Koppeln per QR-Code, Suche im Heimnetz, Explorer-Ersatz
- **Koppeln per QR-Code**: Bei „Gerät koppeln“ erscheint neben dem Code ein QR-Code. Mit dem Handy scannen koppelt das
  Handy und öffnet RAIDPool dort direkt (Heimnetz und – wenn eingerichtet – unterwegs). Den Link kann man auch in der
  Windows-App einfügen.
- **RAIDPool im Heimnetz finden**: Die Windows-App sucht RAIDPool automatisch (UDP 5012) und merkt sich eine neue
  Adresse, wenn sich die IP ändert. Adresse oder IP von Hand bleibt möglich; die IP steht zusätzlich in der Übersicht.
- **Windows-App 0.2.0 – Explorer-Ersatz**: Im Dateimanager erscheinen „Dieser PC“ (Desktop, Downloads, Dokumente,
  Bilder, Musik, Videos, Laufwerke, USB) und „Cloud“ (OneDrive, Google Drive für Desktop) mit Cloud-Status je Datei.
  Kopieren/Verschieben/Löschen mit dem Windows-Fortschrittsfenster und Papierkorb, auch zwischen PC und Server,
  Vorschaubilder aus dem Windows-Speicher, Medienplayer, Editor. Packen/Entpacken ohne Zusatzprogramm (Windows-App 0.2.1):
  ZIP (auch mit Kennwort), 7z, RAR, TAR, GZ, BZ2, XZ entpacken, ZIP packen – auch per Rechtsklick im Windows-Explorer
  („Hier entpacken“, „Als ZIP packen“). Liegt die Datei auf dem Server, packt/entpackt der Server selbst.
  Optional: Ordner und Win+E in RAIDPool öffnen (Tray-Menü, jederzeit abschaltbar).

## 0.49.0 – Windows-App (Fernzugang)
- **Windows-App**: RAIDPool als Programm mit Tray-Symbol, Status-Fenster, Schnellsuche (Win+Umschalt+F, Namen und
  Dokumentinhalte), Meldungen bei Problemen, Freigaben als Laufwerke verbinden, Explorer-Rechtsklick (Freigabe-Link,
  In RAIDPool zeigen), mehrere Fenster, Sprungliste und Autostart. Dateien öffnen sich direkt im passenden Windows-Programm –
  im Heimnetz über die Freigabe, unterwegs mit automatischem Zurückspeichern. Optik umschaltbar: RAIDPool oder Windows
  (Systemakzent, hell/dunkel, Windows 10/11).
- Koppeln unter Freigaben → KI-Schnittstelle → „Gerät koppeln“ (6-stelliger Code); Geräte lassen sich dort wieder entfernen.
  Die Oberfläche ist über den Port der KI-Schnittstelle nur für gekoppelte Geräte erreichbar.
- Neues Design „Windows“ (Systemfarben aus der Windows-App).

## 0.48.0 – Inhaltssuche, KI-Schnittstelle (MCP) und Windows-Suche
- **Inhaltssuche**: Text aus PDF, Word, Excel, PowerPoint, OpenDocument, Text, HTML und Mails wird durchsuchbar.
  Ein-/ausschalten je Ordner im Reiter **Duplizierung** (Spalte „Inhalt“, vererbt wie die Duplizierung) und im
  Dateimanager unter Info. Die normale Suche im Dateimanager findet dann auch Treffer im Inhalt – mit Textstelle.
  - Schonend: Was neu oder geändert ist, kommt aus dem Dateiverzeichnis; gelesen wird nur von laufenden Platten
    (schlafende werden nie geweckt); erster Aufbau nachts (Standard 01–06 Uhr), tagsüber höchstens 150 Dokumente am Stück;
    große Kopiervorgänge haben Vorrang. Umbenennen/Verschieben von Ordnern liest nichts neu.
  - Keine Texterkennung für Scans (dafür Paperless). Dateien über 50 MB werden übersprungen (einstellbar).
- **KI-Schnittstelle (MCP)** unter Freigaben → Weitere Zugriffsarten: Assistenten wie Claude, ChatGPT oder Gemini CLI
  können Dateien nach Name, Typ und Datum finden, im Inhalt suchen, Dokumente lesen, Ordner auflisten und den
  NAS-Zustand abfragen. Standard nur lesen; „Aktionen erlauben“ für Freigabe-Links, Aufträge und Einstellungen.
  Löschen gibt es nicht. Jeder Aufruf wird angezeigt. Zugriff über geheimen Schlüssel in der Adresse.
- **Windows-Suche**: Datei „RAIDPool-Suche“ herunterladen und öffnen → eigener Sucheintrag im Explorer, der Namen und
  Inhalte aus dem Index liefert, ohne die Platten zu durchsuchen.
- **Home Assistant**: neue Knöpfe „Integritätsprüfung starten“, „Selbsttest starten“, „Inhaltssuche jetzt aufbauen“
  und Sensoren für durchsuchbare und noch zu lesende Dokumente.

## 0.47.9 – Tastatur im Medienplayer
- **Leertaste / K**: Start/Pause · **← / →**: 5 s zurück/vor · **J / L**: 10 s · **↑ / ↓**: Lautstärke in 5-%-Schritten ·
  **M**: stumm · **0–9**: an 0–90 % springen · **Bild ab / N** und **Bild auf / P** (oder Umschalt + ←/→): nächster/vorheriger Titel.
- Kurze Einblendung in der Bildmitte zeigt, was passiert ist (z. B. „Lautstärke 55 %“, „+5 s“).
- Funktioniert auch, wenn das Video angeklickt wurde, ohne doppelt auszulösen. Bei Bildern bleiben ←/→ Blättern und
  die Leertaste startet/stoppt die Diashow.

## 0.47.8 – Häkchen pro Gruppe
- Jede Gruppenüberschrift hat ein eigenes Häkchen, das die ganze Gruppe aus- oder abwählt – in Liste, Details und Kacheln
  (gruppiert nach Typ, Datum, Größe …) und in der Fotoansicht (Tag, Monat, Jahr, Ordner). Teilauswahl zeigt „–“.

## 0.47.7 – Ganzen Ordner zur Playlist
- In der Medienansicht steht über der Liste ein **+ für alle**: fügt alle Titel und Videos des Ordners zur Playlist hinzu
  (bereits enthaltene werden übersprungen, ein laufender Player bekommt sie hinten angehängt). Sind schon alle drin,
  zeigt es ✓ und entfernt sie mit einem Klick wieder.

## 0.47.6 – Alle auswählen per Häkchen
- In der Detailansicht gibt es oben links im Spaltenkopf ein Häkchen für **alle auswählen / abwählen**.
  Es zeigt auch, ob alles (✓), ein Teil (–) oder nichts markiert ist; bei Teilauswahl wählt ein Klick alles aus.

## 0.47.5 – Große Ordner wieder flüssig
- Behoben: In Ordnern mit sehr vielen Einträgen (z. B. Filme mit 1300 Unterordnern) hing die Seite. Ursache war das Merken
  der Scrollpositionen (seit 0.44.11), das bei jedem Neuzeichnen alle Elemente abfragte – jetzt nur noch die Listen mit eigenem
  Scrollbereich. Neuzeichnen einer solchen Liste: ca. 0,07 s statt über 2 s.
- Datumsanzeige in Listen schneller.

## 0.47.4 – Schnellere Video-Vorschaubilder
- Vorschaubilder werden jetzt aus dem nächsten Schlüsselbild erzeugt statt aus mehreren dekodierten Bildern:
  bei 4K/HEVC etwa 4× schneller und mit rund einem Zehntel der Rechenlast.
- Neue Einstellung im Dateimanager unter **Ansicht → Video-Vorschaubilder**: aus, bis 2/5/10/20 GB oder alle
  (Standard: bis 10 GB). Größere Videos zeigen dann nur das Symbol. Gilt pro Browser.
- Sind gerade viele Vorschaubilder in Arbeit, blockiert das die übrige Oberfläche nicht mehr.

## 0.47.3 – Größere Trefferzonen
- Kleine Symbole (Auswahlkreis in Kacheln und Fotos, + zur Playlist, kleine runde Knöpfe, Tab schließen) reagieren jetzt auch,
  wenn man knapp daneben tippt oder klickt. Die Optik bleibt gleich; auf Touch-Geräten ist die Zone noch etwas größer.

## 0.47.2 – Videos in der Bildleiste erkennbar
- In der Vorschauleiste der Diashow bzw. des Viewers, in der Warteschlange und in der Medien-Liste tragen Videos jetzt ein
  kleines ▶, damit man sie sofort von Bildern unterscheidet (wie schon in Kacheln und Fotos).

## 0.47.1 – Vorschaubilder für Videos
- Videos zeigen jetzt ein **Vorschaubild** wie unter Windows: in Kacheln, Fotos, Medien-Liste, Warteschlange, Leiste im Viewer
  und im Infobereich (mit kleinem ▶ und der Länge).
- Das Bild wird **nur einmal** erzeugt, wenn das Video zum ersten Mal sichtbar ist (ein typisches Bild bei ca. 10 % der Länge,
  kein Schwarzbild), und danach aus dem Zwischenspeicher geladen. Höchstens zwei Videos werden gleichzeitig ausgelesen.
- Umbenennen oder Verschieben auf derselben Platte behält das Vorschaubild; nur geänderte Videos werden neu ausgelesen.

## 0.47.0 – Befehle über die Schnittstelle ausführen
- Neue Schnittstelle `POST /api/term/run` (`{"command": "…", "timeout": 60}`) führt einen einzelnen Befehl aus und gibt
  Ausgabe und Rückgabewert zurück – z. B. um aus Home Assistant heraus ein Gerät im Netzwerk per `curl` anzusprechen.
  Damit wird die File-editor-App für solche Aufgaben überflüssig. Nur für Administratoren bzw. Home Assistant selbst.
- `curl` ist jetzt im Image enthalten.

## 0.46.1 – Design umbenannt
- Das bisherige Standard-Design heißt jetzt **Bernstein-Glas**. Eine bereits getroffene Auswahl bleibt erhalten.

## 0.46.0 – 10 Designs mit Milchglas
- Neuer **Design-Knopf** (Farbpalette) oben rechts: Bubble dunkel/hell, **Bernstein-Glas** (dunkel mit Bernstein-Akzent und Verlauf), **OLED schwarz**, **OLED rot (Amoled)**,
  **HA Standard** dunkel/hell, **Mushroom** dunkel/hell und **„Folgt HA-Theme“** (übernimmt Farben, Rundungen, Rahmen und
  Hintergrund live aus dem aktiven Home-Assistant-Theme).
- **Milchglas** wie bei den Bubble-Pop-ups: Karten, Menüs, Dialoge, Leisten und Viewer werden durchscheinend mit Unschärfe.
  Stufe wählbar (Automatisch, Aus, Leicht, Mittel, Stark). Schwächere Handys nutzen automatisch Durchsicht ohne Unschärfe.
- Alles aus einem Guss: Rundungen, Rahmen, Akzentfarbe und Schrift auf dem Akzent passen sich je Design überall an,
  auch im Dateimanager, Editor und Terminal. Hell/Dunkel-Knopf wechselt zwischen deinem hellen und dunklen Design.
- Die Auswahl wird pro Browser gespeichert (z. B. Handy OLED, PC Bernstein-Glas).

## 0.45.1 – Rückgängig überall erreichbar, auch fürs Kopieren
- **Kopieren lässt sich jetzt rückgängig machen** (die neuen Kopien wandern in den Papierkorb), zusätzlich zu Verschieben,
  Löschen, Umbenennen und Duplizierung.
- „Rückgängig: …“ steht im **Rechtsklick-Menü** ganz oben, und oben neben dem Papierkorb gibt es einen
  **Rückgängig-Knopf** (Pfeil zurück) – zusätzlich zu Strg+Z und der Leiste unten.

## 0.45.0 – In neuem Browser-Tab/Fenster öffnen, Tabs verschieben
- **Rechtsklick → „In neuem Browser-Tab öffnen“ / „In neuem Fenster öffnen“** für Dateien und Ordner: Videos, Musik
  und Bilder öffnen dort direkt im Betrachter bzw. Player (mehrere markierte als Warteschlange), Textdateien im Editor,
  Ordner als Ordner, alles andere (PDF …) direkt im Browser.
- **Rechtsklick auf „Abspielen“** (Playlist, Alle abspielen, Zufällig, gespeicherte Playlists, Dieser Ordner): in neuem
  Browser-Tab oder Fenster abspielen.
- **Tabs per Ziehen verschieben** – zwischen den Spalten der geteilten Ansicht oder innerhalb einer Spalte.

## 0.44.11
- Medienansicht: Beim Hinzufügen zur Playlist mit „+“ springt die Liste nicht mehr nach oben – sie bleibt an der
  Stelle, an der man gerade ist (gilt für alle Listen mit eigenem Scrollbereich im Dateimanager).

## 0.44.10
- Ist die Vorschauleiste ausgeblendet, bleibt unten ein schmaler Streifen für den Einblende-Knopf frei – er liegt nicht
  mehr über der Zeitleiste des Videos.

## 0.44.9
- Der Pfeil zum Ausblenden der Vorschauleiste liegt jetzt im Bereich der Leiste und nicht mehr über der Zeitleiste
  des Videos.

## 0.44.8 – Leisten direkt ausblenden
- Über der Vorschauleiste der Diashow erscheint ein kleiner Pfeil zum Ausblenden; die Warteschlange hat oben einen
  Pfeil-Knopf. Der Umschalt-Knopf oben hat ein eigenes Symbol (Leiste unten bzw. rechts) statt des Listen-Symbols,
  das mit „Medienplayer“ verwechselt werden konnte.

## 0.44.7 – Betrachter auf dem Handy
- Kopfzeile des Bild-/Videobetrachters auf dem Handy: Dateiname in eigener Zeile, darunter alle Knöpfe ohne
  Beschriftung, Schließen immer rechts erreichbar.
- Behoben: Der Dateimanager war auf dem Handy etwas breiter als der Bildschirm – Bilder, Videos und Knöpfe ragten
  seitlich heraus.

## 0.44.6 – Zurück schließt den Betrachter
- Die **Zurück-Taste** (Handy, Maus, Alt+←) schließt jetzt zuerst nur das geöffnete Bild bzw. Video – man bleibt im
  Ordner. Erst das nächste Zurück wechselt in den vorherigen Ordner.

## 0.44.5
- Der Knopf zum Einblenden der Warteschlange sitzt jetzt oben rechts und überdeckt nicht mehr den „Weiter“-Knopf.

## 0.44.4 – Ausgeblendete Leisten am Rand wieder einblenden
- Ist die Warteschlange bzw. Vorschauleiste ausgeblendet, erscheint ein kleiner Knopf, sobald die Maus an den Rand
  kommt (rechts für die Warteschlange, unten für die Vorschauleiste) – ein Klick blendet sie wieder ein.

## 0.44.3 – Warteschlange und Vorschauleiste ausblendbar
- Neuer Knopf (oder Taste **Q**) im Betrachter blendet die Warteschlange des Medienplayers bzw. die Vorschauleiste
  der Diashow aus und wieder ein. Bei **„Browserfenster füllen“** sind beide von selbst ausgeblendet; die Wahl wird für
  die normale Ansicht und für „Browserfenster füllen“ getrennt gemerkt.

## 0.44.2 – Videogröße wählbar
- Neuer Knopf im Videoplayer: **Einpassen** (Standard – auch Videos mit kleiner Auflösung werden so groß wie möglich
  gezeigt), **Füllen** (füllt die Fläche, Ränder werden abgeschnitten) und **Original** (echte Größe). Die Wahl bleibt
  beim nächsten Video erhalten.

## 0.44.1 – Videos starten schneller, schnelles Blättern hängt nicht mehr
- Beim Weiterblättern oder Schließen wird die laufende Wiedergabe sofort beendet – auch die Umwandlung auf dem Server.
  Vorher blockierten alte Ströme die Verbindungen, neue Videos blieben bei „Video wird vorbereitet …“ hängen.
- Umgewandelte Videos kommen in kleinen Stücken (½ s) und ohne Zwischenpuffer im Server – das Bild erscheint sofort,
  auch bei Kameras, die nur alle paar Sekunden ein Schlüsselbild setzen.

## 0.44.0 – Kamera-Begleitdateien, Spulen repariert
- **Kamera-Begleitdateien** (Reiter „Home Assistant“): Zusatzdateien von Kameras und Drohnen (.LRF, .SRT, .THM, .XML,
  .XMP …), die Immich beim Import liegen lässt, legt RAIDPool zur passenden – von Immich umbenannten – Aufnahme in den
  Albumordner, mit demselben Namen: DJI_0042.LRF → 2026-11-12-Urlaub 2026-DJI_0042.LRF. Bei gleichen Dateinamen aus
  verschiedenen Urlauben entscheidet der Albumname. Nichts wird überschrieben; was noch nicht zuzuordnen ist, bleibt liegen.
- Behoben: Beim Spulen in umgewandelten Videos kam manchmal „Failed to set the timestampOffset …“.

## 0.43.4 – Auswahlrechteck wie im Windows-Explorer
- **Mehrere Dateien mit einem Rechteck markieren**: auf freier Fläche oder neben dem Namen drücken und ziehen;
  am Rand scrollt die Liste automatisch mit. Strg hält die bisherige Auswahl dazu (bzw. kehrt sie um).
- **Ziehen zum Verschieben/Kopieren** in Liste und Details nur noch am Symbol oder Dateinamen – wie in Windows.
  Kacheln und Fotos lassen sich weiterhin als Ganzes ziehen.

## 0.43.3 – Video-Player des Browsers für alle Videos
- Alle Videos laufen jetzt im **normalen Player des Browsers** – auch umgewandelte (AVI, MKV, HEVC …). Diese kommen
  über Media Source: volle Länge auf der Zeitleiste, Spulen an jede Stelle, starten sofort.
- Behoben: MP4-Videos, die der Browser nicht selbst abspielen kann, wurden in Diashow und Medienplayer als Standbild
  gezeigt – sie werden jetzt umgewandelt abgespielt.

## 0.43.2 – Bilder zoomen
- Im Bildbetrachter und in der Diashow **zoomt das Mausrad** zur Mausposition hin (bis 1600 %), **Ziehen** verschiebt
  den Ausschnitt, **Doppelklick** wechselt zwischen ganzem Bild und Originalgröße. Auf dem Handy mit zwei Fingern.
  Beim Hineinzoomen wird automatisch das Originalbild statt der Vorschau geladen – scharf bis ins Detail. Eine
  laufende Diashow hält beim Zoomen an. Oben steht die aktuelle Vergrößerung.

## 0.43.1 – Entpacken wie in WinRAR
- Rechtsklick auf ein Archiv bietet jetzt drei Wege: **Hier entpacken** (direkt in den aktuellen Ordner),
  **Entpacken nach „Name/“** (eigener Ordner) und **Entpacken nach …** (Zielordner auswählen, auch in einem
  anderen Pool). Gibt es einen Namen schon, wird „(2)“ angehängt – nichts wird überschrieben.

## 0.43.0 – 7z und RAR im Dateimanager
- **Entpacken** jetzt auch von **7z** und **RAR** (auch mehrteilige RAR ab „.part1.rar“) zusätzlich zu ZIP und TAR.
  Verschlüsselte Archive fragen nach dem Kennwort.
- **Packen** als **ZIP oder 7z**, auf Wunsch mit Kennwort (7z verschlüsselt auch die Dateinamen). RAR kann nur
  entpackt werden – das Erstellen von RAR-Archiven ist dem kostenpflichtigen WinRAR vorbehalten.

## 0.42.4 – „Dateien“ in der Seitenleiste wieder in voller Höhe
- Der Seitenleisten-Eintrag „Dateien“ zeigte bei manchen Home-Assistant-Versionen nur einen schmalen Streifen oben.
  Die Seite nimmt jetzt immer die ganze Höhe ein. Nach dem Update einmal die Browserseite neu laden.

## 0.42.3 – Ein Player für alle Videos
- Direkt abgespielte und live umgewandelte Videos (AVI, MKV, HEVC …) haben jetzt **denselben Player**: Wiedergabe,
  Zeitleiste, Ton an/aus, Lautstärke und Bild im Bild. Doppelklick aufs Video = Vollbild.

## 0.42.2 – Bild/Video im Browserfenster maximieren
- Neuer Knopf **„Browserfenster füllen“** (Taste W) neben Vollbild: Bild oder Video nimmt das ganze Browserfenster
  ein, aber nicht den ganzen Bildschirm – praktisch, wenn der Browser an eine Bildschirmhälfte angedockt ist.
  Esc kehrt zurück. Die Wahl wird fürs nächste Mal gemerkt. Im HA-Seitenleisten-Eintrag „Dateien“ wird dabei auch
  der Rahmen von Home Assistant überdeckt (nach dem nächsten Neustart von Home Assistant).
- Foto-/Video-Angaben (Abmessungen, Aufnahmedatum …) bleiben beim Umbenennen und Verschieben von Ordnern erhalten –
  auch wenn über SMB umbenannt wird – und müssen nicht neu ausgelesen werden.

## 0.42.1 – Dateimanager: Spalten, Tippen zum Springen, Sortierung, Ton merken
- **Zusatzspalten füllen sich zuverlässig**: Abmessungen, Länge, Aufnahmedatum und Kamera werden im Hintergrund
  gelesen und nachgeladen, bis alles da ist (vorher gab die Ansicht nach ~15 s auf). Videos bekommen jetzt auch
  Abmessungen, Aufnahmedatum und Gerät (über ffprobe). „Kopien“ zeigt auch bei Ordnern etwas (z. B. 2× oder 1–2×)
  und funktioniert in großen Ordnern sowie während eines Abgleichs.
- **Buchstaben tippen springt** zum passenden Eintrag (wie im Windows-Explorer): schnell getippt = Namensanfang,
  derselbe Buchstabe mehrmals = nächster Eintrag mit diesem Buchstaben.
- **Sortiermenü**: nochmal auf die aktive Sortierung tippen kehrt die Richtung um; der aktive Eintrag zeigt ▲/▼.
- **Videos: Ton aus bleibt aus** – Stummschaltung und Lautstärke gelten auch für das nächste Video. Der eigene
  Player (umgewandelte Videos) hat jetzt einen Ton-Knopf.

## 0.42.0 – Statuskarte, ein Duplizierungs-Knopf, Rückgängig, Platz-Sicherung, Selbsttest
- **Statuskarte** oben in der Übersicht: ein Satz, ob alles in Ordnung ist – oder was gerade läuft bzw. Aufmerksamkeit braucht.
- **Belegung je Platte** als farbiger Balken: nur auf dieser Platte / mit Kopie auf anderer Platte / Versionen / Sonstiges.
- **Ein Knopf pro Ordner für die Duplizierung**: gestrichelt = geerbt, ausgefüllt = fest. Tippen schaltet
  geerbt (2×) → 2× fest → 3× … → 1× → geerbt; Rechtsklick bzw. langes Drücken öffnet eine Auswahl. Beim Herabsetzen
  wird nachgefragt. Geerbte Unterordner folgen dem Elternordner, feste behalten ihren Wert. Auch im Dateimanager
  (Infobereich eines Ordners).
- **Rückgängig** für Löschen, Verschieben, Umbenennen und Duplizierungs-Änderungen (Leiste unten oder Strg+Z) –
  die Nachfragen bleiben.
- **Expertenmodus** (Knopf oben rechts): ohne ihn sind seltene Einstellungen und Detailansichten ausgeblendet.
- **Platz-Sicherung**: Kopien und Dateiversionen füllen den Pool nie über 97 % (einstellbar unter Duplizierung →
  Einstellungen). Was du selbst speicherst, ist nicht betroffen.
- **Meldungen in Home Assistant** bei Pool über 90/95 %, SMART-Warnungen und neuen Fehlern beim Duplizieren.
- **Selbsttest**: prüft auf dem echten Pool in einem versteckten Testordner Duplizieren, Ändern, Integritätsprüfung,
  Umbenennen, Herabsetzen und Platz-Sicherung und räumt danach auf. Nach Updates, die einen sensiblen Bereich ändern,
  fragt RAIDPool: jetzt testen, später (nachts bei Leerlauf) oder ignorieren.
- Ladeplatzhalter statt leerer Flächen.

## 0.41.1 – AMD-Grafiktreiber nur bei Bedarf
- Die kleinen Intel-Treiber für das Umwandeln von Videos sind weiter dabei. Der große AMD-Treiber (Mesa) wird erst
  geladen, wenn RAIDPool tatsächlich eine AMD-Grafik findet – die App wird dadurch kleiner. Bis der Treiber da ist,
  wandelt der Prozessor um. Reiter „Home Assistant“ → Dateimanager zeigt die gefundene Grafikeinheit.

## 0.41.0 – Abgleich nach Zeitplan statt nach jedem Neustart
- Der vollständige Abgleich startet **nicht mehr nach jedem Update/Neustart**, sondern nur noch nach einem
  unsauberen Ende (Stromausfall, Absturz).
- Stattdessen läuft er in einem **Zeitfenster** (Standard 3–6 Uhr), sobald nichts los ist – keine Kopiervorgänge,
  Mover aus, seit 10 Minuten keine Änderungen –, höchstens täglich und **spätestens alle 7 Tage** auch sonst.
  Wurde das Fenster tagelang verpasst (Server nachts aus), holt er ihn im nächsten ruhigen Moment nach.
- Einstellbar unter Duplizierung → Einstellungen; dort steht auch, wann der letzte vollständige Abgleich war.

## 0.40.0 – Editor wie Studio Code: Einrückung, Hinweise, Vorschläge
- **Einrückung sichtbar wie in VS Code** (indent-rainbow): farbige Bänder je Ebene, Leerzeichen als Punkte,
  falsche Einrückung (Tabulator, ungerade) rot, Leerzeichen am Zeilenende als Punkte.
- **Hinweise beim Tippen** mit welliger Unterstreichung und Meldung am Zeilenende (wie „Error Lens“), Zähler unten
  (Klick oder F8 springt zum nächsten): YAML-Fehler, Tabulator, ungerade Einrückung, fehlendes Leerzeichen nach
  „:“, doppelte Schlüssel, Entitäten, die es nicht gibt („meintest du …?“), unbekannte Namen bei `!secret`,
  veraltetes `service:` statt `action:`.
- **Korrekturen mit einem Klick:** Steht der Cursor in einer Zeile mit Hinweis, erscheint rechts ein Kasten mit
  Korrekturvorschlag (💡) – übernehmen per Klick oder Strg+.
- **Mehr Vorschläge beim Tippen:** Entitäten (auch nach Namen), Aktionen nach `action:`, YAML-Tags nach `!`
  (`!secret`, `!include` …), Namen aus secrets.yaml nach `!secret` (nur die Namen, nie die Werte) und übliche
  HA-Schlüssel am Zeilenanfang – mit Symbol für die Art des Vorschlags.

## 0.39.3 – Editor: Hilfslinien für die Einrückung
- Der Editor zeigt feine senkrechte Linien für jede Einrückungsstufe (wie in VS Code), auch über Leerzeilen hinweg –
  so sieht man in YAML sofort, was zu welchem Block gehört. 2 Leerzeichen je Stufe, bei Python 4.

## 0.39.2 – Videos mit der Grafikeinheit umwandeln
- Ist eine Grafikeinheit mit VAAPI vorhanden (Intel Quick Sync / AMD), werden Videos beim Abspielen damit
  dekodiert und kodiert – deutlich weniger Prozessorlast, auch bei 4K-HEVC. RAIDPool prüft das beim ersten Video
  selbst; klappt es bei einer Datei nicht, übernimmt automatisch der Prozessor.
- Reiter „Home Assistant“ → Dateimanager zeigt, womit umgewandelt wird. Bei Proxmox muss die Grafikeinheit an die
  HA-VM durchgereicht sein.
- Weiterhin gilt: Es wird nur live umgewandelt und gestreamt, nie eine Kopie gespeichert.

## 0.39.1 – Löschen per Ziehen
- Oben rechts im Dateimanager gibt es einen roten Papierkorb: Dateien oder Ordner (auch aus dem Ordnerbaum)
  daraufziehen löscht sie – mit der üblichen Rückfrage, standardmäßig in den Papierkorb des Pools. Während des
  Ziehens wird er groß und deutlich. Ein Klick darauf löscht das Markierte.

## 0.39.0 – Alle üblichen Videoformate abspielen, Medien nur aus dem Ordner
- **Videos in jedem üblichen Format** spielen jetzt im Betrachter und im Medienplayer: AVI, MKV, MOV, MP4, WMV,
  MPG, TS/M2TS u. a. – auch mit HEVC/H.265, MPEG-4/DivX/Xvid oder AC3/DTS-Ton. Was der Browser nicht selbst kann,
  wandelt RAIDPool live um (ffmpeg): passt das Bild schon, wird nur umverpackt und der Ton angepasst, sonst nach
  H.264 umgewandelt (bis 1080p). Umgewandelte Videos haben eine eigene Zeitleiste zum Springen.
- **Fotos- und Medienansicht** zeigen nur noch den aktuellen Ordner; Unterordner gibt es mit dem Schalter
  „mit Unterordnern“.

## 0.38.1 – Playlist sammeln mit +
- In der Medienansicht legt **+** einen Titel jetzt nur in eine neue Playlist, ohne ihn abzuspielen (noch einmal
  klicken nimmt ihn wieder heraus). Oben erscheint die Liste der gesammelten Titel mit „Abspielen“, „Speichern …“
  und „Leeren“; einzelne Titel lassen sich mit ✕ entfernen. Die Sammlung bleibt beim Wechseln der Ordner erhalten.
- Läuft der Player bereits, hängt + den Titel wie bisher an die laufende Warteschlange an.

## 0.38.0 – Mehr Spalten wie im Explorer
- Neue Spalten in der Detailansicht: **Letzter Zugriff**, **Aufnahmedatum**, **Abmessungen**, **Länge**, **Kamera**
  und für Pools **Kopien** und **Platten** (auf welchen Platten die Datei liegt). Alle sortierbar.
- Spaltenauswahl wie im Explorer: Rechtsklick auf den Spaltenkopf (oder das Zahnrad), gruppiert, mit Häkchen;
  dazu „Spaltenbreiten zurücksetzen“ und „Standardspalten“.
- Spalten lassen sich im Kopf per Ziehen umsortieren.

## 0.37.0 – Dateimanager: Breiten verstellbar
- In der Detailansicht lassen sich die Spalten an den Trennern im Spaltenkopf breiter oder schmaler ziehen
  (wie im Windows-Explorer); Doppelklick auf einen Trenner setzt die Spalte zurück.
- Seitenleiste und Infobereich sind an ihrem Rand in der Breite verstellbar (Doppelklick: Standardbreite).
- Alle Breiten werden je Gerät gespeichert.

## 0.36.0 – Zurück und Vor in ganz RAIDPool
- Zurück/Vor des Browsers, die Maustasten und Alt+←/→ funktionieren jetzt überall: Reiterwechsel und jeder
  Ordner in der Duplizierung sind Schritte im Verlauf, im Dateimanager jeder Ordnerwechsel. Aus dem Dateimanager
  geht es nach dem ersten Ordner zurück zum vorigen Reiter – und mit Vor wieder hinein bis in den letzten Ordner.
- Ein offener Betrachter oder Dialog wird mit Zurück zuerst geschlossen.

## 0.35.4 – Dateiversionen am SSD-Cache vorbei
- Dateiversionen werden direkt auf die Platten geschrieben statt über den SSD-Cache – sie füllen den Cache nicht
  mehr und müssen nicht vom Mover verschoben werden. Im Pool und unter Windows („Vorherige Versionen“) sind sie
  unverändert sichtbar.

## 0.35.3 – „erbt“ zeigt sofort den richtigen Wert
- In noch nicht erfassten Ordnern zeigten die Unterordner „erbt 1×“ (Standard des Pools) statt des Werts des
  übergeordneten Ordners. Jetzt rechnet RAIDPool den geerbten Wert immer direkt aus den Einstellungen – ein Klick im
  übergeordneten Ordner ist in allen Unterordnern sofort sichtbar.

## 0.35.2 – Duplizierung einstellen während eines Abgleichs
- Während eines Abgleichs (Index belegt) reagierten die Knöpfe 1×/2×/… scheinbar nicht: Die Einstellung wurde
  zwar gespeichert, die Antwort wartete aber, bis der Abgleich fertig war. Jetzt wird sofort gespeichert und
  angezeigt; die Ordnerstatistik rechnet im Hintergrund nach.

## 0.35.1 – Symbole in den Kacheln mittig
- Die runden Symbole in den Kacheln (z. B. Dateien, Duplizierung auf Soll, abweichende Kopien) saßen nicht mittig.

## 0.35.0 – Umbenennen behält die Duplizierung, gesenktes Soll wird umgesetzt
- **Ordner umbenennen oder verschieben** (im Netzwerk, im Dateimanager oder direkt auf dem Pool): Die eigene
  Duplizierungs-Einstellung des Ordners und seiner Unterordner zieht mit um, der Datei-Index wird mitgenommen
  statt alles neu zu duplizieren. Liegt auf einer Platte noch eine Kopie unter dem alten Namen, wird sie kurz
  danach ebenfalls umbenannt (bzw. zusammengeführt).
- **Soll gesenkt** (z. B. von 4× auf 2×): Die überzähligen Kopien in diesem Ordner werden jetzt entfernt – auch
  wenn „Überzählige Kopien entfernen“ allgemein ausgeschaltet ist. Entfernt wird nur, wenn alle Kopien gleich sind.

## 0.34.4 – Neue Ordner sofort in der Duplizierung
- Ordner, die der Datei-Index noch nicht kennt (neu angelegt oder verschoben, bis zum nächsten Abgleich), stehen
  jetzt trotzdem in der Ordnerliste der Duplizierung – mit dem Hinweis „noch nicht erfasst“. Die Soll-Duplizierung
  lässt sich gleich einstellen und gilt ab dem nächsten Abgleich.

## 0.34.3 – Dateiversionen füllen den Pool nicht mehr
- **Fehler behoben:** Beim Einschalten der Dateiversionen wurde beim ersten Durchlauf eine Kopie *aller* Dateien
  (bis 500 MB) angelegt. Wurde die App dabei neu gestartet, begann ein neuer Stand, und die bisherigen Kopien
  zählten weder zur Platzgrenze noch wurden sie aufgeräumt – der Pool konnte volllaufen.
- Beim ersten Kennenlernen werden jetzt nur Dateien aufgehoben, die in der Aufbewahrungszeit geändert wurden.
- Jeder Stand wird sofort erfasst; abgebrochene Stände werden nachgetragen und aufgeräumt, von Hand gelöschte vergessen.
- Die Platzgrenze gilt schon während des Kopierens. Zusätzlich bleibt immer Platz frei (1 % des Pools,
  20–200 GB); wird es knapper als 50 GB, entfernt RAIDPool die ältesten Versionen.

## 0.34.2 – Einstellungen der Apps im Dateimanager
- Der Ordner **addon_configs** (Einstellungen der Apps) fehlte bei neueren Home-Assistant-Versionen, weil der
  Supervisor ihn dort unter `/app_configs` einbindet. RAIDPool findet ihn jetzt unter beiden Namen (ebenso
  `/addons` bzw. `/apps`).

## 0.34.1 – Nicht-Admins sehen nur ihre Freigaben
- Im Dateimanager (Eintrag „Dateien“) sehen Benutzer ohne Admin-Rechte nur noch die Freigaben, auf die ihr
  Freigabe-Benutzer Zugriff hat – zugeordnet über den gleichen Namen wie in Home Assistant (oder den HA-Namen als
  weitere Anmeldung). Lese-/Schreibrechte wie im Netzwerk, Freigaben mit Gastzugang inklusive. Gelöschtes landet im
  Papierkorb des Pools.
- Übertragungen und Playlists sind je Benutzer getrennt; Einstellungen des Dateimanagers ändern nur Admins.
- Ohne passenden Freigabe-Benutzer erklärt der Dateimanager, was ein Admin einrichten muss.

## 0.34.0 – Terminal, „Dateien“ für alle Benutzer
- **Terminal im Dateimanager** (nur Admins): Knopf oben oder Rechtsklick → „Terminal hier öffnen“. Bash mit der
  Home-Assistant-Kommandozeile `ha`, nano, vim, htop, git, jq, curl, rsync; mehrere Terminals als Tabs, die im
  Hintergrund weiterlaufen und beim Wiederöffnen den letzten Inhalt zeigen. Auf dem Handy mit Zusatztasten
  (Esc, Tab, Strg, Pfeile). Ersetzt die Terminal-&-SSH-App für die tägliche Arbeit.
- Der Eintrag **„Dateien“ in der HA-Seitenleiste** ist jetzt für alle Benutzer da. Nicht-Admins sehen nur Pools und
  Platten – keine Home-Assistant-Ordner, kein Terminal, keine Links und Versionen – und kommen auch über die
  Schnittstelle an nichts anderes von RAIDPool heran.
- Integration 1.2.1 – nach dem Update Home Assistant einmal neu starten.

## 0.33.0 – Home Assistant im Dateimanager, Editor, eigener Eintrag „Dateien“
- **Home-Assistant-Ordner** im Dateimanager: config, share, media, ssl (nur lesen), backup, addons und addon_configs
  stehen in der Seitenleiste wie ein Pool – Kopieren, Verschieben, Hochladen, Löschen (eigener Papierkorb),
  ZIP packen und entpacken. **Nur für Administratoren** von Home Assistant; abschaltbar im Reiter „Home Assistant“.
- **Editor** für Textdateien (ersetzt File editor/Studio Code Server für die üblichen Arbeiten): Farben für YAML,
  JSON, Python, JS, Shell u. a., Zeilennummern, mehrere Dateien als Tabs, Suchen/Ersetzen, Gehe zu Zeile,
  Kommentar umschalten, Einrücken, Entitäten-Vorschläge, sofortige YAML-Prüfung (versteht `!secret`/`!include`),
  Verlauf der letzten 30 Fassungen, Warnung bei gleichzeitiger Änderung, Suche in allen Dateien sowie
  „Konfiguration prüfen“, „YAML neu laden“ und „Neu starten“ (prüft vorher).
- **Eigener Eintrag „Dateien“ in der HA-Seitenleiste** (nur Admins): öffnet den Dateimanager direkt, ohne Umweg über
  RAIDPool. Kommt über die Integration RAIDPool (jetzt 1.2.0) – nach dem Update Home Assistant einmal neu starten.
- Beim Update fragt Home Assistant nach den zusätzlichen Rechten für backup, addons und addon_configs.

## 0.32.4 – RAW + JPG gehören zusammen
- Liegen ein normales Bild und die RAW-Datei mit gleichem Namen im selben Ordner (z. B. IMG_1234.JPG und
  IMG_1234.CR2), zeigen Betrachter, Diashow und Fotoansicht nur das normale Bild – mit dem Hinweis „Dazu gibt es auch
  die RAW-Datei …“ samt „RAW ansehen“ und „RAW herunterladen“.
- In der Dateiliste stehen beide, die RAW-Datei eingerückt direkt unter ihrem Bild und mit Markierung (+CR2 / RAW).
  Beim Sortieren oder Gruppieren nach Dateityp werden sie normal getrennt einsortiert.

## 0.32.3 – Erledigte Übertragungen verschwinden von selbst
- Abgeschlossene (und abgebrochene) Übertragungen werden nach ein paar Sekunden automatisch aus der Liste entfernt.
  Aufträge mit Fehlern bleiben stehen, bis sie über „Fertige entfernen“ gelöscht werden. Ist nichts mehr übrig,
  verschwinden auch die Übertragungskarte und der Reiter „Übertragungen“.

## 0.32.2 – Dateimanager: RAW-Fotos, Löschen ohne Nachzügler
- **RAW-Fotos** (CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF, PEF …) haben jetzt Vorschaubilder, lassen sich im
  Betrachter öffnen und erscheinen in der Fotoansicht mit Aufnahmedatum, Kamera, Belichtung und ISO. Genutzt wird
  das in der RAW-Datei eingebettete JPEG – ohne Zusatzprogramm, Hochkant-Fotos werden richtig gedreht.
- Gelöschte, umbenannte oder verschobene Ordner verschwinden sofort aus Liste, Ordnerbaum und Favoriten. Weil der
  Pool Ordnerlisten kurz zwischenspeichert, wird nach Änderungen zusätzlich nach etwa 2,5 Sekunden nachgeladen.

## 0.32.1 – Neue Optik für alle Reiter, Favoriten zum Anheften
- **Übersicht:** Platten zeigen Temperatur und Schlafzustand; ein Klick klappt alle Werte auf (Betriebsstunden,
  Einschaltvorgänge, Anläufe, Parkvorgänge, Verschleiß, Größe, Seriennummer, SMART-Verlauf).
- **Duplizierung:** kompakte Ordnerliste mit 1×/2×/3×-Schalter direkt in jeder Zeile (oder „erbt“), rechts die
  Details des aktuellen Ordners mit Ring „auf Soll“.
- **Freigaben:** Server-Kopf mit Kacheln, Freigaben als Zeilen mit Benutzer-Bubbles und Ein/Aus-Schalter,
  Benutzer als Kacheln, Links und Zugriffsarten in der rechten Spalte.
- **Schutz:** Sicherungen links, Integritätsprüfung (mit Ring), Versionen und Wochenbericht rechts.
- **RAID, Home Assistant:** neue Köpfe mit Symbolen, RAID-Platten als Kacheln.
- Texte in Kacheln werden sauber umbrochen statt abgeschnitten.
- **Dateimanager – Favoriten wie im Windows-Schnellzugriff:** Ordner in den Favoritenbereich ziehen, per Rechtsklick
  „An Favoriten anheften“ oder mit dem Stern neben der Pfadleiste. Favoriten lassen sich per Ziehen umsortieren;
  Dateien auf einen Favoriten ziehen kopiert/verschiebt sie dorthin.

## 0.32.0 – Neue Optik für ganz RAIDPool, Übertragungen
- **Ganz RAIDPool im Bubble-Card-Stil:** runde Karten, Knöpfe und Reiter, Ringdiagramme und Kacheln, passend zu den
  Home-Assistant-Dashboards. Hell/Dunkel-Schalter oben rechts (gilt auch für den Dateimanager).
- **Übersicht:** Pool mit Ring, Kacheln und Platten-Balken. Details (1×/2×/3×, unter Soll, letzter Scan, Pfad) und
  seltener gebrauchte Aktionen sind ausklappbar. Die Live-Ansicht lässt sich auf- und zuklappen.
- **Platten:** oben das Wichtigste (Belegung, Temperatur, Betriebsstunden, Parkvorgänge), ausklappbar alle Werte
  (Einschaltvorgänge, Anläufe, Parkvorgänge, Verschleiß, alle SMART-Attribute), Energie und Tests sowie Partitionen.
- **Duplizierung:** Unterordner und die Dateiliste mit Kopien je Platte sind ausklappbar. Offene Bereiche bleiben offen.
- **Übertragungen im Dateimanager:** rechts unter dem Infobereich, minimierbar auf %, Restzeit, Datenmenge und
  einen Gesamtbalken. Jeder Auftrag lässt sich aufklappen: Dateiliste mit Haken für Erledigtes und einem Balken je Datei.
  Pausieren, fortsetzen, abbrechen, wartende nach vorn holen.
- **Reiter „Übertragungen“:** große Ansicht mit Filtern (laufend, wartend, fertig, Fehler). Erscheint nur, solange
  etwas übertragen wird.
- **Warteschlange:** Aufträge laufen standardmäßig nacheinander. Mit „Parallel, wenn möglich“ laufen Aufträge
  gleichzeitig, die sich keine Platte teilen. Einzelne fehlerhafte Dateien brechen den Auftrag nicht mehr ab –
  sie werden markiert, beim Verschieben bleibt das Original dann liegen.

## 0.31.2 – Dateimanager: Rechtsklick im Ordnerbaum, Aktualisieren
- **Rechtsklick im Ordnerbaum:** Öffnen, in neuem Tab oder im anderen Bereich öffnen, hier einfügen, neuer Ordner,
  hochladen, Favoriten, Link teilen, umbenennen, Eigenschaften, löschen.
- Beim Wechsel zwischen Tabs wird der Ordner neu eingelesen; geöffnete Ordner aktualisieren sich außerdem
  regelmäßig von selbst (z. B. nach Änderungen über SMB oder einer Übertragung in einen anderen Tab).

## 0.31.1 – Dateimanager: Zurück/Vor, Videos im Betrachter
- **Zurück/Vor wie im Windows-Explorer:** Maustasten Zurück/Vor, Alt+←/→, Rücktaste und die Zurück-Taste des
  Browsers (auch die Wischgeste am Handy) springen im Dateimanager zwischen den Ordnern, statt RAIDPool zu verlassen.
  Ist der Betrachter offen, schließt Zurück ihn.
- **Videos direkt beim Durchblättern:** Fotos und Videos laufen im selben Betrachter mit Filmstreifen. Der Knopf
  „Medienplayer“ wechselt in den Player und spielt an derselben Stelle weiter, „Durchblättern“ geht zurück.
- **Warteschlange:** Ein Klick auf einen Titel oder ein Video spielt nur diese Datei. Sind mehrere markiert und
  wird eine davon geöffnet, kommen alle markierten in die Warteschlange. „Alle abspielen“ bleibt in der Medienansicht.
- Dateien mit falscher Endung (z. B. ein Bild, das als .mp4 gespeichert wurde) werden als Bild gezeigt;
  was der Browser gar nicht abspielen kann, bekommt einen Hinweis mit Download-Knopf statt eines leeren Players.

## 0.31.0 – Dateimanager / file manager
- **Neuer Reiter „Dateien“:** Dateimanager im Bubble-Card-Stil mit Tabs, bis zu drei Bereichen nebeneinander,
  aufklappbarem Ordnerbaum, Favoriten, Ansichten Liste/Details/Kacheln/Fotos/Medien, Sortieren und Gruppieren,
  einstellbaren Spalten, Infobereich mit anpassbaren Reitern (Allgemein, Details, Speicherort, Versionen).
- Kopieren/Verschieben mit Fortschritt im Hintergrund, Ziehen und Ablegen mit Schalter Kopieren/Verschieben/Fragen
  (beim ersten Mal wird gefragt), Hochladen per Ziehen (auch Ordner), Umbenennen, Löschen in den Papierkorb,
  ZIP-Download, Link teilen, Tastenkürzel wie im Windows-Explorer.
- Fotos als Zeitleiste mit Diashow, Medienbibliothek mit Warteschlange, Zufall, Wiederholen und gespeicherten
  Playlists, Betrachter/Player im Vollbild und Mini-Player. Hell/Dunkel und Skalierung je Gerät, Handy-Ansicht.
- **New tab "Files":** file manager with tabs, up to three panes, folder tree, photo timeline, media library with
  playlists, full-screen viewer, drag and drop with copy/move switch, background transfers, light/dark and zoom.
- Kopfzeile auf dem Handy kompakter (Reiter wischbar).
## 0.30.0 – Sofortkopie weckt keine schlafenden Platten
- Läuft eine passende Platte, kopiert die Sofortkopie sofort dorthin (bevorzugt vor der leersten Platte).
- Schlafen alle Platten, werden neue Cache-Dateien gesammelt und spätestens nach der einstellbaren Wartezeit
  (Standard 30 Minuten, 0 = immer sofort) kopiert. Kurzlebige Dateien – z. B. Logs und Temp-Dateien von
  App-Backups – sind bis dahin meist gelöscht und wecken die Platten gar nicht erst.
- Ob eine Platte läuft, wird aus ihren Zugriffen und ihrer Schlaf-Einstellung ermittelt, ohne sie anzusprechen.
- Cache-Anzeige: Anzahl der Dateien, die auf eine laufende Platte warten.

## 0.29.1
- Log aufgeräumt: Cache-Dateien, die vor dem Verschieben bzw. der Sofortkopie gelöscht oder umbenannt wurden
  (z. B. rotierende Logs und Temp-Dateien von App-Backups) oder gerade noch geschrieben werden, erzeugen keine
  Meldung mehr. Sie werden wie bisher einfach übersprungen bzw. beim nächsten Durchlauf erneut versucht.

## 0.29.0 – mehr Sicherheit und Tempo bei der Duplizierung
- **Sofort duplizieren:** fertig geschriebene (geschlossene) Dateien werden nach ca. 2 s dupliziert statt nach
  30 s Ruhezeit. Die Ruhezeit gilt nur noch, wenn unklar ist, ob eine Datei noch geschrieben wird.
- **SSD-Cache mit Sofortkopie:** neue Dateien im Cache bekommen sofort eine geprüfte Kopie auf einer Festplatte –
  keine Datei liegt mehr nur auf der SSD. Der Mover schreibt danach nur die fehlenden Kopien.
- **Geprüfte Kopien:** jede neue Kopie wird gegengelesen und mit der Prüfsumme der Quelle verglichen; die
  Prüfsumme wird gleich für die Integritätsprüfung gespeichert. Eine unbemerkt beschädigte Kopie wird nie als
  Quelle verwendet.
- **Von der günstigsten Kopie lesen:** SSDs und laufende Platten zuerst, schlafende Platten werden nicht geweckt.
- **Neue Dateien verteilen** (optional): gleichzeitige Schreibvorgänge auf mehrere Platten.
- **Lese-Cache** (optional): oft gelesene Dateien zusätzlich auf der SSD.
- Ordnerlisten werden von allen Platten gleichzeitig gelesen (mergerfs `func.readdir=cor`, mit Rückfall).
- Wird eine Datei während des Kopierens verändert, wird das jetzt sicher erkannt und später erneut kopiert.

## 0.28.1 – schnellerer Windows-Explorer
- **Ordnerstruktur im Arbeitsspeicher** (Freigaben → Weitere Zugriffsarten, standardmäßig an): RAIDPool liest
  die Ordnerstruktur ein, während die Platten ohnehin laufen, und Linux hält sie bevorzugt im Speicher.
  Durchblättern und Dateinamen-Suche im Explorer kommen dann meist ohne Plattenzugriff aus.
- **Suche:** neuer Knopf 📋 kopiert den Pfad (z. B. `\\SERVER\Freigabe\Ordner`) zum Einfügen in die
  Adresszeile des Windows-Explorers.

## 0.28.0 – English user interface / Oberfläche auf Englisch
- **English UI:** the interface and the share-link pages are available in English and German. The language
  follows the browser; switch at the top right (DE/EN). Notifications, push messages, the weekly report and
  entity names follow the Home Assistant language (tab "Home Assistant" → Language).
- **Oberfläche auf Englisch:** RAIDPool und die Link-Seiten gibt es jetzt auf Deutsch und Englisch. Die Sprache
  richtet sich nach dem Browser, Umschalten oben rechts. Meldungen, Push, Wochenbericht und Entitätsnamen
  folgen der Sprache von Home Assistant (Reiter „Home Assistant“ → Sprache).
- Dokumentation zu allen neuen Funktionen ergänzt.

## 0.27.0 – Zugriff, Suche, Plattentest, Wochenbericht, Fotogalerie
- **WebDAV** (Freigaben → Weitere Zugriffsarten): Freigaben per WebDAV für Handy-Apps, macOS, Linux und Windows
  (HTTPS). Anmeldung mit den RAIDPool-Benutzern, Rechte wie bei den Freigaben, Löschen in den Papierkorb.
- **DLNA-Medienserver:** Fernseher finden Filme, Musik und Fotos aus ausgewählten Ordnern automatisch.
- **NFS** für Linux-Geräte, pro Freigabe einschaltbar, beschränkt auf das Heimnetz.
- **Dateisuche** über alle Pools (oben rechts „Suchen“) – im Datei-Index, ohne die Platten zu wecken;
  mit Herunterladen und „Ordner öffnen“. Auch auf den Link-Seiten gibt es jetzt eine Suche.
- **Plattentest** für neue Platten: Oberflächentest (nur lesen oder gründlich schreibend) und anschließend
  SMART-Langtest, Ergebnis als Meldung in Home Assistant.
- **SMART-Verlauf** je Platte mit Warnung, sobald Fehlerzähler (defekte/schwebende Sektoren, CRC-Fehler …) steigen.
- **Wochenbericht** (Reiter „Schutz“): Zusammenfassung per Push, E-Mail-Benachrichtigungsdienst oder als
  Meldung in Home Assistant – auf Wunsch nur, wenn es etwas zu beachten gibt.
- **Fotogalerie auf den Link-Seiten:** Vorschaubilder, Vollbild mit Wischen und Pfeiltasten.

## 0.26.0 – Datenschutz: neuer Reiter „Schutz“
- **Externe Sicherung** (restic): verschlüsselte, versionierte Sicherungen auf USB-/Einzelplatte, einen
  anderen Pool, SFTP-Server, S3-Speicher (Backblaze, Wasabi, Hetzner …), REST-Server oder in die Cloud
  (OneDrive, Google Drive, Dropbox, pCloud, Box). Zeitplan oder „sobald die USB-Platte angeschlossen wird“,
  Aufbewahrung täglich/wöchentlich/monatlich/jährlich, monatliche Stichprobenprüfung, Wiederherstellen
  einzelner Dateien oder Ordner in einen eigenen Ordner oder an den Originalort.
- **Integritätsprüfung:** liest nachts alle Dateien, speichert Prüfsummen und erkennt schleichend beschädigte
  Kopien; diese werden automatisch aus einer guten Kopie repariert. RAID-Verbünde werden monatlich geprüft.
- **Dateiversionen:** pro Freigabe einschaltbar. Geänderte Dateien werden regelmäßig aufgehoben und sind unter
  Windows über „Vorherige Versionen“ und in RAIDPool wiederherstellbar – auch gelöschte Dateien.
- **Speicherbegrenzung pro Freigabe:** Windows zeigt die Begrenzung als Laufwerksgröße an; ist sie erreicht,
  wird die Freigabe schreibgeschützt und Home Assistant meldet es.

## 0.25.0 – Vorbereitung für die Veröffentlichung / preparing the public release
- **Beta-Kennzeichnung** im App-Store, Hinweis auf Backup und `read_only`.
- **Englische Beschreibung und Anleitung** (DOCS.md), deutsche Anleitung jetzt in DOCS.de.md; Optionen in
  Home Assistant auf Deutsch und Englisch beschriftet.
- **Sichere Standardwerte für neue Installationen:** externe Links sind aus, bis sie eingeschaltet werden
  (bestehende Links laufen weiter); die HA-Integration wird nur noch auf Wunsch installiert (Updates einer
  schon installierten Integration weiterhin automatisch).
- **„Diagnose herunterladen“** (Reiter „Home Assistant“) für Fehlerberichte – ohne Passwörter, Token, Namen,
  Pfade oder Dateinamen.
- Vorlagen für Fehlerberichte und Ideen auf GitHub, Sicherheitsrichtlinie (SECURITY.md).
- Gerätehersteller in Home Assistant heißt jetzt „RAIDPool“.

## 0.24.9
- **Seite „Freigaben“ zuckte beim Aktualisieren:** Der Bereich „Externe Links“ wurde kurz geleert und dann
  neu geladen, dadurch sprang die Seite. Jetzt wird alles in einem Schritt aufgebaut – und nur, wenn sich
  wirklich etwas geändert hat (auch auf der Übersicht).

## 0.24.8
- **Oberfläche nutzt die ganze Bildschirmbreite** (statt max. 1200 px). Pools werden breit angezeigt –
  links Belegung, Zahlen, Duplizierung und Cache, rechts die Platten. Auf schmalen Bildschirmen wie bisher
  untereinander. Karten-Raster (Freigaben, Links, Platten …) zeigen auf breiten Bildschirmen mehr Spalten.

## 0.24.7
- **Fehler 501 „Unsupported method ('{}GET')“ nach dem Abmelden behoben:** Der Link-Server hat bei manchen
  Anfragen den Inhalt nicht gelesen; die nächste Anfrage über dieselbe Verbindung kam dadurch kaputt an.

## 0.24.6
- **Startseite zeigt alle Freigaben mit Anmeldung:** Links mit „Home-Assistant-Anmeldung“ oder „Eigenes Login“
  stehen auf der Startseite (Name sichtbar, hinein nur mit Anmeldung). Ein Klick führt zur Anmeldung.
  Nach der HA-Anmeldung stehen Ordner mit Zugriff oben („✓ Zugriff“). Links „Jeder mit Link“ werden nie
  aufgelistet. Pro Link abschaltbar („Auf der Startseite anzeigen“).

## 0.24.5
- Link-Seite: neuer Knopf **„🖼 Fotos/Videos“** – öffnet am Handy direkt die Fotoauswahl der Galerie mit
  Mehrfachauswahl. „⬆ Dateien“ bleibt für alles andere (Dateimanager, Kamera).

## 0.24.4
- **Link-Seite: Klick auf einen Unterordner führte zur Startseite.** Ordner, „Zurück“ und die Pfadleiste
  öffnen jetzt den richtigen Unterordner (betraf vor allem Links über die HA-Adresse).

## 0.24.3
- **Link-Server startete nicht („Address already in use“):** Port 8098 war schon von einem anderen Dienst
  belegt. Der Link-Server nutzt jetzt Port **38098** und weicht automatisch auf einen freien Port aus;
  die Integration bekommt den tatsächlichen Port mitgeteilt (Integration 1.1.2).
- Externe HA-Adresse wird nach einem HA-Neustart schneller wieder erkannt.

## 0.24.2
- **Links über die HA-Adresse:** RAIDPool prüft jetzt selbst, ob `https://<ha>/raidpool-share/…` wirklich
  bei RAIDPool ankommt. Wenn nicht (meist: Home Assistant wurde nach dem Update noch nicht neu gestartet),
  steht unter „Externe Links“ ein Hinweis mit Knopf „Home Assistant jetzt neu starten“.
- Integration „RAIDPool“ 1.1.1: Weiterleitung wird immer eingerichtet und alle 5 Minuten aufgefrischt;
  RAIDPool sieht, welche Version in Home Assistant gerade läuft.
- Link-Seite erkennt die Link-Adresse robuster.

## 0.24.1
- **Ordner durchsuchen statt eintippen:** Beim Anlegen eines Links, einer Freigabe, eines Netzwerkspeichers für
  Home Assistant und beim Erlauben einer Zugriffsanfrage öffnet sich eine Ordnerauswahl – mit
  **„+ Neuer Ordner“** direkt an der gewählten Stelle. Die Auswahl zeigt die echten Ordner (auch gerade erst
  angelegte), nicht nur die aus dem Datei-Index.
- „+ Link“ fragt zuerst nach dem Ordner; der Link-Name wird daraus übernommen.

## 0.24.0
- **Links teilen:** Knopf „📤 Teilen“ an jedem externen Link (öffnet sich auch direkt nach dem Anlegen):
  QR-Code, Kopieren, Teilen-Menü des Geräts (Handy und PC), WhatsApp, Telegram, E-Mail, SMS, fertiger
  Text mit Hinweis auf Login/Ablaufdatum, QR-Code speichern, kopieren oder drucken.
- Auch Empfänger können einen Link über „📤 Teilen“ mit QR-Code weitergeben.
- QR-Codes werden direkt im Browser erzeugt – kein fremder Dienst sieht die Links.

## 0.23.0
- **Externe Links: Daten direkt statt über Cloudflare.** Link-Seite und Anmeldung laufen weiter über
  Cloudflare/HA, Up- und Downloads gehen direkt zum Server – mit automatischem Rückfall:
  1. **Direkter Weg** (Portfreigabe): eigener Name als „DNS only“-Eintrag bei Cloudflare. RAIDPool hält
     die IP aktuell (DynDNS, IPv4 + IPv6), holt das HTTPS-Zertifikat bei Let's Encrypt über Cloudflare-DNS
     und richtet die Portfreigabe per UPnP ein (FritzBox: „Selbstständige Portfreigaben erlauben“).
     Der direkte Server nimmt nur signierte, zeitlich begrenzte Tickets an.
  2. **Peer-to-Peer** (WebRTC, ohne Portfreigabe), optional.
  3. Sonst wie bisher.
- Die Link-Seite zeigt, welcher Weg gerade genutzt wird (⚡ Direkt / 🔗 Peer-to-Peer / ☁️ Standard).
- Einstellungen und Status unter Freigaben → Externe Links → Einstellungen.

## 0.22.0
- **Externe Links (wie Google Drive):** Ordner oder bestehende Freigaben per Link nach außen geben
  (Reiter „Freigaben“ → „Externe Links“ oder „🔗 Link“ an einer Freigabe).
  - Zugang: jeder mit Link, Home-Assistant-Anmeldung (optional nur bestimmte Benutzer) oder eigenes
    Login nur für den Link.
  - Rechte: lesen, lesen + schreiben (nur hinzufügen, nie überschreiben) oder lesen, schreiben, löschen
    (Gelöschtes landet im Papierkorb des Pools).
  - Optionale Limits fürs Schreiben: Gesamtmenge, Größe pro Datei, Anzahl Dateien. Ablaufdatum
    (Standard 30 Tage).
  - Datei-Browser für Empfänger: Herunterladen (auch Ordner als ZIP), Videos/Bilder direkt ansehen,
    Hochladen per Ziehen in Teilen (große Dateien, auch über Cloudflare), Ordner anlegen.
- **Portal:** Wer die Link-Adresse ohne Link öffnet, kann sich mit Home Assistant anmelden und sieht die
  für ihn freigegebenen Ordner – oder **Zugriff anfragen**. Anfragen kommen als Push aufs Handy mit
  „Erlauben“/„Ablehnen“ und stehen in RAIDPool.
- **Erreichbar über jeden Fernzugriff:** standardmäßig unter der Home-Assistant-Adresse
  (`…/raidpool-share/`, über die Integration – Cloudflare, Nabu Casa, Portfreigabe, Tailscale) oder
  unter einer eigenen Adresse (Link-Server auf Port 8098, optional mit eigenem HTTPS-Zertifikat).
- Integration „RAIDPool“ 1.1.0 (Home Assistant nach dem Update einmal neu starten).

## 0.21.2
- Neues Symbol (NAS mit vier Einschüben) für App, Integration und Weboberfläche.

## 0.21.1
- Integration „RAIDPool“ in Home Assistant hat jetzt ein eigenes Symbol (nach dem Update Home Assistant einmal neu starten).

## 0.21.0
- **RAIDPool als Backup-Speicherort in Home Assistant:** Die App bringt die Integration „RAIDPool“ mit
  und installiert sie selbst. Nach einem HA-Neustart wird sie gefunden; danach steht RAIDPool unter
  *Einstellungen → System → Backups* als Speicherort zur Verfügung (wie Google Drive). Backups gehen
  direkt an RAIDPool – ohne Netzlaufwerk, beim Neustart kann nichts hängen. Der Backup-Ordner wird
  automatisch 2× gespeichert.
- **Ordner per Klick in Home Assistant einbinden:** Als Medien (Medienbrowser), Share (für andere Apps)
  oder Backup-Speicherort. RAIDPool legt Freigabe, internen Benutzer und Netzwerkspeicher selbst an.
- **Notfall-Kopie:** Die Einstellungen (Pools, RAID, Freigaben, Backup-Ordner) liegen zusätzlich auf
  jeder Pool-Platte. Eine neu installierte RAIDPool-App stellt damit alles automatisch wieder her –
  danach das HA-Backup direkt aus RAIDPool einspielen.
- Neuer Reiter „Home Assistant“ mit Anleitung für den Fall, dass die System-SSD ausfällt.

## 0.20.5
- **Duplikate-Seite öffnet sofort:** Die Liste kommt zuerst, Vorschläge, Ordneransicht und Papierkorb
  werden danach nachgeladen. Der Papierkorb wird nur noch im Hintergrund auf den Platten durchsucht (nach
  Änderungen sofort, sonst alle 10 Minuten) – vorher blockierte das bei vielen gelöschten Dateien die Seite.
- Nach Start, Suche und Löschen bereitet RAIDPool die Ansichten im Hintergrund vor.

## 0.20.4
- **Duplikate-Seite schnell, auch während gelöscht wird:** Ergebnisliste, Zusammenfassung und
  Ordneransicht werden zwischengespeichert statt bei jedem Aufruf ~100.000 Zeilen neu aufzubauen; der
  Papierkorb wird nur noch höchstens einmal pro Minute auf den Platten durchsucht.
- Laufender Löschvorgang (Fortschritt, frei gewordener Platz) auch in der Live-Ansicht auf der Übersicht.

## 0.20.3
- **Lösch-Warteschlange:** Weitere Löschaufträge werden auch während eines laufenden Löschvorgangs
  angenommen, verschwinden sofort aus der Liste und werden nacheinander abgearbeitet (vorher wurden sie
  abgelehnt und blieben stehen).

## 0.20.2
- Ansicht „Nach Ordner“ besser lesbar: Ordnerpfad in normaler Schrift, übergeordnete Ordner grau, der
  Ordner selbst fett (statt dunkelblauem Link-Text). Links überall in der Akzentfarbe.

## 0.20.1
- Nach einem Update zeigt die Weboberfläche sicher die neue Version (Browser hielt bisher alte Skripte
  im Zwischenspeicher, neue Funktionen fehlten bis zum harten Neuladen).

## 0.20.0
- **Duplikate sortieren:** nach Platzverschwendung, Dateigröße, Anzahl Kopien, Ordner, Dateiname, neueste
  oder älteste zuerst (wird gemerkt).
- **Ansicht „Nach Ordner“:** alle Ordner mit Duplikaten, wie viele ihrer Dateien auch woanders liegen und wie
  viel frei würde – mit „Markieren“ (alles in diesem Ordner) und „Behalten“ (Kopien woanders markieren).
- **Ordner-Aktionen an jeder Datei:** „alle hier markieren“ und „nur diesen Ordner“ (zeigt nur Gruppen mit
  Dateien in diesem Ordner). Markieren wirkt über *alle* Gruppen, nicht nur die geladenen; die letzte
  Kopie einer Datei bleibt immer.
- **Vorschläge (Mustererkennung):** erkennt Sammelordner wie „Unsortiert“, „Download“, „DCIM“, „Import“ oder
  Ordner, deren Dateien sortiert in mehreren anderen Ordnern liegen – „Alle markieren“ mit einem Klick.
  Außerdem Kopien am Namen („Foto (1).jpg“, „Foto - Kopie.jpg“), deren Original daneben liegt.
- **Löschen im Hintergrund:** markierte Dateien verschwinden sofort aus der Liste; Vergleich und Verschieben
  in den Papierkorb laufen mit Fortschrittsanzeige weiter.
- **Papierkorb** als eigener Bereich: je Löschvorgang Dateiliste, „Wiederherstellen“ und „Endgültig löschen“,
  dazu „Alles endgültig löschen“.

## 0.19.5
- **Schöneres HA-Dashboard:** Tortendiagramme in TB mit Anteilen in %, Pool-Diagramm in voller Breite;
  je Platte ein kleines Diagramm „xx % belegt“ (zwei nebeneinander) und darunter eine Zeile mit
  Belegung, Temperatur, freiem Platz und Schalter für die Direktfreigabe. Kurze, eindeutige Plattennamen
  (z. B. „WD80EFZZ · A1B“).

## 0.19.4
- „Dashboard in HA erzeugen“ trägt apexcharts-card und Bubble Card als Dashboard-Ressource ein, falls sie
  installiert, aber nicht eingetragen sind (sonst zeigt HA bei den Tortendiagrammen „Konfigurationsfehler“).

## 0.19.3
- **Schnelleres Kopieren vieler Dateien:** Der Pool hält Dateiinfos, Ordnerlisten und „gibt es nicht“-Antworten
  2 Sekunden im Zwischenspeicher. Samba prüft beim Anlegen jeder Datei, ob es sie (auch in anderer
  Groß-/Kleinschreibung) schon gibt – vorher ging das jedes Mal durch alle Platten und beide Pool-Ebenen.
  Kennt die installierte mergerfs-Version eine Option nicht, wird ohne eingehängt.

## 0.19.2
- Live-Ansicht zeigt die CPU-Last je Programm im Add-on (Samba, mergerfs, NTFS-Treiber, RAIDPool) –
  hilft zu sehen, was einen Kopiervorgang bremst.
- Der Abgleich nach dem Start läuft erst nach 15 Minuten (nicht mehr direkt nach jedem Update).

## 0.19.1
- Während der Mover den SSD-Cache auf die Platten verteilt (inkl. aller Kopien), ruht die
  Platte-zu-Platte-Duplizierung; Scans, Abgleich, Ausbalancieren und Duplikatsuche pausieren ebenfalls.
  Wartende Dateien werden danach bearbeitet. Die Live-Ansicht zeigt das an.

## 0.19.0
- **Downloads auf der SSD fertigstellen** (SSD-Cache, standardmäßig an): Archiv- und Downloadteile (.rar,
  .part, .7z, .zip, .001 …) bleiben auf der SSD (bis 24 h einstellbar) – sie werden nach dem Entpacken
  meist gelöscht und müssen so nie auf die Platten. Ein Ordner wird erst verschoben, wenn darin die
  eingestellte Zeit nichts mehr passiert ist (Download bzw. Entpacken fertig). Wird die SSD voll, wird
  trotzdem verschoben.

## 0.18.0
- **Vorrang für Kopiervorgänge:** Wird über die Freigaben viel geschrieben (Datei zum Schreiben geöffnet und
  mehr als 20 MB/s), pausieren Scans, nächtlicher Abgleich, Ausbalancieren und Duplikatsuche. Neue Dateien
  werden weiter sofort bearbeitet. Die Live-Ansicht zeigt „Kopiervorgang erkannt“.
- **SSD-Cache → Platten parallel:** Der Mover schreibt mehrere Dateien gleichzeitig auf verschiedene
  Platten (eine Datei je Platte) und legt dabei direkt die Soll-Anzahl Kopien an – einmal von der SSD
  lesen, auf zwei Platten gleichzeitig schreiben. Kein zusätzlicher Duplizierungsschritt mehr nötig.

## 0.17.0
- **Live-Ansicht** oben in „Übersicht“ und „Duplizierung“ (alle 2 Sekunden aktualisiert, zuklappbar):
  laufende Vorgänge mit Fortschritt und aktueller Datei (Duplizieren inkl. Geschwindigkeit, SSD-Cache →
  Platten, Scans, Abgleich, Duplikatsuche, Dateisystem-Prüfung, Warteschlange), Auslastung von CPU,
  Arbeitsspeicher und RAIDPool selbst, Lese-/Schreibrate und Auslastung jeder Platte, über die Freigaben
  gerade geöffnete Dateien (liest/schreibt) und zuletzt geänderte Dateien.

## 0.16.0
- **Duplikatsuche viel schneller und schonender:** Statt Kandidaten komplett zu lesen, vergleicht sie
  standardmäßig Größe und Inhalt an 10 Stellen (ca. 0,8 MB je Datei; Dateien bis 1 MB ganz). Bei großen
  Videos z. B. 0,8 MB statt mehrerer GB. Vor dem Löschen wird wie bisher jede Datei Byte für Byte mit der
  bleibenden verglichen – ein Fehltreffer kann nichts löschen.
- Einstellung „Vergleich“: Schnell (Stichproben, Standard) oder Gründlich (komplett lesen).
- Stichproben werden gespeichert und bei der nächsten Suche wiederverwendet.

## 0.15.2
- „Abbrechen“ der Duplikatsuche wirkte im Schnell- und Vollvergleich nicht (wurde als Lesefehler der
  aktuellen Datei gewertet, die Suche lief mit der nächsten weiter).

## 0.15.1
- **Duplizierung blieb stehen:** Eine kurz gesperrte Datenbank (während der Duplikatsuche) beendete den
  Duplizierungsdienst, die Warteschlange wuchs nur noch. Fehler werden jetzt abgefangen und später
  erneut versucht; die Duplikatsuche hält die Datenbank nicht mehr während langer Lesevorgänge gesperrt.
- Samba schreibt seine Meldungen in eine Datei statt in eine Pipe – kann Kopiervorgänge nicht mehr
  ausbremsen, wenn RAIDPool kurz beschäftigt ist.
- Dateien, die noch auf dem SSD-Cache liegen, landen nicht mehr unnötig in der Warteschlange (der
  Mover meldet sie nach dem Verschieben).
- Ordnerstatistik bei großen Pools höchstens alle 5 Minuten neu berechnen (spart CPU).

## 0.15.0
- **Duplikatsuche in bestimmten Ordnern:** „Ordner durchsuchen …“ wählt einen oder mehrere Ordner (auch
  ganze Pools oder Netzwerkquellen). Wahlweise mit allen anderen Dateien vergleichen (findet auch Kopien
  außerhalb) oder nur innerhalb der gewählten Ordner. Die letzte Suche zeigt, worauf sie beschränkt war.

## 0.14.0
- **Schneller Scan:** Abgleich und Duplikatsuche lesen nur noch Ordner neu ein, deren Änderungszeit sich
  geändert hat (neue, gelöschte, umbenannte Einträge) – meist Sekunden statt vieler Minuten, kaum
  Plattenlast. Unveränderte Ordner werden nicht einmal aufgelistet.
- Vollständiger Scan nur noch einmal pro Woche, beim ersten Mal, nach Platten-Änderungen (z. B. Ausfall)
  oder auf Knopfdruck („Neu scannen“).

## 0.13.3
- **Dateiliste bleibt bei Abbruch vollständig:** Ein Scan baut die neue Liste erst im Hintergrund auf und
  tauscht sie am Ende in einem Schritt aus. Vorher war die Liste nach einem Neustart/Update mitten im Scan
  nur teilweise gefüllt (Ordner zeigten plötzlich nur noch wenige Dateien – die Dateien selbst waren da).
- Wurde ein Scan abgebrochen, startet er nach dem Neustart automatisch neu.

## 0.13.2
- Echtzeit über Samba funktionierte nicht (/dev/log ist im Container schreibgeschützt). Die Meldungen
  kommen jetzt direkt aus der Samba-Ausgabe; im Log erscheinen sie nicht.
- Duplikatsuche erstellt die Pool-Dateiliste nur neu, wenn sie älter als 6 Stunden ist, und zeigt dabei
  den Fortschritt. Ein gleichzeitiger zweiter Scan desselben Pools wird verhindert (zählte Kopien doppelt).

## 0.13.1
- **Keine Fehlalarme „Platte ausgefallen“ mehr bei Last:** Antwortet eine Platte nur langsam (z. B. Scan
  und Downloads gleichzeitig), ist das Gerät aber vorhanden, wird sie bis zu 5 Minuten beobachtet statt
  sofort aus dem Pool genommen. Echte Ausfälle (Platte weg) werden weiter sofort erkannt.

## 0.13.0
- **Echtzeit-Duplizierung über Samba:** Jede über die Freigaben geschriebene, umbenannte oder gelöschte
  Datei meldet Samba direkt an RAIDPool – unabhängig von der Ordnerzahl (der HAOS-Kernel hat kein
  fanotify, das inotify-Kontingent reicht bei großen Pools nicht). Reines Lesen/Abspielen löst nichts aus.
- Vom SSD-Cache auf die Platten verschobene Dateien werden sofort dupliziert.
- **Netzwerkspeicher in HA, die auf RAIDPool zeigen** (z. B. Backup-Ziel \\SERVER\Backup), werden
  automatisch neu geladen, sobald RAIDPool läuft – beim HA-Start sind sie sonst „fehlgeschlagen“.

## 0.12.4
- Weboberfläche bleibt während eines laufenden Scans/Abgleichs bedienbar (zeigt kurz die letzten Werte),
  statt bis zum Ende zu warten und nicht zu laden.

## 0.12.3
- **Echtzeit-Duplizierung für große Pools:** neue und geänderte Dateien werden jetzt per fanotify für die
  ganze Platte erkannt – unabhängig von der Anzahl der Ordner. Vorher stand bei großen Pools
  „auf 0 Ordner begrenzt“ und dupliziert wurde erst beim Abgleich.
- Ordner-Überwachung (für Löschen/Verschieben) nutzt bis zu einem Drittel des Systemkontingents.

## 0.12.2
- **Schreibschutz erkannt:** Hängt der NTFS-Treiber eine Platte stillschweigend nur lesend ein (Windows-
  Schnellstart/Ruhezustand oder unsauberes Dateisystem), zeigt RAIDPool das jetzt an („unsauber“ +
  „nur lesend“) statt fälschlich [rw]. Vorher war dann der ganze Pool schreibgeschützt.
- „Prüfen und reparieren“ verwirft bei NTFS einen vorhandenen Windows-Ruhezustand und stellt so den
  Schreibzugriff wieder her.

## 0.12.1
- **Wichtig:** Die Echtzeit-Überwachung belegt nicht mehr das gesamte inotify-Kontingent des Systems.
  Vorher konnten dadurch u. a. Netzwerkspeicher (Backup-Ziel) in Home Assistant nicht eingehängt werden
  („No space left on device“). Jetzt höchstens ein Drittel, Rest per regelmäßigem Abgleich.
- Samba: Log-Meldungen „idmap range not specified“ und „usershares … Permission denied“ abgestellt.

## 0.12.0
- **SSD-Cache pro Pool**: neue Dateien landen zuerst auf der SSD und werden vom Mover auf die Platten
  verschoben (nach Alter, ab Füllstand und täglich zur eingestellten Uhrzeit), dort dupliziert.
- Cache-Ziel: **System-SSD von Home Assistant** (Ordner im Datenbereich, nicht in HA-Backups) oder eine
  **eigene SSD**; eine SSD kann von mehreren Pools geteilt werden. Größenlimit und Mindest-Freiplatz.
- Dateien in Benutzung werden nicht verschoben; Pause bei USV-Batteriebetrieb
- Beim Ausschalten/Wechsel wird der Cache vorher geleert; MQTT-Sensoren und Taste „Cache verschieben“
- Datei-Index wird nicht mehr in HA-Backups gesichert (wird neu aufgebaut)

## 0.11.0
- Neuer Reiter **RAID**: Software-RAID (mdadm) anlegen – RAID 0, 1, 5, 6, 10 und JBOD – mit ext4 oder XFS.
  Nur leere bzw. freie Platten wählbar (keine Pool-, System- oder DrivePool-Platten), Bestätigung durch
  Eintippen des Namens. Anzeige des nutzbaren Speichers schon bei der Auswahl.
- Status mit Erstsynchronisation/Wiederaufbau in %, Platten-Zustand, Prüfung, Platte ersetzen, Löschen
- Verbünde werden beim Start automatisch zusammengesetzt und eingehängt, erscheinen unter „Platten“
  und können in Pools aufgenommen werden
- Meldung in HA, wenn ein Verbund beeinträchtigt ist; MQTT-Gerät je Verbund (Zustand, Fortschritt, Problem, Prüfen)

## 0.10.1
- Erkennt den **Schutzmodus** der App: Hinweis in der Oberfläche und im Protokoll, statt der
  irreführenden Meldung zum Windows-Schnellstart
- Klare Fehlermeldung, wenn der Zugriff auf eine Platte verweigert wird

## 0.10.0
- Name überall nur noch **RAIDPool** (auch MQTT-Gerät, Seitenleiste, Meldungen)
- Neue Entitäten: **Größe, Frei, Belegt (GB)** je Platte; je Pool zusätzlich Belegt (GB),
  Duplizierte Kopien und Sonstiges – passend für Tortendiagramme
- Weboberfläche: **Tortendiagramme** für Pools (Daten/Duplikate/Sonstiges/Frei) und Platten (Belegt/Frei)
- **Dashboard „RAIDPool“ in HA erzeugen** (Knopf in der Übersicht): Tortendiagramme mit apexcharts-card
  und Bubble Cards (Füllstand als Slider, Schalter, Tasten) für alle Pools und Platten

## 0.9.0
- **Integration in Home Assistant über MQTT-Discovery** – kommt automatisch mit dem Add-on, sobald
  der Mosquitto-Broker läuft. Geräte für Add-on, jeden Pool und jede Platte mit Sensoren,
  Problem-Sensoren, Schaltern (SMB, Duplizierung, Direktfreigaben) und Tasten (Abgleich,
  Ausbalancieren, Scan, Duplikatsuche, SMART). Entfernte Platten verschwinden auch aus HA.
  Ohne Broker werden wie bisher einfache Sensoren gesetzt.
- **Direktfreigaben**: jede Platte eines Pools zusätzlich als eigene Freigabe (`\\server\Platte-<Name>`),
  Haupt- und Einzelschalter in der Oberfläche und als Schalter in HA, eigene Zugriffsrechte.

## 0.8.0
- **Weitere Servernamen**: HA ist zusätzlich z. B. als `\\SERVER` erreichbar (NetBIOS-Alias),
  mit Prüfung, ob der Name im Netzwerk noch belegt ist.
- **Zusätzliche IP-Adressen**: die alte IP des Windows-Servers übernehmen – mit Konfliktprüfung (ARP),
  automatischem Wiederherstellen und Entfernen beim Stoppen.
- **Weitere Anmeldenamen** pro Benutzer (z. B. die E-Mail-Adresse des Microsoft-Kontos), damit
  gespeicherte Anmeldungen der Geräte weiter funktionieren.
- **Freigaben vom alten Server übernehmen**: Namen, Beschreibung und (mit Adminrechten) Ordner werden
  ausgelesen und dem Pool zugeordnet. Zugangsdaten werden nicht gespeichert.

## 0.7.0
- **Plattenausfall im Betrieb** wird erkannt: Platte wird aus dem Pool gelöst (ohne Aushängen des
  Pools), Meldung in Home Assistant, fehlende Kopien werden sofort auf die übrigen Platten kopiert.
  Kommt die Platte zurück (z. B. USB), wird sie automatisch wieder eingebunden.
- **Platte hinzufügen** und **Platte ersetzen** für bestehende Pools – danach automatischer Abgleich.
- **Dateisystem-Prüfung (wie chkdsk)**: Prüfen bzw. Prüfen und reparieren pro Partition – NTFS mit
  `ntfsck` (Fallback `ntfsfix`), ext4, XFS, exFAT, btrfs (nur prüfen). Live-Protokoll, die Platte wird
  dafür kurz aus dem Pool gelöst.
- **SMART-Oberflächentest** (wie chkdsk /r) pro Platte.
- **Unsaubere NTFS-Platten** (z. B. nach Stromausfall) werden erkannt: nur lesend einbinden und melden
  (Standard), automatisch reparieren oder trotzdem einbinden.
- **USV über NUT**: bei Batteriebetrieb Pause von Duplizierung/Duplikatsuche/Ausbalancieren, optional
  Aushängen bei niedrigem Akku.
- Reste abgebrochener Kopien (`.nas-tmp-*`) werden aufgeräumt und nie mitgezählt.
- Basis jetzt Debian trixie (neuere Samba/mergerfs, ntfsck verfügbar).

## 0.6.0
- **Duplizierung wird hergestellt**: fehlende Kopien werden auf die Platte mit dem meisten freien
  Platz kopiert (Temp-Datei → Größenprüfung → umbenennen), Änderungszeit bleibt erhalten.
- **Echtzeit**: neue und geänderte Dateien werden nach kurzer Ruhezeit dupliziert, Änderungen an
  einer Kopie auf die anderen Platten übertragen, Umbenennen/Löschen über den Pool erkannt.
- **Täglicher Abgleich** (Standard 04:00) und beim Start – fängt alles ab, was die Echtzeit verpasst.
- **Unterschiedliche Kopien**: neueste übernehmen oder nur melden; gleich alte Kopien mit anderem
  Inhalt werden nie automatisch entschieden. Dialog „Lösen …“ zum Auswählen der richtigen Version.
- **Ausbalancieren** (manuell oder täglich) ab einstellbarem Füllstands-Unterschied, mit Obergrenze pro Lauf.
- **Platte aus Pool nehmen**: Dateien werden vorher umkopiert; auf der Platte selbst wird nichts gelöscht.
- Sicherheit: DrivePool-Übernahme setzt das Soll automatisch auf die erkannte Duplizierung;
  „Überzählige Kopien entfernen“ ist standardmäßig aus. Alles nur mit ausgeschaltetem `read_only`.

## 0.5.0
- Neuer Reiter **Freigaben** (SMB/Samba): ganze Pools und einzelne Ordner freigeben – auch beides
  gleichzeitig. Ordnerauswahl per Popup, fehlende Ordner werden angelegt.
- Rechte pro Freigabe und Benutzer (kein Zugriff / lesen / lesen + schreiben) und optionaler Gastzugriff
- Benutzer aus Home Assistant übernehmen (eigenes SMB-Passwort) oder reine SMB-Benutzer anlegen,
  Benutzer sperren, Passwort ändern
- Optionen: im Netzwerk sichtbar, Papierkorb (`.nas-recycle`), macOS-Optimierung, Time Machine mit Größenlimit
- Anzeige in der Windows-Netzwerkumgebung (WS-Discovery), aktive Verbindungen, Server-Einstellungen
- Das Add-on nutzt jetzt das Host-Netzwerk (für Port 445). Läuft das offizielle Samba-Add-on, wird das erkannt.

## 0.4.0
- **Netzwerkfreigaben** (SMB/CIFS und NFS) einbinden – Reiter Platten → „+ Netzwerkfreigabe“.
  Passwörter werden getrennt in `/data` gespeichert (nicht im sichtbaren Konfigurationsordner).
- Freigaben (und Platten) als **Pool-Mitglied**: mit eigenem PoolPart-Ordner oder
  „vorhandenen Inhalt direkt einbinden“ (z. B. ein externes NAS oder einen anderen Pool).
  Direkt einbinden geht auch mit aktivem Schreibschutz.
- **Duplikatsuche über zusätzliche Quellen**: Platten oder Freigaben außerhalb der Pools
  können mit durchsucht werden – Duplikate werden auch zwischen Pool und Quelle gefunden.

## 0.3.1
- Ordner ausschließen per Ordnerauswahl (Popup) statt Texteingabe; Ausschlüsse wirken sofort
- Liste „Dauerhaft ignoriert“ mit „Wieder anzeigen“ (einzeln oder alle)
- Korrektur: leere Auswahlleiste wurde manchmal angezeigt

## 0.3.0
- Neuer Reiter **Duplikate**: findet inhaltsgleiche Dateien (z. B. doppelt heruntergeladen),
  auch mit unterschiedlichen Namen. Pool-Duplizierung zählt nicht als Duplikat.
- Vergleich in Stufen: Größe → Anfang/Mitte/Ende → kompletter Inhalt; vor dem Löschen zusätzlich
  Byte-für-Byte. Hash-Cache, erneute Suchen lesen nur neue/geänderte Dateien.
- Auswahl zum Löschen mit Pfadvergleich, automatisch markieren (neueste/älteste/kürzester Pfad),
  einmalig oder dauerhaft ignorieren, Ordner ausschließen, Papierkorb mit automatischer Leerung.
- Ausführung manuell, nach Zeitplan (Tage + Uhrzeit) oder automatisch im Leerlauf
  (pausiert bei CPU-/Plattenlast). Niedrigste CPU- und I/O-Priorität, Lesegeschwindigkeit begrenzbar.

## 0.2.0
- Energieverwaltung pro Platte: Dauerbetrieb (Standard), Herstellervorgabe oder Abschalten nach Zeit
- Dauerbetrieb: Standby-Timer aus (hdparm -S 0), Kopfparken aus (APM 254), zusätzlich alle 3 min
  ein kurzer Lesezugriff – hält auch USB-Gehäuse wach, die sich selbst abschalten
- SMART: Anläufe (Motor) und Kopf-Parkvorgänge, Warnung ab 300.000 Parkvorgängen, eigene Sensoren

## 0.1.0
- Erste Version: Platten- und SMART-Übersicht, DrivePool-Übernahme (nur lesend), Pool per
  mergerfs, Duplizierungs-Analyse pro Ordner, Soll-Duplizierung, Sensoren, Weboberfläche.
