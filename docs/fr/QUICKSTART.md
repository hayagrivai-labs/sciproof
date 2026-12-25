# Prise en main de SciProof

Cet exemple estime π par la méthode de Monte-Carlo avec une graine fixe. Vous allez
enregistrer l’expérience, la reproduire et insérer le résultat dans un document LaTeX.

## Installer SciProof

Utilisez Python 3.11 ou une version ultérieure. Pour disposer à la fois de la commande
`sciproof` et des fichiers d’exemple, installez le projet depuis les sources dans un
environnement virtuel actif.

```bash
git clone https://github.com/hayagrivai-labs/sciproof.git && cd sciproof
python -m pip install -e ".[dev]"
sciproof --version
```

Exécutez les commandes suivantes à la racine du dépôt, dans ce même environnement.

## Enregistrer l’expérience

```bash
sciproof record --name baseline -- python examples/experiment.py
```

Par défaut, `record` lance trois fois la commande qui suit `--`. Les deux premières
exécutions servent à repérer les fichiers utilisés et à comparer les résultats.
La troisième crée le manifeste `baseline.sciproof.json`.

```bash
sciproof inspect baseline.sciproof.json
```

Vérifiez que le manifeste mentionne le script et `examples/params.json` en entrée,
ainsi que `results.json` et `convergence.csv` en sortie. Avant de le partager,
vérifiez aussi que les journaux enregistrés ne contiennent rien de confidentiel.

## Vérifier les fichiers et reproduire le résultat

```bash
sciproof verify baseline.sciproof.json
```

Cette commande vérifie l’intégrité des fichiers sans exécuter le script. Pour
relancer l’expérience, utilisez la commande suivante uniquement si vous avez lu
le manifeste et faites confiance au code. L’option `--yes` confirme l’exécution.

```bash
sciproof verify baseline.sciproof.json --rerun --yes
```

Avec cet exemple, le résultat attendu est `RESULT: PASS`. Les sorties de la nouvelle
exécution concordent avec celles du manifeste selon les critères de comparaison
enregistrés. Ce contrôle ne garantit pas la validité scientifique de la méthode.

## Exporter l’estimation pour LaTeX

```bash
sciproof export baseline.sciproof.json --format latex -o numbers.tex \
  --value estimationPi examples/out/results.json '$.pi_estimate'
```

SciProof lit le champ `pi_estimate` du fichier JSON et définit la commande
`\estimationPi` dans `numbers.tex`. Chargez ce fichier avec `\input{numbers.tex}`
dans le préambule de votre document, puis utilisez `\estimationPi` dans le texte.

Pour aller plus loin, consultez les guides en anglais sur
[l’enregistrement](../RECORD.md) et [l’export des valeurs](../LIST_AND_EXPORT.md).
