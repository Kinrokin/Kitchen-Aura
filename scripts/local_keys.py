"""Generate an installation's local signing keys. Never overwrite an existing key."""
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

directory = Path(".local-keys")
directory.mkdir(mode=0o700, exist_ok=True)
private, public = directory / "private.pem", directory / "public.pem"
if private.exists() or public.exists():
    raise SystemExit("Key files already exist. Keep both together.")
key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
with private.open("xb") as output:
    private.chmod(0o600)
    output.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
with public.open("xb") as output:
    output.write(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
