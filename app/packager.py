"""Copie les fichiers MQTT lisibles dans le projet App Inventor."""

from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


def packager() -> None:
    """Met à jour les assets du .aia sans modifier son interface ou ses blocs."""
    dossier = Path(__file__).resolve().parent
    projet = dossier / "PriseWifiSAE301.aia"
    with ZipFile(projet) as archive:
        fichiers = {nom: archive.read(nom) for nom in archive.namelist()}
    for fichier in (dossier / "mqtt").iterdir():
        if fichier.is_file():
            fichiers[f"assets/{fichier.name}"] = fichier.read_bytes()
    with ZipFile(projet, "w", ZIP_DEFLATED) as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, contenu)


if __name__ == "__main__":
    packager()
