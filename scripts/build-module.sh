#!/usr/bin/env bash
set -euo pipefail

tag=$(jq -er .module_tag build/build-info.json)
[[ "$tag" =~ ^v?[0-9]+(\.[0-9]+)+$ ]]
source=$(mktemp -d)
trap 'rm -rf "$source"' EXIT
git -C "$source" init --quiet
git -C "$source" -c transfer.fsckObjects=true fetch --depth 1 \
    https://github.com/doandat943/TeleVip-Next-LSPosed.git "refs/tags/$tag"
git -C "$source" checkout --quiet --detach FETCH_HEAD
commit=$(git -C "$source" rev-parse HEAD)
if [[ "${OVERWRITE_CURRENT:-}" == true ]]; then
    [[ "$commit" == "$(jq -er .module_commit build/build-info.json)" ]]
fi
python3 scripts/patch-source.py "$source"

# Include the exact module source, with the local patch applied.
git -C "$source" add app/src/main/java/com/magiii/televipnext/updater/{UpdateDialog,UpdateSettings}.java
git -C "$source" ls-files -z | tar -C "$source" --null -T - -czf "$PWD/build/televip-source.tar.gz"
(cd "$source" && bash ./gradlew :app:assembleRelease --no-daemon)
cp "$source/app/build/outputs/apk/release/app-release-unsigned.apk" build/TeleVip.apk

jq --arg commit "$commit" '.module_commit = $commit' build/build-info.json > build/build-info.tmp
mv build/build-info.tmp build/build-info.json
