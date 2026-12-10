# Telegram Web + TeleVip Next

[![Последний релиз](https://shields.io/github/v/release/cergo666/telegram-televip?label=release)](https://github.com/cergo666/telegram-televip/releases/latest)
[![Сборка](https://github.com/cergo666/telegram-televip/actions/workflows/build.yml/badge.svg?branch=main)](https://github.com/cergo666/telegram-televip/actions/workflows/build.yml)
[![Загрузки](https://shields.io/github/downloads/cergo666/telegram-televip/total)](https://github.com/cergo666/telegram-televip/releases)
[![Звёзды](https://badgen.net/github/stars/cergo666/telegram-televip)](https://github.com/cergo666/telegram-televip)
[![Лицензия](https://badgen.net/github/license/cergo666/telegram-televip)](LICENSE)

Сборки Android на основе Telegram Web с уже встроенным модулем TeleVip Next. В каждом релизе два подписанных APK. [Скачать последний релиз](https://github.com/cergo666/telegram-televip/releases/latest)

- [Установка](#установка)
- [Обновления и уведомления](#обновления-и-уведомления)
- [Автоматическая сборка](#автоматическая-сборка)
- [Настройка своего репозитория](#настройка-своего-репозитория)
- [История звёзд](#история-звёзд)

## Установка

Выберите APK по суффиксу. В имени файла указаны версии Telegram и TeleVip, затем номер сборки `build-N`.

- **Telegram** (`-web.apk`) использует пакет `org.telegram.messenger.web`. При первом переходе с официального Telegram Web Android потребует удалить установленное приложение из-за смены подписи. При удалении теряются локальные данные, включая секретные чаты.
- **TeleVip, клон приложения** (`-clone.apk`) использует пакет `org.telegram.messenger.tvp` и устанавливается рядом с официальным Telegram.

При чистой установке TeleVip применяет [преднастройки](presets/first-install.json), включая фильтры сообщений и переводчик. При обновлении сохраняются текущие настройки.

Последующие версии устанавливаются поверх того же варианта. Сборки подписаны одним ключом. Android `versionCode` увеличивается даже при обновлении только модуля.

## Скриншоты

<p>
  <img src="docs/screenshots/tools.jpg" width="270" alt="Вкладка «Инструменты» TeleVip Next">
  <img src="docs/screenshots/about.jpg" width="270" alt="Раздел «О модуле» и настройки обновлений">
</p>

## Обновления и уведомления

- **Обновления APK.** Клиент читает манифест последнего релиза GitHub и выбирает APK для своего пакета. По умолчанию проверка идёт раз в час, пока приложение открыто. В **TeleVip → О модуле** можно запустить её вручную, выбрать интервал 3, 6, 12 или 24 часа либо отключить автопроверку. После нажатия «Скачать и установить» приложение показывает прогресс загрузки, проверяет APK и открывает системный установщик Android. При первой установке Android может запросить разрешение на установку из этого приложения. Ссылка на репозиторий сборки есть в разделах «Инструменты» и «О модуле».
- **Список изменений.** В русских и английских заметках сначала идут изменения сборки, затем Telegram Web и TeleVip Next, если эти компоненты обновились. Ссылки на APK идут после заметок. В приложении русский перевод показывается при русской системной локали. Для остальных локалей доступен английский оригинал.
- **Уведомления.** При наличии Google Play Services приложение запрашивает токен Firebase Cloud Messaging автоматически. На Android 13 и новее нужно разрешить уведомления приложению. [Как Telegram регистрирует push](https://core.telegram.org/api/push-updates)

## Автоматическая сборка

[GitHub Actions](https://github.com/cergo666/telegram-televip/actions/workflows/build.yml) запускает проверку на **50-й минуте каждого часа** по cron `50 * * * *`. В истории GitHub такой запуск называется **Hourly release check**. Планировщик GitHub может запустить его с задержкой. [Расписание в workflow](.github/workflows/build.yml#L4)

1. Workflow проверяет стабильный релиз TeleVip Next и заголовок `ETag` официального APK Telegram. APK скачивается при изменении `ETag`, отсутствии заголовка или выходе модуля. Версия и номер сборки читаются из манифеста.
2. Сборка начинается при изменении Telegram или модуля. Если Telegram новее версии, подтверждённой TeleVip, workflow ждёт совместимого релиза модуля.
3. Перед публикацией проверяются подпись и содержимое обоих APK. Тест на Android 15 проверяет запуск, установку клона рядом с официальным Telegram Web, повторную установку клона, подключение параметров входа и интервал проверки обновлений. Кэшируются зависимости Gradle и чистый снимок эмулятора.
4. Для новой версии CI устанавливает APK последнего релиза и обновляет его через встроенный апдейтер. Обычная сборка и клон должны установить подписанный APK своего пакета, запуститься и сохранить изменённую настройку. Публикация запускается только после двух успешных проверок. Чистая установка отдельно проверяет совместимость включённых в преднастройку параметров с модулем. Новые параметры, которых в преднастройке нет, получают значения по умолчанию из модуля.

### Ручной запуск

В GitHub Actions откройте **Build Telegram with TeleVip → Run workflow**.

- Без параметров — обычная проверка версий.
- `verify_current` — пересобрать текущий релиз и запустить тесты без публикации.
- `rebuild_client` — выпустить изменения сборки, даже если версии Telegram и TeleVip прежние.
- `verify_upgrade` — проверить переход с последнего релиза на новую сборку без публикации.
- `overwrite_current` — заменить APK текущего релиза, сохранив его номер сборки и чейнджлог.

### Файлы релиза

- `build-info.json` — версии, исходный коммит модуля, проверенная версия Telegram и имена APK.
- `update-manifest.json` — номер сборки, имя, размер и SHA-256 APK для каждого пакета. Приложение загружает его напрямую со страницы релизов.
- `changelog.json` — заметки для диалога обновления. Источники — релиз TeleVip и совпавшая версия из официального канала Telegram Android Beta. Проверенные переводы хранятся в [`changelogs/reviewed.json`](changelogs/reviewed.json). Для других пунктов используется Яндекс Переводчик с резервом на Google Translate. При недоступности перевода остаётся оригинал.
- `televip-source.tar.gz` — исходники модуля с патчами.
- `SHA256SUMS` — контрольные суммы APK.

## Настройка своего репозитория

Добавьте секреты GitHub Actions:

- `TELEGRAM_API_ID` и `TELEGRAM_API_HASH` — данные [собственного приложения Telegram](https://core.telegram.org/api/obtaining_api_id). Они встраиваются в оба APK и доступны для извлечения из них. Архив исходников содержит только код настройки. После смены этих параметров запустите `rebuild_client`.
- `APK_KEYSTORE_BASE64` и `APK_KEYSTORE_PASSWORD` — хранилище ключа подписи и его пароль. Обновите публичный отпечаток в [`scripts/signing-cert.sha256`](scripts/signing-cert.sha256). Для совместимости с установленными сборками сохраняйте тот же ключ.

## История звёзд

[![История звёзд репозитория](https://gitshine.com/stars/cergo666/telegram-televip)](https://gitshine.com/cards?repo=cergo666/telegram-televip)

## Исходные проекты

- [Telegram for Android · GPL-2.0](https://github.com/DrKLO/Telegram)
- [TeleVip Next · GPL-3.0](https://github.com/doandat943/TeleVip-Next-LSPosed)
- [JingMatrix LSPatch · GPL-3.0](https://github.com/JingMatrix/LSPatch/tree/v1.2)
