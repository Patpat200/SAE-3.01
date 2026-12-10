"""Envoi simple des mails et SMS enregistrés en base."""

from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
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
    donnees = urlencode({
        "user": settings.FREE_MOBILE_SMS_USER,
        "pass": settings.FREE_MOBILE_SMS_KEY,
        "msg": message,
    }).encode("ascii")
    requete = Request(
        "https://smsapi.free-mobile.fr/sendmsg", data=donnees,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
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


def envoyer_notifications() -> None:
    """Essaie chaque alerte une fois et note le résultat en base."""
    notifications = Notification.objects.filter(statut="attente").select_related("evenement__prise")
    for notification in notifications:
        evenement = notification.evenement
        message = (
            f"SAE301 : {evenement.prise.nom}, "
            f"température {evenement.donnees['temperature']} °C, "
            f"seuil {evenement.donnees['seuil']} °C dépassé."
        )
        try:
            if notification.canal == "mail":
                nombre = EmailMessage(
                    subject="Alerte température SAE301",
                    body=message,
                    from_email=settings.DEFAULT_FROM_EMAIL,
                    to=[notification.destinataire],
                ).send()
                if nombre != 1:
                    raise ValueError("Le serveur mail n'a pas confirmé l'envoi.")
            else:
                if notification.destinataire != "Free Mobile":
                    raise ValueError("Ancienne notification SMS sans ligne Free associée.")
                envoyer_sms_free(message)
            notification.statut = "envoyee"
        except Exception as erreur:
            notification.statut = "echec"
            notification.erreur = str(erreur)
        notification.save()
