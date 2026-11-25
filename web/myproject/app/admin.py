"""Affichage des prises et des journaux dans l’administration Django."""

from django.contrib import admin

from .models import Commande, Evenement, Notification, PlageHoraire, Prise


class PlageInline(admin.TabularInline):
    """Édition des deux plages sur la fiche de la prise."""
    model = PlageHoraire
    extra = 2
    max_num = 2


@admin.register(Prise)
class PriseAdmin(admin.ModelAdmin):
    """Configuration des prises et consultation de leur dernier état."""
    list_display = ["id", "nom", "active", "en_ligne", "relais", "temperature", "programme", "alerte_temperature"]
    list_filter = ["active", "programme", "alerte_temperature"]
    search_fields = ["id", "nom"]
    readonly_fields = ["id", "relais", "led", "temperature", "alerte_temperature", "programme", "connectee", "derniere_vue",
                       "boot_id", "sequence", "programme_cible", "creee_le"]
    inlines = [PlageInline]

    def save_related(self, request, form, formsets, change) -> None:
        """Recalcule le programme après une modification de ses plages."""
        super().save_related(request, form, formsets, change)
        for formset in formsets:
            for plage in formset.forms:
                if plage.has_changed():
                    Prise.objects.filter(pk=form.instance.pk).update(programme_cible=None)
                    return


class JournalAdmin(admin.ModelAdmin):
    """Consultation des journaux sans modification manuelle."""
    def has_add_permission(self, request) -> bool:
        """Empêche l'ajout manuel d'une ligne de journal."""
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        """Garde le journal en lecture seule."""
        return False


@admin.register(Commande)
class CommandeAdmin(JournalAdmin):
    """Liste des commandes envoyées aux prises."""
    list_display = ["id", "prise", "action", "valeur", "origine", "statut", "creee_le"]
    list_filter = ["statut", "origine"]


@admin.register(Evenement)
class EvenementAdmin(JournalAdmin):
    """Historique des changements de relais et de température."""
    list_display = ["prise", "type", "cree_le"]


@admin.register(Notification)
class NotificationAdmin(JournalAdmin):
    """Résultat des envois de mails et de SMS."""
    list_display = ["evenement", "canal", "statut", "erreur"]
