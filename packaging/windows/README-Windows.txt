TiRail für Windows (portabel)
=============================
Copyright (c) 2026 Taxis Instruments

Keine Installation nötig: Ordner entpacken und starten.

TiRail.exe
    Qt-Oberfläche. Oben die Adresse des TiRail-Servers eintragen,
    z. B. raspberrypi.local:8080 (der Server läuft normalerweise auf dem Pi).

TiRail-Server.exe
    Der Server zum Ausprobieren am PC. Unter Windows gibt es kein SocketCAN
    und keinen I2C-Bus, darum laufen Gleisbox und Hardware hier immer im
    Simulationsmodus. Beim ersten Start entsteht config.json neben der EXE.
    Danach im Browser http://localhost:8080/ öffnen oder TiRail.exe mit
    localhost:8080 verbinden.

Windows-Firewall: Beim ersten Start des Servers fragt Windows nach dem
Netzwerkzugriff. Für den Zugriff von anderen Geräten "Private Netzwerke"
erlauben.

Anleitung und Quelltext: https://github.com/franzhefekranz/tirail
