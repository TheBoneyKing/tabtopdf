# TabToPDF

Met en page une tablature d'accords (texte) et l'exporte en PDF, avec les réglages de ton choix :
police à chasse fixe, 1 ou 2 colonnes, papier A4/Letter, portrait/paysage, marges, interligne,
couleur des accords, numéros de page, aperçu avant export.

Deux versions, qui partagent les mêmes réglages :

| Dossier | Quoi | Pour qui |
|---|---|---|
| [`extension/`](extension) | Extension Brave / Chrome / Edge (chargée en local) | le plus simple : lit la page déjà ouverte |
| [`app/`](app) | Application Windows (Python + interface sombre, `.exe` constructible) | à partir d'un lien |

> **Usage personnel uniquement.** Ce dépôt ne contient aucune tablature ni aucune parole : l'outil se
> contente de mettre en page ce que *ton* navigateur affiche déjà. Il n'est ni affilié à, ni approuvé par
> Ultimate Guitar ou les ayants droit des morceaux. Respecte les conditions d'utilisation des sites et le droit
> d'auteur, et ne redistribue pas les PDF obtenus. Les noms de marques sont cités à titre purement descriptif.

## Extension (Brave / Chrome / Edge)

1. Ouvre `brave://extensions` (ou `chrome://extensions`) et active le **Mode développeur**.
2. **Charger l'extension non empaquetée**, puis choisis le dossier `extension/`.
3. Ouvre une tablature (accords) et clique sur l'icône de l'extension.
4. Une page de mise en page s'ouvre : l'aperçu est paginé et suit tes réglages en direct.
5. **Télécharger le PDF** (export direct) ou **Boîte d'impression…** (choisis « Enregistrer au format PDF »).

Réglage optionnel, désactivé par défaut : *Ouvrir TabToPDF au clic sur le bouton PDF du site*, avec en plus
un téléchargement direct sans aperçu. Si aucun bouton PDF n'est reconnu sur la page, un petit bouton
« TabToPDF » apparaît en bas à droite.

**Permissions demandées**

- `activeTab` + `scripting` : lire le texte de la tab dans l'onglet sur lequel tu cliques.
- `storage` : mémoriser tes réglages (en local).
- `debugger` : produire le PDF d'un clic via la commande d'impression du navigateur. Brave affiche brièvement
  un bandeau « débogage ». Si ça échoue, l'extension ouvre la boîte d'impression normale.
- Script de contenu sur `tabs.ultimate-guitar.com` : uniquement pour l'option « bouton PDF du site » et le bouton de secours.

## Application Windows

Prérequis : Python **3.10.1 ou plus récent** (3.10.0 est bugué avec PyInstaller) et Edge ou Chrome.

```bat
cd app
pip install -r ..\requirements.txt
python tab2pdf_gui.py
```

Colle le lien d'une tab, règle le format, clique sur **Aperçu** puis **Créer le PDF**. Les PDF vont dans
`Documents\TabsPDF`, les réglages sont mémorisés dans `.tabtopdf.json` (dossier utilisateur).

En ligne de commande :

```bat
python tab2pdf.py "https://tabs.ultimate-guitar.com/tab/artiste/titre-chords-123456" --cols 2 --landscape --font Consolas --size 9
python tab2pdf.py --list-fonts
```

**Construire l'exe** : double-clique sur `app\build.bat` (résultat : `app\dist\TabToPDF.exe`, autonome).

## Limites connues

- La lecture de la page repose sur la structure actuelle du site (`.js-tab-text`, accords dans `span[data-name]`).
  Si le site change, la récupération peut casser. Une détection d'accords par motif sert de secours.
- Seules les polices à chasse fixe conviennent (sinon l'alignement accords/paroles est perdu).
- Pas de transposition, pas de traitement par lots.

## Confidentialité

Aucune donnée n'est envoyée nulle part : pas de télémétrie, pas de serveur. L'extension ne lit que l'onglet sur
lequel tu cliques (ou la page de tab si l'option du bouton PDF est activée). L'application ne charge que le lien
que tu lui donnes.

## Avertissement

Ce projet a été entièrement généré par une intelligence artificielle (Claude, développé par Anthropic) à la
demande de son éditeur, qui l'a publié tel quel. Il n'a pas été testé sur toutes les pages ni dans tous les
environnements et peut contenir des erreurs. Il est fourni « en l'état », sans aucune garantie, et tu l'utilises
à tes propres risques. L'éditeur du dépôt n'est responsable ni du fonctionnement du programme, ni des dommages
éventuels, ni de l'usage qui en est fait. Chaque utilisateur est seul responsable du respect des conditions
d'utilisation des sites visités et du droit d'auteur.

## Licence

[GNU AGPL-3.0](LICENSE). L'aperçu de l'application utilise PyMuPDF, lui-même sous AGPL-3.0 (ou licence commerciale).
