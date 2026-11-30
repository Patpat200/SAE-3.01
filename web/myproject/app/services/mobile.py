"""Commandes et états de l'application mobile, uniquement par MQTT."""

import json

from app.models import Commande, Prise
from .prises import preparer_commande


def etat_mobile() -> dict:
    """Renvoie les prises et les deux plages affichées dans l'application."""
    prises = []
    for prise in Prise.objects.filter(active=True).prefetch_related("plages"):
        donnees = {
            "id": prise.id,
            "identifiant_mqtt": prise.identifiant_mqtt,
            "nom": prise.nom,
            "en_ligne": prise.en_ligne,
            "relais": prise.relais,
            "led": prise.led,
            "temperature": prise.temperature,
            "alerte_temperature": prise.alerte_temperature,
            "programme": prise.programme,
            "debut1": "--:--", "fin1": "--:--",
            "debut2": "--:--", "fin2": "--:--",
        }
        for plage in prise.plages.all():
            donnees[f"debut{plage.numero}"] = plage.debut.strftime("%H:%M")
            donnees[f"fin{plage.numero}"] = plage.fin.strftime("%H:%M")
        prises.append(donnees)
    return {"prises": prises}


def recevoir_commande_mobile(transport, client: str, donnees: dict) -> None:
    """Prépare la commande mobile sans bloquer la réception des réponses MQTT."""
    try:
        if donnees.get("action") == "etat":
            commandes = []
        else:
            commandes = preparer_commande(donnees)
        if commandes:
            transport.demandes_mobile.append({"client": client, "ids": [c.id for c in commandes]})
        else:
            transport.publier_topic(f"sae301/mobile/{client}/retour", etat_mobile())
    except ValueError as erreur:
        transport.publier_topic(f"sae301/mobile/{client}/retour", {"erreur": str(erreur)})


def publier_mobile(transport) -> None:
    """Publie les changements et répond aux commandes mobiles terminées."""
    if not transport.connecte:
        return
    donnees = etat_mobile()
    contenu = json.dumps(donnees)
    if contenu != transport.dernier_etat_mobile:
        if transport.publier_topic("sae301/mobile/etat", donnees, retained=True):
            transport.dernier_etat_mobile = contenu

    for demande in transport.demandes_mobile[:]:
        statuts = list(Commande.objects.filter(pk__in=demande["ids"]).values_list("statut", flat=True))
        if any(statut in ("attente", "envoyee") for statut in statuts):
            continue
        if len(statuts) == len(demande["ids"]) and all(statut == "confirmee" for statut in statuts):
            reponse = donnees
        else:
            reponse = {"erreur": "La prise n'a pas confirmé la commande."}
        transport.publier_topic(f"sae301/mobile/{demande['client']}/retour", reponse)
        transport.demandes_mobile.remove(demande)
