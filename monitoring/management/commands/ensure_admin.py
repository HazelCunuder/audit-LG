"""Crée le compte admin à partir de variables d'environnement, s'il n'existe pas.

L'offre gratuite de Render n'a pas de shell pour lancer `createsuperuser` :
cette commande tourne donc au build. Sans DJANGO_SUPERUSER_USERNAME et
DJANGO_SUPERUSER_PASSWORD, elle ne fait rien.

Le mot de passe configuré est toujours vérifié (SEC-05), y compris quand le
compte existe déjà : un mot de passe faible fait échouer le build. Si le compte
existe avec un autre mot de passe, il est aligné sur la variable (SEC-17) : un
compte créé avant SEC-05 ne garde plus un mot de passe faible. La variable
d'environnement est donc la référence ; changer le mot de passe dans l'admin
ne survit pas au build suivant.
"""

import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


# Identifiants que les robots essaient en premier (SEC-16). Le blocage après 5 échecs
# se fait par identifiant (django-axes) : avec l'un d'eux, n'importe qui pourrait
# bloquer l'accès de l'exploitant pendant 1 h sans avoir à le deviner.
OBVIOUS_USERNAMES = {"admin", "administrateur", "administrator", "root", "superuser", "staff",
                     "django", "test", "user", "webmaster", "gestion", "studio", "lanterne"}


class Command(BaseCommand):
    help = "Crée le superutilisateur décrit par DJANGO_SUPERUSER_USERNAME / _PASSWORD s'il n'existe pas."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        if not username or not password:
            self.stdout.write("ensure_admin : variables absentes, aucun compte créé.")
            return
        if username.strip().lower() in OBVIOUS_USERNAMES:
            raise CommandError(
                f"ensure_admin : identifiant « {username} » refusé, trop facile à deviner : un tiers "
                "pourrait bloquer le compte en se trompant 5 fois. Choisir un identifiant non trivial."
            )
        User = get_user_model()
        existing = User.objects.filter(username=username).first()
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "")
        try:
            # Mêmes règles que l'admin (AUTH_PASSWORD_VALIDATORS) : un mot de passe
            # faible fait échouer le build (SEC-05), que le compte existe ou non (SEC-17).
            validate_password(password, user=existing or User(username=username, email=email))
        except ValidationError as exc:
            raise CommandError("ensure_admin : mot de passe refusé : " + " ".join(exc.messages)) from exc
        if existing is None:
            User.objects.create_superuser(username, email, password)
            self.stdout.write(self.style.SUCCESS(f"ensure_admin : compte « {username} » créé."))
        elif not existing.check_password(password):
            # SEC-17 : un compte créé avant SEC-05 pouvait garder un mot de passe faible.
            existing.set_password(password)
            existing.save(update_fields=["password"])
            self.stdout.write(self.style.WARNING(
                f"ensure_admin : mot de passe du compte « {username} » aligné sur DJANGO_SUPERUSER_PASSWORD."))
        else:
            self.stdout.write(f"ensure_admin : le compte « {username} » existe déjà, mot de passe à jour.")
