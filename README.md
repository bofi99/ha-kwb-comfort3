# KWB Comfort 3 (RS485 / TCP) für Home Assistant

Custom-Integration für **KWB-Heizungen mit Comfort-3-Steuerung** (RS485-Bus an Port 25 über einen RS485-zu-Ethernet-Adapter wie z. B. Waveshare RS485-TO-ETH oder USR-TCP232).

Im Gegensatz zur älteren Home-Assistant-Standard-Integration (`pykwb`) dekodiert diese Integration die **95-Byte-`SENSE`- (`0x20`)** und **29-Byte-`CTRL`-Telegramme (`0x21`)** inkl. `0x02 0x00`-Byte-Stuffing, benötigt keine externen Python-Pakete und verbindet sich bei Verbindungsabbrüchen automatisch neu.

### Getestet mit
- **Kesseltyp:** KWB Easyfire EF2 GS 15 (Steuerung Comfort 3)
- **Softwareversion:** `KWBEF 3.119.1`

---

## Voraussetzungen & Hardware-Einstellungen

- **KWB Comfort 3** angeschlossen über **RS485 (Port 25)** an einen RS485-TCP-Adapter (z. B. [Waveshare RS485-TO-ETH auf Amazon](https://www.amazon.de/dp/B0BGHVRMPJ?th=1))
- **Adapter-Einstellungen:**
  - **Work Mode:** `TCP Server`
  - **Port:** z. B. `4196`
  - **Baud Rate:** `19200`
  - **Data Bits:** `8` | **Parity:** `None` | **Stop Bits:** `1` (`8N1`)
  - **Flow Control:** `None`
  - **Protocol / Modbus Conversion:** `None` (reiner transparenter TCP-Stream)

> **Erste Inbetriebnahme (Waveshare):** Für die erstmalige Einrichtung empfiehlt sich das kostenlose Windows-Tool **VirCom** (auf der Waveshare-Wiki-Seite zum Adapter erhältlich). Damit wird der Adapter automatisch im Netzwerk gefunden – dort lässt sich die gewünschte IP-Adresse (oder DHCP) vergeben sowie Modus (`TCP Server`), Port (`4196`) und serielle Schnittstelle (`19200, 8N1`) bequem einstellen. Danach ist der Adapter auch direkt über sein Webinterface erreichbar.

---

## Verkabelung (KWB Comfort 3 → Waveshare RS485-TO-ETH)

Der Anschluss erfolgt an **Port 25** (RS485-Bus / Fernbedienungsanschluss) der KWB Comfort 3. Die RS485-Datenverbindung wird als reine 2-Draht-Leitung (ohne RS485-GND/Erde) geführt; der Waveshare kann direkt über die 24V-DC-Fernbedienungsversorgung gespeist werden:

| KWB Comfort 3 (Port 25 / BUS) | Waveshare RS485-TO-ETH | Hinweis |
|---|---|---|
| **RS485 A (+)** | **A (485+)** | Datenleitung A |
| **RS485 B (-)** | **B (485-)** | Datenleitung B |
| **24V DC (FB-Versorgung +)** | **V+ / 24V (+)** | Spannungsversorgung positiv |
| **GND (FB-Versorgung -)** | **V- / GND (-)** | Spannungsversorgung negativ |

> **Hinweis:** Polarität bei 24V DC (`+`/`-`) beachten und niemals 24V auf die RS485-Klemmen (`A`/`B`) legen. Falls keine Daten ankommen (ACT-LED blinkt nicht), einfach **A und B** tauschen.

<img src="images/kwb_port25.jpg" alt="KWB Comfort 3 Anschluss Bus/24VDC FB-Versorgung (Port 25)" width="350" />

---

## Installation

### Variante 1: Über Home Assistant Marketplace / HACS (empfohlen)

1. Öffne in Home Assistant **Einstellungen → Marketplace** (bzw. **HACS**).
2. Klicke oben rechts auf das Menü (**⋮**) → **Benutzerdefinierte Repositorys** (*Custom repositories*).
3. Füge die URL dieses GitHub-Repositorys ein und wähle als Kategorie **Integration**.
4. Suche nach **KWB Comfort 3 (RS485/TCP)** und installiere die Integration.
5. Konfiguriere die Integration in der `configuration.yaml` (siehe unten) und **starte Home Assistant neu**.

### Variante 2: Manuelle Installation (Samba / File Editor)

1. Lade dieses Repository herunter (Code → Download ZIP) und entpacke es.
2. Kopiere den Ordner `custom_components/kwb_comfort3` in dein Home-Assistant-Verzeichnis `/config/custom_components/kwb_comfort3`, sodass die Dateien direkt dort liegen:
   ```text
   /config/custom_components/kwb_comfort3/
     ├── __init__.py
     ├── binary_sensor.py
     ├── const.py
     ├── manifest.json
     └── sensor.py
   ```
3. Ergänze deine `configuration.yaml` (siehe unten) und **starte Home Assistant neu**.

---

## Konfiguration (`configuration.yaml`)

Füge folgenden Block ganz links (ohne Einrückung) in deine `configuration.yaml` ein und ersetze die IP-Adresse durch die deines RS485-Adapters:

```yaml
kwb_comfort3:
  host: 192.168.178.XXX
  port: 4196
  # Optional: Kalibrierung der Pellet-Verbrauchsschätzung
  pellet_kg_per_hour: 12.0   # kg/h bei 100 % Dauerlauf der Einschubschnecke (Standard: 12.0)
  pellet_kwh_per_kg: 4.3     # Thermischer Heizwert in kWh/kg inkl. Wirkungsgrad (Standard: 4.3)
```

### Kalibrierung der Pellet-Verbrauchsschätzung
Der Verbrauch wird laufend über das Verhältnis `Einschubzeit / Periodendauer` der Förderschnecke integriert. Vergleiche nach 1–2 Wochen den aufsummierten Wert (`KWB Pelletverbrauch Gesamt`) mit der Verbrauchsanzeige an deiner KWB-Steuerung und passe den Faktor einmalig an:

```text
neuer_pellet_kg_per_hour = alter_wert × (KWB_Anzeige_kg / HA_Anzeige_kg)
```

> **Hinweis:** Falls du zuvor die eingebaute Integration `sensor: - platform: kwb` eingetragen hattest, entferne diesen Block vorher, damit nur eine TCP-Verbindung zum RS485-Adapter offen ist.

Danach **Home Assistant neu starten**. *(Beim ersten „Konfiguration prüfen“ vor dem Neustart kann die Warnung `Integration 'kwb_comfort3' not found` erscheinen – das ist normal, weil Home Assistant neue Custom-Integrationen erst beim Neustart einliest.)*

---

## Bereitgestellte Entitäten

### Sensoren (`sensor.*`)
| Entität | Beschreibung | Einheit |
|---|---|---|
| `KWB Kessel Temperatur` | Kesseltemperatur | °C |
| `KWB Kessel Rücklauf Temperatur` | Kessel-Rücklauftemperatur | °C |
| `KWB Rauchgastemperatur` | Abgas-/Rauchgastemperatur | °C |
| `KWB Puffer 1 (oben) Temperatur` | Pufferspeicher oben | °C |
| `KWB Puffer 2 (unten) Temperatur` | Pufferspeicher unten | °C |
| `KWB Boiler 0 Temperatur` | Warmwasserboiler | °C |
| `KWB HK1 Vorlauf Temperatur` | Heizkreis 1 Vorlauf | °C |
| `KWB Außentemperatur` | Außentemperatur | °C |
| `KWB CPU Temperatur` | Temperatur der Steuerung | °C |
| `KWB Photodiode` | Flammüberwachung / Photodiode | — |
| `KWB Unterdruck` | Feuerraum-Unterdruck | mbar |
| `KWB Drehzahl Saugzug` | Ist-Drehzahl Saugzuggebläse | rpm |
| `KWB Drehzahl Lüfter` | Ist-Drehzahl Lüfter | rpm |
| `KWB Saugzug Soll` | Sollwert Saugzug | % |
| `KWB Lüfter Soll` | Sollwert Lüfter | % |
| `KWB Pumpe Puffer` | Drehzahl/Leistung Puffer-/Kesselpumpe | % |
| `KWB Periodendauer Hauptantrieb` | Zykluszeit Einschubschnecke | s |
| `KWB Einschubzeit Hauptantrieb` | Laufzeit Einschubschnecke pro Zyklus | s |
| `KWB Einschub Anteil` | Berechnetes Verhältnis Einschubzeit / Periodendauer | % |
| `KWB Pelletverbrauch Aktuell` | Geschätzter aktueller Pelletverbrauch | kg/h |
| `KWB Heizleistung Geschätzt` | Geschätzte thermische Kesselleistung | kW |
| `KWB Pelletverbrauch Heute` | Geschätzter Tagesverbrauch (setzt um Mitternacht zurück) | kg |
| `KWB Pelletverbrauch Gesamt` | Geschätzter Gesamtverbrauch (neustartfest, `total_increasing`) | kg |
| `KWB Raw CTRL` / `KWB Raw SENSE` | Roh-Telegramme als Hex (Diagnose) | — |

### Binärsensoren (`binary_sensor.*`)
- **Pumpen & Mischer:** Puffer Pumpe, Boiler Pumpe, HK1 Pumpe, HK2 Pumpe, HK1 Mischer Auf/Zu, HK2 Mischer Auf/Zu, Rücklaufmischer Auf/Zu
- **Brenner & Antriebe:** Kessel Hauptrelais, Hauptschütz, Hauptantrieb, Hauptantrieb Impuls, Saugzug, Zündung, Drehrost, Reinigung, Entaschung, Raumaustragung, Raumaustragung Saugturbine
- **Sicherheit & Status:** Keine Störung, Aschebehälter OK, Füllstandssensor, Türkontakt, Sicherheitsthermostat

---

## Fertiges Dashboard importieren

In [`examples/dashboard_heizung.yaml`](examples/dashboard_heizung.yaml) liegt eine fertige Dashboard-Vorlage (2 Ansichten: **Übersicht** & **Pumpen & Status**, inkl. 24h-Temperaturverlauf und Pelletverbrauch):

1. In Home Assistant unter **Einstellungen → Dashboards → Dashboard hinzufügen** ein neues Dashboard anlegen (z. B. Titel `Heizung`, Icon `mdi:fire`).
2. Das neue Dashboard öffnen → oben rechts auf **Stift (Bearbeiten)** → **⋮ → Raw-Konfigurationseditor**.
3. Den kompletten Inhalt von `examples/dashboard_heizung.yaml` einfügen und auf **Speichern** klicken.

<p>
  <img src="images/Screenshot_Dashboard1.png" alt="KWB Heizung Dashboard – Übersicht" width="450" />
  <img src="images/Screenshot_Dashboard2.png" alt="KWB Heizung Dashboard – Pumpen & Status" width="450" />
</p>

---

## Fehlerbehebung

- **Alle Sensoren bleiben `unavailable`:**
  - Prüfe im Adapter: `19200 8N1`, Modus `TCP Server`, `Protocol: None`.
  - Falls am Adapter keine Daten ankommen: RS485-Adern **A und B tauschen**.
  - Stelle sicher, dass kein anderer Client (z. B. PuTTY oder die alte `platform: kwb`-Integration) die einzige TCP-Verbindung des Adapters blockiert.

---

## Danksagung & Quellen (Credits)

Ein großes Dankeschön an die Community und die bestehenden KWB-Projekte, ohne deren Vorarbeit diese Integration nicht möglich gewesen wäre:

- **[alangibson/pykwb](https://github.com/alangibson/pykwb)** & die von ihm zusammengestellte **[KWB-RS485-Protokolltabelle (Google Sheets)](https://docs.google.com/spreadsheets/d/10MINhWYiCHi0YkDenoOcgA2ugiFmbXnZF5QooIOe2X0/edit?usp=sharing)** – maßgebliche Referenz für die Byte-Offsets, Skalierungen und Bitmasken der `0x20`- (`SENSE`) und `0x21`- (`CTRL`) Telegramme.
- **[Mikrocontroller.net – KWB Kessel RS485 Protokoll](https://www.mikrocontroller.net/topic/274137)** – grundlegende Analyse des KWB-Comfort-3-Busprotokolls (Framing & Byte-Stuffing).
- **[bimbar/pykwb](https://github.com/bimbar/pykwb)** – Pionierarbeit für die KWB-Anbindung an Home Assistant.

---

## Hinweis & Haftungsausschluss (Disclaimer)

- Diese Integration, die Dashboard-Vorlage und die Dokumentation wurden mit Hilfe von **Gemini** erstellt.
- Es handelt sich um ein **inoffizielles Community-Projekt**, das in keiner Verbindung zur KWB Energiesysteme GmbH steht und von KWB weder unterstützt noch geprüft wird.
- Die Nutzung der Software sowie sämtliche Arbeiten an der Verkabelung erfolgen **auf eigene Gefahr**. Es wird keinerlei Gewährleistung oder Haftung für etwaige Schäden an der Heizungsanlage, Steuerung, Hardware oder für fehlerhafte Mess-/Verbrauchswerte übernommen.
- Die Integration arbeitet **rein lesend** (passives Mithören auf dem RS485-Bus) und sendet keine Steuerbefehle an die Heizung.

