#!/usr/bin/env bash
set -euo pipefail

code=$(jq -er .version_code build/build-info.json)
telegram=$(jq -er .telegram_version build/build-info.json)
module=$(jq -er .module_tag build/build-info.json)
commit=$(jq -er .module_commit build/build-info.json)
tag="build-$code"
web_apk=$(jq -er '.apks["org.telegram.messenger.web"]' build/build-info.json)
parallel_apk=$(jq -er '.apks["org.telegram.messenger.tvp"]' build/build-info.json)
notes=$(mktemp)
trap 'rm -f "$notes"' EXIT

cat > "$notes" <<NOTES
- Telegram Web $telegram из [официального APK](https://telegram.org/dl/android/apk).
- TeleVip Next [$module](https://github.com/doandat943/TeleVip-Next-LSPosed/tree/$commit), встроенный через [LSPatch 1.2](https://github.com/JingMatrix/LSPatch/tree/v1.2).
- Android versionCode: $code. APK подписан ключом этого репозитория.

- [Обычная сборка](https://github.com/cergo666/telegram-televip/releases/download/$tag/$web_apk) использует пакет \`org.telegram.messenger.web\`. Для установки поверх официальной Web-версии требуется переустановка из-за смены подписи.
- [Параллельная сборка](https://github.com/cergo666/telegram-televip/releases/download/$tag/$parallel_apk) использует пакет \`org.telegram.messenger.tvp\` и устанавливается рядом с официальной.

При обновлении скачивайте APK своего варианта. \`telegram-televip.apk\` — ссылка для совместимости со старой обычной сборкой.

Исходники модуля с патчем приложены. Публичный репозиторий Telegram for Android — [DrKLO/Telegram](https://github.com/DrKLO/Telegram).
NOTES
printf '\n' >> "$notes"
cat build/changelog.md >> "$notes"

if gh release view "$tag" --json isDraft > build/release-state.json 2>/dev/null; then
    jq -e '.isDraft' build/release-state.json >/dev/null
else
    gh release create "$tag" --draft --target "$GITHUB_SHA" --notes-file "$notes" \
        --title "Telegram $telegram + TeleVip $module ($code)"
fi
gh release upload "$tag" --clobber build/telegram-televip.apk build/telegram-televip.apk.sha256 \
    build/build-info.json build/televip-source.tar.gz build/changelog.json \
    "build/$web_apk" "build/$parallel_apk"
gh release edit "$tag" --draft=false --latest --notes-file "$notes"
