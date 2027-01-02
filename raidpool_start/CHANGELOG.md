# Changelog

## 0.36.8
- Start auf dem Laptop ohne eigene Einblendung, Bilder werden vollständig gelesen

## 0.36.7
- Mail: Blindkopie, Entwürfe zeigen den Empfänger. Vorbereitung für das Programm Mail von RAIDPool OS

## 0.36.6
- YouTube-Kommentare und Videodaten, Suche bleibt auf dem Laptop in der Mitte

## 0.36.5
- Suche findet Alben, Personen und Musik

## 0.36.4
- Auf einem Laptop mit RAIDPool OS öffnen sich die Einstellungen als eigenes Programm. Im Browser bleibt alles wie bisher.

## 0.36.3
- YouTube: Solange ein Video lädt, steht sein Vorschaubild mit einem Ladekreis da, statt einer schwarzen Fläche mit der Bedienung von YouTube.
- YouTube auf einem Laptop mit RAIDPool OS: Der Player lässt sich im Seitenmenü mit dem eigenen YouTube-Konto anmelden. Dann gilt ein vorhandenes Premium auch dort.

## 0.36.2
- Uhr, Suche und Meldungen schieben sich nicht mehr hinter ein Fenster, das auf dem Schreibtisch fixiert ist. Sie nehmen den Platz daneben und verschwinden erst, wenn er nicht mehr reicht.
- Ein fixiertes Home Assistant zeigt Titelzeile und Dashboard-Auswahl nur, wenn die Maus genau dort steht, und läuft unten weich aus.
- YouTube: Das Vorschaubild bleibt nicht mehr über einem laufenden Video stehen, und nach einem Sprung läuft das Video weiter.

## 0.36.1
- „Dateien“ öffnet auf einem Laptop mit RAIDPool OS das eigene Programm statt der Webansicht. Im Browser bleibt alles wie bisher.
- Andocken: Oben erscheinen nur noch wenige Aufteilungen. Welche, legst du unter Einstellungen → Andocken fest, dort lassen sich auch eigene anlegen.

## 0.36.0
- YouTube: Das Seitenmenü steht in jedem Fenster, auch neben einem laufenden Video. In schmalen Fenstern klappt es zu Symbolen ein, von Hand geht es mit dem Knopf „Menü“ oder der Taste B. Im Vollbild ist es ausgeblendet.

## 0.35.4
- Uhr und Datum werden nur noch neu gezeichnet, wenn sie sich ändern. Das entlastet den Laptop im Leerlauf.

## 0.35.3
- Ein großes fixiertes Fenster verdeckt keine anderen Fenster mehr. „Immer im Vordergrund“ legt es als Streifen an den Rand

## 0.35.2
- RAIDPool OS: JDownloader erscheint direkt im Fenster „Downloads“ statt in einem eigenen Browserfenster (braucht JDownloader-App 26.09.1-46)

## 0.35.1
- Fenster mit Pinnnadel (Home Assistant) kennen jetzt drei Arten: als Fenster, fest auf dem Schreibtisch oder immer im Vordergrund. Nur im Vordergrund bleibt ihr Platz frei, und dann wird nur das Fenster schmaler, das direkt daneben liegt.
- Andocken links und rechts ist immer die halbe Fläche. Für alles andere gibt es oben mehr Aufteilungen in zwei Reihen.
- Der Pfeil zum Aufklappen dreht sich, ohne den Knopf daneben auf den Kopf zu stellen.
- RAIDPool OS: Eigene Fenster sind bis in die Ecken rund, auch der Schatten.
- YouTube: Einblendungen des Players bleiben auch dann außerhalb des Bildes, wenn das Format des Videos nicht zu erfahren ist oder das Fenster sehr groß ist.

## 0.35.0
- RAIDPool OS: Eigene Programme öffnen sich als echte Fenster des Schreibtischs

## 0.34.0
- RAIDPool OS: Maschinen auf dem Laptop lassen sich in „Maschinen“ verwalten, ähnlich wie die auf dem Server
- RAIDPool OS: Vorbereitet für eine Leiste, die der Schreibtisch selbst zeichnet

## 0.33.1
- Leiste zittert nicht mehr, wenn die Maus darüberfährt

## 0.33.0
- Neue Optik: Farben passend zum Hintergrundbild, federnde Bewegungen, runde oder eckige Symbole, das Suchfeld verwandelt sich beim Tippen in die Trefferliste. Einstellbar unter Einstellungen → Design
- Der Dateimanager trägt dieselbe Optik
- Leiste: Es wächst immer das Symbol unter der Maus, nichts bleibt mehr groß stehen, und auch offene Programme lassen sich verschieben
- Google einrichten: Die Datei wird auch angenommen, wenn die Adresse dieses Geräts darin noch fehlt. Was zu tun ist, steht dann dabei
- Dieselbe Datei lässt sich mehrmals auswählen, vorher passierte beim zweiten Mal nichts. Fehler bleiben im Feld stehen

## 0.32.2
- Dateien lassen sich aus dem eigenen Dateimanager auf alle Ablagefelder ziehen, etwa bei Google, Karte, Papieren und Verlauf.

## 0.32.1
- RAIDPool OS: Programme wie Chrome gehören zum selben Fenstersystem wie die eigenen Fenster. Gleiche Auswahl der Aufteilungen, gleiche Plätze, Nachbarn gehen beim Ziehen einer Kante mit.
- Eigene Fenster, Leiste und Menüs liegen dort auch vor Programmen.

## 0.31.2
- Der unscharfe Hintergrund hinter Fenstern ist fein aufgelöst, ohne Klötzchen und Farbstufen. Safari und Laptops mit RAIDPool OS zeigten dort bisher ein grobes Bild ganz ohne Unschärfe.

## 0.31.1
- Leiste frei anordnen: Symbol greifen und an einen anderen Platz ziehen, die anderen rücken zur Seite. Auf dem Handy erst kurz gedrückt halten. Aus der Leiste gezogen, verschwindet es daraus.
- An- und Abmelden läuft ruhiger: Der Hintergrund blendet weich über, Startseite und Leiste kommen sanft dazu.

## 0.31.0
- Zugänge bleiben erhalten: Google (YouTube, Gmail), Dawarich, TomTom, Google Maps und ArcGIS liegen jetzt zusätzlich in deinem Konto von Home Assistant. Nach einer Neuinstallation und auf jedem weiteren Gerät sind sie mit der Anmeldung wieder da. Dort sind sie nicht verschlüsselt und stecken auch in den Sicherungen von Home Assistant. Abschalten lässt sich das in der Konfiguration der App (`save_logins`).
- JDownloader und andere eigene Seiten erscheinen auch auf Laptops mit RAIDPool OS in der neuen Ansicht. Bisher kam dort nur die klassische.
- Der Anmeldebildschirm steht wieder richtig, das Logo lag über der Überschrift.

## 0.30.1
- Jedes Fenster hat einen Knopf zum Maximieren. Noch ein Klick holt die vorige Größe und den vorigen Platz zurück, ebenso der Doppelklick auf den Kopf.

## 0.30.0
- Die Qualität von YouTube-Videos lässt sich wählen: über die Anzeige in der Leiste (z. B. „1080p“) oder das Zahnrad. Die Auswahl kommt von YouTube, danach geht es im eigenen Player an derselben Stelle weiter. Die Wahl gilt auch für die nächsten Videos.

## 0.29.2
- Startet ein YouTube-Video, halten andere an, auch in anderen Fenstern und Browser-Tabs. Wer mehrere gleichzeitig will, schaltet das im Zahnrad ein.

## 0.29.1
- Tempo 3- und 4-fach steht mit YouTube Premium im Zahnrad.

## 0.29.0
- Werbestellen im Video sind in der Leiste markiert und werden übersprungen, mit „Rückgängig“. Einstellbar je Art im Zahnrad. Die Angaben stammen von SponsorBlock (https://sponsor.ajay.app).
- Kapitel erscheinen als Trennstriche in der Leiste, ihr Name neben der Zeit.
- Der Player läuft mit dem YouTube-Konto, das im Browser angemeldet ist. Mit Premium also ohne Werbung und mit Tempo bis 4-fach. Abschaltbar im Zahnrad.
- Auf dem Regler blinkt keine Schreibmarke mehr. Nach dem Ziehen spulen die Pfeiltasten wieder.

## 0.28.4
- Beim Andocken über das Menü der Leiste behalten Fenster ihre Tabs und Tasten im Kopf.

## 0.28.3
- Wählt man ein Layout, rücken die anderen offenen Fenster von selbst in die freien Plätze.
- Ein neues Fenster nutzt den freien Platz neben einem angedockten, auch wenn dessen Breite von Hand geändert wurde.
- YouTube zeigt bei Pause in jeder Fenstergröße keine eigenen Einblendungen am Rand mehr.
- Beim Vergrößern eines YouTube-Fensters wird kein Video mehr versehentlich mitgezogen.

## 0.28.2
- Auch bei Pause und am Ende zeigt YouTube keine Titel, Logos und Vorschläge mehr im Bild.

## 0.28.1
- Shorts stehen wieder in der Mitte des Fensters.

## 0.28.0
- YouTube blendet beim Darüberfahren nichts mehr ein. Pause, Fortschritt, Spulen, Lautstärke, Untertitel und Vollbild stehen in einer eigenen Leiste unter dem Video.
- Tasten: Leertaste oder K (Pause), Pfeile links und rechts (5 Sekunden), J und L (10 Sekunden), M (Ton), Pfeile hoch und runter (Lautstärke).
- Die Warteschlange ist beim Abspielen eingeklappt.
- Ein Klick auf den Startbildschirm legt keine Fenster mehr ab.

## 0.27.0
- „Dokumente“ zeigt alles aus Paperless: Posteingang, Korrespondenten, Dokumenttypen, Tags, Jahre und Scanverlauf, dazu die Suche im Text.
- Ablagefläche: Dateien hineinziehen oder auswählen, Paperless liest sie ein. Der Fortschritt steht darunter. In einem Tag abgelegt, bekommt das Dokument ihn gleich mit.
- Word, Excel und PowerPoint stehen in der Übersicht.

## 0.26.0
- Die Suche findet Personen (Home Assistant, Immich, Absender aus Gmail und auf Wunsch Google-Kontakte), Alben aus Immich sowie Tags, Korrespondenten und Dokumenttypen aus Paperless.
- Personen, Alben und Dokumente stehen jetzt weiter oben. Bei Personen öffnet ein Klick die Auswahl: Fotos, Karte, Mail, Anrufen.
- Auch direkt nach dem Öffnen der Seite sucht sie in allen Programmen.

## 0.25.0
- YouTube hat eine Warteschlange: Videos einreihen, umsortieren und überspringen. Fertig gesehene fallen von selbst heraus.
- Ganze Playlists lassen sich auf einmal einreihen.
- Untertitel haben eine eigene Taste im Fensterkopf, auch im Vollbild (Taste C).

## 0.24.2
- Leiste und Fenster stehen immer in der Mitte des Bildschirms, solange sie nicht von Hand anders aufgeteilt sind.
- Ist am Rand etwas fixiert, wird das Fenster nur auf dieser Seite schmaler.

## 0.24.1
- Beim Wechsel des Hintergrunds wird nur noch das Bild getauscht. Fenster, Dashboards und eingebettete Programme bleiben stehen, wie sie sind.
- Der neue Hintergrund blendet weich über, und die Glasflächen blenden mit.
- Das Bild wird im Hintergrund vorbereitet, damit beim Wechsel nichts ruckelt.

## 0.24.0
- Medien: Bei Plex anmelden geht jetzt direkt in der Oberfläche, mit E-Mail und Passwort oder mit dem Handy per QR-Code. Es öffnet sich kein Fenster mehr
- Darsteller haben eine eigene Seite mit Lebenslauf und allen Filmen und Serien. „Fehlt mir“ zeigt nur, was nicht in der Mediathek liegt
- Titel außerhalb der Mediathek haben eine Seite mit Inhalt, Besetzung und Trailersuche
- IMDb: Verweis bei jedem Film. Noten und Stimmen lassen sich als Administrator über das Konto unten in der Seitenleiste einschalten
- JDownloader meldet dich still mit deinem Home-Assistant-Konto an (ab Version 26.09.1-41 der App)

## 0.23.3
- Downloads: Die Umwege aus 0.23.1 und 0.23.2 sind wieder entfernt. Die Ursache lag in einem alten Hintergrunddienst im Browser, den die JDownloader-App ab 26.09.1-40 selbst entfernt

## 0.23.2
- Downloads: JDownloader und andere eigene Seiten im Heimnetz erscheinen wieder im Fenster (die Lösung aus 0.23.1 reichte nicht)

## 0.23.1
- Downloads: JDownloader und andere eigene Seiten im Heimnetz erscheinen wieder im Fenster. Chrome hatte sie gesperrt, weil die Startseite aus dem Zwischenspeicher kam

## 0.23.0
- Medien: Beim ersten Öffnen verbindet jeder Benutzer einmal sein Plex-Konto. Danach ist er immer angemeldet und sieht seine und die gemeinsamen Mediatheken
- Administratoren ordnen anderen Benutzern auf Wunsch ein Profil aus Plex Home zu
- Seitenleiste in Medien anpassen: Einträge ausblenden und verschieben, je Benutzer gespeichert. Ausgeblendete Mediatheken fehlen auch auf der Startseite von Medien und bei den Sammlungen
- Große Knöpfe mit Symbol, zum Beispiel „Schreiben“ in Mail, sind wieder mittig
- Medien auf dem Handy: Titel und Suche überlappen nicht mehr

## 0.22.1
- Erkannten Film ändern: Sagt der Dateiname nichts aus, nimmt die Suche den Namen des Ordners oder den bisherigen Titel
- Hinweistexte in kleinen Fenstern werden nicht mehr abgeschnitten

## 0.22.0
- Medien: Jede Kachel hat Auswahlkreis, Abspielen, Stift und Drei-Punkte-Menü. Das Menü gibt es auch per Rechtsklick
- Bearbeiten-Fenster mit Angaben, Schlagwörtern, Plakat, Hintergrund, Logo, Quadrat-Bild, Datei-Info und Erweitert. Eigene Bilder per Auswahl, Hineinziehen oder Adresse
- Falsch erkannt: „Erkannten Film ändern“ sucht gleich mit dem Namen der Datei, danach holt Plex Plakat und Angaben neu
- Hinzufügen zu Sammlungen und Wiedergabelisten, auch für mehrere Titel auf einmal. Neue Sammlungen lassen sich dabei anlegen
- Sammlungen: Titel auswählen und festlegen, wo sie sichtbar sind. Dazu eine Warteschlange
- Bearbeiten können nur Administratoren

## 0.21.0
- Ohne Server: In der Windows-App und in RAIDPool OS bleibt die Startseite benutzbar. Dateien, Fotos, Videos, Musik und die Suche kommen dann von diesem Gerät. Was den Server braucht, sagt es und tritt in der Leiste zurück
- Mit Server zeigt „Dateien“ dort die Ordner des Geräts und des Servers zusammen, die Suche findet auch Dateien auf dem Gerät
- Hintergrund und Einstellungen sind ohne Server dieselben

## 0.20.0
- Dateien: Ein Klick auf Immich, Plex oder Siteloader öffnet die passende Ansicht direkt im selben Fenster, gleicher Platz, gleiches Design. Zurück führt wieder zu den Dateien
- Fotos und Medien haben dafür den Knopf „Als Dateien zeigen“. Damit stehen alle Werkzeuge des Dateimanagers auch für Alben und Mediatheken bereit
- Antwortet Plex nicht, steht der Hinweis mittig und nennt den nächsten Schritt

## 0.19.3
- Dokumente: Verbindung zu Collabora klappt auch, wenn die Startseite über https läuft

## 0.19.2
- Eingebettete Dashboards laden auch direkt nach einem Update nur ihre eigenen Karten

## 0.19.1
- Fehlt in einem eingebetteten Dashboard eine Karte, wird nur noch diese eine nachgeladen statt aller. Das konnte die Seite lange anhalten
- Welche Karten ein Dashboard braucht, bleibt auch nach einem Neustart der App bekannt

## 0.19.0
- Neu: Dokumente. Word, Excel und PowerPoint im Fenster bearbeiten und neu anlegen, auch zu mehreren. Dafür wird die App „Collabora“ gebraucht, die Dateien bleiben auf dem eigenen Server
- Der Stand von vor dem Bearbeiten lässt sich mit einem Knopf zurückholen

## 0.18.0
- Suche über alles: Fotos nach Inhalt („Hund am Strand“), Dokumente aus Paperless mit Textstelle, Filme und Serien, Termine und Mails in einem Feld
- Neu: Sicherung. Eine Ampel zeigt, ob Dateien und Home Assistant gesichert sind, mit „Jetzt sichern“. Fehlt etwas, steht ein Hinweis auf der Startseite
- Eigene Webseiten als Symbol anlegen, unter Apps und auf Wunsch in der Leiste
- Startseite zeigt, was gerade läuft, mit Pause, Weiter und Lautstärke, dazu Fotos von heute vor einigen Jahren

## 0.17.0
- Neu: Mail. Gmail lesen, suchen, ordnen, beantworten und schreiben, mit Anhängen und Labels. Verbunden wird es mit einem Knopf je Benutzer, die Mails bleiben bei Google. Nachrichten laufen ohne Skripte, Bilder aus dem Internet erst auf Wunsch
- Neu: Kalender. Alle Kalender aus Home Assistant als Monat oder Woche, neue Termine eintragen und löschen
- Startseite zeigt die nächsten Termine und die Zahl der ungelesenen Mails

## 0.16.0
- Marktplatz: alle Updates sind zu sehen und lassen sich einzeln oder zusammen starten, mit Fortschritt und Link zu den Neuerungen
- Marktplatz: Kacheln lagen übereinander, das ist behoben. Gestoppte Apps lassen sich dort starten
- Anmeldung: Fehlversuche von unterwegs sperren niemanden zu Hause aus, jede Adresse zählt für sich

## 0.15.1
- Eingebettete Dashboards laden nur die Karten, die sie zeigen. Fehlt in einem Pop-up doch eine, kommt sie von selbst nach

## 0.15.0
- Schneller: Fotos öffnen und scrollen auch bei Tausenden Bildern ohne Hänger
- Die Seite selbst liegt fertig im Browser und muss beim Öffnen nicht mehr Teil für Teil nachfragen
- Der Hintergrund wird nur noch einmal berechnet und danach fertig geladen, vor allem auf breiten Bildschirmen spürbar
- Ein eingebettetes Dashboard lädt erst, wenn die Startseite steht
- Änderungen in Home Assistant lösen nur noch dann Arbeit aus, wenn sie auf der Startseite zu sehen sind

## 0.14.0
- Verkehrslage wahlweise von TomTom oder Google. Google läuft mit fester Tagesgrenze und bleibt so in der Freimenge
- Baustellen, Sperrungen und Unfälle auch mit neueren TomTom-Schlüsseln
- Feste Blitzer aus OpenStreetMap zum Planen, während der Fahrt automatisch aus

## 0.13.3
- Uhr und Suche stehen immer mittig über der Leiste, auch wenn an einer Seite ein Fenster fixiert ist

## 0.13.2
- Quellenzeile der Karte nennt nur die Luftbilder, die gerade zu sehen sind

## 0.13.1
- Liefert ein Luftbild-Dienst leere Bilder, bleibt das normale Satellitenbild stehen statt einer weißen Fläche

## 0.13.0
- Karte läuft bis unter den Fensterkopf
- Satellitenbild scharf bis zum Haus: amtliche Luftbilder für 14 deutsche Bundesländer, Österreich, Schweiz, Frankreich, Niederlande, Spanien, Tschechien und die USA
- Bus und Bahn mit Umstiegen, Gleisen und Verspätungen, Abfahrt oder Ankunft wählbar
- Verkehrslage, Staus, Sperrungen und Baustellen, dazu Autorouten mit aktueller Fahrzeit (kostenloser Schlüssel von TomTom nötig, einmal für alle)
- Suche nach Restaurants, Tankstellen, Apotheken und mehr mit Öffnungszeiten; Orte zeigen Bild, Kurztext, Telefon und Webseite
- Touren als GPX, z. B. aus Komoot, mit Höhenprofil; Routen lassen sich als GPX speichern

## 0.12.0
- Karte: Weltkugel mit flüssigem Zoom, hell, dunkel oder als Satellitenbild, auf Wunsch mit Gelände in 3D. Kommt ohne Konto und ohne Schlüssel aus
- Personen, Autos und Orte aus Home Assistant, live
- Fotos aus Immich als Stapel an ihrem Ort (braucht RAIDPool ab 0.56.121)
- Verlauf aus Dawarich oder Home Assistant mit Zeitraum, Zeitregler und Abspielen
- Suche nach Orten und Adressen, Routen für Auto, Rad und zu Fuß, Sprung zu Google Maps und Street View, Orte merken

## 0.11.0
- Diashow für den Hintergrund: ein Thema aus dem Internet, ein eigenes Album aus Immich oder selbst zusammengestellte Bilder. Wechsel von einer Minute bis täglich, gemischt oder der Reihe nach, für jedes Bildschirmformat getrennt
- Home Assistant lässt sich fixieren (Pin im Fensterkopf): Es bleibt an seiner Stelle, auch auf der Startseite, und der Fensterhintergrund fällt weg
- Leiste mit Rechtsklick (auf dem Handy lange drücken): andocken, anheften oder lösen, umsortieren, schließen, Meldungen lesen
- Fenster gruppieren: zwei Bereiche oder die offenen Fenster bekommen ein gemeinsames Symbol und öffnen sich zusammen an ihrem Platz
- Meldungen aus Home Assistant, Updates und Warnungen vom Speicher stehen als Zahl am Symbol, je Bereich stummschaltbar

## 0.10.0
- Suche ergänzt Adressen wie Chrome: ein paar Buchstaben, Enter öffnet die Seite. Tab oder Pfeil rechts übernimmt den Vorschlag
- Dafür lernt die Startseite besuchte Seiten und Suchen, auf dem Server je Benutzer getrennt. Der Verlauf von Chrome, Edge oder Firefox lässt sich unter Einstellungen → Suche einmal übernehmen
- Einträge lassen sich einzeln (Umschalt+Entf) oder ganz löschen, „Nie vorschlagen“ gilt jetzt auch für Webseiten

## 0.9.1
- Home Assistant öffnet sich als Fenster am Rand. Andere Fenster rücken zur Seite, statt überdeckt zu werden. Es lässt sich verschieben, breiter ziehen und links oder rechts anlegen
- YouTube: Einstellungen im Fensterkopf für Untertitel (aus, Deutsch, Englisch), Tempo und Wiederholen. Untertitel sind zunächst aus
- Frei liegende Fenster lassen den Inhalt dahinter nicht mehr durchscheinen
- Auswahllisten erscheinen auch im Vollbild

## 0.9.0
- Medien neu: Plex mit Startseite, Mediatheken, Sammlungen, Wiedergabelisten und Musik (braucht RAIDPool ab 0.56.120)
- Detailseiten mit Hintergrundbild, Bewertungen, Besetzung, Bild- und Tonspuren, weiteren Titeln aus der Sammlung und Ähnlichem; Serien mit Staffeln und Folgen
- Sortieren und Filtern nach Genre, Jahrzehnt, Auflösung, Altersfreigabe, Tonsprache, Land, Regie und „Ungesehen“, Sprungleiste A–Z, Suche über Titel, Folgen, Sammlungen und Personen
- Eigener Player: weiterschauen, wo man aufgehört hat, Tonspur und Untertitel wählen, nächste Folge, Vollbild. Der Stand landet in Plex
- Hintergründe: Wallhaven als zweite Bildquelle, „Beliebt“ und „Mehr laden“
- Seite zum Datenschutz unter /datenschutz, Google verlangt sie für die Anmeldung

## 0.8.0
- Google: jeder Benutzer meldet sich mit einem Knopf an, unter Einstellungen → Google oder direkt in YouTube. Den Zugang richtet ein Administrator einmal für alle ein, indem er die Datei von Google ins Fenster zieht
- Den Zugang zu Google kann nur noch ein Administrator ändern
- YouTube: alle Tasten und Tabs sind auch im Vollbild da, im Fenster und auf dem ganzen Bildschirm. Sie blenden sich aus und kommen bei Mausbewegung zurück
- YouTube: beim Ziehen eines Videos zeigt ein Platzhalter in der Tableiste, wo es landet
- Hintergründe: Filter nach Bildformat (16:9, 21:9, 32:9, Hochformat) mit echten Panoramen, volle Schärfe bis 5120 Pixel Breite
- Sehr breite Bildschirme und Handys merken sich einen eigenen Hintergrund

## 0.7.0
- YouTube: Anmelden mit Google. Die Verbindung liegt auf dem Server, je Benutzer von Home Assistant getrennt
- YouTube: Startseite aus deinen Abos, Shorts, Abos, Playlists, „Mag ich“, „Später ansehen“ und ein eigener Verlauf
- YouTube: Rechtsklick-Menü (neuer Tab, neues Fenster, Miniatur, Playlist, Kanal, Link), Videos lassen sich auf Tabs, Playlists und andere Fenster ziehen, Tabs herausziehen
- YouTube: Video als Miniatur anheften, verschieben und in der Größe ändern. Sie bleibt über allen Fenstern und der Startseite
- YouTube: Bedienelemente für Vollbild liegen nicht mehr übereinander
- Zurück gilt für das Fenster unter der Maus: Zurück-Knopf im Fensterkopf, Maustaste, Alt+Pfeil links, Rücktaste. Auch in Speicher, Maschinen, Downloads, Dateien und Einstellungen
- Bleibt die Mitte zwischen angedockten Fenstern frei, ist dort die Startseite mit Hintergrund zu sehen
- Downloads: JDownloader wird im Fenster angezeigt, statt fälschlich als nicht einbettbar zu gelten

## 0.6.1
- JDownloader liegt ohne eigenen Rahmen und Hintergrund im Fenster Downloads (ab Version 26.09.1-39 der App, Option `start_url`)

## 0.6.0
- Neu: YouTube mit mehreren Fenstern und Tabs. Videos laufen beim Wechseln weiter, ein Tab lässt sich in ein eigenes Fenster legen und spielt dort an derselben Stelle weiter
- Vollbild im Fenster und auf dem ganzen Bildschirm. Links von YouTube aus der Suche öffnen sich direkt im Player
- Suche in YouTube mit eigenem kostenlosen Schlüssel, der nur auf dem Server liegt
- Suche: passt eine Webseite zum Getippten, öffnet Enter sie direkt. Google öffnet sich wieder richtig, denn im Fenster ließen sich Treffer nicht anklicken
- Downloads: JDownloader und Siteloader mit allen Bereichen in einem Fenster

## 0.5.0
- Dashboards aus Home Assistant liegen auch in neueren Versionen ohne eigenen Hintergrund auf der Seite
- Alben mit großen Titelbildern, sortiert nach „Neueste“ oder „A bis Z“
- Scrollen läuft deutlich flüssiger, beim Nachladen bleiben die vorhandenen Fotos stehen
- Bögen von Fenster und Seitenleiste passen zueinander
- Suche erkennt Webadressen wie die Adresszeile von Chrome und ergänzt besuchte Adressen. Strg+Enter hängt .com an, Alt+Enter öffnet einen neuen Tab
- Google-Ergebnisse öffnen sich in einem Fenster (abschaltbar)
- Maschinen: ein Klick öffnet die Webseite der Maschine oder ihre Konsole direkt im Fenster
- Neuer Bereich Downloads für JDownloader; eigene Webseiten von Apps lassen sich im Fenster zeigen
- Unschärfe des Hintergrunds einstellbar

## 0.4.2
- Bildersuche: Treffer bleiben gespeichert, die Themen werden vorab geholt, und bei Überlastung fragt die Seite selbst weiter nach

## 0.4.1
- Fotos und Medien lassen sich auf dem Handy wieder mit dem Finger scrollen
- Suche über einem offenen Fenster ist gut lesbar, das Fenster blendet so lange aus
- Handy: mehr Fotos nebeneinander, Monatszahlen stimmen auch bei vielen Bildern

## 0.4.0
- Mehrere Fenster gleichzeitig: verschieben, an Kanten und in Ecken andocken, Größe ändern, ablegen
- Beim Ziehen erscheinen oben fertige Layouts; danach fragt die Startseite, was in die freien Felder soll
- Angedockte Fenster teilen sich die Kante: eine ziehen, beide passen sich an
- Layouts für sehr breite Bildschirme (21:9 und 32:9) mit bis zu fünf Feldern
- Fenster sind nach dem Neuladen wieder da, wo sie waren; Strg+Alt+Pfeile dockt mit der Tastatur an
- Neuer Look: Fenster aus einem Guss mit Seitenleiste, weiche Verläufe, größere Uhr, eckige Symbole (umschaltbar)

## 0.3.1
- Suchleiste bleibt immer an ihrem Platz
- Nach einem Update lädt sich eine offene Seite selbst neu, alte und neue Teile mischen sich nicht mehr

## 0.3.0
- Eigener Anmeldebildschirm vor unscharfem Hintergrund, auch mit Zwei-Faktor-Code
- Hintergrund wird unscharf, sobald ein Fenster, die Suche oder die Seitenleiste offen ist
- Leiste unten: Symbole wachsen flüssig wie an Federn
- Viel schneller: Hintergrund und Unschärfe werden einmal fertig gerechnet statt in jedem Bild neu

## 0.2.0
- Klick neben ein Fenster oder die Seitenleiste führt zurück zur Startseite
- Suchleiste liegt nicht mehr über den Widgets
- Dateien: der ganze Dateimanager von RAIDPool, ohne eigenen Rahmen
- Speicher und Maschinen: alle Bereiche von RAIDPool und Proxmox Manager direkt im Fenster
- Zuhause: Dashboard und Ansicht frei wählbar, durchsichtig eingefügt, auch im großen Fenster
- Hintergrund: Fotos im Internet suchen (Wikimedia Commons), Wechsel deckt sich kreisförmig auf
- Neue Animationen beim Laden, Öffnen, Wechseln und in der Leiste

## 0.1.1
- Anmeldung klappt auch, wenn Home Assistant intern nicht auf Port 8123 läuft. Der Port wird selbst ermittelt

## 0.1.0
- Erste Fassung zum Testen: Uhr, Google- und Serversuche, Leiste unten mit allen Fenstern
- Zuhause als Seitenleiste mit einem Dashboard aus Home Assistant oder groß nach Räumen
- Sieben Designs, acht gemalte Hintergründe, eigene Fotos als Hintergrund
