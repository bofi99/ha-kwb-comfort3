# KWB Comfort 3 (RS485 / TCP) für Home Assistant

Custom-Integration für **KWB-Heizungen mit Comfort-3-Steuerung** (RS485-Bus an Port 25 über einen RS485-zu-Ethernet-Adapter wie z. B. Waveshare RS485-TO-ETH oder USR-TCP232).

Im Gegensatz zur älteren Home-Assistant-Standard-Integration (`pykwb`) dekodiert diese Integration die **95-Byte-`SENSE`- (`0x20`)** und **29-Byte-`CTRL`-Telegramme (`0x21`)** inkl. `0x02 0x00`-Byte-Stuffing, benötigt keine externen Python-Pakete und verbindet sich bei Verbindungsabbrüchen automatisch neu.

---

## Voraussetzungen & Hardware-Einstellungen

- **KWB Comfort 3** angeschlossen über **RS485 (Port 25)** an einen RS485-TCP-Adapter (z. B. Waveshare RS485-TO-ETH)
- **Adapter-Einstellungen:**
  - **Work Mode:** `TCP Server`
  - **Port:** z. B. `4196`
  - **Baud Rate:** `19200`
  - **Data Bits:** `8` | **Parity:** `None` | **Stop Bits:** `1` (`8N1`)
  - **Flow Control:** `None`
  - **Protocol / Modbus Conversion:** `None` (reiner transparenter TCP-Stream)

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

## Fehlerbehebung

- **Alle Sensoren bleiben `unavailable`:**
  - Prüfe im Adapter: `19200 8N1`, Modus `TCP Server`, `Protocol: None`.
  - Falls am Adapter keine Daten ankommen: RS485-Adern **A und B tauschen**.
  - Stelle sicher, dass kein anderer Client (z. B. PuTTY oder die alte `platform: kwb`-Integration) die einzige TCP-Verbindung des Adapters blockiert.
