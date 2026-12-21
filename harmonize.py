import sys, csv, io, json, time, urllib.request
MODEL = 'llama3.1:8b'
URL = 'http://localhost:11434/api/chat'
SYSTEM = ('Du bist ein Daten-Assistent fuer ein CRM. Du bekommst EINE Zeile aus einer Excel-Tabelle '
 '(Spalten durch | getrennt) mit Auftragsnummer, Firma, Mailverlauf, Projektsumme usw. '
 'Antworte NUR mit einem JSON-Objekt mit diesen Feldern: '
 'auftragsnummer (String), firma (bereinigter Name ohne Tippfehler/Rechtsform-Varianten, einheitlich), '
 'projektsumme_eur (Zahl, ohne Waehrungszeichen, Punkt als Dezimaltrenner, null wenn unbekannt), '
 'mail_zusammenfassung (max 2 Saetze, Deutsch), '
 'status (offen/angebot/verhandlung/beauftragt/abgeschlossen/unklar), '
 'naechster_schritt (kurz, oder null). Erfinde nichts, was nicht in der Zeile steht.')
def ask(row):
    body = {'model': MODEL, 'stream': False, 'format': 'json',
            'options': {'temperature': 0, 'num_ctx': 16384},
            'messages': [{'role': 'system', 'content': SYSTEM},
                         {'role': 'user', 'content': row}]}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(json.loads(r.read())['message']['content'])
print('=== CRM-Harmonisierung mit ' + MODEL + ' ===')
print('Excel-Zeilen hier einfuegen (Cmd+V), dann Enter und danach Ctrl+D druecken.')
print('Zum Beenden ohne Lauf: Ctrl+C')
print()
text = sys.stdin.read()
rows = [r for r in csv.reader(io.StringIO(text), delimiter=chr(9)) if any(c.strip() for c in r)]
out = open('ergebnis_' + time.strftime('%Y%m%d_%H%M%S') + '.jsonl', 'w')
print(str(len(rows)) + ' Zeilen erkannt. Starte...')
for i, r in enumerate(rows, 1):
    line = ' | '.join(c.strip().replace(chr(10), ' / ') for c in r)
    try:
        res = ask(line)
    except Exception as e:
        res = {'fehler': str(e), 'original': line}
    out.write(json.dumps(res, ensure_ascii=False) + chr(10)); out.flush()
    print('[' + str(i) + '/' + str(len(rows)) + '] ' + json.dumps(res, ensure_ascii=False))
print()
print('Fertig. Datei: ' + out.name + ' in ' + __import__('os').getcwd())
