"""Envoi simple des mails, SMS et notifications Pushbullet enregistrés en base."""

import html
import json
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from django.conf import settings
from django.core.mail import EmailMessage

from app.models import Notification


class SansRedirection(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def envoyer_sms_free(message: str) -> None:
    """Envoie une notification à la ligne Free associée à la clé API."""
    if not settings.FREE_MOBILE_SMS_USER or not settings.FREE_MOBILE_SMS_KEY:
        raise ValueError("Identifiant ou clé API Free Mobile manquants.")
    donnees = json.dumps({
        "user": settings.FREE_MOBILE_SMS_USER,
        "pass": settings.FREE_MOBILE_SMS_KEY,
        "msg": message,
    }).encode("utf-8")
    requete = Request(
        "https://smsapi.free-mobile.fr/sendmsg", data=donnees,
        headers={"Content-Type": "application/json"},
    )
    try:
        with build_opener(SansRedirection).open(requete, timeout=10) as reponse:
            if reponse.status != 200:
                raise ValueError(f"Réponse Free Mobile inattendue (HTTP {reponse.status}).")
    except HTTPError as erreur:
        erreur.close()
        raise ValueError(f"Free Mobile a refusé la notification (HTTP {erreur.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("Impossible de joindre Free Mobile. Livraison non confirmée.") from None


def envoyer_pushbullet(titre: str, message: str) -> None:
    """Envoie une notification sur tous les appareils du compte Pushbullet."""
    if not settings.PUSHBULLET_TOKEN:
        raise ValueError("Jeton Pushbullet manquant.")
    donnees = json.dumps({"type": "note", "title": titre, "body": message}).encode("utf-8")
    requete = Request(
        "https://api.pushbullet.com/v2/pushes", data=donnees,
        headers={"Content-Type": "application/json", "Access-Token": settings.PUSHBULLET_TOKEN},
    )
    try:
        with build_opener(SansRedirection).open(requete, timeout=10) as reponse:
            if reponse.status != 200:
                raise ValueError(f"Réponse Pushbullet inattendue (HTTP {reponse.status}).")
    except HTTPError as erreur:
        erreur.close()
        raise ValueError(f"Pushbullet a refusé la notification (HTTP {erreur.code}).") from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("Impossible de joindre Pushbullet. Livraison non confirmée.") from None


def envoyer_mail_brevo(destinataire: str, sujet: str, message: str) -> None:
    """Envoie un mail transactionnel avec l'API HTTP de Brevo."""
    if not settings.BREVO_API_KEY:
        raise ValueError("Clé API Brevo manquante.")
    donnees = json.dumps({
        "sender": {"name": settings.BREVO_SENDER_NAME, "email": settings.DEFAULT_FROM_EMAIL},
        "to": [{"email": destinataire}],
        "subject": sujet,
        "textContent": message,
        "htmlContent": f"<html><body><p>{html.escape(message)}</p></body></html>",
    }).encode("utf-8")
    requete = Request(
        "https://api.brevo.com/v3/smtp/email", data=donnees,
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "api-key": settings.BREVO_API_KEY},
    )
    try:
        with build_opener(SansRedirection).open(requete, timeout=10) as reponse:
            if reponse.status not in (200, 201, 202):
                raise ValueError(f"Réponse Brevo inattendue (HTTP {reponse.status}).")
    except HTTPError as erreur:
        detail = erreur.read(300).decode("utf-8", "replace")
        erreur.close()
        raise ValueError(f"Brevo a refusé le mail (HTTP {erreur.code}) : {detail}") from None
    except (URLError, TimeoutError, OSError):
        raise ValueError("Impossible de joindre Brevo. Livraison non confirmée.") from None


def envoyer_mail(destinataire: str, sujet: str, message: str) -> None:
    """Brevo si la clé est configurée, sinon le serveur mail de Django."""
    if settings.BREVO_API_KEY:
        envoyer_mail_brevo(destinataire, sujet, message)
        return
    nombre = EmailMessage(subject=sujet, body=message, from_email=settings.DEFAULT_FROM_EMAIL,
                          to=[destinataire]).send()
    if nombre != 1:
        raise ValueError("Le serveur mail n'a pas confirmé l'envoi.")


def texte_notification(evenement) -> tuple[str, str]:
    """Titre et message selon le type d'événement."""
    nom = evenement.prise.nom
    if evenement.type == "relais":
        etat = "allumée" if evenement.donnees.get("apres") else "éteinte"
        origines = {"bouton": "bouton de la prise", "commande": "site ou application",
                    "utilisateur": "site ou application", "horaires": "plage horaire"}
        origine = origines.get(evenement.donnees.get("origine"), evenement.donnees.get("origine") or "")
        suite = f" ({origine})" if origine else ""
        return f"{nom} {etat}", f"SAE301 : la prise {nom} est {etat}{suite}."
    return ("Alerte température SAE301",
            f"SAE301 : {nom}, température {evenement.donnees['temperature']} °C, "
            f"seuil {evenement.donnees['seuil']} °C dépassé.")


def envoyer_notifications() -> None:
    """Essaie chaque alerte une fois et note le résultat en base."""
    notifications = Notification.objects.filter(statut="attente").select_related("evenement__prise")
    for notification in notifications:
        titre, message = texte_notification(notification.evenement)
        try:
            if notification.canal == "mail":
                envoyer_mail(notification.destinataire, titre, message)
            elif notification.canal == "pushbullet":
                envoyer_pushbullet(titre, message)
            else:
                if notification.destinataire != "Free Mobile":
                    raise ValueError("Ancienne notification SMS sans ligne Free associée.")
                envoyer_sms_free(message)
            notification.statut = "envoyee"
        except Exception as erreur:
            notification.statut = "echec"
            notification.erreur = str(erreur)
        notification.save()
