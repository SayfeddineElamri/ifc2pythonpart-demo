# IFC2PythonPart — démo

**Convertir un objet d'une maquette IFC en PythonPart Allplan, automatiquement.**

*Turn an IFC object into a parametric Allplan PythonPart — no manual remodelling.*

![tests](https://github.com/SayfeddineElamri/ifc2pythonpart-demo/actions/workflows/tests.yml/badge.svg)
![python](https://img.shields.io/badge/python-3.10%2B-blue)

---

## Le problème

Un projet BIM fait rarement tourner un seul logiciel. Les charpentiers livrent en
Tekla, les architectes en Revit, le gros œuvre modélise sous Allplan. L'IFC sert
de passerelle — mais un IFC importé dans Allplan arrive comme un bloc mort : pas
d'attributs exploitables, pas de cotes modifiables, rien qui entre dans une
bibliothèque d'objets.

Résultat, en pratique : **on remodélise à la main**. Une platine, un goujon, une
réservation, un insert. Objet par objet, projet après projet.

Cet outil supprime cette étape.

```
   objet IFC                     IFC2PythonPart                    Allplan
┌────────────────┐            ┌──────────────────┐         ┌────────────────────┐
│ IfcPlate       │            │  tessellation    │         │  .py   géométrie   │
│ IfcMechanical- │  ───────▶  │  nettoyage       │ ──────▶ │  .pyp  palette     │
│ Fastener …     │            │  mesures         │         │        cotes +     │
│ + Psets        │            │  génération      │         │        attributs   │
└────────────────┘            └──────────────────┘         └────────────────────┘
```

## Aperçu

L'outil écrit aussi un aperçu 3 vues, pour vérifier le résultat sans ouvrir
Allplan :

![Aperçu de la platine](docs/preview_platine.svg)

![Aperçu du goujon](docs/preview_goujon.svg)

## Démarrage rapide

```bash
pip install -r requirements.txt

# 1. fabriquer un IFC de démonstration (géométrie inventée, aucune donnée réelle)
python make_sample_ifc.py examples/sample_insert.ifc

# 2. voir ce qu'il contient
python ifc2pythonpart.py examples/sample_insert.ifc --list

# 3. tout convertir, avec aperçu SVG
python ifc2pythonpart.py examples/sample_insert.ifc --all -o out --preview
```

```
Platine 240x180x15  [IfcPlate]
  encombrement : 240.0 x 180.0 x 15.0 mm
  volume       : 648.0 cm3   surface : 990.0 cm2
  maillage     : 8 sommets / 12 triangles
  -> out/Platine_240x180x15.py
  -> out/Platine_240x180x15.pyp
```

Les fichiers déjà générés sont dans [`examples/output/`](examples/output) : on peut
lire le résultat sans rien lancer.

## Ce que produit l'outil

**`<objet>.py`** — le script PythonPart. Il reconstruit la géométrie face par
face avec l'API Allplan, sous une matrice d'échelle pilotée par la palette :

```python
MODEL_SIZE = (240, 180, 15)

MESH_FACES = [
    [(0,0,15),(0,0,0),(240,0,0)],
    [(240,0,15),(0,0,15),(240,0,0)],
    ...
]
```

La géométrie est sortie en table de données plutôt qu'en appels de fonction
déroulés : le script reste court et lisible même pour un maillage dense, et une
seule boucle suffit à le construire.

**`<objet>.pyp`** — la palette XML. Page *Géométrie* : trois cotes modifiables
dans Allplan. Page *Attributs IFC* : nom, classe, GUID, repère, matériau, volume,
surface et point d'insertion d'origine, tous repris de l'IFC source.

```xml
<Parameter>
  <Name>dim_l</Name>
  <Text>Longueur (X)</Text>
  <Value>240.000</Value>
  <ValueType>Length</ValueType>
</Parameter>
```

Le GUID IFC est conservé : l'objet Allplan reste traçable jusqu'à la maquette
d'origine, ce qui permet de rejouer un import après une mise à jour du modèle
amont.

## Le pipeline, étape par étape

| Étape | Ce qui se passe | Pourquoi |
|---|---|---|
| **Tessellation** | `ifcopenshell.geom` transforme la représentation IFC en triangles | seule forme universelle : marche sur les extrusions comme sur les BRep |
| **Soudure** | fusion des sommets confondus, suppression des triangles dégénérés | les tesselleurs dupliquent les points ; sans ça, faces en double dans Allplan |
| **Mesures** | encombrement, surface, volume par somme de tétraèdres signés | alimente la palette et permet de contrôler l'import |
| **Recentrage** | l'objet est ramené à l'origine | un PythonPart s'insère au point cliqué ; la position d'origine est conservée en attribut |
| **Génération** | écriture du `.py` et du `.pyp` | |

## Installer un objet généré dans Allplan

```
.py   ->  ...\Std\PythonPartsScripts\IFC2PP\
.pyp  ->  ...\Std\Library\PythonParts\IFC2PP\
```

Puis **Bibliothèque > PythonParts > IFC2PP**. L'objet s'insère au clic, ses cotes
sont modifiables dans la palette.

## Limites de cette démo

C'est une démonstration du principe, pas un outil de production. Elle est
volontairement réduite à ce qui tient dans un fichier qu'on peut lire en entier :

- **Maillage uniquement.** Les extrusions IFC ne sont pas détectées et rendues en
  BRep exact — tout passe par la triangulation. La géométrie est juste, mais un
  cylindre reste facetté.
- **Pas de fusion coplanaire.** Les triangles adjacents d'une même face plane ne
  sont pas recombinés en polygone, ce qui alourdit le script sur les gros
  maillages.
- **Paramétrage par mise à l'échelle.** Les cotes de la palette étirent l'objet ;
  elles ne pilotent pas un profil paramétrique reconstruit.
- **Un objet à la fois.** Pas de fusion multi-objets, pas de traitement par lot
  sur une maquette complète.
- **Pas d'interface graphique** ni de fiche technique.

Ces points sont traités dans la version complète de l'outil, qui n'est pas
publiée ici.

## Contrôles

```bash
python test_demo.py
```

Quatre contrôles : volume exact au mm³ sur une géométrie de référence, soudure du
maillage (un pavé droit doit se réduire à 8 sommets), recentrage à l'origine, et
validité syntaxique des fichiers générés (le `.py` doit s'analyser comme du
Python, le `.pyp` comme du XML). Ils tournent aussi en intégration continue sur
Python 3.10 et 3.12.

## Dépendances

`ifcopenshell` et `numpy`. Rien d'autre. Python 3.10+.

Aucune installation d'Allplan n'est nécessaire pour exécuter la démo : elle
produit des fichiers, elle ne pilote pas le logiciel.

## Licence

Code publié à des fins de démonstration et d'évaluation. Tous droits réservés —
voir [LICENSE](LICENSE).

La géométrie de démonstration (`make_sample_ifc.py`) est entièrement inventée.
Ce dépôt ne contient aucune donnée issue d'un projet réel.
