# Plate & Face Recognition for Home Assistant 🚗👤

High-performance, ultra-lightweight License Plate and Facial Recognition integration for Home Assistant, specifically optimized for **Home Assistant Yellow (Raspberry Pi CM4)** and **Eufy Kameras**.

---

## ⚡ Highlights & Performance

* **Ultra-schnell (< 100 ms Reaktionszeit):** Nutzt leichtgewichtige, ARM64-optimierte ONNX-Modelle (**YuNet**, **MobileFaceNet** & **Fast-ALPR**).
* **Perfekt für Eufy & Akku-Kameras (Zero-Idle-CPU):** Durch den **Motion-Triggered Burst-Modus** wird die Erkennung nur aktiv, wenn der Bewegungssensor der Eufy-Kamera (`binary_sensor.eufy_...`) Bewegung meldet. Es werden 3–4 Frames in schneller Folge analysiert – akkuschonend und extrem treffsicher.
* **Personen-Zuordnung:**
  * **Kennzeichen zu Person:** Weist Kennzeichen wie `B-MW 1234` einer Person (z.B. *Max Mustermann*) zu.
  * **Gesichter zu Person:** Liest Referenzfotos aus `/config/faces/<Personenname>/*.jpg` ein. Embeddings werden beim Start gecacht, sodass Neustarts sekundenschnell sind.
* **Native Home Assistant Integration:**
  * **Device Trigger** im Automations-Editor (ohne YAML konfigurierbar).
  * **Sensoren:** `sensor.<kamera>_last_plate`, `sensor.<kamera>_last_person`.
  * **Bild-Entität:** `image.<kamera>_latest_annotated_snapshot` mit Bounding-Boxes und Namen.
  * **Events:** `plate_face_recognition_detection` mit allen Metadaten für komplexe Automationen.

---

## 📂 Vorbereitung: Gesichter-Ordner

Erstelle im Home Assistant Konfigurationsverzeichnis (`/config`) einen Ordner namens `faces`:

```text
/config/
└── faces/
    ├── Max_Mustermann/
    │   ├── portrait_1.jpg
    │   └── portrait_2.jpg
    └── Anna_Schmidt/
        └── foto.png
```

* Pro Person ein Unterordner mit 1–3 klaren Porträtfotos (gut ausgeleuchtet, Blick zur Kamera).
* Unterstützte Formate: `.jpg`, `.jpeg`, `.png`, `.webp`.

---

## ⚙️ Einrichtung in Home Assistant

1. Starte Home Assistant neu.
2. Gehe zu **Einstellungen** ➡️ **Geräte & Dienste** ➡️ **Integration hinzufügen**.
3. Suche nach **Plate & Face Recognition**.
4. Wähle deine Einstellungen:
   * **Kamera-Entität:** z.B. `camera.eufy_einfahrt`
   * **Auslöser / Bewegungssensor:** z.B. `binary_sensor.eufy_einfahrt_motion`
   * **Modus:** *Motion-Triggered Burst (Eufy / Battery)* oder *Periodic Interval*
5. Nach dem Hinzufügen kannst du unter **Konfigurieren** (Zahnrad / Optionen):
   * Kennzeichen zu Personen zuordnen (Format pro Zeile: `KENNZEICHEN: Name`, z.B. `B MW 1234: Max Mustermann`)
   * Schwellenwerte für Gesichter und Kennzeichen feintunen.

---

## 🤖 Beispiel-Automationen

### 1. Garagentor öffnen bei bekanntem Kennzeichen

```yaml
alias: "Einfahrt: Garagentor für Max öffnen"
trigger:
  - platform: event
    event_type: plate_face_recognition_detection
    event_data:
      camera_entity: camera.eufy_einfahrt
      detection_type: plate
      person: "Max Mustermann"
action:
  - service: cover.open_cover
    target:
      entity_id: cover.garagentor
  - service: notify.persistent_notification
    data:
      title: "Willkommen zuhause"
      message: "Kennzeichen von Max Mustermann erkannt. Garage öffnet."
```

### 2. Begrüßung bei erkanntem Gesicht an der Haustür

```yaml
alias: "Haustür: Sprachansage bei bekanntem Gesicht"
trigger:
  - platform: event
    event_type: plate_face_recognition_detection
    event_data:
      camera_entity: camera.eufy_haustuer
      detection_type: face
      known: true
action:
  - service: tts.speak
    target:
      entity_id: tts.piper
    data:
      media_player_entity_id: media_player.flur_speaker
      message: "Hallo {{ trigger.event.data.person }}, willkommen zuhause!"
```

### 3. Alarm bei fremdem Kennzeichen

```yaml
alias: "Einfahrt: Unbekanntes Fahrzeug nachts erkannt"
trigger:
  - platform: event
    event_type: plate_face_recognition_detection
    event_data:
      camera_entity: camera.eufy_einfahrt
      detection_type: plate
      known: false
condition:
  - condition: time
    after: "23:00:00"
    before: "06:00:00"
action:
  - service: notify.mobile_app_smartphone
    data:
      title: "Unbekanntes Fahrzeug gesichtet!"
      message: "Kennzeichen: {{ trigger.event.data.plate }}"
      data:
        image: "/api/image_proxy/image.eufy_einfahrt_latest_annotated_snapshot"
```

---

## 🛠️ Manuelle Dienste (Developer Tools)

* **`plate_face_recognition.scan_camera`**: Führt sofort einen Einzelscan auf einer Kamera durch.
* **`plate_face_recognition.reload_faces`**: Lädt geänderte/neue Fotos aus dem `faces/`-Ordner neu ein.
* **`plate_face_recognition.register_plate`**: Verknüpft dynamisch ein neues Kennzeichen mit einer Person.
