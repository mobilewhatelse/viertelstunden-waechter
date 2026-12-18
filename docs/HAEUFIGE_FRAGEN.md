# Häufige Fragen (technisch)

Fragen, die Nutzer wirklich gestellt haben, mit kurzer Antwort. Mehr steht in der [Anleitung](ANLEITUNG.md).
*English: [FAQ.md](FAQ.md)*

## Einrichten

**Brauche ich eine PV-Anlage?**
Nein. Der Wächter braucht nur den Netzbezug. PV nutzt nur der Ladeplan, und dort ist sie optional.

**Welche Sensoren brauche ich?**
1. **Leistung Netzbezug** (Pflicht): in W oder kW, mit neuem Wert alle paar Sekunden. Ein Sensor, der beim Einspeisen negativ
   wird, geht auch.
2. **Zählerstand Netzbezug** (empfohlen): in Wh oder kWh, zählt nur den Bezug und steigt dauernd. Damit stimmt die
   Viertelstunde auch nach einem Neustart.

**Ich habe keinen eigenen Zähler, nur den Smart Meter des Netzbetreibers.**
Zwei Wege, siehe [Anleitung, Abschnitt 1](ANLEITUNG.md#ohne-pv-und-ohne-wechselrichter-zähler):
- Ein Messgerät im Verteiler, zum Beispiel ein Shelly mit Stromwandlern. Das ist der einfachste Start.
- Die Kundenschnittstelle des Smart Meters mit einem Lesekopf. Den Schlüssel dafür gibt der Netzbetreiber auf Anfrage heraus.

Das Webportal des Netzbetreibers reicht nicht: Die Werte kommen erst am nächsten Tag.

**Reichen Werte alle 15 Minuten oder stündlich?**
Nein, zum Regeln nicht. Der Wächter muss die *laufende* Viertelstunde sehen. Ein Wert, der älter als 2 Minuten ist, gilt als fehlend:
Der Wächter greift dann nicht ein und zeigt *keine Daten*. Spitzen und Kosten zeigt er trotzdem im Nachhinein.

**Mein Template-Sensor (z. B. aus einem Shelly 3EM Pro) fehlt in der Auswahl.**
Seit 0.13.3 lässt sich jeder Sensor wählen. Geprüft wird die **Einheit** (W/kW bzw. Wh/kWh), nicht die Geräteklasse.

**Wie richte ich einen Akku mit einstellbarem Mindest-Ladestand ein (ab 0.15)?**
Gilt für jeden Akku, bei dem sich in Home Assistant eine Untergrenze in Prozent einstellen lässt (Mindest-SOC, Entladegrenze,
Reserve). Beispiel mit einem Victron: Normal steht der Mindest-SOC auf 30 %, zum Abfangen einer Spitze soll der Akku bis 15 %
liefern. Beim Gerät *Batterie*:

| Feld | Eintrag |
|---|---|
| Ladestand | der SOC-Sensor des Akkus |
| Einstellung, die die Batterie freigibt / Wert | die Einstellung *ESS Minimum SOC* / `15` |
| Vorherige Werte wiederherstellen | an |
| Mindest-Ladestand folgt dem Ladestand zurück | an: Nach der Spitze geht das Minimum nicht auf einmal auf 30 %, sondern folgt dem Ladestand in den Schritten der Einstellung (beim Victron 5 %: 20, 25, 30), sonst lädt der Victron sofort aus dem Netz |
| Schrittweite Mindest-Ladestand | optional, z. B. `1`: dann 20, 21, 22 …, wenn dein Akku jedes ganze Prozent annimmt (einmal von Hand ausprobieren) |
| Nachladen ab | optional, z. B. 22:00: Hat die PV die 30 % bis dahin nicht geschafft, lädt der Akku aus dem Netz nach |
| Einstellung beim Nachladen / Wert | optional, z. B. *ESS maximaler Ladestrom* / `40`: damit langsam geladen wird, danach kommt der alte Wert zurück |
| Einstellung, die die Ladung hält / Wert | optional für die Akku-Reserve vor einer Spitze: *ESS Minimum SOC* / `soc` (bleibt beim aktuellen Ladestand) |

Eigene Automationen fürs Peak-Shaving (Min-SOC bei einer Spitze senken, danach zurückstellen, abends nachladen) braucht es
dann nicht mehr: **deaktivieren** (nicht löschen), sonst stellen zwei an denselben Werten. Die Betriebsart des Wächters muss *Aktiv*
sein, und beim Akku darf *Nur beobachten* nicht an sein. Beim ersten Mal im Protokoll nachsehen, ob alles wie erwartet läuft.

Mehr in der [Anleitung](ANLEITUNG.md), Abschnitt *Akku-Reserve vor einer Spitze*.

**Fronius: Bei einer Spitze die Entladegrenze (Mindest-Reserve) senken, danach zurück und abends nachladen?** (ab 0.16.2 beschrieben)
Das geht ohne eigenes Skript mit dem Gerät **Batterie** (nicht *Einstellung ändern*: Das kennt weder Ladestand noch das schrittweise
Zurück). Beispiel: normal 20 %, bei einer Spitze bis 10 %.

| Feld | Eintrag |
|---|---|
| Ladestand | der SOC-Sensor des Akkus |
| Mindest-Ladestand | z. B. `12`: darunter gibt der Wächter den Akku nicht frei |
| Einstellung, die die Batterie freigibt / Wert | die Einstellung *Mindest-Reserve* (Minimum reserve) / `10` |
| Erwartete Entlastung | deutlich unter *Grenze − Abstand*, so viel, wie der Akku sicher liefert |
| Höchste Dauer | 15 bis 30 min |
| Vorherige Werte wiederherstellen | an |
| Mindest-Ladestand folgt dem Ladestand zurück | an: Sonst springt die Reserve auf 20 %, und der Wechselrichter lädt gleich aus dem Netz; diese Ladung zählt als Last in derselben Viertelstunde |
| Nachladen ab / Einstellung beim Nachladen | optional, z. B. 22:00 und eine Ladeleistungs-Einstellung, wenn vorhanden |

Ob der Fronius unter der Reserve aus dem Netz lädt, entscheidet der Wechselrichter (Einstellung *Laden aus dem Netz erlaubt*).
Ungetestet an einer echten Anlage: Bitte zuerst mit *Nur beobachten* ansehen und Rückmeldung geben. Fronius über Modbus ist manchmal
kurz nicht erreichbar; ab 0.16.2 holt der Wächter ein misslungenes Zurückstellen nach (siehe *Was passiert, wenn das Zurückstellen
scheitert?*).

## Im Betrieb

**Betriebsart *Aktiv*, das Protokoll sagt „würde drosseln“, aber es passiert nichts.**
Jedes Gerät hat zusätzlich einen eigenen Schalter *Nur beobachten*. Ist er an, greift der Wächter bei diesem Gerät nie ein.
Seit 0.14.2 erscheint dann unter **Einstellungen > Reparaturen** ein Hinweis, und *Reparieren* schaltet es mit einem Klick aus.
Ohne Update: beim Gerät die drei Punkte > *Neu konfigurieren* > *Nur beobachten* aus.

**Ich habe die Grenze auf 4 kW gestellt, aber bei 7 kW greift der Wächter nicht ein.**
Prüfe den Schalter **Bereits erreichte Spitze als Grenze nutzen** (standardmäßig an). Ist die höchste Viertelstunde des Monats schon höher als deine
Grenze, gilt für den Rest des Monats diese Spitze statt der Grenze, weil Viertelstunden darunter nichts extra kosten. Bei einer erreichten
Spitze von 9,7 kW regelt der Wächter also gegen 9,7 kW, und 7 kW sind kein Anlass zum Eingreifen. Ab 0.16.0 zeigt das Dashboard unter den Einstellungen die *Wirksame Grenze* mit einem Satz, warum sie höher ist;
im Status-Sensor stehen dazu `effective_limit_kw` und `limit_note`, im Protokoll „Grenze 9,7 kW“. Willst du unabhängig von der Kostenfrage immer unter der eingestellten Grenze bleiben,
schalte *Bereits erreichte Spitze als Grenze nutzen* aus; in diesem Monat spart das dann kein Geld mehr, weil die Spitze schon bezahlt ist.
Weitere Punkte: Eine Wallbox wird nur bis zum Mindeststrom gesenkt und (ohne den Beta-Schalter *Darf als letzte Maßnahme pausiert werden*) nie gestoppt (3-phasig bei 6 A etwa 4,1 kW, 1-phasig etwa 1,4 kW,
2-phasig etwa 2,8 kW). Zum Mithelfen braucht ein Speicher eine eingetragene Freigabe-Einstellung. Und bei *Nur beobachten* am Gerät wird nur
protokolliert (siehe die Frage davor).

**Die Viertelstunden-Prognose zeigt 10,96 kW, aber so viel hatte ich in den letzten 24 Stunden nicht.**
Der Wert ist keine Vorhersage aus der Vergangenheit. Er ist der Durchschnitt der *laufenden* Viertelstunde, wenn die Leistung so bleibt wie jetzt: (bisherige Energie + aktuelle Leistung x Restzeit) / 0,25 h. Eine kurze hohe Last, zum Beispiel Backofen, Wasserkocher oder ein Auto, das gerade zu laden beginnt, lässt ihn kurz springen, und er fällt zurück, sobald die Last endet. Abgerechnet wird nur der Durchschnitt der ganzen Viertelstunde, und den beobachtet der Wächter. Was das Haus üblicherweise braucht, zeigt *Typischer Bezug jetzt (Prognose)*, und die höchste erwartete Viertelstunde der nächsten 24 Stunden zeigen *Erwartete Spitze in 24 h (Prognose)* und die Grafik *Die nächsten 24 Stunden* auf dem Reiter *Heute*.

**Der Ladeplan startet und pausiert, stellt aber den Ladestrom nicht ein.**
Richtig, das tut er bisher nicht: Im geplanten Fenster lädt das Auto mit dem, was an der Wallbox eingestellt ist. Den Strom senkt
nur der Wächter, und nur, wenn eine Spitze droht. Der Ladeplan des Wächters ist ein einfacher Planer und bekommt keine neuen
Funktionen mehr. Wann und wie stark das Auto lädt, plant [Plugwhen](https://github.com/mobilewhatelse/plugwhen); dort ist das
Einstellen des Ladestroms geplant.

**Kann er meinen Wattpilot steuern?**
Ja, über die Integration `wattpilot-HA` (Ladestrom und Phasen). Das ist auf echter Hardware getestet.
Andere Wallboxen: siehe [Kompatibilität](KOMPATIBILITAET.md).

**Meine Wallbox kennt den Ladestrom nur als Dienst, z. B. KEBA P20/P30 mit `keba.set_current`. Kann der Wächter sie direkt steuern, ohne evcc?** (ab 0.16.2, experimentell)
Ja, mit dem Gerätetyp *Wallbox mit Dienst-Steuerung*. Die Dienste der Integration `keba` sind voreingestellt. Das ist **nicht an Hardware
getestet**. Steuert evcc die Wallbox heute, behalte evcc als Rückfall, aber nie
zwei Steuerungen gleichzeitig: Probier es zuerst mit *Nur beobachten* aus, und stell für einen kurzen Test im Modus *Aktiv* den Ladepunkt
in evcc auf *Aus* oder festen Strom. Trag die Wallbox nie doppelt ein. Den Sensor *Eingestellter Ladestrom* bei KEBA vorerst **leer lassen**:
Ob er den Strom zeigt, den die Integration sendet, ist nicht geprüft und nicht bestätigt (ab 0.16.3 wertet der Wächter ihn erst, wenn er einen
Befehl des Wächters gezeigt hat). Ohne ihn sieht der Wächter einen abgelehnten Befehl nur an der Leistung, und bei der Freigabe gibt er den
Höchststrom zurück: dort den Wert eintragen, den die Box sonst hat. Steuert auch Plugwhen dieselbe KEBA, dort zum Stoppen `keba.disable`/
`keba.enable` statt „0 A als Stopp“ nehmen (nicht geprüft). Einzelheiten und was noch nicht geprüft ist:
[Anleitung](ANLEITUNG.md#wallbox-mit-dienst-steuerung-seit-0162-experimentell). Die Frage *Welche Wallbox?* (KEBA oder Andere) dient
nur der Fehlersuche und der Statistik: Mit *Anonyme Daten teilen* und dem Text ab 0.15 geht nur die Klasse mit, nie die Namen der Dienste,
und niemand wird deshalb neu gefragt. KEBA ist eine Marke der KEBA AG, keine Verbindung.

**Meine Wallbox hat den Ladestrom als Auswahlliste („6 A“, „8 A“ …), z. B. Anker SOLIX V1.**
Seit 0.14.3 nimmt das Feld *Einstellung Ladestrom* auch eine solche Liste. Der Wächter wählt den passenden Eintrag, nie einen
höheren, und drosselt stufenweise. Bis 0.14.2: als *Gerät mit Einstellung* eintragen, Wert `6 A` (genau wie in der Liste),
*Vorherige Werte wiederherstellen* an. Dann senkt er in einem Schritt auf 6 A.

Video (40 s, Testsystem, Wallbox nachgebildet; [als MP4](videos/wallbox_mit_auswahlliste.mp4)):

![Wallbox mit Auswahlliste hinzufügen](videos/wallbox_mit_auswahlliste.gif)

**Wie binde ich meinen Speicher ein, wenn ich schon eine eigene Min-SOC-Logik habe (z. B. Victron)?**
**Ab 0.15 brauchst du dafür in der Regel kein eigenes Skript:** Für einen Min-SOC in Prozent (Victron ESS und ähnliche) gibt es
*Mindest-Ladestand folgt dem Ladestand zurück* (Min-SOC wird nach der Spitze auf den aktuellen Ladestand gesetzt und folgt ihm bis zum alten Wert),
*Nachladen ab* und *Einstellung, die die Ladung hält* mit dem Wert `soc`; siehe die Frage „Wie richte ich einen Akku mit einstellbarem
Mindest-Ladestand ein (ab 0.15)?“ weiter oben. **Nimm diesen Weg zuerst.** Das folgende Beispiel mit eigenem Skript ist für Speicher
gedacht, bei denen das nicht passt (kein Prozent-Min-SOC, eigene Sonderlogik). Beides zugleich ergibt Doppelarbeit; im Zweifel das eingebaute
nehmen und das Skript weglassen. **Wichtig:** *Mindest-Ladestand folgt dem Ladestand zurück* und *Nachladen ab* wirken **nur bei
eingeschaltetem *Vorherige Werte wiederherstellen***. Ist es aus (so, wie es für den Weg mit eigenem Skript nötig ist), bleiben beide ohne
Wirkung, und nur das Skript läuft. Mit dem Skript zusammen kann außerdem das Mitziehen abbrechen, wenn das Skript einen anderen Wert setzt als der
Wächter („geändert von jemand anderem“).
Ein erprobtes Beispiel von Markus (Victron, Spitzen unter 4 kW halten; der Min-SOC liegt normalerweise hoch, der Speicher wird nur für Spitzen
freigegeben, danach wird der Min-SOC auf den aktuellen Ladestand eingefroren; bei ihm: *Erwartete Entlastung* 2500 W, *Höchste Dauer* 15 Minuten,
vielen Dank für das Beispiel):
1. **Skript anlegen** (*Einstellungen > Automationen & Szenen > Skripte*, drei Punkte > *In YAML bearbeiten*). Die beiden Entitäten durch deine
   ersetzen (Min-SOC-Zahl und Ladestand-Sensor), das Präfix `number.` bzw. `sensor.` nur **einmal**:
   ```yaml
   alias: Min-SOC auf aktuellen Ladestand einfrieren
   sequence:
     - action: number.set_value
       target:
         entity_id: number.victron_settings_ess_batterylife_minimumsoc
       data:
         value: "{{ states('sensor.victron_system_battery_soc') | float(0) | round(0) }}"
   ```
   Einmal mit *Ausführen* testen: Die Min-SOC-Entität muss auf den aktuellen Ladestand springen. Der Wert muss im erlaubten Bereich der Entität liegen.
2. **Gerät *Batterie* im Wächter:** *Ladestand* = dein Ladestand-Sensor; *Mindest-Ladestand* z. B. 15 %; *Einstellung, die die Batterie freigibt* = die
   Min-SOC-Entität, *Wert für „freigegeben“* = der niedrige Min-SOC (z. B. `15`); *Vorherige Werte wiederherstellen* **aus**; *Skript nach dem
   Zurücknehmen* = das Skript aus Schritt 1. Deine eigene Auslöse-Automation abschalten, sonst regeln zwei gleichzeitig.
3. **Zurücknehmen verstehen:** Der Wächter nimmt die Batterie erst zurück (und führt dann das Skript aus), wenn (a) die *Mindestdauer* vorbei ist
   (Standard 5 Minuten) **und** (b) der Spielraum größer ist als die *Erwartete Entlastung*. Der Spielraum kann höchstens **Grenze minus
   Sicherheitsabstand** betragen (4,0 − 0,3 = 3,7 kW). Steht die *Erwartete Entlastung* darüber (z. B. 4000 W), wird die Bedingung **nie** erfüllt,
   und die Batterie bleibt freigegeben, bis der Ladestand unter den Mindest-Ladestand fällt. Trag daher einen Wert **deutlich unter** der
   Grenze ein, der zu deiner üblichen Hauslast passt (z. B. 2500 W), und zusätzlich eine **Höchste Dauer** (z. B. 15 bis 30 Minuten) als Sicherheitsnetz.
4. **Voraussetzungen beim Victron:** Im ESS-Modus *Batterien geladen halten* wird der Min-SOC ignoriert, der Speicher hilft dann nicht. Damit der
   Wächter überhaupt eingreift, muss die wirksame Grenze erreicht sein (siehe die Frage zum Schalter *Bereits erreichte Spitze als Grenze nutzen*).

**Mein Speicher braucht zum Freigeben mehr als zwei Einstellungen (z. B. Marstek Venus E: Modus, Timer, Leistung). (ab 0.16.2)**
Nimm das Feld *Skript beim Freigeben* beim Gerät *Batterie*: Der Wächter startet dieses Skript, wenn er die Batterie freigibt, zusätzlich zu
den beiden Einstellungen oder allein. Ein zweites Skript unter *Skript nach dem Zurücknehmen* stellt alles zurück. Der Wächter **gibt den
Skripten keine Variablen mit**, er startet sie nur; schreib die Werte also in die Skripte selbst. Noch nicht an einem echten Marstek getestet;
die Entitätsnamen unten sind Beispiele und heißen je nach Integration anders (unter *Einstellungen > Geräte* nachsehen), und teste jedes
Skript einmal mit *Ausführen*.
1. **Skript, das freigibt** (*Einstellungen > Automationen & Szenen > Skripte*, drei Punkte > *In YAML bearbeiten*):
   ```yaml
   alias: Marstek freigeben für den Wächter
   sequence:
     - action: select.select_option          # 1. Modus, in dem du die Leistung selbst vorgibst
       target:
         entity_id: select.marstek_venus_e_work_mode
       data:
         option: manual
     - action: switch.turn_on                # 2. Timer / Zeitraum aktivieren
       target:
         entity_id: switch.marstek_venus_e_time_period_1
     - action: number.set_value              # 3. Entladeleistung
       target:
         entity_id: number.marstek_venus_e_discharge_power
       data:
         value: 2500
   ```
2. **Skript, das zurückstellt** (Modus von vorher, Timer aus):
   ```yaml
   alias: Marstek zurück auf normal für den Wächter
   sequence:
     - action: switch.turn_off
       target:
         entity_id: switch.marstek_venus_e_time_period_1
     - action: select.select_option
       target:
         entity_id: select.marstek_venus_e_work_mode
       data:
         option: anti_feed
   ```
3. **Gerät *Batterie* im Wächter:** *Ladestand* und *Mindest-Ladestand* wie gewohnt; *Einstellung, die die Batterie freigibt* und die zweite
   Einstellung **leer**; *Skript beim Freigeben* = Skript 1; *Skript nach dem Zurücknehmen* = Skript 2 (Pflicht, wenn keine Einstellung gewählt
   ist, damit eine Freigabe ein Ende hat); *Erwartete Entlastung* etwa die Entladeleistung (hier 2500 W); eine *Höchste Dauer* (z. B. 30 min)
   als Sicherheitsnetz. Zuerst im Beobachten-Modus ausprobieren: Dann sagt das Protokoll nur, was der Wächter tun würde, und startet nichts.
4. **Was im Protokoll steht:** „Marstek: Batterie freigegeben (...)“ und „Marstek: Skript beim Freigeben gestartet (script....)“. Ist das Skript
   nicht da oder lässt es sich nicht starten: „... nicht gestartet (...), Freigabe nicht erfolgt, nächster Versuch frühestens in 10 min“, keine
   Einstellung wurde geändert. Der Wächter startet das Skript nur; einen Fehler *in* einem seiner Schritte (z. B. eine Marstek-Entität kurz nicht
   erreichbar) sieht er nicht, die Freigabe gilt dann als erfolgt: Schau ins Protokoll von Home Assistant und in die Ablaufverfolgung des Skripts
   (*Skripte*, drei Punkte > *Ablaufverfolgung*). Lässt sich Skript 2 beim Zurücknehmen nicht starten, startet der Wächter es, sobald es geht
   (auch nach einem Neustart), solange das Gerät so eingerichtet bleibt; löschst du inzwischen das Gerät oder nimmst *Skript beim Freigeben*
   heraus, bittet eine Protokollzeile, die Batterie von Hand zurückzustellen.
5. **Schreib beide Skripte so, dass sie jederzeit laufen dürfen.** Ein nachgeholtes Skript 2 kann Stunden nach der Freigabe laufen (bis zu 24
   Stunden) und überschreibt dann einen Modus, den du inzwischen von Hand eingestellt hast. Skript 1 wird beim Zurücknehmen nicht angehalten:
   Mit Wartezeiten (`delay`) könnte es nach Skript 2 noch weiterschreiben; halte es also kurz wie im Beispiel, oder lass es selbst den Zustand
   prüfen.

**Typische Fehler bei der Einrichtung eines Speichers (aus echten Fällen).**
- **Entität im falschen Feld:** Bei *Einstellung beim Nachladen* gehört der **Ladestrom des Speichers** hin (z. B. beim Victron „Ess maxchargecurrent“),
  **nicht** der Ladestrom einer Wallbox (z. B. „Maxcurrent“ des evchargers). Sonst stellt der Wächter zur *Nachladen ab*-Uhrzeit den Strom der Wallbox
  um. Prüfe bei jeder Entität, ob sie wirklich zum Speicher gehört; der Name vor dem Punkt (`number.`, `sensor.`) und die Geräteangabe darunter
  zeigen es.
- **Wert außerhalb des erlaubten Bereichs:** Hat die Entität zum Beispiel einen Bereich von 0 bis 20, kann sie `40` nicht annehmen. Der Bereich steht im
  Entwicklerwerkzeuge-Dialog der Entität und im Fehlerbericht.
- **Nachladen nicht nötig:** Beim Ablauf „Min-SOC einfrieren“ (siehe oben) lässt du *Nachladen ab*, *Einstellung beim Nachladen* und *Wert beim
  Nachladen* **leer** (mit dem X löschen). Das Nachladen ist nur für den Fall gedacht, dass der Speicher abends aus dem Netz nachladen soll.
- **Entität doppelt eingetragen:** Beim Einfügen in YAML das Präfix (`number.`, `sensor.`) nur einmal schreiben; ein Rest einer Klammer oder Zeile am
  Ende macht den Editor rot.
- **Sensor mit `_2` am Ende:** Gibt es zwei Ladestand-Sensoren (z. B. aus zwei Victron-Integrationen), prüfe, welcher aktuell ist.
- **Eingebauter Weg und eigenes Skript zugleich:** Nutzt du *Mindest-Ladestand folgt dem Ladestand zurück* (mit *Vorherige Werte wiederherstellen* **an**),
  lass *Skript nach dem Zurücknehmen* **leer**. Das Skript läuft sonst nach dem Wächter und kann das Mitziehen abbrechen, wenn es einen anderen
  Wert setzt. Nutzt du dagegen das Skript, schalte *Vorherige Werte wiederherstellen*, *folgt zurück* und *Nachladen* aus.
- **Das Nachladen passiert nicht „jeden Abend um 20 Uhr“:** Es gehört zum Mitziehen nach einer **echten Freigabe**. Erst wenn der Wächter den Speicher bei
  einer Spitze freigegeben und wieder zurückgenommen hat, wird bis zum **alten Wert** nachgeladen, ab der Uhrzeit *Nachladen ab* und bis zu 12 Stunden
  danach. Ohne vorherigen Eingriff passiert zur Uhrzeit nichts. Der **alte Wert ist der, der beim Freigeben in der Min-SOC-Entität stand**: Hat zuvor ein
  eigenes Skript den Min-SOC auf den Ladestand gesetzt (z. B. 21), ist 21 der alte Wert, und es gibt nichts auf 30 % nachzuladen. Stell den
  Min-SOC einmal von Hand auf deinen normalen Wert (z. B. 30), bevor der Eingriff kommt. Wird die Integration mitten im Eingriff neu geladen (z. B. beim
  Ändern der Einstellungen), wird alles sofort zurückgegeben und das Mitziehen beginnt nicht. Im Fehlerbericht steht unter *Verlauf* „… freigegeben (…,
  Ladestand 30 %)“ und „Alles freigegeben: Integration beendet“.
- **Nachladen zählt als Last:** Lädt der Speicher abends aus dem Netz nach (z. B. 40 A bei etwa 52 V, grob 2 kW), erscheint das als Netzbezug und zählt
  für die Grenze mit. Für eine sichere Grenze einen kleineren Wert (z. B. 20 A) oder eine spätere Uhrzeit wählen.
- **Restwerte in nicht benutzten Feldern:** Ein *Wert, der die Ladung hält* ohne gewählte *Einstellung, die die Ladung hält* wird nicht benutzt (am besten
  löschen); für „bleibt beim aktuellen Ladestand“ gehört dort `soc` hinein, und es braucht den Schalter *Akku-Reserve vor einer Spitze*.
- **Leistung des Akkus** (optional) dient dem Geräte-Check (wie viel der Akku speichert) und ab 0.16.3 mit *Nachladen ab* dazu, die
  Ladeleistung beim Nachladen zu lernen (nur der Teil aus dem Netz, verfällt nach 24 Stunden) und zu sehen, dass der Akku noch lädt (ab 50 W).
- **Speicher pendelt, lädt sofort nach** (Freigabe, Zurücknehmen, gleich wieder Nachladen aus dem Netz, neue Freigabe alle 10-20 Minuten): Bis 0.16.2
  begann das Nachladen im selben Durchlauf wie das Zurücknehmen, ohne Blick auf den Spielraum. Ab 0.16.3 wartet es auf die nächste Viertelstunde und
  auf Spielraum für die erwartete Ladeleistung plus 0,2 kW. Trag bei *Erwartete Entlastung* mindestens die Ladeleistung beim Nachladen ein (z. B. 40 A
  bei etwa 52 V, grob 2000 W) oder wähle *Leistung des Akkus*; dann pendelt er auch beim ersten Mal nicht. Folge: Mit wenig Spielraum und ohne PV wird
  später oder gar nicht aus dem Netz nachgeladen. Ausnahme: Ist der Wächter gerade nicht nötig (*Nur nötig, solange* aus oder Pause), wird kein
  Spielraum verlangt. Eine Freigabe während des Nachladens ohne *Leistung des Akkus* hebt die erwartete Ladeleistung um höchstens 0,5 kW (verfällt
  nach 24 Stunden); ein gerade gestartetes Nachladen eines anderen Speichers zählt 2 Minuten lang als Last.
- **Speicher lädt nicht bis zum Soll, Nachladestrom bleibt reduziert** (z. B. 37 % bei altem Mindest-Ladestand 40 %, die *Einstellung beim
  Nachladen* bleibt auf dem kleinen Wert): Manche Speicher (z. B. Victron ESS) laden bei so kleinem Abstand wegen ihrer eigenen Hysterese nicht nach.
  Bis 0.16.2 wartete der Wächter dann ohne Ende auf den alten Wert. Ab 0.16.3 gilt das Nachladen als beendet, wenn der Ladestand höchstens
  3 Prozentpunkte darunter liegt und 10 Minuten nicht weiter geladen hat (geladen: ein neuer Höchstwert, oder *Leistung des Akkus* mindestens 50 W;
  ohne diesen Sensor und nach einem gesehenen Anstieg bis zu 30 Minuten, damit ein langsames Laden nicht zu früh endet): Die Einstellung kommt
  zurück, der Mindest-Ladestand geht auf den Ladestand und folgt ihm wieder nach oben (in dieser Nacht kein zweites
  Nachladen), im Protokoll steht „Nachladen beendet, Ladestand … reicht nahe genug an …, Mindest-Ladestand jetzt …“. Liegt der Ladestand weiter darunter, lädt der Wächter weiter
  nach (dann lädt der Speicher aus einem anderen Grund nicht, z. B. Ladestrom zu klein oder Speicher gesperrt).
- **Die Grenze greift nicht:** Prüfe *Bereits erreichte Spitze als Grenze nutzen* (siehe die Frage dazu): Liegt die Monatsspitze über deiner Grenze, rechnet der
  Wächter damit.

**Wie prüfe ich, ob die Einrichtung des Speichers funktioniert (Testablauf und Fehlerbericht lesen)?**
1. **Vorher einstellen:** Min-SOC auf den **normalen Wert** (z. B. 30), *Vorherige Werte wiederherstellen* an, *Mindest-Ladestand folgt dem Ladestand zurück* an,
   *Nachladen ab* (z. B. 20:00) mit der **Ladestrom-Entität des Speichers** (Victron: „Ess maxchargecurrent“) und einem Wert im erlaubten Bereich, *Skript
   nach dem Zurücknehmen* leer. Danach **nichts mehr an den Einstellungen des Wächters ändern**: Jede Änderung lädt die Integration neu und gibt laufende
   Eingriffe sofort zurück (im Verlauf: „Alles freigegeben: Integration beendet“).
2. **Einen Eingriff auslösen:** warten, bis es eine echte Spitze gibt, oder die Grenze kurz sehr niedrig stellen (z. B. 0,5 kW), bis im Protokoll
   „… freigegeben (… zu viel, Ladestand 30 %)“ steht, und dann die Grenze **zurückstellen**.
3. **Erwartete Zeilen im Verlauf:** Freigabe, Rücknahme, dann „Mindest-Ladestand folgt …“ (der Min-SOC steht auf dem Ladestand und steigt Schritt für Schritt
   bis zum alten Wert) und ab der Uhrzeit *Nachladen ab* (bis 12 Stunden danach) „Nachladen …“: Der Min-SOC geht auf den alten Wert, die Ladestrom-Entität auf den
   eingetragenen Wert, am Ende kommt beides zurück. Ohne vorherige Freigabe passiert zur Uhrzeit nichts.
4. **Fehlerbericht lesen:** Dashboard, Taste *Fehlerbericht senden* (enthält keine Namen und Adressen). Wichtig sind `werte.limit_kw` (die wirksame Grenze), bei
   den Geräten `eingriff_aktiv` und `nur_beobachten`, und die Zeilen unter *Verlauf* (neueste zuerst, mit „vor x Stunden“). Typische Zeilen: „Wallbox 16 A -> 8 A“
   (gesenkt), „… freigegeben (…)“ (Speicher freigegeben), „… wieder 16 A“ / „… wieder wie vorher“ (zurückgegeben), „Alles freigegeben: Integration beendet“
   (Neuladen, z. B. nach Änderungen), „Nur beobachten: … würde …“ (am Gerät ist *Nur beobachten* an).
5. **Bereiche prüfen:** Der Wert beim Nachladen muss im erlaubten Bereich der Entität liegen (Victron „Ess maxchargecurrent“: z. B. −100 bis 100 in Schritten von 10;
   die Maxcurrent-Entität einer Wallbox hat einen anderen Bereich und gehört dort nicht hin).

**Kann er die Wärmepumpe auf „Bereitschaft“ stellen?**
Ja, Gerätetyp *Gerät mit Einstellung*: die Modus-Auswahl, Wert `Bereitschaft`. Zum Schutz *Komfort-Sensor* (z. B. Warmwasser),
*Mindestdauer* und *Pause nach dem Zurücknehmen* setzen, damit der Verdichter nicht taktet.

**Ich habe keine Wallbox, aber eine Heizpatrone (z. B. 3 Phasen mit je 1,5 kW). Geht das?**
Ja. Der Wächter braucht nur die Netzmessung, eine Wallbox ist nicht nötig.
- Phasen einzeln schaltbar (drei Schalter): drei *Schaltbare Geräte* mit eigener Priorität. Dann nimmt er nur so viel weg wie
  nötig (1,5, 3 oder 4,5 kW).
- Leistungssteller mit Zahlenwert (Prozent oder Watt): *Leistung drosseln*. Dann regelt er stufenweise.
- Nur als Ganzes schaltbar: ein *Schaltbares Gerät*, er schaltet dann alle 4,5 kW auf einmal.

Andere Großverbraucher mit einem Schalter in Home Assistant gehen genauso. Den Verbrauch eines einzelnen Geräts sieht er nur mit
einem eigenen Leistungssensor. Am Anfang ein paar Tage in der Betriebsart *Nur beobachten* laufen lassen: Er schaltet nichts und zeigt, was er
tun würde.

**Ich sehe kein Update.**
Updates kommen über den Marketplace unter **Einstellungen > Updates**. Bis eine neue Version dort auftaucht, kann es ein paar
Stunden dauern.

**Grenze 10 kW, aber im Mittel nur etwa 9 bis 9,5 kW. Warum nutzt der Wächter nicht mehr aus?**
Das liegt vor allem an den Stufen der Wallbox: 1 A mehr sind dreiphasig 0,69 kW (einphasig 0,23 kW). Der Wächter hebt erst an,
wenn eine ganze Stufe plus 0,15 kW Platz hat, und senkt mit etwas Reserve. Dazu kommt der *Abstand zur Grenze*. In einer
Simulation (Grenze 10 kW, Abstand 0,2 kW, ein Auto mit 16 A dreiphasig) lag das Mittel bei 9,3 bis 9,4 kW statt 9,8 kW. Mit evcc
setzt der Wächter nur die Obergrenze, darunter regelt evcc selbst (im PV-Modus lädt evcc unter Umständen weniger). Was hilft:
den Abstand nicht unter 0,2 kW stellen, eine Wallbox mit Phasenumschaltung, bei evcc den Lademodus prüfen.
„Am Anfang der Viertelstunde mehr erlauben“ klingt naheliegend, braucht aber genau das Polster auf, das späte Spitzen abfängt:
In der Simulation stieg das Mittel auf bis zu 9,7 kW, aber die Viertelstunden über der Grenze wurden deutlich mehr (bei träger
Wallbox 31 statt 17 von 240). Ab 0.16.2 gibt es dafür den Schalter *Gespartes Budget der Viertelstunde nutzen (Beta)*,
standardmäßig **aus**, mit einem festen Polster von 0,1 kWh (auf der Einstellungskarte des Dashboards, nach *Dashboard neu erstellen*, und unter *Einstellungen > Geräte & Dienste >
Viertelstunden-Wächter*, Entitäten). Ist er an, darf nur das Anheben von Wallbox und Drossel das früher in
der Viertelstunde gesparte Budget nutzen, abzüglich des Polsters, und nur mit mindestens 3 Minuten Rest; nie nach einem Neustart
ohne Zähler, nach einer Lücke im Netzwert (bis zur nächsten Viertelstunde), mit der Prognose-Reserve, solange ein Befehl
unbestätigt ist und bei einer Wallbox, deren Leistung nur alle 30 s oder seltener kommt oder deren Intervall unbekannt ist (bei evcc immer, bei einer Wallbox ohne eigenen Leistungssensor und nach jedem Start oder Neuladen, bis der Wächter das Intervall beim Laden gemessen hat). Im Protokoll steht beim Anheben
„(gespartes Budget der Viertelstunde, bis +… kW)“, im Status-Sensor das Attribut `budget_extra_kw`. Er bringt laut Simulation nur
wenig (rund +0,07 kW) und **mehr Risiko**: Wer das Budget nutzt, hat weniger Polster gegen späte Spitzen (mit einer um 60 s trägen Wallbox 19 statt
17 von 240 Viertelstunden über der Grenze, siehe CHANGELOG). Die Wallbox wird außerdem öfter umgestellt, und in manchen Fällen
sinkt das Mittel sogar leicht. Bei trägen Wallboxen
(Wattpilot, Cloud) aus lassen. Aus verhält sich der Wächter genau wie in 0.16.1.

**Was passiert, wenn das Zurückstellen scheitert (Akku, Einstellung, vorsorgliche Sperre)?** (ab 0.16.2)
Ist die Einstellung beim Zurückstellen gerade nicht erreichbar, oder schlägt der Befehl fehl, merkt sich der Wächter den alten
Wert (auch über einen Neustart) und stellt ihn zurück, sobald die Einstellung wieder erreichbar ist und **noch den Freigabewert**
zeigt; höchstens ein Versuch je Minute, ein Fehler höchstens alle 10 Minuten im Protokoll. Steht dort inzwischen ein anderer Wert
(von Hand, vom Netzbetreiber), bleibt er. Klappt es 24 Stunden lang nicht, kommt ein Hinweis unter *Einstellungen > Reparaturen*
(„… stand zuletzt auf 10, bitte von Hand auf 20 stellen“); er verschwindet, sobald die Einstellung einen anderen Wert hat. Vorher
(bis 0.16.1) war der alte Wert in diesem Fall verloren, und der Akku blieb z. B. auf 10 %.

**Vorsorgliche Sperre: Die Sperre dauert oft nur kurz (wenige Minuten). Braucht es eine längere Haltezeit?**
Die gibt es schon: Das Feld *Mindestabstand* ist die Mindestzeit zwischen Sperre und Freigabe. Bei Wärmepumpen mit eigener
Wiederanlaufzeit sind **10 min** ein guter Wert; in einer Simulation gab es damit keine Sperre unter 6 min mehr. *Läuft ab* unter
der Leistung der Umwälzpumpe lassen (Standard 100 W), sonst bricht die Sperre Starts ab. Ab 0.16.2 zeigt das Attribut
`precaution` des Status-Sensors je Gerät die Sperren von heute (Anzahl, Minuten, längste), und um Mitternacht steht eine Zeile für
den Vortag im Protokoll. Mehr in [Entwurf: Vorsorgliche Sperre](ENTWURF_VORSORGLICHE_SPERRE.md).

**Kann der Wächter verhindern, dass die Waschmaschine startet, solange der Verbrauch hoch ist?** (ab 0.16.2, Entwurf)
Ja, wenn sie an einer schaltbaren Steckdose mit Leistungsmessung hängt: beim Gerät *Schaltbar* die **Anlaufleistung** eintragen
(z. B. 2 kW, die Heizung), *Läuft ab* knapp über den Standby setzen (z. B. 5 W). Solange die Maschine nicht läuft und der
Spielraum kleiner ist, bleibt die Steckdose aus; reicht er zwei Minuten lang, geht sie wieder an. Eine laufende Maschine
(Leistung über *Läuft ab* oder Läuft-Entität an) schaltet die Sperre nie ab, und erst nach der *Ruhezeit nach dem Lauf*
(Standard 30 min). Pausen im Programm bis zu dieser Länge sind geschützt; längere Pausen unter *Läuft ab* nur mit einer
Läuft-Entität. Die normale Regelung kann eine laufende Maschine bei einer Spitze weiter abschalten (Priorität 10 = letzter
Hebel). Eine Steckdose, die aus war, schaltet der Wächter nie ein; ein Aus während der Sperre sieht er aber nicht (die Steckdose
ist dann schon aus), bei der Freigabe schaltet er sie ein. Wichtig: Während die Steckdose aus ist, lässt sich die Maschine nicht
starten; das Programm vorher wählen (Startzeit, Fernstart) klappt nur, wenn die Maschine die Vorwahl über eine
Stromunterbrechung behält. Länger als die *Höchstdauer* (Standard 30 min) dauert die Sperre nie. Eine feste Grenze „nur unter
9 kW“ gibt es nicht: Der Wächter rechnet mit dem Spielraum der Viertelstunde (Ziel minus Netzbezug). Bei Grenze 10 kW und
Abstand 0,5 kW wirkt eine Anlaufleistung von 0,5 kW wie „aus, solange mehr als etwa 9 kW fließen“; danach kann die Heizung die
Viertelstunde über das Ziel heben, dann greift die normale Regelung. Zuerst mit *Nur beobachten* testen. Mehr in der
[Anleitung](ANLEITUNG.md#steckdose-vorsorglich-aus-lassen-z-b-waschmaschine-ab-0162-entwurf-standard-aus).

**Warum komme ich trotz Wächter über die Grenze?**
Der Wächter kann nur senken, was er steuern darf, und nur so schnell, wie die Geräte und ihre Messwerte reagieren. Die häufigsten
Gründe: Es läuft mehr, als sich abschalten oder drosseln lässt (Herd, Backofen, Wärmepumpe ohne Eintrag). Ein Gerät steht auf
*Nur beobachten*. Eine Wallbox ist schon am Mindeststrom. Ein Befehl kommt spät an oder der Leistungswert des Geräts kommt über
eine Cloud nur alle paar Minuten. Oder der Abstand zur Grenze ist für die Anlage zu klein eingestellt. Im Protokoll *Letzte
Eingriffe* steht, was der Wächter versucht hat und was nicht umgesetzt wurde. Auch mit eingerichteter Wallbox kann es passieren, wenn
der Rest des Hauses allein schon nahe an der Grenze liegt: die Wallbox lässt sich nur bis zu ihrem Mindeststrom senken. Passiert es
regelmäßig und der Grund ist unklar, hilft die Taste *Rückmeldung senden* (mit Kontaktadresse, wenn du eine Antwort möchtest).

**Kann der Wächter die Wallbox ganz ausschalten, wenn das Senken des Ladestroms nicht mehr reicht?**
Ab 0.16.0 als **Beta, standardmäßig aus**: Schalter **Darf als letzte Maßnahme pausiert werden (Beta)** beim Gerät *Wallbox* oder *evcc-Ladepunkt*.
Solange er aus ist, wird eine Wallbox wie bisher nur **bis zum Mindeststrom gesenkt und nie gestoppt**. Ist er an, pausiert der Wächter das Laden nur, wenn
(1) die Wallbox schon mit dem Mindeststrom lädt (dreiphasig mit erlaubter Umschaltung erst nach dem Wechsel auf 1 Phase), (2) alle anderen Geräte
ausgeschöpft sind (Schalter, Speicher, Einstellungen, Drosseln) und (3) das 2 Minuten lang so bleibt (bei evcc nur, wenn der Modus bekannt ist). Wie: bei evcc wird der Modus auf *Aus* gestellt und
der Modus von vorher gemerkt (auch über einen Neustart); bei einer anderen Wallbox braucht es einen **Befehl zum Pausieren** und einen **zum Erlauben**
(Knopf, Schalter, Auswahl oder Zahl, wie beim Ladeplan). Zurück geht es **als Erstes** (umgekehrte Reihenfolge), wenn der Spielraum für den Mindeststrom
plus 0,5 kW reicht, frühestens nach der *Mindestdauer einer Pause* (0 = 5 Minuten); danach keine neue Pause vor Ablauf der *Pause nach dem Zurücknehmen*
(0 = 5 Minuten). Beim Neuladen, Neustart, Wechsel auf *Nur beobachten* oder *Aus* und beim Ausschalten des Schalters wird sofort wieder erlaubt. Hat
jemand den evcc-Modus (oder den Pausieren-Schalter) inzwischen selbst geändert, bleibt es dabei, und der Wächter pausiert diese Wallbox eine Stunde lang
nicht. Jede Pause kommt als Meldung (bei *Meldung bei Eingriff*), zählt als Eingriff, steht im Protokoll („… pausiert (… kW zu viel, Mindeststrom reicht
nicht …)“, „… wieder erlaubt“), im Fehlerbericht (`eingriff_aktiv`, `pausiert`) und im Dashboard („Wallbox vom Wächter pausiert“, Attribut
`paused_by_guard` am Status-Sensor, z. B. für Plugwhen). **Wichtig:** Nicht jedes Auto und nicht jede Wallbox lädt nach einer Pause von selbst weiter
(manchmal muss der Stecker neu gesteckt werden). Deshalb vorher mit **Nur beobachten** testen (dann steht nur „würde pausiert“ im Protokoll, gesendet
wird nichts) und am eigenen Auto ausprobieren.
Die bisherige Lösung geht weiterhin, z. B. wenn du mehr als Pausieren brauchst (oder ohne den Schalter): ein eigenes Gerät vom Typ **Skript** (Notfall-Aktion) mit zwei kleinen Skripten, *Skript: eingreifen*
(z. B. evcc-Modus auf *Aus* oder die Wallbox pausieren) und *Skript nach dem Zurücknehmen* (den alten Modus wieder setzen), und der **niedrigsten
Priorität** (10 = nur, wenn sonst nichts hilft). Der Wächter löst es erst aus, wenn Wallbox, Speicher und die anderen Geräte nicht ausreichen, und gibt es
in umgekehrter Reihenfolge zuerst zurück. Beachten: Ein gestoppter Ladevorgang startet je nach Auto und Wallbox nicht immer von selbst wieder; im Zweifel
vorher am eigenen Auto ausprobieren und *Nur beobachten* nutzen.

**Nach dem Nachladen steht der maximale Ladestrom (z. B. Ess maxchargecurrent) noch auf dem Nachladewert (z. B. 40 A) statt wieder auf dem alten Wert.**
In 0.15.0 passiert das, wenn der Mindest-Ladestand **während des Nachladens von Hand** geändert wird: Der Wächter beendet dann das Mitziehen („anders
eingestellt“), stellte aber den Ladestrom nicht zurück. **Ab 0.15.1 ist das behoben** (der Strom geht zurück, wenn er noch den Wert hat, den der Wächter
gesetzt hat). Bis dahin: den Ladestrom von Hand zurückstellen und den Mindest-Ladestand während des Nachladens nicht ändern.

**Ich bekomme keine Meldung bei Eingriff, obwohl der Schalter an ist.**
Die Meldung geht über die **Benachrichtigungsdienste in den allgemeinen Einstellungen** des Wächters (Zahnrad der Integration, z. B. `notify.mobile_app_handy`).
Ohne eingetragenen Dienst wird nichts gesendet; der Schalter allein reicht nicht. Im Beobachtungsmodus und bei *Nur beobachten* am Gerät kommt ebenfalls keine
Meldung. Gesendet wird beim **ersten echten Eingriff** (höchstens alle 30 Minuten) und als **Zusammenfassung**, wenn alles wieder freigegeben ist.

**Ich habe Gäste oder eine Party: wie schalte ich den Wächter kurz aus?**
Ab 0.16.1 mit der Auswahl **Pause** (Dashboard, *Einstellungen*, direkt unter der Betriebsart): 1, 2, 4, 8 oder 24 Stunden. Der Wächter gibt sofort alles
zurück, was er verändert hat, greift in der Zeit nicht ein (auch der Ladeplan pausiert nichts) und arbeitet danach von selbst wie vorher weiter. Die
Betriebsart musst du dafür nicht ändern, und vergessen kannst du die Pause nicht: länger als 24 Stunden geht nicht. *Keine* beendet sie früher. Der Status
zeigt *Pausiert* mit dem Ende, ein Neustart dazwischen setzt die restliche Zeit fort. Mit *Meldung bei Eingriff* kommt beim Start und am Ende eine Meldung.
Ist Plugwhen ab Version 0.11 installiert, pausiert es mit (und eine Pause in Plugwhen pausiert den Wächter); die letzte Eingabe gilt für beide, gemeldet wird nur auf der Seite,
an der du sie eingegeben hast. Abschalten kannst du das mit *Pause mit Plugwhen koppeln*. Falls evcc eingerichtet ist, gilt die Pause auch für evcc-Ladepunkte:
der Wächter gibt sie zurück und sendet in der Zeit nichts an evcc.

**Plugwhen und der Wächter stellen beide den Ladestrom ein. Kommen sie sich in die Quere?**
Nein. Plugwhen senkt den Strom nur in seinem eigenen Fenster, der Wächter drosselt nur, wenn eine Spitze käme, und der Wächter liest Plugwhens Wert (er schreibt nie
bei Plugwhen). Nach Plugwhens Fenster gibt der Wächter bis zu Plugwhens echtem Original frei, die Wallbox bleibt also nicht auf dem gesenkten Wert. Ohne Plugwhen
ändert sich nichts. Eine Pause gilt für beide (siehe die Frage zu Gästen).

**Der Wächter meldet „Gerät nicht erreichbar seit …“. Was heißt das?**
Die Entität dieses Geräts (Wallbox, Steckdose, Speicher …) hat in Home Assistant länger als 30 Minuten keinen Zustand (nicht verfügbar, gelöscht). Prüfe Stromversorgung,
WLAN und die Integration des Geräts. Eine kurze Lücke wird nicht gemeldet, und die Zeit, in der Home Assistant aus war, zählt nicht. Ein Gerät meldet sich höchstens
einmal in 6 Stunden und noch einmal, wenn es wieder da ist. Die Zeile steht immer im Protokoll, als Meldung nur mit *Meldung bei Eingriff*. Sie sagt nur, dass kein Zustand
kommt, nicht, dass das Gerät defekt ist; der *Geräte-Check* ist etwas anderes.

**Warum steht der Geräte-Check bei meiner Wallbox auf „lernt noch (0 von 3 Ladungen)“, obwohl ich schon geladen habe?**
Der Check lernt aus Ladungen, die sich sauber messen lassen. Eine Ladung zählt nur, wenn alles zugleich zutrifft: Die Wallbox lädt mit **mehr als 1000 W**, der Wächter hat
**nicht eingegriffen** (nicht gedrosselt, nicht pausiert), Ladestrom und Phasenzahl bleiben **10 Minuten lang gleich** (ändert sich der Strom, zum Beispiel beim Laden mit
Überschuss, auch über evcc, beginnt das Fenster neu), der Ladestand des Autos liegt **unter 85 %** (falls bekannt; darüber begrenzt sich das Auto selbst) und die
Außentemperatur liegt **bei mindestens 0 °C** (falls bekannt). Zwei Alltagsladungen zählen deshalb oft noch nicht. Das ist kein Fehler und kein defektes Gerät: Der Check urteilt
erst nach drei solchen Ladungen, damit er keine falschen Hinweise gibt, und meldet bis dahin nichts. Du musst nichts einstellen; eine Ladung mit festem Strom (zum Beispiel
10 A oder 16 A, mindestens 10 Minuten) und ohne Eingriff beschleunigt das Lernen.

**Was ändert die Strategie (*Strenge Reihenfolge* oder *Geringster Komfortverlust*)?**
*Strenge Reihenfolge* arbeitet wie eine feste Liste: erst Priorität 1 ganz ausreizen, dann 2, dann 3. *Geringster Komfortverlust* nimmt die günstigste Kombination
(Summe der Prioritäten), die reicht. Beispiel: 0,7 kW zu viel, Pool Priorität 1, Wallbox 3: nur der Pool geht aus, das Auto lädt weiter. Es macht nur einen
Unterschied, wenn mehrere Geräte nötig wären; für das Nachladen und die Freigabe eines Speichers ändert es nichts.

**Der Speicher gibt zu viel ab oder greift zu hart ein. Was bestimmt, wie viel er liefert?**
Das hängt davon ab, **was** der Wächter beim Speicher „freigibt“.
Mit einem **Mindest-Ladestand** (z. B. Victron ESS) auf einem niedrigeren Wert darf der Wechselrichter so viel entladen, wie er kann, bis der Mindest-Ladestand erreicht ist; der Wächter bestimmt die Abgabe dann nicht. Das ist sicher für die Grenze, verbraucht aber mehr Akku als nötig.
Mit einer **Leistung** (z. B. maximale Ausgangsleistung) als Wert „für freigegeben“ liefert der Speicher höchstens diese Leistung. Reicht sie nicht, steigt der Netzbezug, und der Wächter nimmt der Reihe nach die nächsten Geräte dazu; der Wert wird in dieser Viertelstunde nicht erhöht.
Die **Erwartete Entlastung** ist eine Schätzung für die Planung und für die Rückgabe: Der Wächter gibt den Speicher erst zurück, wenn der Abstand zur Grenze größer ist als dieser Wert. Ein zu hoher Wert hält den Speicher länger freigegeben (bis zur *Höchsten Dauer*), ein zu niedriger lässt den Wächter mehr Geräte dazunehmen. Trag die Leistung ein, die der Speicher bei einem Eingriff wirklich abnimmt.
Eine stufenlose Regelung, die nur so viel abgibt, wie bis zur Grenze fehlt, gibt es noch nicht (als Kandidat vorgemerkt, nicht zugesagt). Ob eine zweite Einstellung die Leistung zusätzlich begrenzt, hängt vom Gerät ab (bei einem Victron war „Ess maxdischargepercentage“ in Ampere und brachte keinen Unterschied); teste es mit einem echten Eingriff.
Willst du immer **erst die Wallbox, dann den Speicher**, wähle *Strenge Reihenfolge* und gib der Wallbox die **kleinere** Prioritätszahl.

**Meine Wallbox lädt auf zwei Phasen. Wird das richtig gerechnet?**
Ab **0.16.0** ja, wenn evcc (*phasesActive*) oder der Sensor *Genutzte Phasen* genau **2** meldet. Vorher wurden zwei Phasen wie drei gerechnet: Der Wächter sah bei der Wallbox kaum Spielraum (z. B. 0,3 statt 1,6 kW bei 9 A) und zog zuerst andere Geräte heran. Bei zwei Phasen wird nur bis zum Mindeststrom gesenkt, nie auf eine Phase umgeschaltet. Meldet die Wallbox die Phasenzahl nicht, zählt sie als drei.

**Beim Speicher mit Nachladen: Der Ladestrom bleibt auf dem Nachladewert (z. B. 30 A). Was ist bei Sonne? Lädt der Speicher bei kleiner Abweichung nicht sofort nach?**
Solange das Nachladen läuft, ist der maximale Ladestrom des Speichers auf den **Nachladewert** begrenzt, **auch wenn die Sonne scheint**. Erreicht der Ladestand den alten
Mindest-Ladestand (z. B. 30 %), stellt der Wächter den Strom auf den alten Wert (z. B. 70 A) zurück. Bei einem Abstand von nur 2 % ist das nach kurzer Zeit. **Ob** der
Speicher sofort aus dem Netz nachlädt, wenn der Mindest-Ladestand wieder höher steht als der Ladestand, entscheidet der **Wechselrichter** (bei Victron der ESS-Modus
und BatteryLife, z. B. der Zustand *Sustain*), nicht der Wächter. Der Wächter setzt nur den Min-SOC und den Ladestrom; die Werte stehen im Fehlerbericht
(`mindest_ladestand_folgt`).

**Ich will den Mindest-Ladestand dauerhaft höher haben (z. B. 40 statt 30 %). Muss ich ihn einmal selbst umstellen? Ab der Nachladezeit lädt er nicht auf 40 %.**
Ja, einmal von Hand: Stell den Mindest-Ladestand direkt am Akku (z. B. Victron „ESS Minimum SOC“) auf den neuen Wert, am besten tagsüber.
Der Wächter legt den Mindest-Ladestand nie selbst neu fest. Bei einer Freigabe merkt er sich den Wert, der **vorher** eingestellt war, und
stellt genau diesen wieder her. *Nachladen ab* greift nur nach einer echten Freigabe; ohne Eingriff vorher passiert zur Uhrzeit nichts. Ab der
nächsten Freigabe merkt er sich den neuen Wert und lädt ab der Nachladezeit bis dorthin nach.
- *Wert beim Nachladen* (z. B. `40`) ist der Wert der *Einstellung beim Nachladen*, meist der Ladestrom in A, **keine** Prozent.
- *Wert, der die Ladung hält* wirkt nur, wenn darüber eine *Einstellung, die die Ladung hält* gewählt ist; ohne sie macht der Wert nichts.
- Änderst du den Mindest-Ladestand, während der Wächter nach einer Freigabe gerade zurückregelt, gilt das als deine Entscheidung: Er hört für
  diese Runde auf und stellt auch den Ladestrom zurück. Danach läuft alles mit dem neuen Wert.

**Welchen Leistungssensor trage ich bei der Wallbox ein?**
Möglichst einen, der direkt von der Wallbox kommt und die **gesamte** Ladeleistung zeigt, nicht nur eine Phase (L1) und nicht den
Wert aus der Cloud des Autos. Ein Sensor für nur eine Phase zeigt bei dreiphasigem Laden ein Drittel; ein Wert, der über eine
Cloud nur alle paar Minuten kommt, lässt den Wächter zu spät sehen, ob ein Befehl gewirkt hat.

**Eine Viertelstunde ist falsch verbucht (z. B. eine Spitze, die es nie gab). Wie korrigiere ich das?**
Mit der Aktion `viertelstunden_waechter.correct_quarter` unter **Entwicklerwerkzeuge > Aktionen** (nur Administratoren):
*Beginn* ist der Anfang der Viertelstunde in Ortszeit, z. B. `2026-11-16T06:15`. Mit einem *Wert* (kW laut Zähler) wird sie
ersetzt; **ohne Wert wird sie aus der Aufzeichnung genommen** (wenn der richtige Wert nicht bekannt ist). Die Spitze des Tages
und des Monats wird neu berechnet, im Protokoll steht eine Zeile, und der CSV-Export enthält danach den neuen Stand.
Ab 0.15 erkennt der Wächter den häufigsten Auslöser selbst: Stand der Bezugszähler länger als eine Viertelstunde still (Zähler
oder Verbindung weg) und bringt dann alles auf einmal, wird diese Viertelstunde nicht als Spitze verbucht.

**Was macht der Berater auf dem Reiter Woche? Ändert er meine Einstellungen?**
Nein. Er liest nur die gespeicherten Daten (Tagesspitzen, Protokoll, Eingriffe) und gibt Ratschläge, die du selbst einträgst
(*Vorschlag: trage es selbst ein*); *Grenze testen* und *Tag wählen* ändern nur seine Anzeige, nie die echte Grenze. Er braucht
mindestens 14 Tage (Zeitmuster) bzw. 28 Tage (Grenze testen); aus Ampere abgeleitete Mengen heißen *geschätzt*. Alles bleibt in
deinem Home Assistant; den Flotten-Vergleich gibt es nur mit *Anonyme Daten teilen*. Details: ANLEITUNG, Abschnitt *Berater*.

## Dashboard

**Wie lege ich das Dashboard an?** (Administrator-Konto nötig)

Video (1 Min., Home Assistant 2026.11; [als MP4](videos/dashboard_anlegen.mp4)):

![Dashboard anlegen](videos/dashboard_anlegen.gif)

*Dashboard erzeugen lassen*
1. **Einstellungen > Werkzeuge** (in älteren Versionen links unten **Entwicklerwerkzeuge**), oben den Reiter **Aktionen**.
2. Im Feld *Aktion* „Dashboard erstellen“ tippen, **Viertelstunden-Wächter: Dashboard erstellen** wählen.
3. Unten rechts **Aktion ausführen**.
4. Darunter erscheint die Antwort, ein langer Text, der mit `views:` beginnt. Alles kopieren (Kopier-Symbol oder Strg+A, Strg+C).

*Leeres Dashboard anlegen*
1. **Einstellungen > Dashboards**, unten rechts **+ Dashboard hinzufügen**.
2. **Neues Dashboard von Grund auf**, Namen eingeben (z. B. „Spitzenwächter“), **Erstellen**.
3. Das neue Dashboard in der Seitenleiste öffnen.

*Text einfügen*
1. Oben rechts auf den **Stift** (Bearbeiten).
2. Oben rechts **drei Punkte > Raw-Konfigurationseditor**.
3. Alles markieren (Strg+A), löschen, den kopierten Text einfügen (Strg+V).
4. **Speichern**, mit dem **X** schließen, **Fertig**.

Danach hat das Dashboard drei Reiter: *Heute* (fürs Handy), *Woche* und *Einstellungen*.

**Es klappt nicht.**
- **Fehler beim Speichern, Version 0.14.1 oder älter:** Dort enthält die Antwort das Dashboard zweimal. Auf 0.14.2 aktualisieren,
  oder den Text aus der Benachrichtigung (Glocke links unten) nehmen, ohne die Zeilen mit den drei Backticks.
- **„Entity … not found“:** Home Assistant nach dem Update einmal neu starten, dann die Aktion noch einmal ausführen.
- **Aktion nicht in der Liste:** Der Wächter ist noch nicht eingerichtet, oder Home Assistant wurde nach der Installation nicht
  neu gestartet.
- **Kein „Raw-Konfigurationseditor“ im Menü:** Erst auf den Stift klicken. Das Menü gibt es nur im Bearbeiten-Modus.

**Die Grafiken sind in meinem dunklen Thema zu blass (oder im hellen zu hell).** Konfigurieren → *Farbschema der Grafiken*:
*Dunkles Thema* gibt helle Schrift, *Helles Thema* dunkle. Der Standard *Mittel* ist wie bisher. Die Bilder können das Thema
nicht lesen, deshalb wählst du es einmal. Für die Grafik der Quellen das Dashboard neu erstellen.

**Was ist die Karte „Vom Beobachten zum Eingreifen“ auf *Heute*?** (ab 0.16.2) Nur in der Betriebsart *Nur beobachten*: Mit einem
eingerichteten Gerät sagt sie, in wie vielen Viertelstunden der letzten 7 Tage der Wächter eingegriffen hätte und wie hoch die
Prognose die Grenze höchstens überschritten hat (ab 3 Tagen Beobachtung und mindestens einer solchen Viertelstunde); ohne Gerät
oder wenn alle Geräte auf *Nur beobachten* stehen, zeigt sie, was zu tun ist. Der Wächter stellt nie selbst auf *Aktiv* um. *Hinweis ausblenden* auf der Karte blendet sie aus
(zurück über die Geräteseite, *Konfiguration*). Die Zahlen bleiben in deinem Home Assistant; mit *Anonyme Daten teilen* gehen nur
grobe Klassen mit der Wochenstatistik mit (siehe Anleitung, *Anonyme Nutzungsstatistik*). Keine Karte nach dem Update? Das
Dashboard neu erstellen.

## evcc

**evcc kann den Netzbezug auch auf z. B. 10 kW begrenzen. Was ist der Unterschied?**
evcc begrenzt die Leistung **im Moment**, und nur an seinen Ladepunkten. Abgerechnet wird aber der **Mittelwert der Viertelstunde**.
Der Wächter rechnet mit diesem Mittelwert: Kurze Spitzen (Wasserkocher, Backrohr) gleicht er aus, ohne gleich das Auto zu bremsen.
Er kann außerdem jedes Gerät in Home Assistant einbeziehen, nicht nur die Wallbox.
Wer nur evcc und eine Wallbox hat und eine feste Grenze will, kommt mit evcc aus. Beides geht auch zusammen: Der Wächter setzt dann nur
die Obergrenze in evcc.

**Im Protokoll steht oft „Netzbezug: Dein Sensor zeigt 8,6 kW, evcc zeigt 4,1 kW“, kurz darauf umgekehrt. Ist etwas falsch?**
Nein. Der Wächter regelt immer mit dem Sensor, den du bei ihm als Netzbezug gewählt hast. Springen die Werte so hin und her, liest
evcc den Netzbezug aus einer anderen, verzögerten Quelle (Beispiel aus einer Rückmeldung: evcc vom Anker über die Cloud, der Wächter
direkt vom Smartmeter des Netzbetreibers). Bei Lastsprüngen zeigt dann eine Quelle schon den neuen Wert, die andere noch den alten.
Abhilfe: in evcc denselben Zähler als Netzzähler einstellen wie im Wächter; dann zeigen beide dasselbe.

## Allgemein

**Kann ich den Wächter für einen zweiten Zählpunkt (zweites Haus) doppelt laufen lassen?**
Noch nicht. Der Wächter erlaubt einen Eintrag je Home Assistant, und seine Dienste sprechen immer diesen einen an. Für einen zweiten Zählpunkt: entweder weglassen, oder, wenn beide gemeinsam abgerechnet werden (eine Spitze für beide), die beiden Leistungen in einem Template-Sensor addieren und diesen als Netzleistung eintragen. Mehrere Zählpunkte sind für eine spätere Version geplant (etwa Februar 2027, keine Zusage).

**Braucht der Wächter Internet oder KI?**
Nein. Die Regelung läuft lokal. Nur der Schalter *Nachrichten* (ab 0.16.2) holt Texte aus dem Internet, siehe unten; ohne
Internet bleibt die Karte einfach leer.

**Was macht der Schalter *Nachrichten*?** (ab 0.16.2, standardmäßig an)
Ist er an, holt der Wächter höchstens alle 12 Stunden eine kleine Datei mit kurzen Texten von www.aiwhatelse.eu, zum Beispiel einen
Hinweis auf ein Update oder eine bekannte Störung. Mitgeschickt wird nur der Produktname „waechter“, keine Werte und keine Kennung;
der Webserver sieht wie bei jedem Aufruf deine IP-Adresse. Welche Texte zu dir passen (Wallbox, evcc, Speicher, PV, deine Version),
entscheidet der Wächter bei dir zu Hause. Sie erscheinen auf *Heute* in einer eigenen Karte, nur wenn es etwas gibt. Der Schalter
ist unabhängig von *Anonyme Daten teilen*. Aus (oder die Entität in der Entitätenliste deaktiviert): nichts wird geholt, und die Karte ist sofort weg. Für die Karte das Dashboard nach
dem Update neu erstellen.
