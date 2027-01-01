# Schnellstart

SciProof zeichnet computergestützte Experimente auf und ermöglicht die Überprüfung der Integrität ihrer Nachweise sowie ihrer Reproduzierbarkeit. Die Ergebnisse werden in einem Evidence-Manifest gespeichert.

## Installation

SciProof benötigt Python 3.11 oder höher.

```bash
pipx install sciproof
# alternativ:
python -m pip install sciproof

sciproof --version
```

## 1. Experiment aufzeichnen

Mit `record` kannst du ein Experiment aufzeichnen. Gib die relevanten Eingabedateien an. Der auszuführende Befehl wird durch `--` getrennt.

```console
sciproof record --name baseline \
    --input examples/experiment.py \
    --input examples/params.json \
    -- python examples/experiment.py
```

SciProof erstellt das Evidence-Manifest `baseline.sciproof.json` mit den aufgezeichneten Nachweisen.

## 2. Integrität überprüfen

Überprüfe, ob die aufgezeichneten Dateien unverändert sind:

```console
sciproof verify baseline.sciproof.json
```

Diese Prüfung führt den aufgezeichneten Befehl nicht erneut aus. Sie überprüft lediglich die Integrität der erfassten Nachweise.

## 3. Experiment erneut ausführen

Um das Experiment erneut auszuführen und die Ergebnisse zu vergleichen, verwende `--rerun`. Mit `--yes` bestätigst du die erneute Ausführung automatisch.

```console
sciproof verify baseline.sciproof.json --rerun --yes
```

SciProof vergleicht die neuen Ergebnisse mit den aufgezeichneten Ergebnissen und gibt ein Urteil aus:

- `PASS` – die durchgeführten Prüfungen wurden bestanden.
- `FAIL` – mindestens eine Prüfung ist fehlgeschlagen.
- `INCONCLUSIVE` – es konnte kein eindeutiges Ergebnis ermittelt werden.

## 4. Ergebnisse nach LaTeX exportieren

Du kannst aufgezeichnete Ergebnisse in LaTeX exportieren, um sie in wissenschaftlichen Publikationen zu verwenden.

```console
sciproof export baseline.sciproof.json --format latex -o values.tex --value piEstimate examples/out/results.json '$.pi_estimate'
```

Die exportierten Werte können in LaTeX-Dokumenten verwendet werden. Mit `--value` exportierst du zusätzlich einen konkreten Wert aus einer deklarierten Ausgabedatei.

## Weitere Informationen

- [README](../../README.md)
- [Manifest-Format](../MANIFEST.md)
- [Vergleichsregeln](../COMPARISON.md)
- [Berichte](../REPORT.md)
