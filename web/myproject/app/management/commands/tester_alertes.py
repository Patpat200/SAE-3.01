"""Vérifie la livraison des alertes aux destinations déjà configurées."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from app.services.notifications import envoyer_mail, envoyer_pushbullet, envoyer_sms_free


class Command(BaseCommand):
    help = "Envoie un message de test à la ligne Free, à Pushbullet ou aux adresses SMTP configurées."

    def add_arguments(self, parser):
        parser.add_argument("canal", choices=["sms", "mail", "pushbullet"])

    def handle(self, *args, **options):
        message = "SAE301 : ceci est un test de notification."
        canal = options["canal"]
        if canal == "mail" and (
            not settings.ALERT_EMAIL_TO
            or (not settings.BREVO_API_KEY
                and settings.MAILERS["default"]["BACKEND"] != "django.core.mail.backends.smtp.EmailBackend")
        ):
            raise CommandError("Configure BREVO_API_KEY (ou SMTP) et ALERT_EMAIL_TO pour tester un vrai envoi.")
        try:
            if canal == "sms":
                envoyer_sms_free(message)
            elif canal == "pushbullet":
                envoyer_pushbullet("Test SAE301", message)
            else:
                for adresse in settings.ALERT_EMAIL_TO:
                    envoyer_mail(adresse, "Test SAE301", message)
        except ValueError as erreur:
            raise CommandError(str(erreur)) from None
        except Exception:
            raise CommandError("La livraison n'a pas pu être confirmée par le service.") from None
        self.stdout.write(self.style.SUCCESS("Le fournisseur a accepté le message de test."))
