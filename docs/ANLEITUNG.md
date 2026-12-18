# Viertelstunden-Wächter – Anleitung

Der Wächter hält den **Mittelwert des Netzbezugs jeder Viertelstunde** unter einer Grenze. Er drosselt dafür die
Wallbox und schaltet andere Verbraucher kurz ab – nur so weit wie nötig, nach deinen Prioritäten, und gibt alles
wieder frei, sobald Platz ist.

**Warum:** Beim Netzentgelt mit Leistungspreis (in Österreich ab 2027) zählt die höchste Viertelstunde des
Monats. Ein Abend mit Auto (11 kW) und Backrohr kann den Preis für den ganzen Monat bestimmen.

---

## 1. Was der Wächter braucht: die Messung

**Wie frisch muss der Messwert sein?** Der Wächter hält die *laufende* Viertelstunde unter der Grenze, braucht also alle paar Sekunden einen
neuen Wert (alle 10 bis 30 s ist gut). Ein Sensor, der nur alle 15 Minuten oder stündlich aktualisiert, taugt nicht zum Regeln: Der Wächter
sähe die Viertelstunde erst, wenn sie vorbei ist. Deshalb gilt ein Messwert, der länger als das **Höchstalter** (Einstellung, Standard
2 Minuten, 0 = aus) nicht geschrieben wurde, als fehlend: kein Eingriff, nach 90 Sekunden wird alles zurückgegeben, Status *keine Daten*.
Die Attribute `grid_age_s` und `grid_stale` des Status-Sensors zeigen es an. Ohne schnellen Zähler zeigt der Wächter Spitzen, Kosten und
Prognose im Nachhinein (Beobachtungsmodus); für das Steuern des Ladens nimmst du dann den Auto-Planer.

Zwei Sensoren in Home Assistant, egal aus welcher Integration (dafür ist **nichts aus dem Marketplace** nötig):

| Sensor | Einheit | Pflicht | Hinweis |
|---|---|---|---|
| **Netzbezug** (Leistung) | W oder kW | ja | aktualisiert alle paar Sekunden; ein Saldo-Sensor (Einspeisung negativ) geht auch, negativ zählt als 0 |
| **Bezugszähler** (Energie) | Wh, kWh oder MWh | empfohlen | macht die Viertelstunde auch nach einem Neustart genau |

Woher die Werte kommen können – alles mit Integrationen, die in Home Assistant eingebaut sind:

| Quelle | Wie | Tempo | Für den Wächter |
|---|---|---|---|
| **Zähler des Wechselrichters** am Netzübergabepunkt (z. B. Fronius Smart Meter, SMA, Huawei, SolarEdge) | Integration des Wechselrichters, lokal | alle 1–10 s | gut |
| **Kundenschnittstelle des Netzbetreiber-Zählers** | Lesekopf mit ESPHome oder MQTT; den Schlüssel für die Schnittstelle gibt der Netzbetreiber auf Anfrage heraus | ca. 1 s | am besten |
| **Messgerät im Verteiler** (3-Phasen-Energiezähler, Hutschienenzähler) | eigene Integration oder Modbus | 1–5 s | gut |
| **Selbst gebauter Template-Sensor**, z. B. aus den drei Phasenwerten eines **Shelly 3EM Pro** (Summe der Phasen, der positive Teil als Bezug) | Template in der Konfiguration; jeder Sensor mit der Einheit W oder kW geht, **eine Geräteklasse ist nicht nötig** (geprüft wird die Einheit) | wie der Shelly | gut; **von einem Nutzer mit einem echten Shelly 3EM Pro bestätigt** (Vorlagen-Sensor für den Bezug: Einrichtung und 24 h Betrieb, 0.13.3, November 2026, [Issue 1](https://github.com/mobilewhatelse/viertelstunden-waechter/issues/1)); dazu im Installationstest mit einem gleichwertigen simulierten Sensor abgedeckt |
| **Webportal des Netzbetreibers** | Portal-Integration | am nächsten Tag | **ungeeignet** (nur für Statistik) |

Beispiel: Wechselrichter mit eigenem Zähler am Netzübergabepunkt

```
Zähler am Netzübergabepunkt ──Kabel──► Wechselrichter ──LAN (lokal)──► Home Assistant
                                                                          ├─ Netzbezug (W)      → Wächter
                                                                          └─ Bezugszähler (Wh)  → Wächter
```

### Netzbezug aus evcc (seit 0.14, optional)

Läuft [evcc](https://evcc.io) im Haus, kann der Wächter den Netzbezug von dort nehmen: in den allgemeinen Einstellungen die **Adresse von evcc**
eintragen (zum Beispiel `http://192.168.1.20:7070`; mit dem evcc-Add-on von Home Assistant die IP-Adresse deines Home Assistant und Port 7070,
nicht die Adresse aus der Seitenleiste). Beim Speichern werden die Verbindung und der Netzzähler in evcc geprüft.

**Wenig einzutragen:** Läuft evcc auf demselben Rechner wie Home Assistant (Add-on, oder Docker im Netz des Rechners), findet der Wächter es
bei der Einrichtung und in den Einstellungen unter `http://localhost:7070` und schlägt die Adresse vor (nur, wenn evcc einen Netzzähler meldet).
Gespeichert wird sie erst mit dem Formular; wer evcc nicht nutzen will, leert das Feld. Ein evcc an anderer Stelle im Netz trägst du wie
bisher mit seiner Adresse ein. Der Auto-Planer Plugwhen übernimmt Adresse und Passwort von hier, sie müssen nur einmal eingetragen werden.

**Regel für zwei Quellen:** Der Sensor, den du eingetragen hast, **gilt immer zuerst**. evcc zählt, wenn kein Sensor eingetragen ist, oder als
**Reserve** (Schalter *evcc als Reserve für den Netzbezug*, standardmäßig an), solange dein Sensor nichts Brauchbares liefert (fehlt oder älter als
das Höchstalter). Der Wächter wechselt von selbst zurück. Die beiden Werte werden **nie gemittelt**. Sind beide frisch und weicht der Bezug zwei Minuten lang
deutlich ab (mehr als 0,3 kW und mehr als 15 %; Einspeisung zählt auf beiden Seiten als 0), steht einmal ein Hinweis im Protokoll; der Wächter regelt weiter mit deinem Sensor. Der
Status-Sensor zeigt `grid_source` (`sensor` oder `evcc`), `grid_evcc_kw` und `sources_differ`.
Hat evcc keinen Netzzähler (evcc braucht ihn nur für das Laden mit Sonne), wird die Adresse abgelehnt.
Mit evcc-Adresse hat das erzeugte Dashboard eine kleine Karte **Quellen im Vergleich**: beide Werte als Balken, welcher gerade gilt, und
eine Warnzeile, wenn sie abweichen oder eine Wallbox doppelt eingetragen scheint. Ohne evcc gibt es die Karte nicht.

### Ohne PV und ohne Wechselrichter-Zähler

Der Wächter braucht **keine PV-Anlage**. Er braucht nur den Netzbezug in Watt; die Sonne nutzt nur der optionale Ladeplan.
Wer nur den Zähler des Netzbetreibers hat (in Österreich der Smart Meter des *Netzbetreibers*, nicht des Stromlieferanten,
zum Beispiel Netz Burgenland bei Kunden von Energie Burgenland), hat zwei Wege:

- **Einfachster Start: ein eigener Zähler im Verteiler.** Ein 3-Phasen-Energiezähler mit Klemmen oder für die Hutschiene (zum
  Beispiel ein Shelly Pro 3EM oder Shelly EM mit Stromwandlern; die Integration ist in Home Assistant eingebaut) liefert den Bezug etwa
  jede Sekunde. Dafür braucht man nichts vom Netzbetreiber.
- **Beste Quelle: die Kundenschnittstelle des Smart Meters.** Der Netzbetreiber muss die Schnittstelle freischalten und den Schlüssel
  herausgeben; bitte dort anfragen (Formular oder E-Mail, der Weg hängt vom Netzbetreiber ab, in Österreich ist es kostenlos). Danach liest
  ein Lesekopf mit ESPHome oder MQTT die Werte. Ein Beispiel für das Netz Burgenland und den Landis+Gyr E450 ist
  [smartmeter_homeassistant_burgenland](https://github.com/r00tat/smartmeter_homeassistant_burgenland), ein allgemeines Lesekopf-Projekt
  [esp-smartmeter-reader](https://github.com/aldadic/esp-smartmeter-reader), die Adapter-Spezifikation
  [von Österreichs Energie](https://oesterreichsenergie.at/fileadmin/user_upload/Datenblatt_Smart_Meter_Adapter_V7_20220808__2_.pdf).
  Vom Autor nicht getestet; wie oft der Zähler einen Wert liefert, hängt vom Zählertyp ab.

In beiden Fällen arbeitet der Wächter mit dem Netzbezug in W oder kW und, wenn vorhanden, dem Bezugszähler (siehe Tabelle oben).

---

## 2. Einrichten

1. **Einstellungen → Marketplace** öffnen (bis Home Assistant 2026.10 hieß das HACS), nach **Viertelstunden-Wächter** suchen, herunterladen →
   Home Assistant neu starten. (Wird es im Marketplace noch nicht gefunden, weil der Antrag für die Standardliste noch läuft,
   einmalig als Benutzerdefiniertes Repository hinzufügen: Marketplace → ⋮ → Benutzerdefinierte Repositories → dieses
   Repository, Kategorie *Integration*.)
2. Einstellungen → Geräte & Dienste → Integration hinzufügen → **Viertelstunden-Wächter**. Ein Assistent führt in vier Schritten
   durch das Nötige (seit 0.14):
   1. **Netzbezug:** Leistungssensor deines Zählers und/oder evcc mit Netzzähler (läuft evcc auf demselben Rechner, ist die Adresse
      schon eingetragen), dazu empfohlen der Bezugszähler.
   2. **Stimmt das Vorzeichen?** Der Wächter zeigt den aktuellen Wert und prüft den Verlauf der letzten Nächte (0 bis 5 Uhr, ohne
      Sonne muss Bezug positiv sein). Zählt dein Zähler den Bezug negativ, ist **„Vorzeichen umkehren“** schon angekreuzt. Ein
      eigener Template-Sensor zum Umdrehen ist nicht mehr nötig.
   3. **Grenze** (z. B. 10 kW) und Sicherheitsabstand (z. B. 0,5 kW), mit deiner höchsten Viertelstunde der letzten Tage als Hinweis.
   4. **Geräte:** evcc-Ladepunkt (Name, Mindest- und Höchststrom und ob er Phasen umschalten kann, werden aus evcc übernommen; bei
      mehreren Ladepunkten wählst du ihn nach Namen) oder Wallbox direkt. Dann **Einrichtung abschließen**.
3. Weitere Geräte **auf der Integrationsseite** hinzufügen (siehe 3.): Schaltflächen **Wallbox / Schaltbares Gerät /
   Notfall-Aktion hinzufügen**. Neben jedem Leistungssensor eines Geräts gibt es ebenfalls **„Vorzeichen umkehren“**; zeigt der
   Sensor eines Verbrauchers fast nur negative Werte, weist der Dialog beim Speichern darauf hin. Jedes Gerät steht danach als eigener Eintrag in der Liste, mit ⋮ → **Ändern**
   oder **Löschen**. Das Zahnrad öffnet die allgemeinen Einstellungen.

Der Wächter startet in der Betriebsart **„Nur beobachten“**: Er entscheidet und schreibt mit, schaltet aber
nichts.

---

## 3. Geräte

Der Wächter kennt keine Marken, nur **Rollen**. Jedes Gerät bekommt eine **Priorität**:
**1 = wird zuerst eingeschränkt**, 10 = nur, wenn sonst nichts hilft. Zurückgegeben wird in umgekehrter
Reihenfolge.

### Wallbox (Ladestrom senken)

| Feld | Beispiel | Bedeutung |
|---|---|---|
| Ladeleistung | `sensor.wallbox_ladeleistung` | W oder kW |
| Einstellung Ladestrom | `number.wallbox_max_ladestrom` | die Zahl, mit der man den Strom setzt; seit 0.14.3 auch eine Auswahlliste („6 A“, „8 A“ …, z. B. Anker SOLIX V1): der Wächter wählt den passenden Eintrag, nie einen höheren |
| Mindeststrom / Höchststrom | 6 / 16 A | darunter wird nie gestellt |
| Phasenwahl (optional) | `select.wallbox_phasen` | ohne sie wird nur gedrosselt |
| Option für 1 Phase | `1 Phase` | genauer Text der Auswahl |
| Genutzte Phasen (optional) | `sensor.wallbox_phasen` | |

Ablauf: 3-phasig schrittweise bis zum Mindeststrom → reicht das 2 Minuten lang nicht, auf 1 Phase umschalten
(kurze Ladepause) → zurück auf 3 Phasen erst nach 5 Minuten mit genug Luft. **Das Laden wird nie gestoppt** (außer mit dem Beta-Schalter unten).
Geht, wenn die Integration der Wallbox (oder des Autos) einen einstellbaren Ladestrom anbietet. Wallboxen, die
sich nur starten und stoppen lassen, werden nicht unterstützt.

**Als letzte Maßnahme pausieren (seit 0.16.0, Beta, standardmäßig aus):** Mit dem Schalter *Darf als letzte Maßnahme pausiert werden (Beta)* darf der
Wächter das Laden pausieren, aber nur, wenn die Wallbox schon mit dem Mindeststrom lädt (bei erlaubter Umschaltung erst einphasig), alle anderen Geräte
ausgeschöpft sind und das 2 Minuten lang so bleibt. Dazu gehören zwei Befehle wie beim Ladeplan: *Befehl: Laden pausieren* und *Befehl: Laden erlauben*
(Knopf, Schalter, Auswahl oder Zahl, mit Wert). *Mindestdauer einer Pause* und *Pause nach dem Zurücknehmen* (je 0 = 5 Minuten) verhindern ein ständiges
Stoppen und Starten. Zurückgenommen wird zuerst, sobald der Spielraum für den Mindeststrom plus 0,5 kW reicht, sofort beim Neuladen, Neustart, Wechsel auf
*Nur beobachten* und beim Ausschalten des Schalters. Nicht jedes Auto lädt danach von selbst weiter: vorher mit *Nur beobachten* testen. Die Lösung mit
einem eigenen Gerät *Skript* (Notfall-Aktion, Priorität 10) geht weiterhin (siehe Häufige Fragen).

### evcc-Ladepunkt (seit 0.14, experimentell)

Eine Wallbox, die evcc steuert, lässt sich als Gerätetyp **evcc-Ladepunkt** eintragen: Adresse von evcc, Nummer des Ladepunkts (1 = erster),
Passwort nur, wenn evcc eines verlangt. Adresse und Passwort sind schon ausgefüllt, wenn evcc in den allgemeinen Einstellungen steht (sonst wird
ein evcc auf demselben Rechner vorgeschlagen). Eine andere Integration ist nicht nötig. Der Wächter setzt den **maximalen Ladestrom des Ladepunkts** in
evcc, eine Obergrenze: darunter regelt evcc weiter (Sonne, Pläne, Tarife). Er rechnet mit dem Strom, den evcc gerade anbietet (eine Obergrenze von
16 A bewirkt nichts, solange evcc 8 A anbietet), und gibt danach die **ursprüngliche** Obergrenze zurück, auch nach einem Neustart. Das Laden wird
nie gestoppt, der Modus von evcc bleibt unberührt. Umschalten auf 1 Phase nur, wenn erlaubt und die Wallbox es kann. Ausnahme (seit 0.16.0, Beta,
standardmäßig aus): mit *Darf als letzte Maßnahme pausiert werden* stellt der Wächter als letzte Maßnahme (nur bei bekanntem Modus) den Modus auf *Aus*
(`POST /api/loadpoints/{n}/mode/off`) und später den gemerkten Modus von vorher zurück (siehe Wallbox oben).

| Feld | Beispiel | Bedeutung |
|---|---|---|
| Adresse von evcc | `http://192.168.1.20:7070` | mit dem Add-on: IP von Home Assistant, Port 7070 |
| Nummer des Ladepunkts | `1` | 1 = der erste Ladepunkt in evcc |
| Passwort von evcc | | nur wenn evcc eines verlangt |
| Mindeststrom / Höchststrom | 6 / 16 A | darunter wird nie gestellt |
| Darf auf 1 Phase umschalten | aus | nur wenn die Wallbox die Phasen umschalten kann |
| Ladeleistung (optional) | | ohne sie liest der Wächter die Leistung aus evcc |

*Experimentell:* getestet gegen einen Demo-evcc (0.319.0, simulierte Wallbox) in einem frischen Home Assistant (Installationstest
`tests/install/itest_evcc.py`), noch nicht an echter Hardware. Dieselbe Wallbox nicht zusätzlich über ihre eigene Integration eintragen.

### Wallbox mit Dienst-Steuerung (seit 0.16.2, experimentell)

Für eine Wallbox, deren Ladestrom keine Zahl-Entität hat, sondern nur über **Dienste** von Home Assistant gesetzt wird. Der Wächter
behandelt sie wie eine Wallbox: Er senkt den Strom stufenweise bis zum Mindeststrom, pausiert nur als letzte Maßnahme (wenn erlaubt) und gibt
den Spielraum nach 120 s wieder zurück. Er sendet nie 0 A; eine Pause läuft über den eigenen Dienst zum Pausieren.

**Experimentell, nicht an Hardware getestet.** Die einzige bisher bekannte Wallbox dafür ist die **KEBA P20/P30** mit der Integration `keba`
von Home Assistant. Das stützt sich auf die Doku und den Quellcode dieser Integration und auf die Bestätigung eines Nutzers. Wer die Wallbox
heute über evcc steuert: evcc als Rückfall behalten, aber **nie zwei Steuerungen gleichzeitig an einer Wallbox**. Zuerst mit *Nur beobachten*
ausprobieren (evcc darf dabei weiterlaufen, der Wächter sendet dann keine Begrenzung). Für einen kurzen Test im Modus *Aktiv* den Ladepunkt
in evcc auf *Aus* oder auf festen Strom stellen; sonst setzt evcc den Strom in jedem Zyklus neu, und der Wächter lässt los oder seine Absenkung
wird überschrieben. Dieselbe Wallbox nie gleichzeitig als *evcc-Ladepunkt* und als *Wallbox mit Dienst-Steuerung* eintragen; laden beide mit
fast gleicher Leistung, meldet der Wächter *Wallbox doppelt eingetragen*.

Zuerst fragt der Dialog **Welche Wallbox?**: *KEBA (P20/P30)* füllt die Dienste der Integration `keba` vor, bei *Andere* trägst du sie
selbst ein. Die Auswahl dient nur der Fehlersuche und der Statistik und ändert nichts an der Steuerung. Gesendet wird sie nur mit *Anonyme
Daten teilen* und dem Zustimmungstext ab 0.15, und nur als Klasse *KEBA* oder *Andere*, nie die Namen der Dienste. Es gibt dafür keine neue
Zustimmung. Geräte von vor der Auswahl zählen als *KEBA*, wenn ihr Dienst einer der Integration `keba` ist, sonst als *Andere*; im
Ändern-Dialog lässt sich das anpassen.

| Feld | Voreinstellung | Bedeutung |
|---|---|---|
| Welche Wallbox? | KEBA | *KEBA (P20/P30)* oder *Andere*; nur für Fehlersuche und Statistik |
| Ladeleistung | | Pflicht, Sensor mit der Ladeleistung |
| Eingestellter Ladestrom (Sensor) | | optional: damit prüft der Wächter, ob die Box den Wert übernommen hat, und merkt, wenn jemand anderer den Strom ändert. **KEBA: vorerst leer lassen** (siehe unten, ab 0.16.3) |
| Wallbox erreichbar (Online) | | optional: ist er aus, steuert der Wächter nichts |
| Stecker, Lädt | | optional, empfohlen ohne Online-Sensor: damit prüft der Wächter, ob *Laden erlauben* angekommen ist (Auto angesteckt und lädt nicht = erneut senden) |
| Failsafe-Modus (Binärsensor) | | optional: ist er aus, kann die Box nicht zurückfallen (ein niedrigerer Wert ist immer eine fremde Änderung); an allein ist kein Beweis für einen Rückfall |
| Ersatzstrom der Wallbox | 0 (unbekannt) | optional: der Strom, auf den die Box mit ihrem Failsafe zurückfällt (KEBA: `keba.set_failsafe`) |
| Mindeststrom / Höchststrom | 6 / 16 A | erlaubt sind 6 bis 62 A; mehr als den Höchststrom setzt der Wächter nie. Ohne Sensor *Eingestellter Ladestrom* gibt der Wächter bei der Freigabe den Höchststrom zurück, auch wenn vorher weniger eingestellt war: den Wert eintragen, den die Box sonst hat |
| Phasen | 3 | mit wie vielen Phasen das **Auto** lädt (einphasiges Auto: 1); eine Phasenumschaltung gibt es bei diesem Typ nicht |
| Wert wiederholen alle | 15 s | solange der Wächter begrenzt (0 = nie), siehe Failsafe unten |
| Dienst: Ladestrom setzen / Feld für den Strom | `keba.set_current` / `current` (bei *Andere* leer) | Pflicht |
| Dienst: Laden pausieren / erlauben | `keba.disable` / `keba.enable` (bei *Andere* leer) | optional, nur beide zusammen; nötig für *Darf als letzte Maßnahme pausiert werden* |

So verhält sich der Wächter:

- **Mindestabstand:** Zwischen zwei geänderten Befehlen liegen mindestens 10 s, auch bei einer Wiederholung, die einen anderen Wert bringt.
  Ein früherer Befehl wartet und wird dann gesendet.
- **Failsafe:** Eine Wallbox mit Failsafe fällt auf ihren Ersatzstrom zurück, wenn eine Zeit lang kein Strombefehl kommt. Solange der Wächter
  begrenzt, sendet er den Wert deshalb im eingestellten Abstand erneut. Fällt die Box trotzdem zurück (Ersatzstrom eingetragen und angezeigt,
  oder die Wiederholung schlug fehl bzw. ist überfällig), sendet der Wächter seinen Wert erneut und schreibt eine Zeile; er lässt deshalb nicht
  los. Das gilt **einmal je Eingriff**: Fällt der Wert danach wieder unter den gehaltenen, gilt das als fremde Änderung, und der Wächter lässt
  los. Der Sensor *Failsafe-Modus* zeigt nur, ob der Failsafe eingeschaltet ist: an allein ist kein Beweis für einen Rückfall, aus schließt ihn
  aus. So kämpft der Wächter nie dauerhaft gegen eine Automation, die den Strom niedriger setzt. **Nach einer Freigabe sendet der Wächter nichts mehr:** Mit aktivem Failsafe fällt die Box dann nach dessen Zeit
  auf ihren Ersatzstrom zurück und bleibt dort. Den Failsafe nur nutzen, wenn etwas anderes regelmäßig sendet, sonst ausschalten. Den Failsafe
  selbst stellt der Wächter nicht ein.
- **Freigabe:** Er setzt den Strom von vor seinem Eingriff (Sensor, sonst den zuletzt gesendeten Wert), höchstens den Höchststrom; ist keiner
  bekannt, den Höchststrom. Nie 0. Beim Neustart, beim Entladen der Integration und beim Wechsel auf *Nur beobachten* gibt er alles so frei und
  erlaubt eine Pause, die er selbst gesetzt hat, wieder. Was andere gesetzt haben, bleibt unberührt.
- **Freigabe geprüft:** Etwa 30 s nach der letzten Freigabe prüft er am Sensor *Eingestellter Ladestrom*, ob die Box den Wert zeigt. Zeigt sie
  noch den alten, sendet er erneut (eine Zeile). Ohne diesen Sensor sendet er die Freigabe einmal erneut. *Laden erlauben* prüft er mit den
  Sensoren *Stecker* und *Lädt* oder der Leistung: Lädt die Box, ist es angekommen; ist das Auto angesteckt und lädt 90 s später nicht, sendet er
  erneut, nach 10 Versuchen eine Zeile und eine Benachrichtigung. Ohne diese Sensoren sendet er *Laden erlauben* einmal erneut. Achtung: Wer die
  Box in genau diesen Sekunden selbst sperrt (App, RFID, andere Automation), dem erlaubt der Wächter das Laden wieder.
- **Pause nicht bestätigt:** Hat der Wächter pausiert und hält die Pause nicht mehr (die Regelung konnte sie nicht bestätigen, Neustart,
  Entladen, *Nur beobachten*), erlaubt er das Laden wieder. Klappt das nicht (Box nicht erreichbar, Befehl kommt nicht an), meldet er es mit
  einer Zeile und einer Benachrichtigung; ohne Online-Sensor und ohne *Stecker*/*Lädt* kann er ein verlorenes *Laden erlauben* nicht sicher
  erkennen. Wird die Wallbox entfernt, während der Wächter sie gesperrt oder gedrosselt hat, steht eine Zeile im Protokoll: dann das Laden an
  der Box selbst erlauben. Vor einem Rückschritt auf 0.16.1 die Wallbox auf *Nur beobachten* stellen und prüfen, dass sie lädt.
- **Nur beobachten:** keine Dienstaufrufe für eine Begrenzung, Pause oder Wiederholung. Nur eine noch ausstehende Freigabe (Laden wieder
  erlauben, Strom von vorher) geht noch raus.
- **Box nicht erreichbar** (Online aus oder Sensor ohne Wert): Der Wächter steuert nichts, schreibt den Grund einmal ins Protokoll und
  versucht es nicht in einer Schleife. Ist die Box wieder da, sendet er den aktuellen Wert neu. Eine Freigabe, die nicht ankam, holt er nach,
  höchstens einmal pro Minute. Zeit, in der die Box weg oder Home Assistant aus ist, zählt nicht. Erst nach 10 vergeblichen Versuchen bei
  erreichbarer Box gibt er auf: eine Zeile und eine Benachrichtigung (über die eingetragenen Benachrichtigungsdienste) bitten, die Box zu
  prüfen und den Ladestrom bzw. das Laden selbst freizugeben. Danach gilt der Zustand als unbekannt.
- **Jemand ändert den Strom:** Zeigt der Sensor nach etwa 30 s einen anderen Wert als den gesendeten (und keinen Rückfall auf den
  Ersatzstrom), lässt der Wächter die Wallbox los, setzt nichts zurück und lässt sie 10 Minuten in Ruhe (kein Hin und Her mit einer anderen
  Steuerung). Eine ausstehende Freigabe sendet er nur, solange die Box noch den gedrosselten Wert zeigt.
- **Sensor zeigt den Befehl nicht (ab 0.16.3):** Den Sensor *Eingestellter Ladestrom* wertet der Wächter erst, wenn er einmal einen Befehl
  des Wächters gezeigt hat (der Sensor wechselte auf den gesendeten Wert). Bis dahin arbeitet er wie ohne Sensor: Es zählt der gesendete Wert,
  eine Freigabe wird einmal erneut gesendet, eine fremde Änderung erkennt er nicht; auch ein Sensorwert 0 (kein Auto, Auto voll) gilt dann
  nicht als fremde Änderung. Hat der Sensor die Befehle gezeigt, ist 0 A während einer Begrenzung (nach etwa 30 s) eine fremde Änderung
  (z. B. „0 A als Stopp“ von Plugwhen): Der Wächter lässt los und gibt nichts zurück, wie bis 0.16.2, aber ohne die 10 Minuten Ruhe: Lädt das
  Auto wieder, begrenzt er sofort. Eine Freigabe gilt bei 0 nie als nicht übernommen.
- **Wächter und Plugwhen an derselben KEBA (nicht geprüft):** In Plugwhen zum Stoppen die Dienste zum Starten und Stoppen (`keba.enable`/
  `keba.disable`) eintragen statt „0 A als Stopp“. Sonst wechselt der Strom der Box zwischen 0 A (Plugwhen) und dem Wert des Wächters, z. B.
  8 A. Das Feld *Eingestellter Ladestrom* beim Wächter weiterhin leer lassen (siehe oben). Anlass: Die Bibliothek `keba_kecontact` 1.3.0 sendet den Strom laut Quellcode als
  `currtime`; ob der Sensor *Eingestellter Ladestrom* der KEBA-Integration diesen Wert zeigt, ist **nicht geprüft und nicht bestätigt**. Zeigte er
  ihn nicht, hätte der Wächter bis 0.16.2 losgelassen, ohne den Strom zurückzugeben (Box bliebe gedrosselt), oder bei jedem Ende einer Ladung
  unter Drosselung nach 10 Versuchen *Box prüfen* gemeldet. **Empfehlung für KEBA:** das Feld *Eingestellter Ladestrom* leer lassen, bis es an
  echter Hardware bestätigt ist.
- **Einphasig ladendes Auto:** Steht *Phasen* auf 3 und lädt das Auto mit etwa einer Phase mal dem erlaubten Strom, rechnet der Wächter mit
  einer Phase. Er schätzt das nur beim Laden, nicht in den 30 s nach einem geänderten Strom und (ab 0.16.3) nur mit dem Sensor *Eingestellter
  Ladestrom*; ohne ihn gilt die eingestellte Phasenzahl. Grenze: Nimmt das Auto weniger als den
  erlaubten Strom (z. B. Box 32 A, Auto einphasig 16 A), erkennt er es nicht; dann *Phasen* auf 1 oder den Höchststrom auf den Wert des Autos
  stellen. Hat das Auto in dieser Ladung schon dreiphasig geladen, bleibt es dreiphasig, auch wenn es gegen Ende stark drosselt. Beginnt eine
  Ladung schon gedrosselt (z. B. fast voller Akku), kann ein dreiphasiges Auto bis zum Ende dieser Ladung als einphasig gelten; eine Absenkung
  wirkt dann nicht und wird als *nicht umgesetzt* gemeldet. Die Schätzung gilt nur für die Absenkung: Eine Pause endet immer nach der
  eingestellten Phasenzahl (sonst käme das Wiedererlauben zu früh).
- **Abgelehnter Befehl:** Lehnt die Box einen Befehl ab, meldet der Dienst das laut Quellcode der Bibliothek 1.3.0 nicht als Fehler. Der Wächter prüft die
  Wirkung deshalb am Sensor *Eingestellter Ladestrom* und an der Leistung, wie bei anderen Geräten (*nicht umgesetzt*). Ohne diesen Sensor
  sieht er nur die Leistung.

**Nicht geprüft** (Angaben laut Quellcode der von Home Assistant verwendeten Bibliothek `keba_kecontact` 1.3.0, nicht an Hardware geprüft):
die Bibliothek sendet ohne Wartezeit, Wiederholung oder Rückmeldung; die Reaktionszeit der Box; wie viele Befehle die Box in kurzer Zeit
verträgt; ob `keba.enable` ohne vorherige Autorisierung abgelehnt wird; ob die Box einen Strom annimmt, den die Bibliothek mit
Nachkommastelle schickt (z. B. „16000.0“ statt „16000“); welchen Wert der Sensor *Eingestellter Ladestrom* nach einem Failsafe-Rückfall
zeigt; ob dieser Sensor den mit `currtime` gesendeten Strom überhaupt zeigt; ob zwei Steuerungen (evcc und Home Assistant) die Box gleichzeitig
ansprechen können. Der Wächter sendet immer ganze Ampere.

Andere Wallboxen mit Diensten lassen sich eintragen, indem man die Dienstnamen ändert. Das ist nicht geprüft.

*KEBA ist eine Marke der KEBA AG, keine Verbindung.*

**Nur beobachten (jedes Gerät, seit 0.14):** ein Schalter in jedem Gerät. Der Wächter schreibt dann nur ins Protokoll, was er mit diesem Gerät
tun würde (*Nur beobachten: Wallbox würde von 16 A auf 12 A begrenzt (−2,0 kW …)*, bei schaltbaren Geräten *würde um 0,8 kW gesenkt*, höchstens einmal je Viertelstunde), sendet nichts und zählt das Gerät nicht als
Hebel, weicht also deshalb auch nicht auf andere Geräte aus. Gut, um ein neues Gerät (zum Beispiel einen evcc-Ladepunkt) neben dem laufenden
Wächter auszuprobieren.

**Eine Wallbox doppelt eingetragen:** Laden ein Gerät *Wallbox* und ein *evcc-Ladepunkt* zwei Minuten lang gleichzeitig mit fast gleicher Leistung
(höchstens 15 % Unterschied, über 1 kW), schreibt der Wächter einmal ins Protokoll, dass es vermutlich dieselbe Wallbox ist, und zeigt es im
Attribut `wallbox_twice` des Status-Sensors. Er ändert nichts; die Wallbox nur einmal eintragen (als evcc-Ladepunkt, wenn evcc sie steuert).

### Schaltbares Gerät (aus / wieder an)

Poolpumpe, Boiler, Heizstab, Klimaanlage, Wärmepumpe über SG-Ready-Kontakt …

| Feld | Beispiel | Bedeutung |
|---|---|---|
| Schalter | `switch.poolpumpe` | |
| Leistungssensor (optional) | `sensor.poolpumpe_leistung` | ohne Sensor gilt die angenommene Leistung |
| Läuft ab | 150 W | darunter gilt das Gerät als aus – kein Eingriff |
| Höchste Auszeit | 30 min | danach wieder an, egal was (0 = ohne Grenze) |
| Nur wieder einschalten, solange (optional) | Vorlage „darf an“ | z. B. eigener Zeitplan des Geräts |

Ein abgeschaltetes Gerät bleibt mindestens 5 Minuten aus. Wieder eingeschaltet wird nur, was der Wächter selbst
ausgeschaltet hat – und nur, wenn es noch aus ist.

#### Steckdose vorsorglich aus lassen, z. B. Waschmaschine (ab 0.16.2, Entwurf, Standard aus)

Normal greift der Wächter bei einem schaltbaren Gerät erst ein, wenn es schon läuft, und schaltet es dann ab – bei einer
Waschmaschine mitten im Waschgang ungünstig. Mit dem Feld **Anlaufleistung** hält er die Steckdose stattdessen **vorher** aus:
Solange das Gerät nicht läuft und der Spielraum bis zur Grenze kleiner ist als die Anlaufleistung, bleibt die Steckdose **aus**
(das Gerät lässt sich dann nicht starten); sobald der Anlauf zwei Minuten lang passt, schaltet er sie wieder **ein**.

| Feld | Beispiel | Bedeutung |
|---|---|---|
| Anlaufleistung | 2 kW | 0 = aus (wie bisher). Was das Gerät bald nach dem Start braucht, bei einer Waschmaschine die Heizung |
| Leistungssensor | `sensor.waschmaschine_leistung` | die Leistung der Steckdose selbst, kein zweiter Sensor nötig; Pflicht, wenn keine Läuft-Entität gesetzt ist |
| Läuft ab | 5 W | knapp über dem Standby: darüber läuft das Gerät und wird **nie** vorsorglich ausgeschaltet |
| Läuft-Entität (optional) | Programmstatus der Maschine | zusätzlich zur Leistung: das Gerät läuft, wenn die Entität an ist **oder** die Leistung über *Läuft ab* liegt |
| Ruhezeit nach dem Lauf | 30 min | 5 bis 120 min: gesperrt wird frühestens so lange nach dem letzten Lauf |
| Höchstdauer | 30 min | länger bleibt die Steckdose nie vorsorglich aus |
| Mindestabstand | 3 min | zwischen Aus und An |
| Tagesgrenze | 4 h | höchstens so lange je Tag vorsorglich aus (0 = keine) |

**Wichtig:**

- **Programm am Gerät vorwählen.** Solange die Steckdose aus ist, kannst du die Waschmaschine nicht starten. Wähle das
  Programm vor (Startzeit- oder Fernstart-Funktion der Maschine), dann startet sie, sobald die Steckdose wieder an ist. Das
  klappt nur, wenn deine Maschine die Vorwahl nach einer Stromunterbrechung behält oder das Programm fortsetzt (steht in ihrer
  Anleitung); sonst startest du sie, wenn die Steckdose wieder an ist (Protokoll: „wieder eingeschaltet“; diese Zeile steht erst,
  wenn der Wächter wirklich eingeschaltet hat). Die Sperre dauert nie länger als die Höchstdauer.
- **Pausen im Programm.** Liegt die Leistung über *Läuft ab* (oder ist die Läuft-Entität an), schaltet die vorsorgliche Sperre
  nie ab. Zusätzlich wartet sie nach dem letzten Lauf die **Ruhezeit nach dem Lauf** (Standard 30 min): Pausen im Programm bis
  zu dieser Länge (Einweichen, Abpumpen) sind geschützt. Hat dein Programm längere Pausen, in denen die Leistung unter *Läuft ab*
  fällt, kann der Wächter die Maschine in so einer Pause ausschalten; nimm dann eine Läuft-Entität (Programmstatus) oder eine
  längere Ruhezeit, und prüf es zuerst mit *Nur beobachten*. Nach einem Neustart zählt die Ruhezeit ab dem Start.
- **Die normale Regelung bleibt.** Die vorsorgliche Sperre schaltet ein laufendes Gerät nie ab, die **normale Regelung** kann es
  bei einer Spitze aber weiter abschalten wie bisher; gib der Waschmaschine Priorität 10, dann ist sie der letzte Hebel.
- **Was aus war, bleibt aus.** Eine Steckdose, die aus ist, fasst der Wächter nicht an und schaltet sie nie ein. Wieder
  eingeschaltet wird nur, was er selbst ausgeschaltet hat, nur wenn es noch aus ist und *Nur wieder einschalten, solange* es
  erlaubt. Solange *Nur wieder einschalten, solange* aus ist, sperrt er gar nicht. Ist es beim Ende der Sperre noch unbekannt
  (kurz nach einem Neustart), wartet er bis zu 10 Minuten darauf; danach bleibt die Steckdose aus.
- **Ein Aus während der Sperre sieht der Wächter nicht.** Während der Sperre ist die Steckdose schon aus. Schaltest du sie in
  dieser Zeit aus (oder eine Automation, z. B. ein Zeitplan „nachts aus“), ändert sich nichts, was der Wächter sehen kann: Bei
  der Freigabe schaltet er sie trotzdem ein. War die Steckdose bei der Freigabe nicht erreichbar, holt er das Einschalten nach,
  sobald sie wieder da ist und noch aus ist, aber nur innerhalb der Höchstdauer der Sperre; danach fragt ein Hinweis unter
  *Reparaturen*. Schaltest du sie in dieser Zeit selbst ein, ist das Nachholen erledigt. Für Zeitpläne setz *Nur wieder
  einschalten, solange*.
- **Selbst eingeschaltet:** Schaltest du die Steckdose während der Sperre ein, gilt dieselbe Ruhezeit nach dem Lauf: So lange
  schaltet der Wächter sie nicht wieder aus, du hast Zeit, die Maschine zu laden und zu starten. Startest du sie in dieser Zeit,
  bleibt sie an. Startet sie nicht und reicht der Spielraum danach weiter nicht, schaltet der Wächter sie wieder aus.
- **Wie „nur unter 9 kW einschaltbar“ aussieht:** Der Wächter rechnet mit dem Spielraum der Viertelstunde
  (Spielraum = kleiner Wert aus *erlaubt* und Ziel, minus Netzbezug; Ziel = Grenze − Sicherheitsabstand), nicht mit einer festen
  Hausleistung. Bei Grenze 10 kW und Abstand 0,5 kW (Ziel 9,5 kW) und Anlaufleistung 0,5 kW bleibt die Steckdose aus, solange
  mehr als etwa 9 kW fließen. Danach kann die Heizung (z. B. 2 kW) die Viertelstunde über das Ziel heben, dann greift die normale
  Regelung. Mit der echten Heizleistung als Anlaufleistung sperrt er schon ab etwa 7,5 kW; das ist unwahrscheinlicher, aber nicht
  ausgeschlossen, denn die Sperre prüft nur den Start, nicht den ganzen Waschgang.
- **Zurück auf 0.16.1:** Setz vorher die Anlaufleistung der Steckdose auf 0 (dann gibt 0.16.2 sie selbst frei). Eine Steckdose,
  die beim Rückschritt gerade gesperrt ist, schaltet 0.16.1 nicht wieder ein.

Zuerst beobachten (*Nur beobachten* am Gerät): Im Protokoll steht dann „hätte vorsorglich ausgeschaltet …“. Details:
[Entwurf: Vorsorgliche Sperre](ENTWURF_VORSORGLICHE_SPERRE.md).

### Batterie (direkt freigeben)

Für den **Hausakku** braucht es keine Skripte und keine Hilfs-Vorlagen: Der Gerätetyp **Batterie** gibt ihn im
Notfall frei, damit er das Haus versorgt und den Netzbezug senkt.

| Feld | Beispiel | Bedeutung |
|---|---|---|
| Ladestand | `sensor.akku_ladestand` | Sensor in % |
| Mindest-Ladestand | 30 % | Freigabe nur ab diesem Wert; fällt der Akku darunter, wird zurückgenommen |
| Einstellung, die die Batterie freigibt + Wert | `number.akku_max_ausgangsleistung` → `800` | eine Zahl, eine Auswahl (Option als Text, z. B. `on`) oder ein Schalter (`on`/`off`) |
| Zweite Einstellung (optional) | `select.akku_modus` → `on` | z. B. der Modus, wenn die erste Einstellung die Leistung ist |
| Skript beim Freigeben (0.16.2, optional) | `script.akku_freigeben` | wird gestartet, wenn der Wächter die Batterie freigibt: zusätzlich zu den Einstellungen oder allein (dann dürfen beide Einstellungen leer bleiben). Je Freigabe einmal, nur bei einer echten Freigabe (im Beobachten-Modus und mit *Nur beobachten* nur eine Protokollzeile). Der Wächter gibt dem Skript **keine Variablen** mit, er startet es nur. Allein braucht es ein *Skript nach dem Zurücknehmen* |
| Erwartete Entlastung | 800 W | für Planung und Ersparnis-Schätzung |
| Höchste Dauer | 0 = ohne Grenze | danach wird auf jeden Fall zurückgenommen |
| Vorherige Werte wiederherstellen | an | stellt die Werte von vor der Freigabe wieder her – **nur die, die noch den Freigabewert haben**; hat inzwischen eine andere Automation etwas gesetzt, bleibt es |
| Skript nach dem Zurücknehmen | optional | z. B. damit deine eigene Automation den Akku setzt (statt Wiederherstellen, wenn der Akku eine eigene Steuerlogik hat); Pflicht beim *Skript beim Freigeben* ohne Einstellung |

Die Batterie wird nur als Maßnahme angeboten, wenn mindestens eine ihrer Einstellungen vom Freigabewert abweicht
(sie wird nicht zweimal „freigegeben“) und der Ladestand es zulässt. Beim *Skript beim Freigeben* ohne Einstellung
gibt es nichts zu vergleichen: Der Wächter merkt sich seine eigene Freigabe und startet das Skript erst wieder,
nachdem er die Batterie zurückgenommen hat. Standard-Priorität ist 10: zuletzt.

**Skript beim Freigeben, was wann passiert** (0.16.2): Im Protokoll steht „Skript beim Freigeben gestartet“. Ist
das Skript nicht da (nicht verfügbar) oder schlägt sein Start fehl, ist die Freigabe nicht erfolgt: Keine
Einstellung wird geändert, das Protokoll sagt es, und der Wächter lässt die Batterie 10 Minuten in Ruhe, bevor er
es wieder versuchen darf. Der Wächter startet das Skript nur: Home Assistant führt es im Hintergrund aus, ein
Fehler in einem seiner Schritte (z. B. eine Entität des Speichers kurz nicht erreichbar) erreicht den Wächter
nicht; die Freigabe gilt dann als erfolgt (siehe das Protokoll von Home Assistant und die Ablaufverfolgung des
Skripts), und das *Skript nach dem Zurücknehmen* läuft später trotzdem. Mit *Skript beim Freigeben* geht ein
*Skript nach dem Zurücknehmen*, das sich nicht starten lässt, nicht verloren, solange das Gerät so eingerichtet
bleibt: Es wird gestartet, sobald es wieder da ist (auch nach einem Neustart), höchstens einmal je Minute; nach
24 Stunden bittet eine Protokollzeile, die Batterie von Hand zurückzustellen. Löschst du inzwischen das Gerät oder
nimmst *Skript beim Freigeben* heraus, wird es nicht mehr nachgeholt; eine Protokollzeile sagt es, und du stellst
die Batterie von Hand zurück. Alle anderen Bedingungen (Ladestand, Höchste Dauer, *Eingriff nur, solange*,
Priorität, Beobachten) gelten wie ohne Skript. Ohne das Feld arbeitet die Batterie genau wie in 0.16.1.

Gut zu wissen zu den Skripten:
- **Ein nachgeholtes Skript läuft blind.** Der Wächter sieht nicht, ob jemand die Batterie inzwischen anders
  eingestellt hat. Ein nachgeholtes *Skript nach dem Zurücknehmen* kann bis zu 24 Stunden nach der Freigabe laufen
  und überschreibt dann eine Einstellung, die du inzwischen von Hand geändert hast. Schreib es so, dass es mehrfach
  und jederzeit laufen darf.
- **Das Skript beim Freigeben wird nicht angehalten.** Beim Zurücknehmen startet der Wächter nur das *Skript nach
  dem Zurücknehmen*; ein *Skript beim Freigeben* mit Wartezeiten (`delay`, `wait_template`), das noch läuft, wird
  nicht angehalten und kann danach noch weiterschreiben, dann bleibt die Batterie freigegeben, ohne dass der Wächter
  es weiß. Schreib es so, dass es schnell endet (keine langen Wartezeiten), oder lass es vor jedem weiteren Schritt
  selbst den Zustand prüfen.
- **Skript plus Einstellungen ohne Skript nach dem Zurücknehmen:** Der Wächter stellt nur die Einstellungen zurück;
  was das Skript zusätzlich gesetzt hat (Timer, Leistung), bleibt so, wie das Skript es hinterlassen hat.
- **Skript allein:** Ohne etwas zum Vergleichen erkennt der Wächter nicht, ob jemand anderes die Batterie schon
  freigegeben hat; er startet sein Skript dann trotzdem und nimmt die Batterie danach mit dem *Skript nach dem
  Zurücknehmen* zurück.

### Wärmepumpen und andere Geräte mit Leistungsbegrenzung

Wärmepumpen werden in Home Assistant auf drei Arten gesteuert; der Wächter unterstützt alle drei.
**Bisher nur im Simulator getestet** (es stand keine Wärmepumpe zur Verfügung) – bitte zuerst im
Beobachtungsmodus ausprobieren.

| Deine Wärmepumpe bietet | Gerätetyp | Beispiel |
|---|---|---|
| eine **Leistungsbegrenzung** als Zahl (Prozent, Watt, Kilowatt; oft über Modbus) | **Leistung drosseln** | Zahl „Maximale Verdichterleistung“ 100 → 30 in Schritten von 10 |
| einen **Sperrkontakt** (SG-Ready / EVU-Sperre) als ein oder zwei Schalter | **Einstellung ändern** | Sperr-Schalter → `on` (SG-Ready-Modus 1: Schalter 1 `on`, Schalter 2 `off`) |
| einen **Betriebsmodus** als Auswahl | **Einstellung ändern** | Modus-Auswahl → `Aus` oder `Eco` |
| nur einen Ein/Aus-Schalter | schaltbares Gerät | immer mit **Höchster Auszeit** |
| eine `climate`-Entität (Solltemperatur) | Notfall-Aktion (Skript) | ein Skript senkt die Solltemperatur, eines setzt sie zurück |

**Leistung drosseln:** Mit Leistungssensor wird der neue Wert aus dem echten Verbrauch berechnet (die Leistung
folgt dem Wert), ohne Sensor wird der Wert je Durchlauf um einen Schritt gesenkt. Der Wächter geht nie unter den
**niedrigsten Wert** und gibt den Wert schrittweise zurück, wenn wieder Platz ist.

**Schutz der Wärmepumpe** (alles optional, für „Leistung drosseln“ und „Einstellung ändern“):

- **Komfort-Sensor und Komfort-Minimum:** eine Raum- oder Warmwassertemperatur. Solange sie unter dem Minimum
  liegt, wird das Gerät in Ruhe gelassen, und ein laufender Eingriff wird beendet.
- **Mindestdauer:** Ein Eingriff bleibt mindestens so lange (Standard 5 Minuten).
- **Pause nach dem Zurücknehmen:** So lange warten, bevor wieder eingegriffen wird – schützt den Verdichter vor
  kurzen Zyklen (auch schaltbare Geräte haben dieses Feld).
- **Höchste Dauer:** Danach wird auf jeden Fall zurückgenommen.

**Einstellung ändern** stellt nach dem Eingriff die vorherigen Werte wieder her, aber nur die, die noch den
geänderten Wert haben (was inzwischen eine andere Automation gesetzt hat, bleibt). Hat deine Wärmepumpe eine
eigene Steuerlogik, schalte „Vorherige Werte wiederherstellen“ aus und nutze das Skript-Feld.

### Notfall-Aktion (Skript)

Für alles, was die anderen Gerätetypen nicht können. Beim **Hausakku** nimmst du besser den Gerätetyp Batterie
(oben). Das Beispiel hier zeigt das Prinzip:

Zwei kleine Skripte: eines greift ein, eines nimmt es zurück.

```yaml
# Beispiel: Akku darf voll ins Haus liefern
script:
  waechter_akku_freigeben:
    alias: "Wächter: Akku freigeben"
    sequence:
      - action: number.set_value
        target: { entity_id: number.akku_max_entladeleistung }
        data: { value: 2500 }
  waechter_akku_zurueck:
    alias: "Wächter: Akku wie vorher"
    sequence:
      - action: number.set_value
        target: { entity_id: number.akku_max_entladeleistung }
        data: { value: 800 }
```

Mit *Eingriff nur, solange* auf eine Vorlage, z. B. „Akku über 30 %“:

```
{{ states('sensor.akku_ladestand') | float(0) >= 30 }}
```

(Einstellungen → Geräte & Dienste → Helfer → Vorlage → Binärsensor.)

### Welche Aktoren gehen?

Der Wächter kann etwas **ein-/ausschalten**, einen **Strom absenken** (Wallbox) oder ein **Skript auslösen**.
Alles, was sich darauf zurückführen lässt, geht.

| Aktor | Geht? | Wie |
|---|---|---|
| Steckdosen, Relais, Pumpe, Boiler | ja | schaltbares Gerät (`switch`, `input_boolean`, `light`, `fan`) |
| Wallbox mit einstellbarem Ladestrom | ja | Wallbox (Zahl für den Strom, Phasenumschaltung optional) |
| Wärmepumpe oder Heizstab mit Kontakt (z. B. SG-Ready), Klimaanlage mit Schalter | ja | schaltbares Gerät |
| Hausakku, Wechselrichter-Modi | ja | Batterie (Einstellungen und Werte) oder Notfall-Aktion (zwei Skripte) |
| Wärmepumpe mit Leistungsbegrenzung, Sperrkontakt oder Betriebsmodus | ja (nur Simulator) | Leistung drosseln / Einstellung ändern, siehe oben |
| Alles, was in Home Assistant eine Aktion hat (Szene, Automation, Modus-Auswahl) | ja | Notfall-Aktion (Skript) |
| `climate` (Solltemperatur) | nur über Skript | ein Skript senkt die Solltemperatur, eines setzt sie zurück |
| Gerät mit **einstellbarer Leistung** (stufenloser Heizstab, Wärmepumpe in Prozent, Ladeleistung) | ja | Leistung drosseln (stufenweise) |
| Wallbox, die nur starten und stoppen kann | möglich, nicht empfohlen | als schaltbares Gerät würde sie das Laden stoppen |
| Rollläden, Beleuchtung, Schlösser | nein | sparen keine nennenswerte Leistung |

Voraussetzung: Das Gerät hat in Home Assistant einen **Zustand** (an/aus), damit der Wächter weiß, ob es
läuft. Ein Leistungssensor ist optional, sonst gilt die „angenommene Leistung“. Eingreifen darf der Wächter nur
bei dem, was du eingetragen hast.

### Welche Wallboxen gehen?

**Die vollständige Liste für Wallboxen, Batterien und Wärmepumpen mit dem Teststand jeder Integration (von uns getestet / Entitätstypen im Quelltext bestätigt / Hilfe gesucht): [KOMPATIBILITAET.md](KOMPATIBILITAET.md).** Für die neuen Gerätetypen ist noch nichts als „getestet“ eingetragen – Berichte sind willkommen (siehe Ende dieser Seite).

Der Wächter braucht von der Wallbox-Integration einen **Leistungssensor** und einen **einstellbaren Ladestrom**
(`number`, A; seit 0.14.3 auch eine Auswahlliste wie „6 A“, „8 A“ …). Geprüft im Quelltext der Integrationen am 25.10.2026, auf echter Hardware der Wattpilot (Autoren) und die Anker SOLIX V1 (Nutzer, 0.14.4).
Entitätsnamen ändern sich zwischen Versionen – bitte in der eigenen Installation nachsehen.

| Integration | Ladestrom als `number` | Leistungssensor | Geht? |
|---|---|---|---|
| Wattpilot (Community, `wattpilot-HA`) | ja, „Max Charging Current“ | ja | **ja** (getestet, Phasenwahl vorhanden) |
| Wallbox (Home Assistant) | ja, „Maximum charging current“ | ja (kW) | **ja** (ohne Phasenumschaltung) |
| OpenEVSE (Home Assistant) | ja, „Charge rate“ (A) | ja | **ja** |
| Zaptec (Community) | ja, „charger_max_current“ | ja (W) | **ja** |
| OCPP (Community, `lbbrhzn/ocpp`) | ja, „Maximum Current“ | ja | **ja** (setzt ein Ladeprofil; Verhalten der Wallbox prüfen) |
| Alfen (Community) | ja, mehrere „max current“-Zahlen | ja | **mit Vorsicht**: Geräteeinstellungen, häufiges Schreiben nicht geprüft |
| KEBA P20/P30 (Home Assistant) | nein, nur Dienst `keba.set_current` | ja | **experimentell** als *Wallbox mit Dienst-Steuerung* (seit 0.16.2, nicht an Hardware getestet), sonst über Hilfsgröße (unten) |
| Easee (Community) | nein, nur Dienste (z. B. Dynamic Limit) | ja | **über Hilfsgröße** (unten) |
| Ohme (Home Assistant) | nein (Zahlen sind Ziel-Prozent u. ä.) | ja | nein |
| Blue Current (Home Assistant) | nein (nur Start/Stopp) | ja | nein |
| myenergi (Community) | nein (Mindest-Grünanteil, Prioritäten) | ja | nein |
| evcc | eigener Gerätetyp **evcc-Ladepunkt** (REST, keine Integration nötig): Obergrenze des Ladepunkts | ja | **ja, experimentell** (Demo-evcc 0.319.0, nicht an Hardware) |
| go-e Charger (Community, `marq24/ha-goecharger-api2`) | ja, Zahl in A (6-32 A); Phasenmodus `psm` als Auswahl | ja | **ja** (im Quellcode geprüft, nicht an Hardware getestet; Gemini flex ist ausdrücklich genannt) |
| openWB, Tesla Wall Connector, andere | nicht geprüft | | unbekannt |

**Über Hilfsgröße** (die Wallbox kennt den Strom nur über einen Dienst): einen `input_number`-Helfer anlegen
(A, Schritt 1, dein Minimum/Maximum) und eine Automation, die bei Änderung des Helfers den Dienst mit dem Wert
aufruft. Den Helfer trägt man als „Einstellung Ladestrom“ ein. Der Wächter ändert dann den Helfer, die Automation
gibt es weiter.

**Noch nicht gebaut (Ausblick):** Tests von „Leistung drosseln“ und „Einstellung ändern“ an echter Hardware (bisher nur im
Simulator), Akku-Reserve vor einem erwarteten Spitzenabend, früheres und sanfteres Eingreifen anhand der Prognose und
ein Tagesplan als Vorschlag einer KI-Aufgabe (gegen feste Grenzen geprüft).

---

## 3b. Lastprognose

Schalter **Lastprognose lernen und anzeigen** (standardmäßig an). Der Wächter lernt, wie hoch der Netzbezug
typischerweise je Wochentag und Viertelstunde ist: Jede fertige Viertelstunde fügt ihrem Platz einen Messwert
hinzu (der Bezug, der **ohne Wächter** entstanden wäre); je Platz bleiben die letzten 8 Werte. Pro Platz gilt:
**typisch** = Median, **hoch** = der zweithöchste Wert (bei weniger als vier Werten der höchste).
Eine Viertelstunde ist ein **Risiko**, wenn ihr „hoch“ über dem aktuellen Ziel liegt und mindestens zwei Werte
vorliegen.

Beim ersten Start wird das Modell aus den **Stundenstatistiken des Bezugszählers** gefüllt (bis zu 12 Wochen),
damit die Prognose sofort brauchbar ist. Ein Stundenmittel ist nur eine Untergrenze für seine vier Viertelstunden:
Spitzen werden anfangs unterschätzt und werden mit den laufenden Messwerten genauer. Voraussetzung: Der Zähler ist
in den allgemeinen Einstellungen eingetragen und der Recorder läuft.

Sensoren:

- **Typischer Bezug jetzt (Prognose)** – Attribute `high_kw`, `samples_here`, `samples_total`, `learned_slots`
- **Erwartete Spitze in 24 h (Prognose)** – Attribute `windows` (Risikofenster mit Beginn, Ende, `high_kw`) und
  `hours` (stündlich `typical` / `high`, für Diagramme und Karten)
- **Nächstes Spitzenrisiko** – Zeitpunkt des nächsten oder laufenden Risikofensters (Attribute `until`, `high_kw`)

Die Prognose wird angezeigt und speist den Ladeplan (3c). Das Verhalten des Wächters ändert sie nur, wenn du den Schalter
**Vorausschauend drosseln nach Prognose** einschalten (siehe unten).

### Wetterkorrektur (seit 0.14, Schalter **Wetterkorrektur der Prognose**, standardmäßig an)

Heizen im Winter und die Klimaanlage im Sommer verändern die Last; das reine Wochenmuster ist an einem kalten oder heißen Tag zu
niedrig. In den allgemeinen Einstellungen wählst du eine **Wetter-Entität** (Vorhersage der Außentemperatur) und optional einen
**Außentemperatur-Sensor**. Ohne beides ändert sich nichts.

- Jeder gelernte Wert merkt sich die Außentemperatur dieser Zeit.
- Aus ganzen Tagen (Hauslast gegen mittlere Temperatur, nachdem die Wochentagsgewohnheit abgezogen ist) bestimmt der Wächter zwei
  Steigungen: zusätzliche kW je Kelvin **unter 15 °C** (Heizen) und **über 22 °C** (Kühlen). Eine Steigung wird nur bestimmt, wenn die
  Tage wirklich kaltes oder heißes Wetter zeigen, sie ist nie negativ und braucht mindestens 14 Tage. Bis dahin gilt die bisherige Prognose.
- Für eine Viertelstunde der Prognose wird jeder Wert auf die erwartete Temperatur umgerechnet (Stundenvorhersage der Wetter-Entität,
  sonst der Tagesmittelwert). Werte ohne Temperatur bleiben unverändert.
- Mit einem Außentemperatur-Sensor mit Langzeitstatistik werden die Temperaturen der letzten 12 Wochen einmal gelesen, die Korrektur
  kann sofort beginnen; ohne ihn lernt der Wächter die Temperatur ab jetzt (etwa zwei Wochen).
- Das Attribut `weather` von **Typischer Bezug jetzt (Prognose)** zeigt, was gelernt ist: Steigungen, verwendete Tage, Güte (`r2`).

Grenzen: Das Modell beschreibt den **Netzbezug**. An einem sonnigen Tag senkt die Solaranlage den Bezug; ein heißer, sonniger Tag kann
daher weniger Kühllast zeigen als ein heißer, bewölkter. Die Solarprognose als weiterer Eingang ist geplant. Die Korrektur ist ein
Tagesmittel, kein Tagesverlauf der Heizung. Mit Wallbox bleibt das Auto aus der Berechnung (Haus ohne Wallbox), sobald der Wächter
es live misst; der erste Import aus der Statistik enthält das Auto noch.

### Laufende Ladung (seit 0.14)

Lädt das Auto gerade, steht diese Ladung bis zu ihrem voraussichtlichen Ende in der Prognose, auch wenn zu dieser Uhrzeit sonst nie
geladen wurde: Hauslast plus die aktuelle Ladeleistung. Das Ende ergibt sich aus dem Fahrzeug-Eintrag (Ladestand bis zur Ladegrenze
des Autos, Kapazität); ohne Fahrzeug-Eintrag werden zwei Stunden angenommen. Die Prognose wird dadurch nie gesenkt.

### Ladeplan eines Auto-Planers (optional)

In den allgemeinen Einstellungen wählst du einfach **den Auto-Planer** aus (zum Beispiel *Plugwhen*; er wird vorgeschlagen, wenn genau einer
installiert ist): Der Wächter findet dann die Ladepläne aller seiner Fahrzeuge selbst, auch später hinzugefügte. Einen anderen Planer
bindest du über das Feld *Andere Ladeplan-Sensoren* an. Ein Ladeplan-Sensor braucht die Attribute `windows` (Beginn, Ende, `energy_kwh`,
`peak_kw`) und `departure` sowie den Zustand `planned`, `not_needed` oder `infeasible`.

- Bis zur Abfahrt ist die Prognose das Haus allein **plus das, was der Plan für das Auto in dieser Viertelstunde vorsieht** (Durchschnitt für
  *typisch*, Spitze für *hoch*). Das gelernte Wallbox-Muster zählt dort nicht: Der Plan weiß besser, wann das Auto wirklich lädt.
- Ein Plan ohne Fenster (*nicht nötig*) heißt: keine Auto-Last bis zur Abfahrt. Nach der Abfahrt gilt wieder die übliche Sicht.
- **Abgestecktes Auto:** Ist das Auto laut Fahrzeug-Eintrag nicht angesteckt, rechnet die Prognose die erste Stunde nur mit dem Haus und
  danach mit dem gelernten Wallbox-Muster (es wird oft später am Tag angesteckt). Ein volles Auto zählt nicht.
- **Nur ein ausgeführter Plan ersetzt das gelernte Wallbox-Muster.** Sagt der Planer mit dem Attribut `executed: false`, dass er nur empfiehlt
  und niemand die Wallbox nach dem Plan schaltet (Plugwhen im Lernmodus), dann zählt der **höhere** Wert aus Plan und gelerntem Muster: Das Auto
  kann ja trotzdem laden, sobald es angesteckt ist. (Vorher hat ein Plan „nicht nötig“ das Auto aus der Prognose genommen; in einem Haus lag die
  erwartete Spitze dadurch bei 2,5 kW, die echte bei 9,1 kW.) Das Attribut `car_plan.executed` zeigt es. Ein Plan ohne das Attribut gilt wie
  bisher als ausgeführt.
- Mehrere Autos addieren sich. Das Attribut `car_plan` von **Typischer Bezug jetzt (Prognose)** zeigt, ob ein Plan benutzt wird.
- **Ohne Ladeplan-Sensor, oder wenn er nicht verfügbar ist oder einen anderen Zustand hat, ändert sich nichts.**

### Wächter und Auto-Planer zusammen

Beide haben verschiedene Aufgaben, und jede läuft auch allein:

| | Spitzenwächter (diese Integration) | Auto-Planer (zum Beispiel Plugwhen) |
|---|---|---|
| Frage | Geht die laufende Viertelstunde über die Grenze? | Wann soll das Auto laden, damit es zur Abfahrt bereit ist? |
| Zeit | alle paar Sekunden, in Echtzeit | im Voraus, für die ganze Standzeit |
| Tut | drosselt die Wallbox, schaltet Verbraucher, gibt alles wieder frei | plant (zuerst Sonne, der Rest mit kleiner Leistung verteilt), warnt, wenn das Auto nicht bereit sein wird |
| Braucht | den Netzbezug in W | Ladestand, Abfahrt, Wallbox-Leistung |

- **Der Wächter hat immer das letzte Wort.** Ein Plan hebt die Grenze nie auf: Käme trotzdem eine Spitze (Herd, Backrohr, ein Auto,
  das von selbst anfängt), drosselt der Wächter wie gewohnt. Er senkt nur, der kleinere Wert gilt.
- **Der Planer merkt das Drosseln selbst.** Er vergleicht, was wirklich angekommen ist, mit seinem Plan und verteilt den Rest neu; am
  Wächter wird dafür nichts geändert, er schickt nichts.
- **Einen Ladeplan verwenden, nicht zwei.** Der Gerätetyp *Fahrzeug (Ladeplan)* des Wächters ist ein einfacher Planer für Anlagen ohne
  Auto-Planer. Ist ein Auto-Planer gewählt, schalte den eigenen Plan des Wächters aus (*Ladeplan berechnen*), sonst stehen zwei
  Pläne nebeneinander, die sich widersprechen können (zum Beispiel festes Ziel 80 % gegen das Reserve-Ziel des Planers).
- **Das Dashboard folgt der Wahl** (Dienst *Dashboard erstellen*, siehe 3d.): Ist in den allgemeinen Einstellungen ein Auto-Planer gewählt,
  zeigt die Ladeplan-Karte **den Plan des Planers** – je Fahrzeug den Plan-Sensor, *Bereit zur Abfahrt*, wenn der Planer einen hat, die
  Fenster mit Energie, höchster Leistung und Anteil aus der Sonne – und die Zeile *Auto-Plan in der Prognose* (verbunden, wie viele Fenster,
  bis wann). **Entweder der Planer oder der Wächter:** Mit Auto-Planer steht der eigene Plan des Wächters mit seinen zwei Schaltern gar nicht
  im Dashboard (er bleibt auf der Geräteseite; dort *Ladeplan berechnen* ausschalten).
  Ohne Auto-Planer ist die Karte wie bisher der eigene Plan des Wächters.
- Beide Integrationen bleiben einzeln voll nutzbar: der Wächter ohne Planer, der Planer ohne Wächter (dann ohne Lastprognose, nur mit
  seinen eigenen Daten).


---

## 3. Geräte – Anhang: Was gehört zur Integration, was stellst du selbst bereit?

**In der Integration** (nichts weiter zu installieren): Entscheidungslogik, Geräteliste mit Prioritäten und
Strategien, Beobachtungsmodus und Sperre, Sicherheitsregeln, alle Entitäten (Betriebsart, Strategie, Grenze,
Sicherheitsabstand, Preise, die vier Zusatz-Schalter, alle Sensoren), Kosten und Ersparnis, „bereits erreichte
Spitze nutzen“, Meldung bei Eingriff, Lastprognose, Diagnose.

**Außerhalb, in deinem eigenen Home Assistant** (hängt von deinem Haus ab, kann die Integration nicht mitbringen):

| Was | Warum | Üblicher Weg |
|---|---|---|
| Sensor für den Netzbezug (und optional der Bezugszähler) | wird von deinem Wechselrichter oder Zähler gemessen | Integration des Wechselrichters, ESPHome, Modbus … |
| Die Entitäten deiner Geräte (Ladestrom, Schalter, Leistungssensoren) | gehören zu deiner Hardware | die Integrationen der Geräte |
| **Optionale Bedingungs-Entitäten:** „Nur nötig, solange“, „Aktiv sperren, solange“, „Eingriff nur, solange“, „Nur wieder einschalten, solange“ | Regeln deines Haushalts | jede An/Aus-Entität: Vorlage-Helfer, `input_boolean`, Zeitplan. Beispiel: „Gerät nur wieder einschalten, solange sein eigener Zeitplan es an haben will“ ist ein Vorlage-Helfer, der diesen Zeitplan liest |
| Skripte für eine Notfall-Aktion | nur für das, was die anderen Gerätetypen nicht können | zwei kleine Skripte (eingreifen / zurücknehmen); ein Hausakku braucht keine: Gerätetyp **Batterie** |
| Ein Dashboard | Geschmackssache | die Entitäten oben; die Karte zur Konfiguration steht in Abschnitt 5 |

Hilfs-Entitäten wie „Gerät darf wieder an“ (ein Vorlage-Helfer, der einen Zeitplan liest) oder „Notfall möglich“
gehören also **nicht** zur Integration. Es sind Bedingungen und Skripte, die man für die eigenen Geräte
anlegt. Die Integration fragt nur an der Stelle danach, an der man ein Gerät einträgt.

---

## 3a. Kosten, Ersparnis und Zusatzfunktionen

Vier Schalter; drei sind **standardmäßig an**, der Beta-Schalter *Gespartes Budget der Viertelstunde nutzen* ist **standardmäßig aus** (nach einem Neustart gilt bei allen der letzte Stand):

| Schalter | Wirkung |
|---|---|
| **Bereits erreichte Spitze als Grenze nutzen** | Abgerechnet wird die höchste Viertelstunde des Monats. Gab es in diesem Monat schon eine Spitze über der Grenze (z. B. 12 kW), kosten Viertelstunden darunter nichts mehr extra. Der Wächter arbeitet dann für den Rest des Monats mit dieser Spitze als Grenze (die Zahl „Grenze“ selbst bleibt unverändert). Das hilft nur nach einer Spitze über der Grenze; liegt die Monatsspitze unter der Grenze, ändert sich nichts. Die Monatsspitze zählt ab dem Zeitpunkt, an dem die Integration misst. |
| **Gespartes Budget der Viertelstunde nutzen (Beta, mehr Risiko für Spitzen)** | Ab 0.16.2, **standardmäßig aus**, steht auf der Einstellungskarte. Nur das Anheben von Wallbox oder Drossel darf das früher in der Viertelstunde gesparte Budget nutzen, abzüglich eines Polsters von 0,1 kWh. Der Gewinn ist klein, das Risiko späterer Spitzen größer; bei trägen Wallboxen (Wattpilot, Cloud) aus lassen. Ausschlüsse und Zahlen: [Häufige Fragen](HAEUFIGE_FRAGEN.md). |
| **Meldung bei Eingriff** | Meldung über die Benachrichtigungsdienste aus den allgemeinen Einstellungen: (1) beim ersten echten Eingriff mit **allem, was der Wächter in diesem Schritt getan hat** (z. B. „Wallbox 16 A -> 12 A (3-phasig, 1,6 kW zu viel)“), höchstens alle 30 Minuten; (2) wenn alles wieder freigegeben ist, eine **Zusammenfassung aller Schritte** mit Uhrzeiten (bis zu 15 Zeilen). Im Beobachtungsmodus wird nichts gesendet. |
| **Kosten und Ersparnis berechnen** | Zeigt, was die Monatsspitze kostet und was sie ohne Wächter gekostet hätte. |

**Kosten erfassen:** die Zahlen **Leistungspreis bis zur Schwelle**, **Leistungspreis über der Schwelle**
(jeweils € pro kW und Jahr) und **Preisschwelle** (kW, Standard 10) – aus dem Preisblatt deines Netzbetreibers.
Sie stehen auf 0, solange nichts eingetragen ist (dann zeigen die Kosten-Sensoren nichts an). Die Monatsspitze
wird mit einem Zwölftel des Jahrespreises abgerechnet; der Teil bis zur Schwelle mit dem ersten Preis, der Teil
darüber mit dem zweiten:

```
Kosten = ( min(Spitze, Schwelle) × Preis_niedrig + max(Spitze − Schwelle, 0) × Preis_hoch ) / 12
```

Beispiel: 13,1 kW ohne Wächter, 9,4 kW mit Wächter, Preise 30 und 60 pro kW und Jahr: 40,50 statt 23,50
im Monat, gespart **17,00**.

Sensoren: **Leistungspreis diesen Monat**, **… ohne Wächter (Schätzung)**, **Ersparnis diesen Monat / dieses Jahr
(Schätzung)** (Attribut `months`), **Entlastung jetzt (Schätzung)**.

**Wie die Ersparnis geschätzt wird** (nur im Modus „Aktiv“; beim Beobachten wird nichts „gespart“): Der Wächter
rechnet je Viertelstunde zusammen, was seine Eingriffe aus dem Netzbezug herausgehalten haben – Wallbox: was ihre
Einstellung beim ursprünglichen Strom erlaubt hätte minus dem, was sie jetzt ziehen kann (nie weniger als das, was
sie wirklich zieht); schaltbares Gerät: die Leistung, die es beim Ausschalten hatte, solange es aus ist;
Notfall-Aktion: die eingetragene erwartete Entlastung. Die höchste dieser „ungeschützten“ Viertelstunden des
Monats wird nach dem Tarif bepreist. Das ist eine Schätzung, keine Messung.

---

### Vorausschauend drosseln nach Prognose (Schalter, Standard aus)

Normalerweise reagiert der Wächter, wenn die laufende Viertelstunde über das Ziel läuft. Mit dem Schalter **Vorausschauend drosseln
nach Prognose** nutzt er zusätzlich das gelernte Muster des Wochentags: In einer **Risiko-Viertelstunde** (die Prognose `high` liegt
über dem Ziel, mindestens 3 Messwerte) hält er eine **Reserve** frei: die übliche Spitze über dem typischen Wert (`high - typisch`,
höchstens 3 kW, unter 0,5 kW ignoriert). Er handelt dann, als läge das Ziel um diese Reserve niedriger – aber nur mit den **sanften**
Hebeln:

- der **Ladestrom der Wallbox** wird gesenkt (nie auf 0, nie unter dein Minimum),
- **Drosseln** (z. B. Wärmepumpe in Prozent) werden schrittweise gesenkt,
- wegen einer Prognose wird **kein Gerät ausgeschaltet** und **nicht auf 1 Phase umgeschaltet** (das unterbricht das Laden); das bleibt
  dem echten Überschreiten vorbehalten.

Zurückgeben läuft umgekehrt: Ist die Risiko-Viertelstunde vorbei, ist die Reserve 0 und die übliche stufenweise Rückgabe folgt. Die
Protokollzeilen beginnen mit „Vorausschauend (laut Prognose Spitzen bis … kW, typisch … kW):“, man sieht also den Grund; das Attribut
`forecast_reserve_kw` des Status zeigt die Reserve der laufenden Viertelstunde. Voraussetzung: *Lastprognose lernen und anzeigen* (an) und
genug Messwerte – der Verlaufsimport füllt das Profil zuerst mit Stundenmitteln (Spitzen werden unterschätzt), die echten Viertelstunden
machen es in einigen Wochen genau. Im **Beobachtungsmodus** wird nur protokolliert, was er tun würde. Empfehlung: nach ein paar Tagen
einschalten, wenn das Wochenprofil stimmig aussieht.

**Ladestrom zusammen mit Plugwhen.** Beide können den Ladestrom derselben Wallbox einstellen, deshalb wechseln sie sich ab und
schreiben nie gleichzeitig. Plugwhen senkt ihn nur in seinem eigenen Fenster (*Ladestrom zum Plan*), der Wächter drosselt nur, wenn
sonst die Spitze käme. Der Wächter liest Plugwhens Wert (Attribut `current` am Ladeplan-Sensor, nur lesend), schreibt nie bei
Plugwhen, und am Ende steht die Wallbox wieder auf dem echten Original, nicht auf dem gesenkten Wert. Ohne Plugwhen wird davon
nichts benutzt. Im englischen Handbuch (*Plugwhen's lowered charging current*) stehen die Attribute genau.

**Gerät nicht erreichbar.** Hat die Entität eines Geräts länger als 30 Minuten keinen Zustand (nicht verfügbar, gelöscht), wird das
einmal gemeldet („… ist nicht erreichbar seit 20:00.“) und noch einmal, wenn es wieder da ist. Eine kurze Lücke sagt nichts; die
Zeit, in der Home Assistant selbst aus war, zählt nicht; ein Gerät meldet sich höchstens einmal in 6 Stunden (der Status zeigt es
trotzdem). Es steht immer im Protokoll, als Meldung nur mit *Meldung bei Eingriff*, und nicht in der Betriebsart *Aus*. Das
Statusattribut `unreachable` nennt die Namen (nur solange es eines gibt, nicht aufgezeichnet), das Dashboard zeigt es unter *Was
jetzt los ist*. Das ist nicht der Geräte-Check: Es sagt nur, ob Home Assistant überhaupt einen Zustand bekommt, nicht, ob das Gerät
richtig arbeitet.

### Sprache

Alles folgt der Sprache von Home Assistant: Deutsch bei deutschen Installationen, Englisch bei jeder anderen Sprache. Das gilt
für Einrichtungsdialoge, Entitätsnamen, Dienste, Dashboard, Wochenbericht, KI-Erklärer und (seit 0.13) auch für die Protokollzeilen und
Meldungen des Wächters („Wallbox 16 A -> 12 A (3-phasig, 1,7 kW zu viel)“). Zeilen, die schon im Protokoll stehen, bleiben in ihrer Sprache.

### Haus und Auto getrennt, Akku-Reserve, Export, KI-Erklärer (0.13)

**Haus und Auto getrennt (automatisch).** Mit einem Wallbox-Eintrag lernt der Wächter aus denselben Viertelstunden zwei Muster: das Haus ohne
Wallbox (gemessener Bezug minus Wallbox-Leistung) und die Wallbox allein. Die Prognose zählt normalerweise beides zusammen. Sagt ein
Fahrzeug-Eintrag, dass das Auto **voll** ist (Ladestand am Ziel) oder **nicht angesteckt** (die optionale Entität *verbunden* ist aus), und
lädt die Wallbox nicht, rechnet die Prognose ohne Auto: Das übliche Laden am Abend ist dann kein Risikofenster, *Vorausschauend drosseln* hält
dafür keine Reserve und die *Akku-Reserve* hält den Akku nicht dafür. Der Ladeplan nutzt nur das Haus (das Auto plant er selbst; vor 0.13
hat er es doppelt gezählt). Ältere Daten (Verlaufsimport, Monate vor dem Update) bleiben Summen, bis neue Viertelstunden sie ersetzen
(8 Werte je Platz).

**Akku-Reserve vor einer Spitze** (Schalter, **Standard aus**). Beim Batterie-Eintrag trägst du eine *Einstellung, die die Ladung hält*, und
ihren Wert ein (z. B. maximale Ausgangsleistung auf einen niedrigen Wert oder einen Modus wie Standby) sowie, wie viele Minuten vor einem
Risikofenster sie beginnt (Standard 60). Mit dem Schalter setzt der Wächter sie vor dem Fenster, damit der Akku nicht für den Eigenverbrauch
leer läuft und im Notfall noch helfen kann; nach dem Fenster stellt er den Wert zurück, den er vorgefunden hat. Er fasst nur Akkus mit
einer solchen Einstellung an, tut nichts, solange er den Akku für einen Notfall freigegeben hat, protokolliert jeden Schritt („Akku-Reserve:
… hält die Ladung …“) und protokolliert im Beobachtungsmodus nur. Nach einem Neustart oder beim Entladen der Integration wird ein gehaltener
Akku zuerst zurückgestellt. Wenn eigene Automationen dieselbe Einstellung ändern (z. B. beim Autoladen), entscheidest du, wer zuständig
ist – der Wächter stellt nur zurück, solange noch sein eigener Wert gesetzt ist.

**Beim aktuellen Ladestand einfrieren (ab 0.15).** Ist die Einstellung ein Mindest-SOC (eine Zahl, z. B. beim Victron), trag
als Wert `soc` ein. Der Wächter setzt das Minimum dann auf den Ladestand in diesem Moment (aus dem Sensor *Ladestand* des
Akkus), **abgerundet** auf die Schrittweite der Einstellung: Ein Minimum über dem Ladestand lässt manche Wechselrichter aus dem
Netz laden, eine neue Spitze. Er setzt nie einen Wert unter dem, der schon eingestellt ist – das Halten gibt den Akku also nie frei.

**Mindest-Ladestand folgt dem Ladestand zurück (ab 0.15, Schalter beim Akku, Standard aus).** Gibt der Wächter einen Akku über
einen Mindest-SOC frei (z. B. 30 → 15 %), stellt er ihn danach normalerweise auf einmal zurück. Liegt der Akku dann bei 20 %, lädt
ein Victron ESS sofort aus dem Netz auf 30 %. Mit dem Schalter setzt der Wächter das Minimum stattdessen auf den Ladestand
(abgerundet, nie unter den Freigabewert) und zieht es bei jedem Durchlauf mit, wenn der Akku z. B. mit PV lädt: 20, 21, 22 … bis der
alte Wert wieder erreicht ist. Ändert jemand anderer den Wert, hört er auf. Im Beobachtungsmodus, beim Ausschalten des Schalters und
beim Entladen der Integration stellt er den alten Wert sofort zurück; nach einem Neustart macht er weiter. Nur für Mindest-SOC-
Einstellungen in Prozent einschalten, nicht für Leistungs- oder Modus-Einstellungen; braucht den Sensor *Ladestand*.

**Schrittweite Mindest-Ladestand (ab 0.15, optional).** Das Minimum folgt in den Schritten, die die Einstellung meldet. Manche
Integrationen melden einen groben Schritt, obwohl der Akku jedes ganze Prozent annimmt (z. B. meldet Victron ESS 5 %). Trag
bei *Schrittweite Mindest-Ladestand* den gewünschten Schritt ein, z. B. `1`; dann folgt es 20, 21, 22 … statt 20, 25, 30. Vorher
einmal von Hand ausprobieren (Entwicklerwerkzeuge > Aktionen > `number.set_value` mit z. B. 22): Bleibt der Wert stehen, nimmt der
Akku ihn an. Gilt für jeden Akku, nicht nur Victron.

**Nachladen ab einer Uhrzeit (ab 0.15, optional, braucht den Schalter darüber).** Hat die PV den alten Mindest-Ladestand bis zur
Uhrzeit *Nachladen ab* (z. B. 22:00) nicht erreicht, stellt der Wächter ihn zurück, und der Akku lädt aus dem Netz nach. Mit
*Einstellung beim Nachladen* und ihrem Wert (z. B. der maximale Ladestrom eines ESS auf 40 A) setzt er diese **zuerst**, damit
langsam geladen wird, und stellt sie zurück, sobald der alte Wert erreicht ist. Endet eine Freigabe erst nach der Uhrzeit, beginnt
das Nachladen trotzdem (bis 12 Stunden nach der Uhrzeit). Wird der Akku währenddessen wieder freigegeben, kommt die Einstellung
sofort zurück. Hat jemand anderer sie inzwischen geändert, lässt er sie so. **Ab 0.16.3** beginnt das Nachladen aus dem Netz erst
ab der Viertelstunde nach dem Zurücknehmen, nur solange der Wächter kein anderes Gerät hält, und nur, wenn der Spielraum für die
erwartete Ladeleistung (*Erwartete Entlastung*, oder mehr, wenn *Leistung des Akkus* beim Nachladen mehr gemessen hat) plus 0,2 kW
reicht; bis dahin folgt der Mindest-Ladestand weiter dem Ladestand. Mit wenig Spielraum und ohne PV wird dann später oder gar nicht
aus dem Netz nachgeladen. **Ausnahme:** Ist der Wächter gerade nicht nötig (*Nur nötig, solange* ist aus oder eine Pause läuft), wird
kein Spielraum verlangt; die Viertelstunde nach dem Zurücknehmen gilt trotzdem. Ebenfalls **ab 0.16.3** gilt das Nachladen als
beendet (Einstellung zurück wie beim Erreichen), wenn der Ladestand höchstens 3 Prozentpunkte unter dem alten Wert liegt und
10 Minuten nicht weiter geladen hat (manche Speicher, z. B. Victron ESS, laden bei so kleinem Abstand wegen ihrer eigenen Hysterese
nicht nach); der Mindest-Ladestand geht dann auf den Ladestand (abgerundet) und folgt ihm wieder nach oben wie nach einer Freigabe,
im selben Nachladefenster startet kein zweites Nachladen (in der nächsten Nacht ein neuer Versuch; Review 18.12.2026). Nimmt die
Einstellung so einen kleinen Wert nicht an, bleibt der alte Wert. Nach dem Review vom 15.12.2026 gilt dabei:
- **Geladen** hat er bei jedem neuen Höchstwert des Ladestands und, mit *Leistung des Akkus*, solange dieser Sensor mindestens 50 W
  zeigt (Vorzeichen egal) und der Ladestand nicht sinkt. Ohne diesen Sensor wartet der Wächter nach einem schon gesehenen Anstieg
  das 1,5-Fache des Abstands zwischen zwei Stufen (10 bis 30 Minuten), damit ein langsam ladender Speicher mit ganzzahligem
  Ladestand nicht zu früh als „fertig“ gilt.
- **Erwartete Ladeleistung:** Gelernt wird nur der Teil, der aus dem Netz kommt (PV-Ladung am Morgen zählt nicht). Wird ein
  Nachladen ohne Messung wieder freigegeben, steigt sie um höchstens 0,5 kW (nie mehr als *Erwartete Entlastung* plus 1 kW). Der
  gelernte Wert verfällt nach 24 Stunden und wird durch die Messung eines ungestört beendeten Nachladens ersetzt.
- **Mehrere Speicher:** Ein gerade gestartetes Nachladen eines anderen Speichers zählt 2 Minuten lang als Last, bis der Mittelwert
  es zeigt; zwei Speicher starten nicht gegen denselben Spielraum.

**CSV-Export** (Dienst `viertelstunden_waechter.export_csv`). Schreibt das Viertelstunden-Lastprofil (120 Tage aufbewahrt: Beginn, Ende,
Bezug in kW und kWh, Schätzung ohne Wächter, Wallbox in kW) oder die Tagesspitzen (400 Tage) nach `config/viertelstunden_waechter/export/`
– kein öffentlicher Ordner. Format `standard` (Komma, Dezimalpunkt) oder `excel_de` (Semikolon, Dezimalkomma). Kleine Dateien kommen
zusätzlich in der Antwort des Dienstes zurück.

```yaml
action: viertelstunden_waechter.export_csv
data:
  kind: quarters      # oder days
  days: 31
  format: excel_de
```

**KI-Erklärer** (Schalter, **Standard aus und nach jedem Neustart aus**). In den allgemeinen Einstellungen eine *KI-Aufgabe* wählen
(Einstellungen > Geräte > KI-Aufgaben; du wählst das Modell, Cloud oder lokal – der Wächter hat keinen eigenen Schlüssel). Jeden Abend um
21 Uhr macht der Erklärer aus dem Protokoll des Tages 2 bis 4 einfache Sätze („Um 16:45 wurde die Wallbox von 16 auf 12 A gesenkt, weil …“),
zeigt sie im Sensor *Erklärung des Tages* und auf dem Reiter *Heute* und sendet sie über die Benachrichtigungsdienste. An einem Tag ohne
Eingriff wird keine KI gefragt (dann ein fester Satz). Höchstens 4 KI-Aufrufe am Tag; die KI schreibt nur Text – sie entscheidet und schaltet
nie. Dienst `viertelstunden_waechter.explain_today` (Feld `push`) fragt auf Wunsch.

## 3c. Ladeplan fürs Auto

Gerätetyp **Fahrzeug (Ladeplan)**. Er plant, in welchen Viertelstunden das Auto laden soll, damit es bis zur nächsten
Abfahrt sein Ziel erreicht, und zeigt den Plan an. **Das Ausführen ist ein eigener Schalter, standardmäßig aus.**

**Was du einträgst:** Ladestand des Autos (Sensor, %), Ziel (fester Prozentwert, optional aus einem Sensor, einer Zahl oder seit 0.14.3 einer Auswahlliste wie dem
Ladelimit des Autos, z. B. „80%“ bei Fordpass), Batteriekapazität (kWh), nächste Abfahrt (eine *Uhrzeit*-Entität – genommen wird das nächste
Auftreten – oder eine Datum-Uhrzeit-Entität / `input_datetime` / Zeitstempel-Sensor), höchste und niedrigste
Ladeleistung der Wallbox, Grundlast des Hauses und Ladewirkungsgrad, optional eine Entität „Auto angesteckt“ und optional die Befehle zum
**Erlauben** und **Pausieren** des Ladens (Knopf, Schalter, Auswahl oder Zahl).

**So plant er** (`plan.py`, mit Tests):

1. Benötigte Energie = (Ziel − Ladestand) × Kapazität / 0,9 (Ladeverluste).
2. **Zuerst die Sonne:** Gibt es eine Solarprognose, werden Viertelstunden mit PV-Überschuss (Prognose minus
   Grundlast des Hauses, mindestens die niedrigste Ladeleistung) zuerst gefüllt – Laden mit Sonne kostet keine
   Netzenergie.
3. **Dann die ruhigsten Viertelstunden:** Der gelernte erwartete Netzbezug (der „hoch“-Wert der Lastprognose)
   entscheidet; eine Viertelstunde wird nur so weit genutzt, dass *erwarteter Bezug + was das Auto aus dem Netz zieht*
   unter dem Spitzenziel bleibt.
4. Schafft das Auto sein Ziel bis zur Abfahrt nicht, steht der Zustand auf **Ziel nicht erreichbar**, und die fehlenden
   kWh werden angezeigt. Der Plan tut nie so, als ginge es.

**So richtest du die Solarprognose ein:** Einstellungen > Dashboards > **Energie** > bei deiner Solaranlage (Solarmodule)
auf **Bearbeiten** > Schalter **„Solarproduktion vorhersagen“** einschalten > die Prognose-Integration wählen (z. B. die
Integration *Forecast.Solar*, die du vorher unter Einstellungen > Geräte & Dienste einrichtest) > Speichern. Ohne diesen
Schritt kennt der Plan die Sonne nicht, auch wenn die Prognose-Integration installiert ist.

**Die Solarprognose ist optional und kommt aus dem Energie-Dashboard.** Der Plan benutzt die Solarprognose, die dort
eingerichtet ist (Einstellungen > Dashboards > Energie > Solarmodule > *Prognose*; Integrationen mit Prognose sind
z. B. Forecast.Solar und Solcast). **Ohne sie funktioniert der Plan trotzdem**, rechnet aber nur mit dem erwarteten
Netzbezug, und der Sensor zeigt einen Hinweis (`solar_used: false`). Die Stundenprognose wird auf ihre vier
Viertelstunden verteilt.

**Ausführen** (Schalter *Ladeplan auch ausführen*, **standardmäßig aus und nach jedem Neustart wieder aus**): Außerhalb
der geplanten Zeiten wird der *Pausieren*-Befehl gesendet, innerhalb der *Erlauben*-Befehl. Dafür braucht es einen
Pausieren-Befehl (ohne ihn bleibt der Plan ein Vorschlag). **Den Ladestrom stellt der Plan nicht ein:** Im Fenster lädt das
Auto mit dem, was an der Wallbox eingestellt ist, auch wenn der Plan mit weniger rechnet. Den Strom senkt nur der Wächter, und
nur, wenn eine Spitze droht. Schutzregeln:

- nur solange der Plan das Ziel erreichen kann (Zustand *Geplant*) und das Auto angesteckt ist (wenn du diese
  Entität eingetragen hast);
- ist der Plan nicht machbar, nicht nötig, ohne Abfahrt, wird der Schalter ausgeschaltet, die Integration entladen oder
  Home Assistant neu gestartet, wird der *Erlauben*-Befehl gesendet, damit das Auto normal lädt;
- höchstens ein Befehl alle fünf Minuten, solange der Plan läuft; das Freigeben wird nie verzögert;
- antwortet ein Gerät langsamer als 15 s (z. B. ein Auto über die Cloud), läuft der Befehl weiter und gilt als gesendet; schlägt er
  wirklich fehl, wird das Pausieren nach fünf Minuten erneut versucht, das Freigeben nach einer Minute (ab 0.14.4);
- der Spitzenwächter arbeitet zusätzlich weiter und stoppt das Auto, wie immer, nie von sich aus.

**Grenzen:** Es wird nur der erste Fahrzeug-Eintrag benutzt; der Plan ist ein Vorschlag aus Gewohnheiten (Lastprognose)
und einer Prognose, keine Garantie; das Auto kann sich anders verhalten (es kann eine Ladung von selbst beenden); er
wurde **noch nicht an echter Hardware ausprobiert** – starte mit dem Schalter aus und vergleiche den Plan
mit dem, was du selbst tun würdest.

Sensor **Ladeplan** (Zustände: Aus, Kein Fahrzeug eingerichtet, Ladestand fehlt, Keine Abfahrtszeit, Nicht nötig,
Geplant, Ziel nicht erreichbar) mit den Attributen `windows`, `text`, `needed_kwh`, `planned_kwh`, `solar_kwh`,
`grid_kwh`, `shortfall_kwh`, `ready_at`, `latest_start`, `departure`, `soc`, `target_soc`, `solar_used`,
`paused_by_plan`, `hint`.

---

## 3d. Fertiges Dashboard

Der Dienst **Dashboard erstellen** (`viertelstunden_waechter.create_dashboard`) baut ein fertiges Dashboard mit den
Entitäten **deiner** Installation (egal wie das Gerät heißt, auf Deutsch oder Englisch) in drei Reitern im selben Design wie
Plugwhen: **Heute**, **Woche** und **Einstellungen**. Die Pfade bleiben `heute`, `statistik` und `waechter`, Links und ein
Startbildschirm der App funktionieren weiter. Grafiken statt Tabellen und Listen: Die Sensoren zeichnen sie (Attribute `chart`
und `chart_alt`, 400 px breit, keine Schrift unter 13 px, ein Status nie nur über die Farbe), die Karten zeigen sie nur an. Es
werden nur Standardkarten benutzt. Ist in den allgemeinen Einstellungen ein Auto-Planer gewählt, zeigt die Ladeplan-Karte dessen
Plan statt des eigenen (siehe *Wächter und Auto-Planer zusammen*); nach dem Wählen oder Entfernen eines Planers das Dashboard neu
erstellen.

**So nutzt du ihn** (nur Administratoren): Entwicklerwerkzeuge → Aktionen → *Dashboard erstellen* ausführen und die ganze
Antwort kopieren (oder das YAML aus der angezeigten Benachrichtigung). Dann Einstellungen → Dashboards → Dashboard hinzufügen, öffnen, drei
Punkte → Bearbeiten → drei Punkte → Roher Konfigurationseditor, einfügen, speichern. Der Dienst **schreibt nie in ein bestehendes
Dashboard**, er liefert nur das YAML. Alle Dienste der Integration (`create_dashboard`, `import_history`, `send_week_report`,
`export_csv`, `explain_today`) dürfen nur Administratoren aufrufen (oder Automationen und Skripte).

**Heute** (fürs Handy gemacht), von oben nach unten:

- **Was jetzt los ist**: eine Überschrift aus dem Status (zum Beispiel *Alles im Rahmen* oder *Der Wächter greift ein*), darunter
  Betriebsart und wirksame Grenze; der Status, der **Netzbezug jetzt** (mit eingetragenem Netzsensor) und die **Betriebsart** als
  schmale Kachel, um unterwegs zwischen *Aus*, *Nur beobachten* und *Aktiv* umzuschalten; dann **diese Viertelstunde**: die
  Prognose als große Zahl mit Balken, das Ziel als Dreieck, die Grenze gestrichelt und der Status in Worten mit seinem Zeichen.
- **Die Viertelstunden von heute**: Kacheln mit Spitze heute, Spitze im Monat und Eingriffen heute, darunter ein Balken je
  abgeschlossener Viertelstunde (rot mit ✕ über der Grenze). Kurz nach Mitternacht: *Noch keine fertige Viertelstunde heute*.
- **Die nächsten 24 Stunden** (nur mit eingeschalteter Lastprognose): das nächste Risikofenster und ein Balken je Stunde (voll =
  typisch, hell = höchster erwarteter Wert, rot mit ✕ über dem Ziel). Solange die Prognose lernt, sagt die Karte das.
- **Letzte Eingriffe** als Zeitstrahl (ein beobachteter mit gestrichelter Marke) und die Erklärung des Tages, wenn der
  KI-Erklärer an ist.
- **Geräte-Check** (klein, nur wenn der Sensor da ist): eine Zeile mit der Zahl der geprüften Geräte und einer Kapsel mit dem
  schlechtesten Ergebnis (*✓ Alles gut*, *⚠ 1 Warnung*, *ⓘ 2 Hinweise*), zuerst die Geräte mit Befund samt Satz, dann ein Chip je
  Gerät, das in Ordnung ist; Geräte, die noch lernen, nur als Zahl (*2 Geräte lernen noch*); bei einem Gerät ohne Check der Grund
  (zum Beispiel *Leistung zu unterschiedlich (wechselnde Geräte an dieser Steckdose)*, mit dem Tipp: ein Gerät je Steckdose gibt
  einen Check). Ohne *Anonyme Daten teilen* steht eine ruhige Zeile da, die zeigt, wie du es einschaltest. Die lange Karte mit
  allen Geräten bleibt im Reiter **Einstellungen**.

**Woche**: die höchste Viertelstunde je Tag der letzten 6 Wochen (rot mit ✕ über der wirksamen Grenze; Werte aus dem
Verlaufsimport sind Stundenmittel, also eine Untergrenze), die typische Woche als zwei Wärmebilder (*Typisch* und *Höchste
Werte*, nur mit Lastprognose), die Spitze je Monat (gestrichelter Umriss = Schätzung ohne Wächter) mit Kosten und Ersparnis, wenn
die Kostenberechnung an ist, und der letzte Wochenbericht als Kacheln mit seinem Text darunter.

**Einstellungen**: alle Einstellungen und Zusatzfunktionen als Kacheln über die ganze Breite (Betriebsart, Strategie, Grenze,
Sicherheitsabstand, Preise …) mit der wirksamen Grenze und ihrem Grund, Prognose und Wetterkorrektur, der Ladeplan, die Quellen
(mit evcc), der Geräte-Check (mit dem Grund für jedes *kein Check*) und die Rückmeldung.

Eine Grafik ohne Daten fehlt, oder die Karte sagt, dass sie noch lernt; bei einer frischen Installation ist das normal. Die
Viertelstunden kommen aus dem Attribut `today_quarters` des Sensors *Letzte Viertelstunde*. Werden die Bilder nicht angezeigt, das
Dashboard neu laden (in der App den Frontend-Cache leeren).

**Farbschema der Grafiken** (Allgemeine Einstellungen, Konfigurieren): Die Grafiken sind Bilder und folgen dem Thema von Home
Assistant nicht. *Mittel* (Standard, wie bisher) ist auf hell und dunkel lesbar; *Dunkles Thema* zeichnet helle Schrift (Titel
und Zahlen fast weiß, Beschriftungen hellgrau), *Helles Thema* dunkle Schrift, jeweils mit einem Kontrast von mindestens 4,5:1.
Die Statusfarben bleiben gleich. Die Sensoren zeichnen sofort neu; für die Grafik der Quellen auf *Einstellungen* das Dashboard
neu erstellen.

### Berater (Spitzen-Berater, Stufe 1)

Ganz oben auf dem Reiter **Woche** steht der Berater. Er liest nur, was der Wächter ohnehin speichert (Tagesspitzen, Protokoll,
Eingriffe, Viertelstunden), und **ändert nie selbst eine Einstellung**; in die Regelung greift er nicht ein. Jeder Rat endet mit
*Vorschlag: trage es selbst ein* und nennt die Einstellung (zum Beispiel *Vorausschauend drosseln* oder die Reihenfolge der Geräte
in den Einstellungen des Wächters). Eine Priorität ist immer nur ein Vorschlag.

**So liest du ihn:**

- **Ratschläge** als Kacheln: ➜ *Vorschlag* (etwas, das du einstellen kannst) oder ⓘ *Befund* (zur Information), mit Wert, Grund
  und Zahl der Tage. Gibt es noch keinen Rat, sagt die Karte, warum (welche Daten noch fehlen).
- **Spitzen-Uhr**: ein 24-Stunden-Kreis (0 Uhr oben), der Ring farbig nach Tageszeit: *Nacht* 22–6, *Morgen* 6–12, *Tag* 12–18,
  *Abend* 18–22. Jeder Kreis ist einer deiner höchsten Tage, die Richtung zeigt die Uhrzeit der Spitze; je höher die Spitze, desto
  röter, größer und weiter außen. Das häufigste 6-Stunden-Fenster ist ein Bogen in der Akzentfarbe, die Mitte nennt es mit der
  Zahl der Tage darin. Liegen 60 % oder mehr darin (klare Häufung), ist der Bogen kräftig, seine Tage haben einen dicken Rand und
  die Zeile darunter beginnt mit ➜. Ist es weniger, bleibt der Bogen blass und die Uhr sagt „Am häufigsten zwischen …, noch keine
  klare Häufung“, als Befund ohne Rat.
- **Grenze testen**: mit dem Regler *Grenze testen (Berater)* eine Probe-Grenze wählen. Die Grafik zeigt die Tagesspitzen der
  letzten 56 Tage (✕ = über der Probe-Grenze), die Probe-Grenze als durchgezogene und deine echte Grenze als gestrichelte Linie,
  dazu den Leistungspreis. Gerechnet wird **mit deinen bisherigen Spitzen, ohne die Wirkung des Wächters neu zu rechnen**. Die
  echte Grenze bleibt, wie sie ist; der Regler wird nach einem Neustart wieder auf die echte Grenze gestellt.
- **Dein Tag im Detail**: mit *Tag wählen (Berater)* einen deiner höchsten Tage der letzten 90 Tage auswählen; die Karte zeigt
  dessen Viertelstunden, Eingriffe und Protokollzeilen. Fehlt etwas (das Protokoll hält nur die letzten 200 Zeilen), steht das dabei.
- **Flotten-Vergleich**: siehe unten.

**Mindestdaten** (darunter gibt es keinen Rat, sondern „lernt noch“): Zeitmuster ab **14 Tagen** mit Uhrzeit der Tagesspitze
(aus dem Verlaufs-Import übernommene Tage haben keine Uhrzeit und zählen dafür nicht), Grenze testen ab **28 Tagen** mit
Tagesspitzen, eine Eingriffs-Auswertung ab **5 Eingriffen**, eine mittlere Menge ab **3 Mengenangaben**.

**Was „geschätzt“ heißt:** Die Menge eines Eingriffs steht nur im Protokolltext. Wo sie in W oder kW steht, wird sie übernommen;
wurde ein Ladestrom in Ampere gesenkt, rechnet der Berater Ampere × Phasen × Spannung und schreibt *geschätzt* dazu. Eingriffe im
Modus *Nur beobachten* werden getrennt von echten gezählt.

**Datenschutz:** Der Berater rechnet ausschließlich in deinem Home Assistant; er sendet nichts. Den **Flotten-Vergleich** gibt es
nur, wenn du *Anonyme Daten teilen* eingeschaltet hast (Reiter *Einstellungen* → Karte *Rückmeldung und Daten teilen* oder *Geräte-Check* →
Schalter *Anonyme Daten teilen*, oder im letzten Schritt der Einrichtung). Bis genug Daten da sind, steht dort „Vergleich folgt,
sobald genug Daten da sind“. Ohne Teilen zeigt die Karte stattdessen, wie man es einschaltet; die Ratschläge bleiben so oder so.

Der **Wochenbericht** bekommt eine Zeile mit dem wichtigsten Rat, und auf **Heute** sagt eine Zeile, wie viele Ratschläge es gibt.
Nach dem Update Home Assistant neu starten und das **Dashboard neu erstellen**, sonst fehlen die Karten.

---

## 3e. Rückmeldung, Vorwarnung und Wochenbericht

### Rückmeldung nach dem Befehl (immer an)

Ein „erledigt“ nach einem Dienstaufruf beweist nichts: Eine Cloud-Wallbox nimmt den Befehl an und ignoriert ihn, ein Stecker
ist offline. Der Wächter liest deshalb etwa **60 Sekunden nach jedem echten Eingriff** zurück, ob er angekommen ist:

| Gerät | Was zu sehen sein muss |
|---|---|
| Wallbox | der Strom-Wert steht höchstens beim neuen Wert, und nach der Phasenpause liegt die Ladeleistung nicht deutlich über dem, was der neue Strom erlaubt |
| Schaltbares Gerät | der Schalter ist aus |
| Drossel | die Zahl hat den neuen Wert |
| Batterie / Einstellung | der Freigabewert steht (es gibt nichts mehr freizugeben) |

Fehlt die Wirkung, wird der Befehl **einmal wiederholt**. Fehlt sie wieder, schreibt der Wächter es ins Protokoll, sendet eine
Meldung je Gerät (höchstens alle 30 Minuten) und lässt dieses Gerät **10 Minuten aus**: Der nächste Hebel der Reihenfolge kommt
dran, statt auf ein Gerät zu warten, das nicht reagiert. Reagiert es später wieder, wird es wieder benutzt. Das Zurückgeben wird
nicht geprüft: Klappt es nicht, bleibt das Gerät begrenzt und der Wächter versucht es erneut. Im Beobachtungsmodus wird nichts
geprüft (es wird ja nichts gesendet). Die Zahl steht im Attribut `unconfirmed` und im Wochenbericht; im Protokoll heißt es
„keine Reaktion … Befehl wird wiederholt“ und „Befehl nicht umgesetzt“.

### Vorwarnung (Schalter, Standard aus)

Schalter **Vorwarnung vor einem Eingriff**: Eine Meldung je Viertelstunde, wenn die Prognose der laufenden Viertelstunde 90 %
der Grenze erreicht und der Wächter noch nicht eingegriffen hat (ein Eingriff sendet eine eigene Meldung). Gut im Beobachtungsmodus,
um zu sehen, wie oft eine Viertelstunde knapp wird. Braucht Benachrichtigungsdienste in den allgemeinen Einstellungen.

### Wochenbericht (Schalter, Standard an)

Montags ab 07:00 sendet der Wächter einen kurzen Bericht über die letzte volle Woche (Montag bis Sonntag): höchste Viertelstunde
mit Tag und Uhrzeit, Tage über der Grenze, Eingriffe (echt, beobachtet, nicht umgesetzt), Spitze des Monats und – wenn Preise
eingetragen sind – Kosten und geschätzte Ersparnis. Ohne Messwerte der Woche (neue Installation) wird nichts gesendet.
Der letzte Bericht steht im Sensor **Wochenbericht** (Zustand = Woche, Attribut `text`) und am Ende des Reiters *Woche*.
Der Dienst **Wochenbericht senden** (`viertelstunden_waechter.send_week_report`, Felder `current_week`, `push`) erzeugt ihn auf
Wunsch, zum Beispiel zum Ansehen:

```yaml
action: viertelstunden_waechter.send_week_report
data:
  current_week: true   # die laufende Woche bisher statt der letzten vollen Woche
  push: false          # nur den Sensor füllen, keine Meldung senden
```

---

## 4. Allgemeine Einstellungen

| Einstellung | Wozu |
|---|---|
| **Nur nötig, solange** | Der Wächter greift nur ein, solange diese Entität an ist. Leer lassen = immer wachsam (empfohlen). |
| **„Aktiv“ sperren, solange** | Läuft noch ein alter Wächter oder eine Automation, die dieselben Geräte steuert: „Aktiv“ wird verweigert. |
| **Benachrichtigungsdienste** | z. B. `notify.mobile_app_handy` – Meldung, wenn die Grenze trotz aller Hebel nicht zu halten ist |
| **Betriebsart nach Neustart** | Wiederherstellen / Beobachten / Aktiv / Aus |
| **Farbschema der Grafiken** | Mittel (Standard) / Dunkles Thema (helle Schrift) / Helles Thema (dunkle Schrift) – siehe *Fertiges Dashboard* |
| **Netzspannung** | Spannung einer Phase, Standard 230 V (Europa); damit werden Ampere in Kilowatt umgerechnet |

Sofort änderbar (Gerät des Wächters oder Dashboard): **Betriebsart**, **Strategie**, **Grenze**,
**Sicherheitsabstand**.

### Strategie

- **Strenge Reihenfolge:** wie eine feste Liste – erst Priorität 1 bis zum Ende, dann 2, …
- **Geringster Komfortverlust:** die günstigste Kombination (Summe der Prioritäten), die reicht.
  Beispiel: 0,7 kW zu viel, Pool hat Priorität 1, Wallbox 3 → nur der Pool geht aus, das Auto lädt weiter.

---

## 5. Was ist eingestellt? – Übersicht

- Die **Integrationsseite** listet alle Geräte (ändern und löschen dort); das Zahnrad enthält die allgemeinen
  Einstellungen.
- ⋮ → **Diagnose herunterladen**: Konfiguration, aktuelle Werte, Eingriffe, Protokoll.
- Dashboard-Karte (Markdown):

```
{% set c = state_attr('sensor.viertelstunden_wachter_status', 'configuration') %}
{% macro n(e) %}{% set s = states[e] if e else none %}{{ s.name if s else (e or '–') }}{% endmacro %}
{% if c %}**Messung:** {{ n(c.get('grid_power')) }} · {{ n(c.get('grid_energy')) }}

| Prio | Gerät | Steuert |
|---:|---|---|
{% for d in c.get('devices', []) %}| {{ d.get('priority') }} | {{ d.get('name') }} | {{ n(d.get('current_entity') or d.get('switch_entity') or d.get('on_script')) }} |
{% endfor %}{% endif %}
```

Dashboards rendern Vorlagen streng: fehlende Felder mit `.get('…')` abfragen, nicht mit `d.feld`.

Protokoll des Tages: Attribut `today` des Status-Sensors. Spitzen der letzten 31 Tage: Attribut `days` von
„Spitze heute“.

---

## 6. Vom Beobachten zum Eingreifen

1. Ein paar Abende **„Nur beobachten“**, an denen wirklich viel läuft (Auto lädt aus dem Netz, gekocht wird).
   Im Protokoll stehen die Entscheidungen mit „(beobachtet)“.
2. Passt das, den alten Wächter bzw. die alte Automation ausschalten.
3. Betriebsart **„Aktiv“**, einen Abend zusehen.
4. Zurück jederzeit: **„Nur beobachten“** oder **„Aus“** – alles, was der Wächter verändert hat, wird sofort
   zurückgegeben.

Für ein paar Stunden ohne Wächter (Party, Gäste, die laden) wähle **„Pause“** (1 bis 24 Stunden), statt die Betriebsart zu ändern: Er gibt sofort
alles zurück und arbeitet nach Ablauf von selbst wie vorher weiter. Ist Plugwhen ab Version 0.11 installiert, pausiert es mit und umgekehrt (Schalter *Pause mit
Plugwhen koppeln*, standardmäßig an); falls evcc eingerichtet ist, auch für die evcc-Ladepunkte. Nach dem Update das Dashboard neu erstellen.

Hinweis: Im Beobachtungsmodus sieht der Wächter den Netzbezug, *nachdem* ein anderer Regler schon eingegriffen
hat. Er braucht dann oft weniger zu tun – wichtig sind Abweichungen in Reihenfolge und Zeitpunkt.

### Umstiegshinweis auf dem Dashboard (ab 0.16.2)

Nur in der Betriebsart **„Nur beobachten“** zählt der Wächter in deinem Home Assistant mit, in wie vielen Viertelstunden er
eingegriffen hätte (Status „Würde jetzt eingreifen“ wegen eines Geräts, das nicht auf *Nur beobachten* steht, jede Viertelstunde
einmal) und um wie viel die Prognose die Grenze dabei höchstens überschritten hat (je Tag diese zwei Zahlen, 30 Tage lang). Für die
Klassen von *Anonyme Daten teilen* merkt er außerdem lokal je Tag, in wie vielen Viertelstunden er im Modus *Aktiv* wirklich
eingegriffen hat und in wie vielen der Bezug über der wirksamen Grenze lag, wie sie zu Beginn der Viertelstunde galt (beides 7 Tage
lang, „über der Grenze“ auch beim Beobachten), ob er schon einmal auf *Aktiv* lief und ob die Karte schon gezeigt wurde. Gesendet
wird davon nur die Liste der groben Klassen und nur mit *Anonyme Daten teilen* (siehe *Anonyme Nutzungsstatistik*). Daraus zeigt
der Reiter *Heute* direkt unter *Was jetzt los ist* eine Karte:

- **Mindestens ein Gerät eingerichtet:** „Der Wächter hätte in den letzten 7 Tagen in N Viertelstunden eingegriffen (größte
  Überschreitung X kW). Zum Eingreifen die Betriebsart auf *Aktiv* stellen.“ Erst ab 3 Tagen Beobachtung und mindestens einer
  solchen Viertelstunde, sonst keine Karte.
- **Kein Gerät eingerichtet:** „Noch kein Gerät angelegt: Der Wächter kann so nichts steuern.“ mit dem Weg zur Integrationsseite
  (*Wallbox hinzufügen*, *Schaltbares Gerät hinzufügen* …). Ein Auto für den Ladeplan zählt nicht als Gerät. Stehen alle Geräte
  auf *Nur beobachten*, sagt die Karte das und bittet, bei einem Gerät *Nur beobachten* auszuschalten. Ist ein Auto-Planer (z. B.
  Plugwhen) gewählt, kommt der Satz dazu, zuerst die Geräteliste zu prüfen, weil die Wallbox vielleicht schon eingerichtet ist.

Der Wächter stellt **nie selbst** auf *Aktiv* um, es gibt keine Benachrichtigung und keine Reparatur-Meldung. Mit dem Schalter
**„Hinweis ausblenden“** auf der Karte verschwindet sie; zurückholen über *Einstellungen → Geräte & Dienste → Viertelstunden-Wächter →
Gerät → Konfiguration → Umstiegshinweis ausblenden*. Im Modus *Aktiv* oder *Aus* gibt es keine Karte, und die Viertelstunden
„hätte eingegriffen“ werden nicht gezählt. Ein Gerät mit *Nur beobachten* zählt in keinem Modus als Eingriff. Die Karte gibt es erst nach dem Neuerstellen des
Dashboards; der Sensor *Umstiegshinweis* zeigt den Stand auch ohne (`none`, `suggest_active`, `no_device`).

---

## 7. Sicherheit

- Messwerte fehlen 90 s, Wächter aus, Neustart von Home Assistant, Integration entladen → alles wird
  freigegeben.
- Höchste Auszeit je Gerät wird immer eingehalten.
- Unplausible Zählersprünge (nach einem Ausfall) werden verworfen.
- Jeder echte Eingriff wird nach etwa 60 s zurückgelesen: einmal wiederholt, dann gemeldet und das Gerät 10 min ausgelassen (siehe 3e).
- Entscheidungen nach Mittelwerten (Herd und Wasserkocher takten): Abschalten nach dem 1-Minuten-Mittel,
  Zurückgeben erst, wenn 2 Minuten lang genug Luft war.
- Der Wächter ersetzt **nicht** die Absicherung im Verteiler und kein vorgeschriebenes Lastmanagement.

---

## 7a. Geplant (noch nicht gebaut)

Erledigt in 0.13: Haus und Auto getrennt, Akku-Reserve, CSV-Export, KI-Erklärer, englische Texte, die Handy-Ansicht *Heute*. Die Reihenfolge ist ein Vorschlag, kein Versprechen.

1. **Veröffentlichung:** Der Installationstest auf einem frischen Home Assistant 2026.10.3 (Docker, `tests/install`) ist am 25.10.2026
   bestanden (Einrichtung von Grund auf, Geräte, Beobachten und Aktiv, Rückgabe, Dienste, Neustart) und **hassfest besteht**. Offen sind die
   HACS-Prüfung (braucht ein öffentliches Repository), Themen (Topics) im Repository, eine erste Version (Release) und Berichte von
   anderen Installationen.
2. **Tests mit echter Hardware** für *Leistung drosseln*, *Einstellungen ändern* (Wärmepumpen) und die Batterie-Freigabe anderer Hersteller;
   bis dahin nur im Simulator getestet. Testberichte sind willkommen (Vorlage *Gerätetestbericht*).
3. **Ladeplan näher an den Risikofenstern** und ein *Tagesplan* aus Solarprognose, Abfahrtszeiten und dem gelernten Lastmuster.
4. **Eine klügere Hausprognose:** Wetter, Außentemperatur und Solarprognose als zusätzliche Eingänge des gelernten Lastmodells
   (eine kältere Woche hebt die Heizlast, ein sonniger Tag senkt den Netzbezug). Das gelernte Muster aus Wochentag und Viertelstunde
   bleibt die Grundlage, das Wetter korrigiert es nur; ohne Wetter-Entität ändert sich nichts.
5. **Anbindungen (optional, nur auf Wunsch):** Den CSV-Export gibt es seit 0.13; wo eine Plattform eine dokumentierte Schnittstelle
   anbietet, könnte ein Connector die Daten dorthin senden (z. B. Plattformen für Energiegemeinschaften). Ein
   Connector hängt ganz von der Schnittstelle der anderen Plattform ab und ist ein eigener, optionaler Teil: Es verlässt nichts die
   Installation, solange der Nutzer es nicht einrichtet.
6. **Dynamische Tarife:** Laden nach Day-Ahead-Preis als weiterer Eingang des Plans (nur sinnvoll mit einem solchen Tarif).

### KI-Funktionen (Erklärer seit 0.13 gebaut, die anderen geplant)

Optional, **Standard aus und nach einem Neustart aus**, mit Tageskostengrenze. Die KI wird über die *KI-Aufgabe* (`ai_task`) von Home Assistant
benutzt: Jeder Nutzer wählt sein Modell (Cloud oder lokal), es ist kein Schlüssel eingebaut. **Die Regel: Die KI erklärt, berät und plant –
was jetzt geschaltet wird, entscheiden immer die festen Regeln** (alle 20 Sekunden, auch ohne Internet), und jeder KI-Vorschlag wird vor
der Verwendung gegen harte Grenzen geprüft.

| Funktion | Was sie macht | Risiko |
|---|---|---|
| **Erklärer** (gebaut, 0.13) | macht aus den Eingriffen des Tages einen kurzen Text, auf Wunsch als Meldung („Pool 12 min pausiert, damit das Auto bis 7 Uhr voll wird“) | keines, nur lesen |
| **Wochenrückblick mit Vorschlägen** | „Dreimal knapp, immer sonntags 18 Uhr mit Backrohr und Auto. Vorschlag: Ladestart auf 20 Uhr.“ Ohne Bestätigung ändert sich nichts | gering |
| **Einrichtung im Gespräch** | ein Satz wie „Pool ist mir egal, die Kühltruhe darf höchstens 30 min aus sein“ wird zum Vorschlag für Geräte, Prioritäten und höchste Auszeit, den der Nutzer bestätigt | gering |
| **Frage an den Wächter** | „Warum war gestern Abend die Wallbox gedrosselt?“ per Assist, Chat oder MCP-Server von Home Assistant | keines |
| **Tagesplan** | aus Solarprognose, Wetter, Terminen und gelerntem Lastmuster ein Vorschlag (z. B. Auto 11–15 Uhr laden, Akku-Reserve 30 %), vor der Verwendung von den Regeln geprüft | mittel, deshalb nur als Vorschlag |

Das Lernen der Lastmuster (Herd taktet, Backrohr am Sonntag) braucht schon heute kein Sprachmodell: Der Wächter macht es lokal mit einfacher
Statistik (siehe Lastprognose).

---

## Anonyme Nutzungsstatistik (freiwillig) und Rückmeldung

**Nutzungsstatistik, aus, solange du sie nicht einschaltest.** Der letzte Schritt der Einrichtung fragt danach; danach der
Schalter *Anonyme Daten teilen* am Gerät der Integration. Solange er an ist, geht einmal pro Woche an
`aiwhatelse.eu`:

| Gesendet | Nie gesendet |
|---|---|
| eine zufällige Kennung, die jeden Monat wechselt (nicht auf dich zurückführbar) | Namen, Entitäts-IDs, Adressen, Standort |
| Version der Integration und von Home Assistant, Land und Sprache von Home Assistant | genaue Messwerte, Verbrauch, Spitzen, Fahrten |
| grob, wie lange der Wächter schon läuft (0–1, 1–3, 3–6, mehr als 6 Monate) | |
| ab 0.15 mit dem neuen Text: die Spitze des letzten Monats mit und ohne Wächter und die Eingriffe der letzten 30 Tage, nur als grobe Klassen (z. B. „8-11“ kW, „6-20“) | |
| ab 0.16.2, ebenfalls nur mit dem Text ab 0.15, nur als grobe Klassen (`einrichtung.nutzung`): wie viele Tage beobachtet (`0`, `1-3`, `4-14`, `>14`), in wie vielen Viertelstunden der letzten 7 Tage der Wächter eingegriffen hätte, wirklich eingegriffen hat und der Bezug über der wirksamen Grenze zu Beginn der Viertelstunde lag (je `0`, `1-5`, `6-20`, `>20`), ob er schon einmal auf *Aktiv* lief (ja/nein) und ob der Umstiegshinweis nie, gezeigt oder ausgeblendet war | Zeiten, Uhrzeiten, Daten, Leistungs- und Verbrauchswerte, die genauen Zahlen |
| ab 0.16.2, ebenfalls nur mit dem Text ab 0.15 (`einrichtung.wallbox_dienst`): bei einer *Wallbox mit Dienst-Steuerung* nur, wie viele als *KEBA* und wie viele als *Andere* ausgewählt sind (für Fehlersuche und Statistik) | die Namen der Dienste und alles, was du dort einträgst |
| welche Gerätearten eingerichtet sind und wie viele (z. B. 1 Wallbox, 2 Schalter) | Kennwörter, Token, Adresse von evcc |
| aus welchen Integrationen ihre Entitäten kommen (z. B. `shelly`, `fronius`) | |
| welche Funktionen genutzt werden (z. B. evcc, Solarprognose, Betriebsart) | |

Es wird keine IP-Adresse gespeichert. Beim Ausschalten wird das Löschen der Daten jeder noch gemerkten Kennung angefordert (dieser
und voriger Monat); der Dienst löscht sie ohnehin nach 60 Tagen. Die feste Kennung früherer Versionen wird nach dem Update einmal
gelöscht. Wozu: um zu sehen, welche Wallboxen, Zähler und Autos verwendet werden, damit diese zuerst getestet werden;
veröffentlichte Zusammenfassungen und Zusammenfassungen, die an Forschung oder Partner weitergegeben werden, immer aus mindestens
10 Installationen, nie einzelne Haushalte.

### Geräte-Check (ab 0.15, nur mit *Anonyme Daten teilen*)

Einmal am Tag fragt der Wächter unseren Dienst, ob die angebundenen Geräte noch wie gewohnt arbeiten. Der Wächter **misst nur**,
beurteilt wird auf dem Dienst. So können die Schwellen besser werden, ohne dass du etwas aktualisieren musst. Geschaltet wird
dabei nichts, der Check sagt nur etwas.

| Gerät | Was geprüft wird | Was dafür gebraucht wird |
|---|---|---|
| Wallbox | Leistung beim Laden im Vergleich zu eingestelltem Strom × Phasen × 230 V: Leistungsabfall, fehlende Phase, langsamer Rückgang | Leistungssensor; gemessen wird nur, wenn die Vorgabe 10 min gleich war, weder Wächter noch evcc gedrosselt haben, das Auto unter 85 % war und es nicht unter 0 °C hatte |
| Hausakku | nutzbare Kapazität aus vollen Hüben (mindestens 40 Prozentpunkte) | Ladestand und das neue Feld *Leistung des Akkus* |
| Schalter, Pumpen, Heizstab | „braucht mehr als sonst“, „zieht nichts, obwohl an“ | Leistungssensor; nur bei gleichmäßigen Geräten (ein Stecker mit wechselnden Geräten bekommt „kein Check“) |
| Wärmepumpe | Tagesenergie gegen die Außentemperatur | Feld *Art des Geräts* = Wärmepumpe, eine Außentemperatur (Wetter) |
| Boiler | Tagesenergie gegen das eigene Mittel | Feld *Art des Geräts* = Boiler/Heizstab |

Am Anfang lernt der Check (die Karte zeigt z. B. „lernt noch, 3 von 10“). Zu sehen ist das Ergebnis am Sensor *Geräte-Check*,
kompakt auf dem Reiter *Heute* und ausführlich auf der Karte *Geräte-Check* im Reiter *Einstellungen*. Hat ein Gerät „kein Check“,
steht der Grund dabei: Schwankt die Leistung der Läufe zu stark (wechselnde Geräte an einer Steckdose, etwa Wasserkocher und
Toaster), lässt sich kein Normalwert bilden; ein Gerät je Steckdose gibt einen Check. Eine Warnung erscheint einmal unter **Reparaturen** und, wenn *Meldung bei
Eingriff* an ist, als Meldung.

**Was gesendet wird:** je Gerät Art, Hersteller und Modell (aus der Geräteliste von Home Assistant) und gerundete Messwerte der
höchstens letzten 120 Tage. Statt eines Datums steht nur „vor so vielen Tagen“. Keine Namen, keine Entitäts-IDs, keine Kennung der
Installation; die Gerätenummern gelten nur in dieser einen Anfrage. Der Dienst speichert die Anfrage nicht, er behält nur anonyme
Werte abgeschlossener Tage ohne Datum. Ab 0.15.1, mit Zustimmung zum Datenkatalog: in der ersten Prüfung danach einmal je Gerät
`neu: true` (Gerätezähler); der Dienst zählt damit nur die Geräte je Art, Hersteller und Modell.

**Wer schon vor 0.15 geteilt hat**, findet unter Reparaturen einmal den Eintrag *Geräte-Check: einmal bestätigen*. Der Schalter
dort steht auf „weiter teilen“; *Senden* startet den Check. Bis dahin läuft die Wochenstatistik wie bisher und der Geräte-Check
sendet nichts.

**Rückmeldung.** In das Textfeld *Rückmeldung* am Gerät der Integration schreiben und *Rückmeldung senden* drücken, oder die
Aktion `send_feedback` (längere Texte, optional eine Kontaktadresse, mit oder ohne die Übersicht der Einrichtung oben). Sie geht
an den Autor, sonst wird nichts gesendet.

**Fehlerbericht (ab 0.15).** Greift der Wächter falsch oder gar nicht ein, *Fehlerbericht senden* drücken (ein Text im Feld
*Rückmeldung* geht mit, ist aber nicht nötig). Er enthält Betriebsart, Grenze, die Werte der laufenden Viertelstunde, je Gerät die
Art, ob gerade eingegriffen wird, je Einstellung Integration, Modell, Firmware und aktuellen Wert, wie schnell und verlässlich die
Befehle ankamen, ob die Sensoren Werte liefern, die letzten Einträge des Protokolls (nur als Abstand, z. B. „vor 2.0 h“) und die
letzten Warnungen. Namen, Entitäts-IDs, Adressen und Kennungen sind entfernt. Danach zeigt eine Benachrichtigung genau, was gesendet
wurde. Unabhängig von *Anonyme Daten teilen*; nur die Auswahl *Welche Wallbox?* (KEBA/Andere, ab 0.16.2) geht wie in der
Wochenstatistik nur mit *Anonyme Daten teilen* und dem Text ab 0.15 mit.

## 8. Häufige Fragen

Mehr Fragen, die Nutzer wirklich gestellt haben: [HAEUFIGE_FRAGEN.md](HAEUFIGE_FRAGEN.md).

**Nur das Auto?** Nein – überwacht wird der gesamte Netzbezug. Eingreifen kann er bei allen eingetragenen
Geräten.

**Was, wenn alle Hebel nicht reichen?** Gegen Ende der Viertelstunde eine Benachrichtigung (falls eingetragen).
Die Viertelstunde liegt dann über der Grenze.

**Zwei Regler an einer Wallbox** (z. B. zusätzlich evcc)? Steuert evcc die Wallbox, trag sie im Wächter als **evcc-Ladepunkt** ein,
nicht zusätzlich über ihre eigene Integration. Der Wächter setzt dann nur die Obergrenze in evcc, evcc regelt darunter.

**Braucht der Wächter Internet oder KI?** Nein. Die Regelung läuft lokal. Nur der Schalter *Nachrichten* (ab 0.16.2, standardmäßig
an) holt höchstens alle 12 Stunden kurze Texte von www.aiwhatelse.eu und zeigt die passenden auf *Heute*; mitgeschickt wird nur der
Produktname „waechter“. Aus: nichts wird geholt. Mehr in den [Häufigen Fragen](HAEUFIGE_FRAGEN.md).
