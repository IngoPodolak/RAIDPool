# RAIDPool

*English documentation: [DOCS.md](DOCS.md)*

Festplatten-Pool und NAS für Home Assistant – Pool aus mehreren Platten mit Duplizierung pro Ordner
(Funktionsweise wie StableBit DrivePool), SMB-Freigaben, SSD-Cache, RAID, Duplikatsuche, Backups und
Freigabe-Links.

> **⚠️ Beta.** RAIDPool arbeitet direkt mit deinen Festplatten. Vor dem Einsatz unbedingt ein Backup
> wichtiger Daten anlegen. Mit `read_only: true` (Standard) wird nichts auf den Platten verändert –
> erst ausschalten, wenn alles passt. Nutzung auf eigenes Risiko.

## Grundfunktionen

- Platten erkennen (SATA/USB/NVMe) inkl. Modell, Seriennummer, Größe
- **SMART-Überwachung** (Temperatur, Betriebsstunden, kritische Attribute, NVMe-Verschleiß).
  Schlafende Platten werden standardmäßig **nicht** geweckt.
- **Bestehenden DrivePool übernehmen**: NTFS-Platten werden eingehängt, die Ordner
  `PoolPart.<GUID>` erkannt und per mergerfs zu einem Laufwerk zusammengefasst.
- **Duplizierung erkennen**: für jede Datei wird gezählt, auf wie vielen Platten sie liegt.
  Pro Ordner zeigt die Oberfläche Ist (z. B. 2× oder „gemischt 1–3×“), Soll, Dateien unter
  Soll und **abweichende Kopien** (gleiche Datei, unterschiedliche Größe).
- **Soll-Duplizierung pro Ordner** festlegen (vererbt sich an Unterordner) oder die erkannte
  DrivePool-Duplizierung mit einem Klick als Soll übernehmen.
- Sensoren in Home Assistant (`sensor.raidpool_<pool>_*`, `binary_sensor.raidpool_<pool>_problem`,
  `sensor.raidpool_disk_*`).

Die Dateien bleiben ganz normale Dateien auf NTFS – jede Platte ist an einem Windows-PC
weiterhin lesbar, und DrivePool kann die Platten jederzeit wieder übernehmen.

## Duplizierung herstellen

Der **Duplizierungsdienst** (Reiter Duplizierung, oben) sorgt dafür, dass jede Datei so oft auf
verschiedenen Platten liegt, wie es das Soll ihres Ordners vorgibt.

- **Echtzeit:** sobald eine Datei fertig geschrieben (geschlossen) ist, wird sie dupliziert – nach etwa
  2 Sekunden statt nach einer Ruhezeit. Die Ruhezeit (Standard 30 s) gilt nur, wenn unklar ist, ob eine Datei
  noch geschrieben wird, oder wenn sie sich während des Kopierens geändert hat. Wird eine Kopie geändert, wird
  die Änderung auf die anderen Platten übertragen.
- **Täglicher Abgleich** (Standard 04:00) und beim Start des Add-ons.
- **Neue Kopien** entstehen auf der Platte mit dem meisten freien Platz, zuerst als Temp-Datei,
  werden geprüft und erst dann umbenannt. Pro Platte bleibt ein einstellbarer Rest frei.
- **Geprüfte Kopien:** beim Kopieren wird eine Prüfsumme gebildet, die neue Kopie wird von der Platte
  gegengelesen und verglichen (Einstellung „Jede neue Kopie gegenlesen“, standardmäßig an). Die Prüfsumme wird
  gleich für die Integritätsprüfung gespeichert. Eine Kopie, deren Inhalt sich seit der letzten Prüfung
  unbemerkt verändert hat (schleichende Beschädigung), wird nie als Quelle verwendet – dann wird die nächste gute
  Kopie genommen und die beschädigte gemeldet.
- **Unterschiedliche Kopien:** je nach Einstellung gewinnt die neueste, oder es wird nur gemeldet.
  Sind beide gleich alt, wird nie automatisch entschieden – „Lösen …“ in der Dateiliste.
- **Überzählige Kopien entfernen** ist standardmäßig aus.
- **Ausbalancieren:** verschiebt Dateien von vollen auf leere Platten (manuell oder täglich).
- **Platte aus Pool nehmen** (Übersicht → Platte): kopiert vorher alles, was sonst fehlen würde.
- Bei der Übernahme eines DrivePools wird das Soll automatisch auf die erkannte Duplizierung gesetzt.
- Läuft nur, wenn `read_only` ausgeschaltet ist.

**Geschwindigkeit** (Einstellungen Duplizierung → „Sicherheit und Geschwindigkeit“):
- **Von der günstigsten Kopie lesen** (standardmäßig an): bei duplizierten Dateien werden zuerst SSDs und
  laufende Platten gelesen – schlafende Platten werden nicht unnötig geweckt.
- **Neue Dateien auf mehrere Platten verteilen** (standardmäßig aus): statt immer auf die Platte mit dem meisten
  freien Platz (wie DrivePool) zufällig, gewichtet nach freiem Platz. Schneller, wenn mehrere Dateien
  gleichzeitig geschrieben werden.
- Ordnerlisten werden von allen Platten gleichzeitig gelesen.

Hinweis: Wie bei der Hintergrund-Duplizierung von DrivePool wird eine neue Datei zuerst auf eine Platte
geschrieben; die zweite Kopie entsteht direkt nach dem Schließen der Datei. Mit SSD-Cache und Sofortkopie liegt
jede Datei sofort zweimal vor.

## SSD-Cache

Übersicht → Pool → **SSD-Cache → Einrichten**. Neue Dateien werden zuerst auf die SSD geschrieben und
später automatisch auf die Platten verschoben – dort greift die Duplizierung. Der Cache zählt nicht
zum Pool-Speicher.

- **SSD:** die System-SSD von Home Assistant (Ordner im Datenbereich der App, nicht in HA-Backups)
  oder eine eigene, eingehängte SSD. Eine SSD kann von mehreren Pools genutzt werden.
- **Verschieben:** nach X Minuten ohne Änderung, sofort ab Füllstand (Standard 80 %), täglich um eine
  feste Uhrzeit und jederzeit mit „Jetzt verschieben“. Geöffnete Dateien werden ausgelassen.
- **Grenzen:** Höchstgröße des Cache und Mindest-Freiplatz auf der SSD – bei der System-SSD genug für
  Home Assistant frei lassen.
- **Sofortkopie** (standardmäßig an): sobald eine Datei fertig geschrieben ist, wird sie zusätzlich (geprüft)
  auf eine Festplatte kopiert. So liegt keine Datei nur auf der SSD, das Schreiben bleibt trotzdem SSD-schnell.
  Der Mover schreibt später nur noch die fehlenden Kopien. Ausgeschaltet liegt eine Datei bis zum Verschieben
  nur einmal (auf der SSD).
  Schlafende Platten werden dafür nicht geweckt: Läuft eine passende Platte, wird sofort dorthin kopiert;
  schlafen alle, sammelt RAIDPool die Dateien und kopiert sie spätestens nach der eingestellten Wartezeit
  (Standard 30 Minuten, 0 = immer sofort). Kurzlebige Dateien (Logs, Temp-Dateien von Backups) sind bis dahin
  meist schon wieder gelöscht. Ob eine Platte läuft, erkennt RAIDPool an ihren Zugriffen und ihrer
  Schlaf-Einstellung, ohne sie anzusprechen.
- **Lese-Cache** (standardmäßig aus): Dateien, die innerhalb von 24 h mehrmals über die Freigaben gelesen
  werden, liegen zusätzlich auf der SSD und werden von dort geliefert. Die Kopien auf den Platten bleiben
  unverändert; nicht mehr genutzte Dateien werden wieder von der SSD gelöscht (standardmäßig nach 14 Tagen,
  oder sofort, wenn der Schreib-Cache den Platz braucht).
- Ein-/Ausschalten oder SSD wechseln hängt den Pool kurz neu ein; beim Ausschalten wird vorher geleert.

## RAID

Reiter **RAID** → „+ RAID anlegen“: Name, Typ (RAID 0/1/5/6/10 oder JBOD), Dateisystem und Platten
wählen. **Alle Daten auf den gewählten Platten werden gelöscht** – zur Bestätigung den Namen eintippen.
Platten aus Pools, mit DrivePool-Ordnern oder eingehängte Platten werden nicht angeboten.
Der Verbund ist sofort nutzbar; die Erstsynchronisation läuft im Hintergrund. Danach erscheint er
unter „Platten“ und kann in einen Pool aufgenommen und so freigegeben werden.
Ob RAID möglich ist, hängt vom Linux-Kern des Systems ab – die App zeigt es an.

## Ausfall, Neustart, Stromausfall

- **Platte fällt aus:** wird nach ca. 20 s erkannt, aus dem Pool gelöst, in HA gemeldet; Dateien mit
  Duplizierung werden sofort auf die übrigen Platten nachkopiert. Dateien, die nur 1× auf der
  defekten Platte lagen, sind verloren (wie bei DrivePool). Übersicht → „Ersetzen …“ nimmt eine neue
  Platte auf und stellt das Soll wieder her.
- **Neustart (Updates):** Core-Updates betreffen das Add-on nicht. Bei OS-/Supervisor-Neustart wird
  sauber ausgehängt; nach dem Start läuft ein Abgleich, Reste abgebrochener Kopien werden entfernt.
- **Stromausfall:** Unsaubere NTFS-Platten werden erkannt und standardmäßig nur lesend eingebunden,
  bis sie geprüft sind (Platten → „Prüfen und reparieren“). Empfehlung: USV + NUT-Integration,
  dann pausiert das Add-on bei Batteriebetrieb und kann bei niedrigem Akku alles sauber aushängen.

## Dateisystem prüfen (chkdsk)

Platten → Partition → **Prüfen** bzw. **Prüfen und reparieren**. Für NTFS wird `ntfsck` verwendet
(echte Prüfung/Reparatur unter Linux, kann aber kein Windows-Journal nachspielen – Platten, die
zuletzt unsauber an Windows hingen, besser unter Windows prüfen). Ist `ntfsck` nicht verfügbar, wird
`ntfsfix` genutzt (nur grundlegende Reparaturen). „Oberflächentest“ startet den SMART-Selbsttest der Platte.

## Integration in Home Assistant

Läuft der **Mosquitto-Broker** (offizielles Add-on), legt RAIDPool automatisch Geräte und
Entitäten an – keine zusätzliche Installation nötig:

- **RAIDPool**: Schalter SMB-Freigaben, Duplizierung, Direktfreigaben; Tasten Abgleich,
  Ausbalancieren, Duplikatsuche, SMART aktualisieren; Sensoren Duplikate, Warteschlange,
  SMB-Verbindungen, Problem, USV.
- **Pool …**: Belegt, Frei, Gesamt, Daten, Dateien, unter Soll, abweichende Kopien, Problem,
  Eingehängt; Tasten Neu scannen und Abgleich.
- **Platte …**: Temperatur, Zustand, Belegt, Betriebsstunden, Anläufe, Kopf-Parkvorgänge,
  Problem und Schalter **Direktfreigabe**.

### Dashboard

Übersicht → **Dashboard in HA erzeugen** legt das Dashboard „RAIDPool“ (Seitenleiste) an bzw.
aktualisiert es: Steuerung (Bubble Cards), je Pool ein Tortendiagramm (apexcharts-card) mit Daten,
Duplikaten, Sonstigem und freiem Platz plus Füllstand als Bubble-Slider, je Platte Füllstand,
Temperatur, Größe/Frei und ein Tortendiagramm. Benötigt die Karten **apexcharts-card** und
**Bubble Card**. Eigene Änderungen an diesem Dashboard werden beim erneuten Erzeugen überschrieben.

## Backups und Notfall (Reiter „Home Assistant“)

**Backup-Ziel:** Im Reiter „Home Assistant“ → **Installieren** kopiert RAIDPool die Integration „RAIDPool“
nach Home Assistant (nur auf Wunsch; Updates danach automatisch). Nach einem Neustart
wird sie unter *Geräte & Dienste* als gefunden angezeigt – hinzufügen, dann unter *Einstellungen → System →
Backups → Backup-Einstellungen* den Speicherort **RAIDPool** einschalten. Pool und Ordner legst du im
Reiter „Home Assistant“ fest.

**Netzwerkspeicher:** „+ Einbinden …“ trägt einen Ordner als Medien, Share oder Backup in Home Assistant
ein. Direkt (ohne Freigabe) geht es nicht: Home Assistant sieht Einhängungen einer App nicht.

**System-SSD defekt:**
1. Neue SSD, Home Assistant OS installieren, kurz einrichten.
2. RAIDPool installieren, Schutzmodus aus, starten – Pools, RAID, Freigaben und Backup-Ordner kommen aus
   der Notfall-Kopie auf den Platten (Ordner `.raidpool`). Passwörter der Freigabe-Benutzer sind darin nicht
   enthalten.
3. Home Assistant neu starten, Integration RAIDPool hinzufügen.
4. *Einstellungen → System → Backups*: neuestes Backup bei RAIDPool → Wiederherstellen. Danach ist alles
   wie vorher, auch die Passwörter.

## Externe Links

Standardmäßig **ausgeschaltet** (öffnet einen Zugang aus dem Internet) – Reiter „Freigaben“ → **Externe Links**
→ „Externe Links einschalten“. Ein Link gibt einen Ordner nach außen – mit Zugang „jeder mit
Link“, „Home-Assistant-Anmeldung“ oder „eigenes Login“, Rechten (lesen / + schreiben / + löschen),
optionalen Limits und Ablaufdatum.

**Adresse:** Standard ist die Home-Assistant-Adresse (`https://<ha>/raidpool-share/…`). Dafür muss die
Integration „RAIDPool“ eingerichtet sein (Reiter „Home Assistant“). Das funktioniert mit jedem
Fernzugriff von HA. Alternativ eine eigene Adresse auf den Link-Server (Port 38098):
- Cloudflare-Tunnel mit Token: im Cloudflare-Dashboard *Zero Trust → Networks → Tunnels → Public
  Hostname* `share.example.de → http://<Server-IP>:38098`.
- Ohne Cloudflare: Portfreigabe auf Port 38098 und in den Link-Einstellungen „HTTPS“ einschalten
  (Zertifikat aus `/ssl`, z. B. vom DuckDNS- oder Let's-Encrypt-Add-on), oder NGINX Proxy Manager.

**Daten direkt statt über Cloudflare** (Einstellungen → „Daten direkt“): Die Link-Seite läuft weiter über
Cloudflare/HA, Dateien gehen direkt zum Server. Dafür:
1. Cloudflare-API-Token mit der Vorlage „Zonen-DNS bearbeiten“ eintragen und einen eigenen Namen wählen
   (z. B. `direkt.example.de`, nicht der Name des Tunnels). RAIDPool legt den DNS-Eintrag (graue Wolke)
   an, hält die IP aktuell und holt das Zertifikat.
2. Port (Standard 8443, TCP) im Router auf den Server weiterleiten – per UPnP automatisch oder von Hand.
Erreicht der Empfänger den direkten Weg nicht, wird Peer-to-Peer (falls eingeschaltet) oder der normale
Weg genutzt.

Der Link-Server liefert nur die Link-Seiten aus, keine Verwaltung. Zugriffsanfragen kommen als Push
(Erlauben/Ablehnen) und stehen in RAIDPool.

## Direktfreigaben

Freigaben → **Direktfreigaben der Platten**: jede Platte eines Pools zusätzlich als eigene
Freigabe `\\server\Platte-<Name>` mit ihrem kompletten Inhalt. Hauptschalter und Schalter pro
Platte – auch in HA (`switch.raidpool_direktfreigaben`, `switch.raidpool_platte_…_direktfreigabe`).
Wird eine einzelne Platte eingeschaltet, während die Funktion aus ist, wird nur diese freigegeben.

## Netzwerkfreigaben

Unter **Platten → + Netzwerkfreigabe** lassen sich SMB- (Windows, Synology, QNAP, …) und
NFS-Freigaben einbinden. Sie verhalten sich danach wie eine Platte:

- **In einen Pool aufnehmen** – entweder mit eigenem `PoolPart`-Ordner (Pool-Daten getrennt vom
  restlichen Inhalt der Freigabe) oder **direkt** (der gesamte Inhalt erscheint im Pool, z. B. um
  ein externes NAS oder einen anderen Pool einzubinden).
- **Nach Duplikaten durchsuchen** – unter Duplikate → Einstellungen → „Zusätzlich durchsuchen“.

Mit `read_only: true` werden auch Freigaben nur lesend verbunden. Netzwerkfreigaben haben keine
SMART-Werte und keine Energieeinstellung.

## Freigaben (SMB)

Reiter **Freigaben**: den **ganzen Pool** und/oder **einzelne Ordner** daraus als Netzwerkfreigabe
anbieten, z. B. `\\homeassistant\DrivePool` und zusätzlich `\\homeassistant\Filme`.

- **Rechte** pro Freigabe und Benutzer: kein Zugriff, lesen oder lesen + schreiben; optional Gastzugriff.
- **Benutzer**: aus Home Assistant übernehmen oder reine SMB-Benutzer (z. B. Fernseher) anlegen.
  Home Assistant gibt Passwörter nicht heraus, daher wird für SMB ein eigenes Passwort vergeben.
- **Andere Apps** (z. B. ein Download-Programm) können diese Rechte übernehmen: Legt eine App in ihrem
  Konfigurationsordner die Datei `raidpool_shares.request` an, schreibt RAIDPool `raidpool_shares.json` daneben – je
  Home-Assistant-Benutzer die erlaubten Ordner unter `/media` und `/share`, sofern sie als Netzwerkspeicher in Home
  Assistant eingebunden sind. Passwörter stehen nicht darin.
- **Papierkorb**: über die Freigabe gelöschte Dateien landen in `.nas-recycle/<benutzer>`.
- **macOS / Time Machine**: Optimierung für Mac und Time-Machine-Ziel mit Größenlimit.
- **Wichtig:** Das offizielle Samba-Add-on belegt ebenfalls Port 445 – beide gleichzeitig geht nicht.
  Ist es aktiv, zeigt der Reiter einen Hinweis; dort stoppen und hier „Starten“.
- Mit `read_only: true` sind alle Freigaben nur lesbar.

### Umzug vom Windows-Server (gleiche Adressen behalten)

1. Windows-Server/VM **ausschalten** (Name und IP dürfen nicht doppelt im Netz sein).
2. Freigaben → **Vom alten Server übernehmen …** (vorher, solange er noch läuft) – oder Freigaben
   gleich benennen wie bisher.
3. Server-Einstellungen → **Weitere Servernamen**: alten Namen eintragen, z. B. `SERVER`.
4. Falls Geräte die IP nutzen: **Zusätzliche IP-Adresse** = alte IP des Servers; die Adresse im
   Router für DHCP sperren.
5. Benutzer mit **gleichem Passwort** anlegen und unter „Anmeldenamen“ den bisherigen Login
   eintragen (z. B. die E-Mail-Adresse des Microsoft-Kontos).

Am zuverlässigsten ist zusätzlich ein DNS-Eintrag im Router (`SERVER` → IP von Home Assistant).

## Duplikate

Reiter **Duplikate** findet Dateien mit identischem Inhalt – egal ob gleicher oder anderer Name.
Kopien, die der Pool selbst zur Duplizierung anlegt, werden nicht mitgezählt.

- **Vergleich:** gleiche Größe → Schnellvergleich (Anfang, Mitte, Ende) → kompletter Inhalt.
  Gleicher Name bei anderem Inhalt ist kein Duplikat. Vor dem Löschen wird jede Datei noch einmal
  Byte für Byte mit einer verbleibenden Kopie verglichen. Mindestens eine Datei pro Gruppe bleibt immer.
- **Ignorieren:** „einmal“ blendet bis zur nächsten Suche aus, „immer“ dauerhaft.
  Ganze Ordner lassen sich in den Einstellungen ausschließen.
- **Papierkorb:** Gelöschte Dateien landen zuerst in `.nas-trash` auf der jeweiligen Platte und
  werden nach der eingestellten Zeit endgültig gelöscht. „Vergleichen“ zeigt je Löschvorgang die gelöschte neben der
  behaltenen Datei; einzelne Dateien lassen sich zurückholen.
- **Ausführung:** manuell, nach Zeitplan oder automatisch im Leerlauf. Die Suche läuft mit
  niedrigster CPU- und I/O-Priorität, ist in der Geschwindigkeit begrenzt und verdrängt keine
  anderen Daten aus dem Cache. Im Automatik-Modus pausiert sie, sobald der Rechner beschäftigt ist.
- Löschen ist erst möglich, wenn `read_only` ausgeschaltet ist.
- **KI-Schnittstelle:** `dupes_status` und `dupes_groups` lesen die Ergebnisse (auch für einen Ordner); mit „Aktionen
  erlauben“ startet `dupes_scan` eine gezielte Suche und `dupes_delete` verschiebt gewählte Kopien nach ausdrücklicher
  Bestätigung in den Papierkorb – je Gruppe bleibt immer eine Datei.

## Sortieren

Reiter **Sortieren** räumt Ordner nach Regeln auf – zuerst als Vorschau, verschoben wird erst nach Freigabe.

- **Profil:** Quelle (was sortiert wird), Zielordner und Regeln. Mehrere Profile möglich.
- **Regeln** (von oben nach unten, die erste passende gewinnt):
  - *Bekannte Namen* – der Name enthält den Namen eines vorhandenen Unterordners (z. B. Personen,
    Projekte, Kunden). Schreibweise egal: Groß/klein, Bindestrich, Unterstrich, zusammengeschrieben,
    wahlweise auch Zahlen, doppelte Buchstaben; längere Namen auch mitten im Wort. Auf Wunsch gleich in Typ-Ordner (Bilder, Videos …). Ordner werden nach
    ihrem überwiegenden Inhalt eingeordnet. Bei mehreren Namen: nächste Regel oder eigener Zielordner.
  - *Mehrteilige* – Teil/Part/Pt/Vol/Folge/Episode/Scene/S01E02 … → `<Ordner>/<Name>/Teil 01`;
    vorhandene Ordner werden wiedererkannt, neue landen im eingestellten Ordner.
  - *Releases und Seiten* (Teil von „Mehrteilige“) – Releases („Titel.DVDRip-Gruppe“, „Seite.JJ.MM.TT.…“)
    und Titel, die mit einer bekannten Seite oder einem vorhandenen Serienordner beginnen („seite-a titel …“), werden
    zur Folge dieser Serie; der Inhalt solcher Ordner kommt direkt in den Folgen-Ordner.
  - *Muster oder Dateityp* – „Name enthält“, Platzhalter (`*`, `?`) oder regulärer Ausdruck, optional
    nur ein Dateityp. Im Ziel: `{name}`, `{typ}`, `{1}` …
  - *Neue Namen* (Teil von „Bekannte Namen“) – Namen, die in mehreren Titeln wiederkehren (vorne oder hinten, in
    beliebiger Schreibweise), Namen mit
    Datum und Ordner, die wie ein Name heißen, bekommen einen eigenen Ordner im eingestellten Ordner (z. B.
    `Zu entscheiden`), ab einer einstellbaren Zahl von Treffern.
  - *Rest* – was keine Regel trifft, kommt in einen Sammelordner (z. B. `Zu entscheiden/Unklar`)
    oder bleibt liegen.
- **Ordnernamen und Ordner öffnen:** Sagt ein Dateiname nichts aus oder passt keine Regel, zählt der Name des
  Ordners darüber. Passt ein Ordner als Ganzes nirgends hin, wird sein Inhalt einzeln einsortiert (Tiefe einstellbar);
  der Rest bleibt im Ordner, ganz geleerte Ordner werden entfernt.
- **Unterordner auflösen** (beim Aufräumen, abschaltbar): nur Typ-Ordner bleiben, reine Bildordner bleiben als
  Bilderserie; übrig gebliebene `Thumbs.db` u. Ä. kommen in den Papierkorb des Pools.
- **Aufräumen:** in gewählten Ordnern bekommt jeder Unterordner seine Typ-Ordner; lose Dateien und
  Unterordner werden dort einsortiert.
- **Zusatznamen:** anderer Name → Hauptordner. Wird beim Zuordnen mitgesucht, vorhandene Ordner mit dem
  Zusatznamen werden in den Hauptordner zusammengeführt.
- **Vorschau:** liest nur den Datei-Index (keine Plattenzugriffe), zeigt Zusammenfassung je Regel,
  vollständige Liste alter → neuer Pfad (als CSV herunterladbar) und Vorschläge: fast gleich
  benannte Ordner (als Zusatznamen übernehmen) und häufige Namensteile im Rest (als Regel übernehmen).
  Einzelne Einträge lassen sich abwählen oder umleiten.
- **Verschieben:** im selben Pool, ohne Überschreiben (Dateien bekommen „(2)“, Ordner werden
  zusammengeführt), mit niedriger Priorität. Jeder Lauf wird protokolliert und lässt sich unter
  „Letzte Läufe“ rückgängig machen – auch nach einem Neustart.
- **Nicht Erkanntes nochmal prüfen:** Rest-Ordner und „Zu entscheiden“ der Serien werden bei jeder Vorschau mit
  geprüft (abschaltbar); der Knopf „Nicht Erkannte nochmal prüfen“ prüft nur diese Ordner.
- **Leere Ordner entfernen** (je Profil): nach dem Verschieben alle leeren Unterordner in Quelle, „Zu entscheiden“,
  Serien-, Namens- und Aufräum-Ordnern entfernen; Rückgängig stellt sie wieder her.
- **Sammlung sortieren** (eigene Profilart): teilt fest ein in Darsteller (Videos/Bilder), Serien (Folgen ohne
  Unterordner, wahlweise einheitlich benannt), Filme (alle Teile in einem Ordner) und Zu entscheiden mit Grund. Jeder
  Eintrag wird anhand aller Merkmale eingeordnet (Namen, Seiten, Datum, Release, Teile, Folgennummern, Länge); die
  vorhandenen Ordner gelten als bekannt.
- **Korrekturen merken** (Sammlung): „Merken als … Darsteller / Serie / Film“ in der Vorschau – gilt künftig für alle
  Einträge mit dem Kennwort.
- **Eigene Wortlisten:** Kennwörter für Releases, Seiten/Studios (mit Kürzeln „Name|kurz“), Allerwelts- und Füllwörter –
  im Reiter bearbeiten, importieren und exportieren; sie liegen nur auf dem Server.
- **Exportieren / Importieren:** Profil als JSON-Datei sichern (oder für einen anderen RAIDPool) und wieder
  einlesen – als neues Profil; gibt es den Pool aus der Datei nicht, wird der aktuelle genommen.
- **KI-Schnittstelle:** Mit den Werkzeugen `sorter_*` (Profile, Vorschau, Einträge, Anpassen, Export/Import)
  kann ein Assistent einen Sortier-Lauf vorbereiten; Verschieben und Rückgängig nur mit „Aktionen erlauben“
  und ausdrücklicher Bestätigung.

## Dateimanager (Reiter „Dateien“)
Dateien direkt in RAIDPool ansehen, kopieren, verschieben und teilen – Pools, weitere Platten und Netzwerkfreigaben.

- **Tabs und Bereiche:** Ordner in Tabs öffnen; ein, zwei oder drei Bereiche nebeneinander (Knöpfe oben rechts).
  Der Ordnerbaum links klappt auf wie in Windows; per Rechtsklick kommt ein Ordner zu den Favoriten.
- **Ansichten:** Liste (nur Namen), Details (Spalten über ⚙ wählen), Kacheln (mit Vorschau), Fotos (Zeitleiste
  nach Tag/Monat/Jahr oder Ordner, Diashow) und Medien (Musik und Videos mit Playlists). Sortieren nach Name,
  Datum, Größe, Typ oder Erweiterung, wahlweise gruppiert nach Typ, Datum, Größe oder Anfangsbuchstabe.
- **Markieren:** Klick, Strg+Klick, Umschalt+Klick oder die runden Kästchen. Tastatur: Pfeile, Enter, Rücktaste,
  F2 (umbenennen), Entf, Strg+A/C/X/V, Tab wechselt zwischen den Bereichen.
- **Ziehen und Ablegen:** zwischen den Bereichen, auf Ordner, Tabs, die Pfadleiste oder den Baum. Der Schalter
  „Ziehen: Kopieren / Verschieben / Fragen“ legt fest, was passiert; beim ersten Ablegen fragt RAIDPool einmal.
  Strg beim Loslassen kopiert immer, Umschalt verschiebt immer. Vom Computer hereingezogene Dateien (auch ganze
  Ordner) werden hochgeladen.
- **Übertragungen** laufen im Hintergrund mit Fortschritt (Knopf „Übertragungen“ oben). Gibt es eine Datei schon:
  beide behalten, ersetzen oder überspringen.
- **Löschen** verschiebt in den Papierkorb des Pools (`.nas-recycle/Dateimanager`); endgültig löschen ist wählbar.
- **Infobereich:** Allgemein, Details (Fotodaten wie Kamera und Belichtung, Videolänge), Speicherort (auf welchen
  Platten die Datei liegt, SMB-Freigabe, Links) und Versionen (ältere Stände zurückholen). Sichtbare Reiter über ⚙.
- **Betrachter und Player:** Fotos, Videos und Musik im Vollbild, Pfeiltasten, Diashow, Warteschlange, Zufall,
  Wiederholen, „Als Playlist speichern“, Mini-Player beim Weiterarbeiten.
- **Aussehen:** Hell/Dunkel-Schalter und Skalierung (− 100 % +), beides je Gerät gespeichert. Auf dem Handy öffnet
  ☰ den Ordnerbaum, Tippen öffnet Dateien direkt.
- Die Suche nutzt bei Pools den Datei-Index (sofort, Platten bleiben im Ruhezustand), bei anderen Platten eine Live-Suche.
- Mit der Option `read_only` oder bei schreibgeschützten Platten ist alles nur lesbar.

### Home-Assistant-Ordner und Editor (nur Admins)
- **Home Assistant** steht in der Seitenleiste wie ein Pool, mit den Ordnern config, share, media, ssl (nur lesen),
  backup, addons und addon_configs – Kopieren, Verschieben, Hochladen, ZIP packen/entpacken und Löschen (in einen
  eigenen Papierkorb) wie bei einem Pool. Nur Administratoren von Home Assistant sehen ihn; abschalten im Reiter
  „Home Assistant“ → „Dateimanager“.
- **Editor:** Textdateien (YAML, JSON, Python, JS, Shell …) öffnen sich im eingebauten Editor mit Farben,
  Zeilennummern, Tabs, Suchen/Ersetzen (Strg+F/H), Gehe zu Zeile (Strg+G), Kommentar umschalten (Strg+/), Einrücken
  und Entitäten-Vorschlägen in YAML (`light.` tippen oder Strg+Leertaste). YAML-Fehler werden sofort markiert,
  `!secret`/`!include` werden verstanden.
- Jedes Speichern hebt die vorige Fassung auf (**Verlauf**, die letzten 30). Wurde die Datei inzwischen geändert,
  fragt RAIDPool nach.
- **In Dateien suchen** (Strg+Umschalt+F, auch reguläre Ausdrücke) und Knöpfe **Konfiguration prüfen**,
  **YAML neu laden** und **Neu starten** (prüft vorher).
- **Terminal** (nur Admins): Knopf oben oder Rechtsklick → „Terminal hier öffnen“. Eine Bash in der RAIDPool-App mit
  `ha` (z. B. `ha core check`, `ha core restart`, `ha addons`), nano, vim, htop, git, jq, curl, rsync.
  Home-Assistant-Ordner: `/homeassistant` (config), `/share`, `/media`, `/ssl`, `/backup`, `/addons`,
  `/addon_configs`; Pools unter `/mnt/nas/pools`. Mehrere Terminals als Tabs; sie laufen weiter, wenn das Fenster
  zugeht. Strg+C mit Markierung kopiert, Strg+V fügt ein. Auf dem Handy gibt es eine Zusatz-Tastenleiste (Esc, Tab,
  Strg, Pfeile …). Hinweis: Das ist keine Shell direkt auf dem Home-Assistant-System (wie bei „Advanced SSH“ mit
  ausgeschaltetem Schutzmodus), und es gibt keinen SSH-Zugang von anderen Rechnern.
- **Eigener Eintrag „Dateien“ in der HA-Seitenleiste:** Ist die Integration RAIDPool eingerichtet, zeigt Home
  Assistant den Dateimanager als eigenen Eintrag – für alle Benutzer. Wer kein Admin ist, sieht nur die Freigaben,
  auf die sein Freigabe-Benutzer Zugriff hat (der SMB-Benutzer mit gleichem Namen wie in Home Assistant oder mit dem
  HA-Namen als weiterer Anmeldung; Reiter „Freigaben“) – lesen oder schreiben genau wie im Netzwerk. Keine Pools,
  Platten, Home-Assistant-Ordner, kein Terminal, keine Links und Versionen; Übertragungen und Playlists anderer
  bleiben verborgen. Ein/aus im Reiter „Home Assistant“. Die
  Integration wird beim Update automatisch erneuert; Home Assistant danach einmal neu starten.

### Umbenennen und Soll ändern
- Wird ein Ordner umbenannt oder verschoben, zieht seine Duplizierungs-Einstellung mit; Kopien auf anderen
  Platten werden mit umbenannt.
- Wird das Soll eines Ordners gesenkt, entfernt RAIDPool die überzähligen Kopien darin (nur wenn alle gleich sind).

## Reiter „Schutz“

- **Externe Sicherung:** verschlüsselt und mit Versionen (restic). Ziele: USB-/Einzelplatte (auch „sobald die
  Platte angeschlossen wird“), anderer Pool, SFTP-Server (RAIDPool zeigt seinen öffentlichen SSH-Schlüssel),
  S3-Speicher (Backblaze B2, Wasabi, Hetzner, Amazon, MinIO), restic-REST-Server oder Cloud über rclone
  (OneDrive, Google Drive, Dropbox, pCloud, Box – anmelden, danach die Adresse der Fehlerseite einfügen).
  **Das Passwort der Sicherung notieren** – ohne es lässt sich die Sicherung nach einem Totalausfall nicht
  öffnen. Wiederherstellen einzelner Dateien/Ordner in einen neuen Ordner „Wiederhergestellt“ oder an den
  ursprünglichen Ort.
- **Integritätsprüfung:** liest nachts jede Datei, speichert Prüfsummen und vergleicht alle Kopien. Eine
  beschädigte Kopie wird aus einer guten ersetzt; Dateien ohne gute Kopie werden gemeldet. RAID-Verbünde
  werden monatlich geprüft.
- **Dateiversionen:** pro Freigabe „Vorherige Versionen“ einschalten. Geänderte Dateien werden aufgehoben
  (Standard: stündlich, 30 Tage, höchstens 10 % des Pools) und erscheinen unter Windows bei Eigenschaften →
  Vorherige Versionen oder in RAIDPool unter „Datei wiederherstellen“ – auch gelöschte Dateien.
- **Wochenbericht:** Zusammenfassung über die Home-Assistant-App, einen E-Mail-Benachrichtigungsdienst oder
  als Meldung in HA.

## Weitere Zugriffsarten (Reiter „Freigaben“)

- **WebDAV** (Port 5005 HTTP / 5006 HTTPS): gleiche Benutzer, Passwörter und Rechte wie bei SMB.
- **DLNA-Medienserver:** Fernseher finden Filme, Musik und Fotos der gewählten Ordner.
- **NFS** (Port 2049, ohne Portmapper): `mount -t nfs -o vers=3,proto=tcp,port=2049,mountport=2049,nolock server:/pfad /mnt/x`.
- **Speicherbegrenzung pro Freigabe:** Windows zeigt sie als Laufwerksgröße; ist sie erreicht, wird die
  Freigabe schreibgeschützt.

## Suche, Plattentest, SMART-Verlauf

- **Suchen** (oben rechts): durchsucht den Datei-Index aller Pools, ohne die Platten zu wecken.
- **Plattentest** (Reiter „Platten“, nur für Platten außerhalb von Pools): Oberflächentest nur lesend oder
  gründlich (löscht alles), danach SMART-Langtest. Der **SMART-Verlauf** zeichnet Fehlerzähler auf und warnt,
  wenn sie steigen.

## Sprache

Die Oberfläche richtet sich nach der Sprache des Browsers, Umschalten oben rechts. Meldungen, Wochenbericht
und Namen der Entitäten folgen der Sprache von Home Assistant (Reiter „Home Assistant“ → Sprache).

## Energie / Dauerbetrieb

Pro Platte einstellbar unter **Platten → Energie** (Standard über die Option `power_default`):

- **Immer an (Dauerbetrieb)** – Standard. Kein Standby, Kopfparken aus, alle 3 Minuten ein
  kurzer Lesezugriff direkt auf die Platte. Das hält auch USB-Gehäuse wach, die sich unabhängig
  vom Betriebssystem abschalten.
- **Herstellervorgabe** – nichts wird verändert.
- **Abschalten nach …** – Standby nach 30 min bis 5 h.

Zum Beobachten gibt es pro Platte die Zähler „Anläufe“ und „Kopf-Parkvorgänge“
(auch als Sensoren). Steigen die Parkvorgänge im Dauerbetrieb trotzdem schnell, unterstützt die
Platte das Abschalten des Kopfparkens nicht über APM (z. B. WD Green – dort hilft `idle3-tools`).

## Wichtig nach der Installation: Schutzmodus ausschalten

RAIDPool braucht direkten Zugriff auf die Festplatten. Home Assistant schaltet bei neuen Apps den
**Schutzmodus** ein, der genau das verhindert („Operation not permitted“ beim Einhängen).
Einstellungen → Apps → RAIDPool → **Schutzmodus** ausschalten → App neu starten.

## Sicherheit

`read_only: true` (Standard) bindet **alles nur lesend** ein. Auf den Platten wird dann nichts
verändert. Erst wenn alles passt, `read_only` ausschalten.

Pool entfernen löscht **keine Dateien** – nur die Einstellung und den Index.

## Proxmox

Für SMART-Werte den **SATA-/HBA-Controller per PCIe durchreichen**. Werden nur einzelne
Platten durchgereicht (`qm set … -scsiX /dev/disk/by-id/…`), sieht HA nur „QEMU HARDDISK“
ohne SMART. Pool und Duplizierung funktionieren trotzdem.

Windows-Schnellstart: Waren die Platten zuletzt an einem Windows-PC mit aktivem Schnellstart,
lassen sie sich nur lesend einbinden. Windows vorher vollständig herunterfahren.

## Optionen

| Option | Bedeutung |
|---|---|
| `read_only` | Alles nur lesend einbinden (empfohlen für den Anfang) |
| `auto_mount_ntfs` | NTFS-Platten beim Start einhängen, um DrivePool-Ordner zu finden |
| `power_default` | Standard-Energiemodus: `always`, `vendor` oder `spindown` |
| `spindown_minutes` | Zeit bis zum Abschalten im Modus `spindown` |
| `smart_interval_minutes` | Abstand der SMART-Abfragen |
| `smart_wake_disks` | Schlafende Platten für SMART wecken |
| `publish_sensors` | Sensoren an Home Assistant senden |
| `sensor_interval_seconds` | Aktualisierung der Sensoren |

## Fehler melden

Bitte über [GitHub Issues](https://github.com/IngoPodolak/RAIDPool/issues). Am besten mit der
Diagnose-Datei aus RAIDPool (Reiter „Home Assistant“ → „Diagnose herunterladen“) – sie enthält keine
Passwörter, Token oder Dateinamen.
