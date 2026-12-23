# Betrieb auf einem eigenen Server in der EU

Ziel: Das CRM läuft auf einem eigenen Server mit Standort in der EU (z. B. Österreich oder Deutschland).
Keine Cloud-Dienste, alle Daten auf diesem Server.

## 1. Server

- Virtueller Server bei einem Anbieter mit Rechenzentrum in der EU und **AVV** (Auftragsverarbeitungsvertrag).
- Größe für 5–7 Nutzer: 2–4 vCPU, 8 GB RAM, 80 GB SSD. Mit lokaler KI (Ollama): 8 vCPU, 32 GB RAM.
- Betriebssystem: aktuelles Debian oder Ubuntu LTS mit automatischen Sicherheitsupdates.
- Nur die Ports 80 und 443 öffnen (Firewall). SSH nur mit Schlüssel, nicht mit Passwort.
- Optional sicherer: Zugriff nur über VPN (z. B. WireGuard) statt offen im Internet.

## 2. Einrichtung

```bash
# auf dem Server
git clone <Repository> ecocan-crm && cd ecocan-crm
cp .env.example .env      # Werte setzen, siehe unten
docker compose up -d --build
```

In `.env` mindestens setzen:

| Variable | Wert |
|---|---|
| `POSTGRES_PASSWORD` | langes Zufallspasswort |
| `ADMIN_LOGIN`, `ADMIN_PASSWORT`, `ADMIN_NAME`, `ADMIN_KUERZEL` | erster Admin (Passwort nach der ersten Anmeldung ändern) |
| `OEFFENTLICHE_URL` | `https://crm.ecocan.at` (Beispiel) |
| `SITZUNG_COOKIE_SECURE` | `true` |
| `*_ADAPTER` | zunächst `test`; erst umstellen, wenn Zugangsdaten und AVV vorliegen (siehe `DATENSCHUTZ.md`) |
| `KARTE_KACHEL_URL` | EU- oder eigener Kachel-Server |
| `TEST_PASSWORT` | im Echtbetrieb **leer lassen**, keine Testnutzer anlegen |

HTTPS: In `frontend/Caddyfile` die Zeile `:80 {` durch den Hostnamen ersetzen (z. B. `crm.ecocan.at {`)
und Port 443 freigeben. Caddy holt das Zertifikat automatisch.

## 3. Bestehende Daten übernehmen

Die drei Excel-Listen werden mit dem Import übernommen (Phase 5, Z-01/Z-02). Ablauf:
1. Excel-Dateien in `daten/` legen (werden nie ins Git-Repository übernommen).
2. Import starten; das CRM erstellt eine **Dubletten-Prüfliste**.
3. Prüfliste freigeben, dann wird endgültig übernommen.

**Stand:** Der Import ist noch nicht gebaut. Bisher ist nur Liste 1 analysiert, und zwar anhand der
Ollama-Ausgabe, nicht der Original-Excel-Datei. Für den Import werden die drei Original-Listen
(anonymisierte Ausschnitte reichen zum Bauen) gebraucht.

## 4. Sicherung

- Täglich automatisch: `scripts/backup.sh` (Datenbank + Dateien) in das Volume `dateien/backups`.
- **Zusätzlich außer Haus** in der EU, verschlüsselt, z. B.:
  ```bash
  gpg --symmetric --cipher-algo AES256 backup.tar   # oder restic/borg mit Verschlüsselung
  ```
- Aufbewahrung festlegen (Einstellung `backup_aufbewahrung_tage`) und ins Löschkonzept aufnehmen.
- Wiederherstellung regelmäßig testen: `scripts/restore.sh`.

## 5. Umzug

Projektordner, `.env` und die zwei Volumes `pgdata` und `dateien` (oder das letzte Backup) auf den neuen
Server kopieren, dann `docker compose up -d`.

## 6. Stand der Prüfung (ehrlich)

- `docker compose up` ist **noch nicht getestet**, weil Docker auf dem Entwicklungs-Mac fehlt
  (bitte OrbStack oder Docker Desktop installieren). Alle Funktionen sind ohne Docker getestet.
- Vor dem Echtbetrieb: Abschnitt 4 und 5 in `DATENSCHUTZ.md` erledigen.
