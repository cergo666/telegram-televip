# Telegram Web + TeleVip Next

Автоматическая сборка APK с интегрированным TeleVip Next. Для установки достаточно APK со страницы последнего релиза. [Скачать сборку](https://github.com/cergo666/telegram-televip/releases/latest)

## Установка и обновление

1. Скачайте `telegram-televip.apk` и установите его. Пакет сохраняет ID `org.telegram.messenger.web`. При первом переходе с официального Telegram Web Android потребует удалить установленный APK из-за другой подписи. Сделайте это только после проверки, что вы сможете войти в аккаунт снова. Локальные данные, включая секретные чаты, теряются при удалении.
2. Последующие сборки устанавливаются поверх предыдущей. Во всех релизах используется один ключ, а Android versionCode растёт даже при обновлении только модуля.
3. APK проверяет обновления этого репозитория при открытии Telegram и предлагает скачать новую сборку. Ручная проверка находится в TeleVip → «О модуле» → «Проверить обновления». Для установки откройте скачанный APK и подтвердите обновление в Android.

## Сборка

GitHub Actions запускает проверку на 17-й минуте каждого часа. Ручной запуск доступен в [Actions](https://github.com/cergo666/telegram-televip/actions/workflows/build.yml). Проверка скачивает APK Telegram, если CDN изменил `ETag`, заголовка нет или появился новый стабильный релиз TeleVip. Решение о сборке использует `versionName` и `versionCode` Telegram из манифеста APK и тег TeleVip из API GitHub. Базой для сравнения служит `build-info.json` последнего опубликованного релиза.

Патч делает подавление штатного обновления Telegram постоянным через встроенные хуки TeleVip и заменяет обновляющий код TeleVip на проверку нашего GitHub Releases. LSPatch встраивает модуль в Telegram. Перед выпуском workflow проверяет подпись, содержимое APK и запуск APK на Android 15. `build-info.json` содержит версии и коммит TeleVip. Архив `televip-source.tar.gz` содержит исходники модуля с патчем.

Ключ находится в секретах репозитория `APK_KEYSTORE_BASE64` и `APK_KEYSTORE_PASSWORD`. Публичный отпечаток сертификата хранится в `scripts/signing-cert.sha256`. Сохранение ключа необходимо для дальнейших обновлений уже установленных сборок.

### Исходные проекты

- [Telegram for Android · GPL-2.0](https://github.com/DrKLO/Telegram)
- [TeleVip Next · GPL-3.0](https://github.com/doandat943/TeleVip-Next-LSPosed)
- [JingMatrix LSPatch · GPL-3.0](https://github.com/JingMatrix/LSPatch/tree/v1.2)
