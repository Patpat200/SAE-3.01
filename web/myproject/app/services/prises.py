"""Commandes des prises et horaires du site Django."""

import time
from datetime import datetime, time as Heure, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from app.models import Commande, PlageHoraire, Prise, PriseDetectee, normaliser_mac


def expirer_commandes() -> None:
    """Clôture les commandes sans réponse après le délai prévu."""
    with transaction.atomic():
        expirees = Commande.objects.filter(statut__in=["attente", "envoyee"], expire_le__lte=timezone.now())
        Prise.objects.filter(pk__in=expirees.filter(origine="horaires").values("prise_id")).update(programme_cible=None)
        expirees.update(statut=Commande.Statut.EXPIREE)


def creer_commandes(prises: list[Prise], action: str, valeur: bool, origine: str = "utilisateur") -> list[Commande]:
    """Ajoute une commande par prise sans modifier les états affichés."""
    expirer_commandes()
    commandes = []
    with transaction.atomic():
        for prise in prises:
            if not prise.en_ligne:
                raise ValueError(f"{prise.nom} est hors ligne.")
            if Commande.objects.filter(prise=prise, statut__in=["attente", "envoyee"]).exists():
                raise ValueError("Une commande est déjà en cours.")
            commande = Commande.objects.create(
                prise=prise,
                action=action,
                valeur=valeur,
                origine=origine,
                expire_le=timezone.now() + timedelta(seconds=settings.IOT_COMMAND_TIMEOUT),
            )
            commandes.append(commande)
    return commandes


def attendre_commandes(commandes: list[Commande]) -> None:
    """Attend la confirmation des prises, au maximum trois secondes."""
    ids = [c.pk for c in commandes]
    limite = time.monotonic() + settings.IOT_COMMAND_TIMEOUT
    while time.monotonic() < limite:
        statuts = list(Commande.objects.filter(pk__in=ids).values_list("statut", flat=True))
        if len(statuts) == len(ids) and all(s == "confirmee" for s in statuts):
            return
        if any(s in ("expiree", "echec") for s in statuts):
            break
        time.sleep(0.05)
    expirer_commandes()
    raise ValueError("La prise n'a pas confirmé la commande.")


def lire_heure(valeur: str) -> Heure:
    """Convertit une heure HH:mm ou signale un horaire invalide."""
    if not isinstance(valeur, str):
        raise ValueError("Horaire invalide.")
    try:
        return datetime.strptime(valeur, "%H:%M").time()
    except ValueError:
        raise ValueError("Horaire invalide.")


def enregistrer_horaires(prise: Prise, donnees: dict) -> None:
    """Enregistre la plage 1 (obligatoire) et la plage 2 (facultative), puis active le programme."""
    plages = []
    for numero in (1, 2):
        debut_brut, fin_brut = donnees.get(f"debut{numero}"), donnees.get(f"fin{numero}")
        vide = (None, "", "--:--")
        if numero == 2 and debut_brut in vide and fin_brut in vide:
            continue  # plage 2 laissée vide : une seule plage
        debut = lire_heure(debut_brut)
        fin = lire_heure(fin_brut)
        if debut == fin:
            raise ValueError("Le début et la fin doivent être différents.")
        plages.append((numero, debut, fin))

    with transaction.atomic():
        prise.plages.exclude(numero__in=[numero for numero, _, _ in plages]).delete()
        for numero, debut, fin in plages:
            PlageHoraire.objects.update_or_create(
                prise=prise, numero=numero, defaults={"debut": debut, "fin": fin}
            )
        # Enregistrer des horaires active le programme ; run_iot l'applique dans la seconde.
        Prise.objects.filter(pk=prise.pk).update(programme=True, programme_cible=None)


def lire_seuil(valeur):
    """Seuil de température en °C, ou None pour désactiver l'alerte."""
    if valeur is None or (isinstance(valeur, str) and not valeur.strip()):
        return None
    try:
        seuil = float(str(valeur).replace(",", "."))
    except ValueError:
        raise ValueError("Seuil de température invalide.") from None
    if not -55 <= seuil <= 125:
        raise ValueError("Le seuil doit être compris entre -55 et 125 °C.")
    return round(seuil, 1)


def ajouter_prise(mac, nom) -> Prise:
    """Ajoute une prise à partir de son adresse MAC, sans passer par l'administration."""
    mac = normaliser_mac(mac)
    nom = nom.strip() if isinstance(nom, str) else ""
    if not nom or len(nom) > 80:
        raise ValueError("Le nom doit contenir entre 1 et 80 caractères.")
    with transaction.atomic():
        if Prise.objects.filter(identifiant_mqtt=mac).exists():
            raise ValueError("Cette prise est déjà ajoutée.")
        # Nouvelle fiche, donc nouvel identifiant à 8 caractères (CdC5.1).
        # run_iot l'envoie à la prise dès son prochain état.
        prise = Prise.objects.create(identifiant_mqtt=mac, nom=nom)
        PriseDetectee.objects.filter(mac=mac).delete()
    return prise


def retirer_prise(prise: Prise) -> None:
    """Retire une prise du système. Ses historiques restent en base."""
    with transaction.atomic():
        prise.commandes.filter(statut__in=["attente", "envoyee"]).update(statut="echec")
        Prise.objects.filter(pk=prise.pk).update(active=False, identifiant_mqtt=None, connectee=False,
                                                 programme=False, programme_cible=None)


def preparer_commande(donnees: dict) -> list[Commande]:
    """Enregistre la demande et renvoie les commandes matérielles à confirmer."""
    action = donnees.get("action")
    if action not in ("relais", "toutes", "programme", "horaires", "nom", "ajouter", "supprimer", "seuil"):
        raise ValueError("Action inconnue.")
    if action in ("relais", "toutes", "programme") and type(donnees.get("valeur")) is not bool:
        raise ValueError("La valeur doit être un booléen.")
    if action == "ajouter":
        ajouter_prise(donnees.get("mac"), donnees.get("nom"))
        return []
    if action == "toutes":
        # La LED de chaque prise suit son relais : ce bouton couvre le CdC3.1.
        prises = [p for p in Prise.objects.filter(active=True, identifiant_mqtt__isnull=False) if p.en_ligne]
        if not prises:
            raise ValueError("Aucune prise en ligne.")
        return creer_commandes([p for p in prises if p.relais != donnees["valeur"]], "relais", donnees["valeur"])
    identifiant = donnees.get("id")
    if not isinstance(identifiant, str) or len(identifiant) != 8:
        raise ValueError("Identifiant de prise invalide.")
    prise = Prise.objects.filter(pk=identifiant, active=True).first()
    if prise is None:
        raise ValueError("Prise inconnue.")
    if action == "relais":
        return creer_commandes([prise], action, donnees["valeur"])
    elif action == "supprimer":
        retirer_prise(prise)
    elif action == "seuil":
        seuil = lire_seuil(donnees.get("seuil"))
        Prise.objects.filter(pk=prise.pk).update(seuil_temperature=seuil,
                                                 **({} if seuil is not None else {"alerte_temperature": False}))
    elif action == "nom":
        nom = donnees.get("nom")
        if not isinstance(nom, str) or not nom.strip() or len(nom.strip()) > 80:
            raise ValueError("Le nom doit contenir entre 1 et 80 caractères.")
        Prise.objects.filter(pk=prise.pk).update(nom=nom.strip())
    elif action == "programme":
        if donnees["valeur"] and not prise.plages.exists():
            raise ValueError("Enregistre au moins une plage horaire avant d'activer le programme.")
        Prise.objects.filter(pk=prise.pk).update(programme=donnees["valeur"], programme_cible=None)
    else:
        enregistrer_horaires(prise, donnees)
    return []


def commander(donnees: dict) -> None:
    """Traite un formulaire web et attend les confirmations matérielles."""
    commandes = preparer_commande(donnees)
    if commandes:
        attendre_commandes(commandes)
