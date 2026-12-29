from django.core.management.base import BaseCommand, CommandError

from openbank import signing
from openbank.models import SCOPES, ApiClient


class Command(BaseCommand):
    help = "Register an API client (the bank, a specialist, our platform) and print its key id. We store only the PUBLIC key."

    def add_arguments(self, p):
        p.add_argument("name")
        p.add_argument("--kind", default="bank", choices=["bank", "specialist", "platform"])
        p.add_argument("--scopes", default="", help="comma list; see --list-scopes")
        p.add_argument("--public-key", default="", help="base64 Ed25519 public key supplied by the client")
        p.add_argument("--generate-sandbox-keypair", action="store_true", help="SANDBOX ONLY: make a keypair here and print the private key once")
        p.add_argument("--list-scopes", action="store_true")
        p.add_argument("--deactivate", action="store_true")

    def handle(self, *a, **o):
        if o["list_scopes"]:
            for k, v in SCOPES.items():
                self.stdout.write(f"{k:22} {v}")
            return
        if o["deactivate"]:
            n = ApiClient.objects.filter(name=o["name"]).update(is_active=False)
            self.stdout.write("deactivated" if n else "no such client")
            return
        scopes = [s for s in o["scopes"].split(",") if s]
        bad = [s for s in scopes if s not in SCOPES]
        if bad:
            raise CommandError(f"Unknown scopes: {bad}")
        priv = None
        if o["generate_sandbox_keypair"]:
            priv, pub = signing.new_keypair()
        else:
            pub = o["public_key"]
            if not pub:
                raise CommandError("Give --public-key (the client keeps its private key) or --generate-sandbox-keypair.")
        import secrets
        c, created = ApiClient.objects.update_or_create(name=o["name"], defaults=dict(kind=o["kind"], scopes=scopes, public_key=pub, is_active=True,
                                                         **({"key_id": "k_" + secrets.token_hex(8)} if not ApiClient.objects.filter(name=o["name"]).exists() else {})))
        self.stdout.write(f"{'created' if created else 'updated'} {c}\nX-CM-Key-Id: {c.key_id}\nscopes: {','.join(scopes) or '(none)'}")
        if priv:
            self.stdout.write(self.style.WARNING(f"SANDBOX private key (shown once, never use in production): {priv}"))
