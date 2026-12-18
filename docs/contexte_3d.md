# Contexte du projet — Apparence de personnages 3D (Mixamo 30 fps)

## 1. Objectif du projet
Explorer et comparer différentes approches d’apparence pour des personnages 3D riggés et animés, avec une double cible potentielle : **temps réel (moteur/jeu)** et **rendu hors ligne (film/pub/motion design)**.
- **Entrée de référence** : modèles Mixamo en **FBX Binary (with skin)** animés à **30 fps**.
- **Piste active prioritaire** : **sphères instanciées** sur un sous-ensemble de points/sommets du maillage animé, colorées à partir de la couleur du modèle (transfert UV/texture vers attribut couleur), en conservant le mouvement à 30 fps.
- **Pistes suivantes (à comparer ensuite)** : particules verrouillées au maillage, nuage de points / sprites, vertex colors + remesh, puis autres couches (PBR, NPR, etc.).

## 2. Environnement matériel et logiciel
- **OS** : Windows 11 (laptop Vector 17 HX AI A2XW)
- **GPU** : NVIDIA RTX 5080 (accélération GPU / OptiX à privilégier quand pertinent)
- **IDE & Python** : VS Code, environnement virtuel Python (base Python 3.12)
- **Pipeline d’automatisation** : scripts Python reproductibles (orchestration CLI + exécution Blender en mode headless via `blender.exe --background --python ...` pour préserver le skinning FBX et l'animation 30 fps).

## 3. Arborescence et conventions
- `assets/mixamo/` : fichiers FBX sources à 30 fps
- `scripts/common/` : utilitaires partagés (inspection FBX, lancement CLI)
- `tracks/01_instanced_spheres/` : piste active (`scripts/`, `blend/`, `caches/`, `renders/`, `logs/`)
- `tracks/02_locked_particles/`, `03_point_cloud_sprites/`, `04_vertex_colors_remesh/` : pistes suivantes
- `config/project_config.json` : paramètres globaux (`fps: 30`, chemin `blender.exe`, ratios/seeds)

## 4. Règles attendues pour les réponses
- Rester ancré sur **01_instanced_spheres** tant que la piste n’est pas validée, sauf comparaison courte demandée.
- Proposer des étapes concrètes, scriptables en Python et compatibles Windows 11 / 30 fps.
- Signaler explicitement les pièges techniques (densité non uniforme des sommets, *popping* inter-frames, *meshes* annexes comme yeux/accessoires, limites d'export).
- Adapter le niveau de détail à la demande (réponses concises si `/short` ou question ciblée).