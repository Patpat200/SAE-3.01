"""Assemble les sources App Inventor et l'extension MQTT native dans le .aia."""

import json
import os
from pathlib import Path
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


def packager() -> None:
    """Conserve les autres ressources et remplace le projet seulement après validation."""
    dossier = Path(__file__).resolve().parent
    projet = dossier / "PriseWifiSAE301.aia"
    extension = dossier / "extensions/de.ullisroboterseite.ursai2pahomqtt.aix"
    anciens_assets = {"assets/mqtt.html", "assets/mqtt.js", "assets/paho-mqtt.js"}
    extension_prefix = "assets/external_comps/de.ullisroboterseite.ursai2pahomqtt/"
    with ZipFile(projet) as archive:
        fichiers = {
            nom: archive.read(nom)
            for nom in archive.namelist()
            if nom not in anciens_assets and not nom.startswith(extension_prefix)
        }
    for suffixe in ("scm", "bky"):
        destinations = [nom for nom in fichiers if nom.endswith(f"/Screen1.{suffixe}")]
        if len(destinations) != 1:
            raise ValueError(f"Une unique source Screen1.{suffixe} est attendue.")
        fichiers[destinations[0]] = (dossier / f"src/Screen1.{suffixe}").read_bytes()

    with ZipFile(extension) as archive:
        for entree in archive.infolist():
            if not entree.is_dir():
                fichiers[f"assets/external_comps/{entree.filename}"] = archive.read(entree)
    composants = json.loads(fichiers[extension_prefix + "components.json"])
    if composants[0]["type"] != "de.ullisroboterseite.ursai2pahomqtt.UrsPahoMqttClient":
        raise ValueError("L'extension fournie n'est pas le client MQTT attendu.")

    with tempfile.NamedTemporaryFile(dir=dossier, suffix=".aia", delete=False) as temporaire:
        sortie = Path(temporaire.name)
    try:
        with ZipFile(sortie, "w", ZIP_DEFLATED) as archive:
            for nom, contenu in sorted(fichiers.items()):
                entree = ZipInfo(nom, date_time=(1980, 1, 1, 0, 0, 0))
                entree.compress_type = ZIP_DEFLATED
                entree.external_attr = 0o100644 << 16
                archive.writestr(entree, contenu)
        with ZipFile(sortie) as archive:
            erreur = archive.testzip()
            if erreur:
                raise ValueError(f"Ressource corrompue dans le projet : {erreur}")
        os.replace(sortie, projet)
    finally:
        sortie.unlink(missing_ok=True)


if __name__ == "__main__":
    packager()
