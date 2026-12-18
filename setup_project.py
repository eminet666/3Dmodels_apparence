"""
setup_project.py
Crée l'arborescence fonctionnelle du projet 3D (Mixamo FBX 30 fps)
avec un dossier `assets/` et un dossier dédié par piste visuelle.

Exécution (dans votre environnement virtuel Python) :
    python setup_project.py
"""

from pathlib import Path

PROJECT_STRUCTURE = [
    # Assets sources (modèles Mixamo FBX, textures, références)
    "assets/mixamo",
    "assets/references",
    # Scripts communs (orchestration, inspection FBX, utilitaires Blender CLI)
    "scripts/common",
    # Piste 1 : Sphères instanciées (en cours)
    "tracks/01_instanced_spheres/scripts",
    "tracks/01_instanced_spheres/blend",
    "tracks/01_instanced_spheres/caches",
    "tracks/01_instanced_spheres/renders",
    "tracks/01_instanced_spheres/logs",
    # Pistes futures (prêtes à accueillir vos prochains tests)
    "tracks/02_locked_particles/scripts",
    "tracks/02_locked_particles/caches",
    "tracks/02_locked_particles/renders",
    "tracks/03_point_cloud_sprites/scripts",
    "tracks/03_point_cloud_sprites/caches",
    "tracks/03_point_cloud_sprites/renders",
    "tracks/04_vertex_colors_remesh/scripts",
    "tracks/04_vertex_colors_remesh/caches",
    "tracks/04_vertex_colors_remesh/renders",
    # Configuration et documentation globale
    "config",
    "docs",
]

DEFAULT_FILES = {
    ".gitignore": (
        "# Environnement virtuel Python\n"
        ".venv/\n"
        "venv/\n"
        "__pycache__/\n"
        "*.pyc\n"
        "\n"
        "# Fichiers lourds 3D / caches / rendus\n"
        "*.abc\n"
        "*.blend1\n"
        "tracks/*/caches/*\n"
        "tracks/*/renders/*\n"
        "tracks/*/logs/*\n"
        "!tracks/*/*/.gitkeep\n"
    ),
    "README.md": (
        "# Projet 3D — Personnages Mixamo (30 fps)\n"
        "\n"
        "## Structure\n"
        "- `assets/mixamo/` : fichiers FBX Binary (with skin) à 30 fps\n"
        "- `scripts/common/` : scripts partagés (inspection FBX, lancement Blender CLI)\n"
        "- `tracks/01_instanced_spheres/` : piste sphères instanciées\n"
        "- `tracks/02_locked_particles/` : piste particules verrouillées au maillage\n"
        "- `tracks/03_point_cloud_sprites/` : piste nuage de points / sprites\n"
        "- `tracks/04_vertex_colors_remesh/` : piste vertex colors + remesh\n"
        "- `config/` : paramètres JSON/YAML (chemins Blender, FPS, seeds, ratios)\n"
        "- `docs/` : notes et cadrage du projet\n"
    ),
    "config/project_config.json": (
        '{\n'
        '  "fps": 30,\n'
        '  "blender_executable": "C:/Program Files/Blender Foundation/Blender/blender.exe",\n'
        '  "mixamo_dir": "assets/mixamo",\n'
        '  "default_track": "tracks/01_instanced_spheres"\n'
        '}\n'
    ),
}


def create_structure(base_dir: Path) -> None:
    print(f"Initialisation de l'arborescence dans : {base_dir.resolve()}\n")

    for rel_path in PROJECT_STRUCTURE:
        folder = base_dir / rel_path
        folder.mkdir(parents=True, exist_ok=True)
        # Ajoute un .gitkeep dans les dossiers de sortie vides
        if any(folder.name == name for name in ("caches", "renders", "logs", "blend")):
            gitkeep = folder / ".gitkeep"
            if not gitkeep.exists():
                gitkeep.touch()
        print(f"  [OK] {rel_path}/")

    for rel_file, content in DEFAULT_FILES.items():
        file_path = base_dir / rel_file
        if not file_path.exists():
            file_path.write_text(content, encoding="utf-8")
            print(f"  [OK] {rel_file}")
        else:
            print(f"  [SKIP] {rel_file} existe déjà")

    print("\nArborescence prête ! Placez vos FBX Mixamo dans assets/mixamo/.")


if __name__ == "__main__":
    create_structure(Path.cwd())
