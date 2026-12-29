from django.apps import AppConfig
from django.core import checks


class DeskConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'desk'
    verbose_name = 'Private Advisor Desk'

    def ready(self):
        checks.register(check_desk_config)


def check_desk_config(app_configs, **kwargs):
    # Warnings only: a missing desk setting must not stop the rest of the platform from
    # migrating or booting. The desk API itself refuses to serve (503) until fixed.
    from .config import problems
    return [checks.Warning(message, id=f'desk.{code}') for code, message in problems()]
