#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
BUILD_DIR="$PROJECT_ROOT/build"
TERRAFORM_VERSION="${TERRAFORM_VERSION:-1.9.8}"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

echo "=== Packaging Lambda functions ==="

for lambda_dir in "$PROJECT_ROOT"/lambdas/*/; do
    lambda_name=$(basename "$lambda_dir")
    echo "  Packaging $lambda_name..."
    (cd "$lambda_dir" && zip -r "$BUILD_DIR/${lambda_name}.zip" . -x '__pycache__/*' '*.pyc')
done

echo "=== Building Terraform Lambda Layer ==="

LAYER_DIR="$BUILD_DIR/terraform_layer"
mkdir -p "$LAYER_DIR/bin"

ARCH=$(uname -m)
case "$ARCH" in
    x86_64)  TF_ARCH="amd64" ; LAMBDA_ARCH="x86_64" ;;
    aarch64|arm64) TF_ARCH="arm64" ; LAMBDA_ARCH="arm64" ;;
    *) echo "Unsupported architecture: $ARCH" ; exit 1 ;;
esac

TF_ZIP="terraform_${TERRAFORM_VERSION}_linux_${TF_ARCH}.zip"
TF_URL="https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/${TF_ZIP}"

echo "  Downloading Terraform ${TERRAFORM_VERSION} (${TF_ARCH})..."
curl -sL "$TF_URL" -o "$BUILD_DIR/$TF_ZIP"
unzip -qo "$BUILD_DIR/$TF_ZIP" -d "$LAYER_DIR/bin"
chmod +x "$LAYER_DIR/bin/terraform"

echo "  Creating layer zip..."
(cd "$LAYER_DIR" && zip -r "$BUILD_DIR/terraform_layer.zip" .)

echo "=== Packaging Terraform remediation source ==="

(cd "$PROJECT_ROOT/terraform_remediations" && zip -r "$BUILD_DIR/terraform_remediations.zip" . -x '.terraform/*' '*.tfstate*')

echo "=== Build complete ==="
echo "Artifacts in $BUILD_DIR:"
ls -lh "$BUILD_DIR"/*.zip
