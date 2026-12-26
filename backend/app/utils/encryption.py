"""Never silently replace a lost ledger key."""
from cryptography.fernet import Fernet
from app.config import Settings


def load_cipher(settings: Settings, existing: bool) -> Fernet:
    """Use an external secret when configured, otherwise persist a local key."""
    if settings.fernet_key is not None:
        return Fernet(settings.fernet_key.get_secret_value().encode())
    path = settings.directory / "ledger.key"
    if not path.exists():
        if existing:
            raise RuntimeError("Missing ledger key. Restore the original key.")
        with path.open("xb") as file:
            file.write(Fernet.generate_key())
        path.chmod(0o600)
    return Fernet(path.read_bytes())
