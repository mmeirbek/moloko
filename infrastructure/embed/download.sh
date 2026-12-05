#!/usr/bin/env bash
# The `embed-models` job: downloads the local embedding model once into the embed-models
# volume (pinned Hugging Face commit, every file SHA-256 checked), then exits; later runs see
# the model is there and exit at once. It runs in the text-embeddings-inference image (curl,
# sha256sum) on its own network, the only one with internet access for this; `embed` has none.
#   EMBED_MODEL   the model (only the ones listed below are known)  default BAAI/bge-m3
#   MODELS_DIR    where models live                                 default /models
set -euo pipefail

MODEL="${EMBED_MODEL:-BAAI/bge-m3}"
MODELS_DIR="${MODELS_DIR:-/models}"

case "$MODEL" in
  BAAI/bge-m3)  # MIT; multilingual (good Russian), 1024 dimensions; ONNX weights ~2.3 GB
    REVISION=5617a9f61b028005a4858fdac845db406aefb181
    FILES=(
      "config.json 26159e7ad065073448460117eb24b7a4572f6f4e78eadff65dc0a11c052449fa"
      "config_sentence_transformers.json 1eef72430e7194a1e59680e635aed81ffa083f05668dbc5bb1c56c04c0999c38"
      "sentence_bert_config.json eb9b44b13c0f52a3b3685c3b1cbdea1ba8b04bea123b98f61610048940776eb1"
      "1_Pooling/config.json e54c164a07274f2eb45bb724f54a79d1efcc90c41573887cd9a29aeee0597352"
      "tokenizer.json 21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08"
      "tokenizer_config.json a62b2b6784f990259fddef5f16388693a8043be4f69179e6a5257eeb3f9abac4"
      "onnx/model.onnx f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b"
      "onnx/model.onnx_data 1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4"
    )
    ;;
  *)
    echo "embed-models: unknown EMBED_MODEL '$MODEL' (known: BAAI/bge-m3)." >&2
    echo "Add it to infrastructure/embed/download.sh with a pinned revision and checksums." >&2
    exit 1
    ;;
esac

target="$MODELS_DIR/$MODEL"
marker="$target/.complete"
if [[ -f "$marker" && "$(cat "$marker")" == "$REVISION" ]]; then
  echo "embed-models: $MODEL @ ${REVISION:0:7} is already here"
  exit 0
fi

partial="$target.partial"
mkdir -p "$partial"
echo "embed-models: downloading $MODEL @ ${REVISION:0:7} (once)"
for entry in "${FILES[@]}"; do
  read -r name sha <<<"$entry"
  file="$partial/$name"
  mkdir -p "$(dirname "$file")"
  if [[ ! -f "$file" ]] || ! echo "$sha  $file" | sha256sum -c --status; then
    echo "embed-models: $name"
    # -C -: a download cut off last time goes on where it stopped.
    if ! curl -fL --retry 5 --retry-delay 5 --retry-all-errors -sS -C - -o "$file" \
      "https://huggingface.co/$MODEL/resolve/$REVISION/$name"; then
      rm -f "$file"
      echo "embed-models: could not download $name — run again" >&2
      exit 1
    fi
  fi
  if ! echo "$sha  $file" | sha256sum -c --status; then
    rm -f "$file"
    echo "embed-models: checksum mismatch for $name — removed, run again" >&2
    exit 1
  fi
done
rm -rf "$target"
mv "$partial" "$target"
echo "$REVISION" >"$target/.complete"
echo "embed-models: $MODEL ready"
