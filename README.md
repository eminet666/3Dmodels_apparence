# Projet 3D — Personnages Mixamo (30 fps)

## Structure
- `assets/mixamo/` : fichiers FBX Binary (with skin) à 30 fps
- `scripts/common/` : scripts partagés (inspection FBX, lancement Blender CLI)
- `tracks/01_instanced_spheres/` : piste sphères instanciées
- `tracks/02_locked_particles/` : piste particules verrouillées au maillage
- `tracks/03_point_cloud_sprites/` : piste nuage de points / sprites
- `tracks/04_vertex_colors_remesh/` : piste vertex colors + remesh
- `config/` : paramètres JSON/YAML (chemins Blender, FPS, seeds, ratios)
- `docs/` : notes et cadrage du projet
