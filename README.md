# Nussbaum Therm-Control for Home Assistant (local only)

[![Validate](https://github.com/gmb2012/ha-nussbaum-thermcontrol/actions/workflows/validate.yml/badge.svg)](https://github.com/gmb2012/ha-nussbaum-thermcontrol/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)

> **Beta.** Runs in the author's home since September 2026 with two base stations (firmware 4.3-6.10).
> Other setups are untested, feedback is welcome.

Unofficial Home Assistant integration for the **Nussbaum Therm-Control** floor heating controller.
It talks **directly to the base station in your own network**:

- no Nussbaum account and no internet connection needed
- it never contacts `connect.nussbaum.ch`
- values are read every 60 s

> **Disclaimer:** This project is not affiliated with, endorsed by or supported by R. Nussbaum AG or
> Oblamatik AG. "Nussbaum" and "Therm-Control" are trademarks of their respective owners. The local
> API is undocumented and may change with any firmware update. Use at your own risk.

*Deutsch weiter unten.*

## Schedules come from Home Assistant, not from the cloud

This integration **does not read or write the weekly profiles** of the Nussbaum app, and that is
intentional. In the author's tests the base station only applied profile changes made through the
Nussbaum cloud; changes sent to it locally were confirmed but not applied. So the schedule belongs in
Home Assistant:

1. Set the select **Profile mode** of the base station to **Manual**. Otherwise the station's own
   weekly profile overwrites your temperatures at its next switching time. The setpoints may jump
   when you switch, because the station goes back to its stored manual values.
2. Create a **schedule** helper per room (Settings → Devices & services → Helpers). Give each block
   the additional data `temperature: 22`.
3. Let an automation set the temperatures:

```yaml
alias: Heating schedule
mode: queued
triggers:
  - trigger: state
    entity_id:
      - schedule.heating_living_room
  - trigger: state
    entity_id:
      - select.therm_control_ground_profile_mode
      - select.therm_control_ground_operating_mode
    not_from:
      - unavailable
      - unknown
  - trigger: homeassistant
    event: start
  - trigger: time_pattern   # catches up if the station was briefly unreachable
    minutes: /30
conditions:
  - condition: state
    entity_id: select.therm_control_ground_operating_mode
    state: heating
actions:
  - action: climate.set_temperature
    target:
      entity_id: climate.living_room_ground
    data:
      # temperature of the current block, otherwise 19 °C
      temperature: "{{ state_attr('schedule.heating_living_room', 'temperature') | float(19) }}"
```

With this automation, a temperature set by hand is replaced after 30 minutes at the latest. Leave out
the `time_pattern` trigger if it should last until the next block (or the next restart of Home
Assistant). If Home Assistant is down, the
rooms keep their last temperature.

## Installation (HACS custom repository)

1. HACS → three-dot menu → **Custom repositories**
2. Add `https://github.com/gmb2012/ha-nussbaum-thermcontrol`, category **Integration**
3. Install **Nussbaum Therm-Control**, restart Home Assistant (2026.11 or newer)
4. Settings → Devices & services → **Add integration** → *Nussbaum Therm-Control*, enter the IP address
   of the base station. Repeat this for every base station.

Give the base station a fixed IP address in your router. If it changes anyway, use **Reconfigure** in
the menu of the integration entry.

## Entities

| Entity | Per | Description |
|---|---|---|
| Climate | Room | Current and target temperature (16 to 30 °C) |
| Binary sensor *Battery* | Room | On when the station reports a weak thermostat battery |
| Sensor *Battery level*, *Signal strength* | Room | Raw levels as reported by the station |
| Select *Operating mode* | Station | Heating / Cooling / Standby, for all rooms of the station |
| Select *Profile mode* | Station | Manual / Weekly profile of the station / Setback |
| Binary sensor *Problem* | Station | On when the station reports errors, e.g. risk of condensation; texts in the attribute `errors`, numbers in `codes` |

## Known limits

- **Password:** stations with a password are not supported. Without one, everybody in your network can
  change the temperatures.
- **Cooling:** switching the mode works, but the author has not cooled with it for a longer time yet.
- **Error messages:** numbers and texts come from the station's own web page; the author's stations have
  not reported a real error so far.
- **Several base stations behind one address:** all rooms appear, but the mode selects and the *Problem*
  sensor exist only for the first station. Only tested with simulated data. Stations with their own
  address, the usual case, are added one by one and fully supported.
- **New rooms** appear after reloading the integration.
- **Valve position and "currently heating"** are not available through this API.
- Heating and cooling cannot be switched per room; the station only knows one mode.

## Reporting a problem

Please attach the diagnostics file (Settings → Devices & services → Nussbaum Therm-Control →
three-dot menu → **Download diagnostics**). Names, addresses and serial numbers are removed.

## Deutsch

Inoffizielle Home-Assistant-Integration für die Fussbodenheizungs-Regelung **Nussbaum Therm-Control**.
Sie spricht **direkt mit der Basisstation im eigenen Netzwerk**: kein Nussbaum-Konto, kein Internet,
kein Zugriff auf `connect.nussbaum.ch`. **Kein Zusammenhang mit R. Nussbaum AG oder Oblamatik AG**; die
lokale Schnittstelle ist nicht dokumentiert und kann sich mit jedem Firmware-Update ändern.

**Der Zeitplan kommt aus Home Assistant, nicht aus der Cloud.** Die Wochenprofile der Nussbaum-App
werden bewusst weder gelesen noch geschrieben. So geht es:

1. Auswahl **Profilmodus** der Basisstation auf **Manuell** stellen. Sonst überschreibt das
   Wochenprofil der Station die Temperaturen beim nächsten Schaltpunkt. Beim Umstellen können die
   Sollwerte kurz springen.
2. Pro Raum einen Helfer **Zeitplan** anlegen und jedem Block die Zusatzdaten `temperature: 22` geben.
3. Die Automation aus dem Beispiel oben übernehmen und die Entitäten anpassen.

- **Installation:** HACS → *Benutzerdefinierte Repositories* → URL dieses Repos, Kategorie
  *Integration* → installieren → HA neu starten (mindestens 2026.11) → Integration hinzufügen und die
  IP-Adresse der Basisstation eingeben, für jede Station einmal.
- **Entitäten:** je Raum Thermostat, Batteriewarnung, Batteriestufe und Signalstärke; je Station
  Betriebsmodus, Profilmodus und Problem (Fehlermeldungen der Station).
- **Grenzen:** Stationen mit Passwort werden nicht unterstützt; Ventilstellung und „heizt gerade“
  liefert die Schnittstelle nicht; Heizen/Kühlen gilt immer für die ganze Station.

## Development

```bash
pip install -r requirements_test.txt
ruff check .
pytest --cov=custom_components/nussbaum_thermcontrol
```

## License

MIT, see [LICENSE](LICENSE).
