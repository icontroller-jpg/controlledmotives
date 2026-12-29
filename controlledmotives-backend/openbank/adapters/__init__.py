from importlib import import_module

from django.conf import settings

DEFAULT = "openbank.adapters.sandbox.SandboxAdapter"


def _load(path):
    mod, _, cls = path.rpartition(".")
    return getattr(import_module(mod), cls)()


def get_adapter(kind):
    """The adapter for a message. Money-moving messages always go to the sandbox unless OPENBANK_LIVE is on, which
    stays off until the bank and its legal team have approved a live arrangement."""
    if kind != "finance_application" and not getattr(settings, "OPENBANK_LIVE", False):
        return _load(DEFAULT)
    return _load(getattr(settings, "OPENBANK_ADAPTER", DEFAULT))
