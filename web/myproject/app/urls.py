"""Routes des pages Django et de l'installation des prises."""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .installation import installer_prise

urlpatterns = [
    path("installation/prise/", installer_prise, name="installer_prise"),
    path("", views.home, name="home"),
    path("etats/", views.etats_prises, name="etats_prises"),
    path("connexion/", auth_views.LoginView.as_view(template_name="app/connexion.html"), name="connexion"),
    path("deconnexion/", auth_views.LogoutView.as_view(), name="deconnexion"),
]
