"""Données partagées entre Django et le processus run_iot."""

import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone


def nouvel_identifiant() -> str:
    """Génère les huit caractères hexadécimaux d'une prise."""
    return secrets.token_hex(4).upper()


class Prise(models.Model):
    """Configuration d'une prise et dernier état reçu par MQTT."""
    id = models.CharField(primary_key=True, max_length=8, default=nouvel_identifiant,
                          validators=[RegexValidator(r"\A[0-9A-F]{8}\Z")], editable=False)
    identifiant_mqtt = models.CharField(
        "adresse MAC", max_length=12, unique=True, null=True, blank=True,
        validators=[RegexValidator(r"\A[0-9A-F]{12}\Z")],
        help_text="Adresse MAC de la prise (12 caractères hexadécimaux), utilisée dans ses topics MQTT.",
    )
    demande_installation = models.UUIDField(null=True, unique=True, editable=False)
    nom = models.CharField(max_length=80, default="Nouvelle prise")
    active = models.BooleanField(default=True)
    relais = models.BooleanField(default=False)
    led = models.BooleanField(default=False)
    temperature = models.FloatField(null=True, blank=True,
        validators=[MinValueValidator(-55), MaxValueValidator(125)])
    seuil_temperature = models.FloatField(null=True, blank=True,
        validators=[MinValueValidator(-55), MaxValueValidator(125)],
        help_text="En °C. Vide : alertes de température désactivées.")
    alerte_temperature = models.BooleanField(default=False)
    connectee = models.BooleanField(default=False, editable=False)
    derniere_vue = models.DateTimeField(null=True, blank=True, editable=False)
    boot_id = models.CharField(max_length=32, blank=True, editable=False)
    sequence = models.PositiveBigIntegerField(null=True, editable=False)
    programme = models.BooleanField(default=False)
    programme_cible = models.BooleanField(null=True, editable=False)
    creee_le = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        """Règles de tri et contraintes de ce modèle."""
        ordering = ["id"]

    @property
    def en_ligne(self) -> bool:
        """Indique si la prise a envoyé un état dans les trente dernières secondes."""
        if not self.active or not self.identifiant_mqtt or not self.connectee or self.derniere_vue is None:
            return False
        limite = timezone.now() - timedelta(seconds=settings.IOT_OFFLINE_SECONDS)
        return self.derniere_vue >= limite

    def __str__(self) -> str:
        """Affiche le nom et l'identifiant dans l'administration."""
        return f"{self.nom} ({self.pk})"


def normaliser_mac(valeur) -> str:
    """Accepte « 60:01:94:25:90:fd » ou « 6001942590FD » et renvoie « 6001942590FD »."""
    if not isinstance(valeur, str):
        raise ValueError("Adresse MAC invalide.")
    mac = valeur.replace(":", "").replace("-", "").strip().upper()
    if len(mac) != 12 or any(c not in "0123456789ABCDEF" for c in mac):
        raise ValueError("Adresse MAC invalide : 12 caractères hexadécimaux attendus.")
    return mac


class PriseDetectee(models.Model):
    """Prise qui publie sur le broker mais n'a pas encore été ajoutée par un utilisateur."""
    mac = models.CharField(primary_key=True, max_length=12, validators=[RegexValidator(r"\A[0-9A-F]{12}\Z")])
    vue_le = models.DateTimeField(default=timezone.now)
    temperature = models.FloatField(null=True, blank=True)

    class Meta:
        """Les plus récentes d'abord."""
        ordering = ["-vue_le"]

    def __str__(self) -> str:
        """Affiche l'adresse MAC."""
        return self.mac


class PlageHoraire(models.Model):
    """Une des deux plages quotidiennes d'allumage d'une prise."""
    prise = models.ForeignKey(Prise, on_delete=models.CASCADE, related_name="plages")
    numero = models.PositiveSmallIntegerField(choices=[(1, "Plage 1"), (2, "Plage 2")])
    debut = models.TimeField()
    fin = models.TimeField()

    class Meta:
        """Règles de tri et contraintes de ce modèle."""
        ordering = ["numero"]
        constraints = [
            models.UniqueConstraint(fields=["prise", "numero"], name="plage_numero_unique"),
            models.CheckConstraint(condition=~models.Q(debut=models.F("fin")), name="plage_non_vide"),
            models.CheckConstraint(condition=models.Q(numero__in=[1, 2]), name="plage_numero_valide"),
        ]

    def clean(self) -> None:
        """Refuse une plage dont les deux heures sont identiques."""
        if self.debut == self.fin:
            raise ValidationError("Le début et la fin doivent être différents.")

    def __str__(self) -> str:
        """Affiche la prise et les heures de la plage."""
        return f"{self.prise_id} : {self.debut:%H:%M} - {self.fin:%H:%M}"


class Commande(models.Model):
    """Consigne à envoyer à une prise et résultat de sa confirmation."""
    class Statut(models.TextChoices):
        """Étapes d'une commande, de sa création à sa confirmation."""
        ATTENTE = "attente", "En attente"
        ENVOYEE = "envoyee", "Envoyée"
        CONFIRMEE = "confirmee", "Confirmée"
        EXPIREE = "expiree", "Expirée"
        ECHEC = "echec", "Échec"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    prise = models.ForeignKey(Prise, on_delete=models.CASCADE, related_name="commandes")
    action = models.CharField(max_length=10, choices=[("relais", "Relais")])
    valeur = models.BooleanField()
    origine = models.CharField(max_length=16, default="utilisateur")
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.ATTENTE)
    creee_le = models.DateTimeField(default=timezone.now)
    expire_le = models.DateTimeField()
    confirmee_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        """Règles de tri et contraintes de ce modèle."""
        ordering = ["creee_le"]
        constraints = [models.UniqueConstraint(fields=["prise"],
            condition=models.Q(statut__in=["attente", "envoyee"]), name="une_commande_en_cours_par_prise")]


class Evenement(models.Model):
    """Changement de relais ou de niveau d'alerte à conserver en historique."""
    prise = models.ForeignKey(Prise, on_delete=models.CASCADE, related_name="evenements")
    type = models.CharField(max_length=32, choices=[("relais", "Changement de relais"),
        ("temperature_haute", "Température élevée"), ("temperature_normale", "Température normale")])
    cree_le = models.DateTimeField(default=timezone.now)
    donnees = models.JSONField(default=dict)

    class Meta:
        """Règles de tri et contraintes de ce modèle."""
        ordering = ["-cree_le", "-pk"]


class Notification(models.Model):
    """Mail ou SMS à envoyer pour un événement de température."""
    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="notifications")
    canal = models.CharField(max_length=12, choices=[("mail", "Mail"), ("sms", "SMS"), ("pushbullet", "Pushbullet")])
    destinataire = models.CharField(max_length=254)
    statut = models.CharField(max_length=12, default="attente",
        choices=[("attente", "En attente"), ("envoyee", "Envoyée"), ("echec", "Échec")])
    erreur = models.TextField(blank=True)

    class Meta:
        """Règles de tri et contraintes de ce modèle."""
        constraints = [models.UniqueConstraint(fields=["evenement", "canal", "destinataire"],
                                               name="notification_unique")]
