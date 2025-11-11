#!/bin/bash
# scripts/generate-keys.sh
# Creates fresh development keys for our kitchen's secret seals (JWTs). 🔑
# These are like temporary labels, NOT for the final packaged product!

DIR="dev-secrets" # Where we store the temporary keys
mkdir -p "$DIR"   # Create the folder if it's not there

PRIVATE_KEY_PATH="$DIR/private.pem"
PUBLIC_KEY_PATH="$DIR/public.pem"

# Don't overwrite existing keys if they're already there
if [ -f "$PRIVATE_KEY_PATH" ]; then
    echo "🔑 Development keys already exist in $DIR/. Using existing ones."
    exit 0
fi

echo "✨ Generating a fresh private key for development..."
openssl genpkey \
  -algorithm RSA \
  -out "$PRIVATE_KEY_PATH" \
  -pkeyopt rsa_keygen_bits:2048 # Standard strength

echo "✨ Extracting the matching public key..."
openssl rsa \
  -pubout \
  -in "$PRIVATE_KEY_PATH" \
  -out "$PUBLIC_KEY_PATH"

# Make the private key readable only by the owner (good practice)
chmod 600 "$PRIVATE_KEY_PATH"

echo "✅ Keys generated successfully in $DIR/"