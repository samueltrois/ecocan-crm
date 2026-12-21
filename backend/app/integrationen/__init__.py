"""Adapter für Fremdsysteme (docs/architektur.md, Abschnitt 2).

Jede Integration hat eine Schnittstelle und eine Implementierung `test` (deterministisch, ohne
Netz). Die Auswahl erfolgt per Umgebungsvariable `<NAME>_ADAPTER`.
"""


class AdapterNichtKonfiguriert(Exception):
    """Der gewählte Adapter ist (noch) nicht eingerichtet; die API antwortet mit 503."""

    def __init__(self, dienst: str, adapter: str, meldung: str):
        super().__init__(meldung)
        self.dienst = dienst
        self.adapter = adapter
        self.meldung = meldung
