# Contexte du projet — Apparence de personnages 3D (Mixamo 30 fps)

## 1. Objectif du projet
Explorer et comparer différentes approches d’apparence pour des personnages 3D riggés et animés, avec une double cible potentielle : **temps réel (moteur/jeu)** et **rendu hors ligne (film/pub/motion design)**.
- **Dépôt local** : `D:\GITHUB\eminet_3Dmodels_apparence`
- **Entrée de référence** : modèles Mixamo en **FBX Binary (with skin)** animés à **30 fps** (ex. `assets/mixamo/demo.fbx`).
- **Piste active prioritaire** : **sphères instanciées** (`tracks/01_instanced_spheres/`) sur un sous-ensemble de points/sommets du maillage animé, colorées à partir de la couleur du modèle (transfert UV/texture vers attribut couleur), en conservant le mouvement à 30 fps.
- **Pistes suivantes** : particules verrouillées au maillage (`02_locked_particles`), nuage de points / sprites (`03_point_cloud_sprites`), vertex colors + remesh (`04_vertex_colors_remesh`), puis autres couches (PBR, NPR, etc.).

## 2. Environnement matériel et logiciel
- **OS** : Windows 11 (laptop Vector 17 HX AI A2XW)
- **GPU** : NVIDIA RTX 5080 (OptiX / accélération GPU à privilégier quand pertinent)
- **IDE & Python** : VS Code, environnement virtuel `.venv312` (Python 3.12)
- **Moteur 3D** : Blender 5.0 en mode headless (`blender.exe --background --python ...`) pour préserver le skinning FBX et l'animation 30 fps.

## 3. Interface graphique (GUI Tkinter)
- **Framework** : Tkinter (`ui/app_tkinter.py`), style **flat modern** inspiré d’Apple.
- **Navigation** : un onglet dédié par track.
- **Journalisation** : console intégrée non bloquante pour afficher les logs en temps réel.

## 4. Workflow de mise à jour par patch (`apply_patch.py`)
- Les mises à jour de code sont fournies sous forme d’archive **`patch.zip`** contenant les fichiers à leur chemin relatif depuis `D:\GITHUB\eminet_3Dmodels_apparence` et un **`manifest.json`** à la racine (avec `sha256`, `delete`, `protected`, `selftest`).
- Application recommandée : simulation `--dry-run` puis application via `python apply_patch.py ...`.

## 5. Règles attendues pour les réponses
- Rester ancré sur la piste demandée (sauf comparaison courte).
- Préciser systématiquement le chemin exact de chaque fichier créé ou modifié.
- Signaler les pièges techniques (densité non uniforme, *popping* à 30 fps, *meshes* annexes comme yeux/cheveux, compatibilité Blender 5.0, blocage du thread Tkinter).
- Adapter le niveau de détail à la demande (réponses concises si `/short` ou question ciblée).