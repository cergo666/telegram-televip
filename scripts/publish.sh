#!/usr/bin/env bash
set -euo pipefail

code=$(jq -er .version_code build/build-info.json)
telegram=$(jq -er .telegram_version build/build-info.json)
module=$(jq -er .module_tag build/build-info.json)
commit=$(jq -er .module_commit build/build-info.json)
tag="build-$code"
web_apk=$(jq -er '.apks["org.telegram.messenger.web"]' build/build-info.json)
parallel_apk=$(jq -er '.apks["org.telegram.messenger.tvp"]' build/build-info.json)

jq -e --arg tag "$tag" '.tag == $tag' build/update-manifest.json >/dev/null

if [[ "${OVERWRITE_CURRENT:-}" == true ]]; then
    [[ "$(gh release view --json tagName --jq .tagName)" == "$tag" ]]
    gh release download "$tag" -p build-info.json -O - | jq -S . > build/published-info.json
    legacy_clone_apk="${parallel_apk%-clone.apk}-parallel.apk"
    published_clone_apk=$(jq -er '.apks["org.telegram.messenger.tvp"]' build/published-info.json)
    [[ "$published_clone_apk" == "$parallel_apk" || "$published_clone_apk" == "$legacy_clone_apk" ]]
    jq -S --arg clone "$parallel_apk" '.apks["org.telegram.messenger.tvp"] = $clone' \
        build/published-info.json | cmp - <(jq -S . build/build-info.json)
    gh release upload "$tag" --clobber "build/$web_apk" "build/$parallel_apk" \
        build/SHA256SUMS build/televip-source.tar.gz
    if [[ "$published_clone_apk" != "$parallel_apk" ]]; then
        gh release upload "$tag" --clobber build/build-info.json
    fi

    gh release view "$tag" --json body,assets > build/published-release.json
    if jq -e --arg legacy "$legacy_clone_apk" 'any(.assets[]; .name == $legacy)' \
        build/published-release.json >/dev/null; then
        jq -j --arg legacy "$legacy_clone_apk" --arg clone "$parallel_apk" \
            '.body | split($legacy) | join($clone)' build/published-release.json > build/release-notes.md
        gh release edit "$tag" --notes-file build/release-notes.md
        gh release delete-asset "$tag" "$legacy_clone_apk" --yes
    fi
    gh release upload "$tag" --clobber build/update-manifest.json
    exit 0
fi
notes=$(mktemp)
trap 'rm -f "$notes"' EXIT

if [[ "${PRERELEASE:-}" == true ]]; then
    printf '> Тестовая сборка. Скачайте APK своего варианта для ручной проверки.\n\n' > "$notes"
fi
cat build/changelog.md >> "$notes"
cat >> "$notes" <<NOTES

## APK и установка
- Telegram Web $telegram из [официального APK](https://telegram.org/dl/android/apk).
- TeleVip Next [$module](https://github.com/doandat943/TeleVip-Next-LSPosed/tree/$commit), встроенный через [LSPatch 1.2](https://github.com/JingMatrix/LSPatch/tree/v1.2).
- Android versionCode: $code. APK подписан ключом этого репозитория.

- [Обычная сборка](https://github.com/cergo666/telegram-televip/releases/download/$tag/$web_apk) использует пакет \`org.telegram.messenger.web\`. Для установки поверх официальной Web-версии требуется переустановка из-за смены подписи.
- [Клон приложения](https://github.com/cergo666/telegram-televip/releases/download/$tag/$parallel_apk) использует пакет \`org.telegram.messenger.tvp\` и устанавливается рядом с официальной.

При обновлении скачивайте APK своего варианта.

Исходники модуля с патчем приложены. Публичный репозиторий Telegram for Android — [DrKLO/Telegram](https://github.com/DrKLO/Telegram).
NOTES

if gh release view "$tag" --json isDraft > build/release-state.json 2>/dev/null; then
    jq -e '.isDraft' build/release-state.json >/dev/null
else
    gh release create "$tag" --draft --target "$GITHUB_SHA" --notes-file "$notes" \
        --title "Telegram $telegram + TeleVip $module ($code)"
fi
gh release upload "$tag" --clobber build/SHA256SUMS \
    build/build-info.json build/televip-source.tar.gz build/changelog.json \
    "build/$web_apk" "build/$parallel_apk" build/update-manifest.json
if [[ "${PRERELEASE:-}" == true ]]; then
    gh release edit "$tag" --draft=false --prerelease --latest=false --notes-file "$notes"
else
    gh release edit "$tag" --draft=false --latest --notes-file "$notes"
fi
