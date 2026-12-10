#!/usr/bin/env python3
"""Apply the bundled-client patches to the selected TeleVip source tree."""

import json
import re
import sys
from pathlib import Path

project = Path(sys.argv[1])
info = json.loads(Path("build/build-info.json").read_text())
java = project / "app/src/main/java/com/magiii/televipnext"


def replace(path, original, replacement):
    text = path.read_text()
    if text.count(original) != 1:
        raise SystemExit(f"Patch context changed in {path}")
    path.write_text(text.replace(original, replacement))


hide = java / "features/other/HideUpdateApp.java"
replace(hide, "import com.magiii.televipnext.Configs.ConfigManager;\n", "")
replace(hide, "return ConfigManager.hideUpdateApp != null && ConfigManager.hideUpdateApp.isEnable();",
        "return true;")
replace(hide, "            HMethod.hookMethod(checkMethod, SUPPRESS_HOOK);",
        "            HMethod.hookMethod(checkMethod, SUPPRESS_HOOK);\n"
        '            android.util.Log.i("TeleVipBuild", "Telegram updater hook installed");')
config = java / "Configs/ConfigManager.java"
replace(config, "        items.add(hideUpdateApp);\n", "")
replace(config, "        ConfigPreferences.init();\n        load();",
        "        ConfigPreferences.init();\n        FirstInstallDefaults.apply();\n        load();")
preset = json.loads(Path("presets/first-install.json").read_text())
if (not isinstance(preset.get("settings"), dict)
        or not preset["settings"] or preset.get("includes_api_keys") is not False):
    raise SystemExit("Invalid first-install preset settings or API key flag")
preset_source = Path("patches/FirstInstallDefaults.java").read_text()
preset_literal = json.dumps(json.dumps(preset, ensure_ascii=False, separators=(",", ":")))
(java / "Configs/FirstInstallDefaults.java").write_text(
    preset_source.replace("@FIRST_INSTALL_PRESET@", preset_literal)
                 .replace("@FIRST_INSTALL_SETTING_COUNT@", str(len(preset["settings"]))))

replace(java / "TeleVip.java", "import com.magiii.televipnext.Configs.ConfigManager;",
        "import com.magiii.televipnext.Configs.ConfigManager;\n"
        "import com.magiii.televipnext.features.other.HideUpdateApp;")
replace(java / "TeleVip.java",
        '        if (!runSafe("ConfigManager.loadAndRead", ConfigManager::loadAndRead)) failed++;',
        '        if (!runSafe("ConfigManager.loadAndRead", ConfigManager::loadAndRead)) failed++;\n'
        '        HideUpdateApp.init();')

replace(java / "Clients/ClientManager.java", "return this.pkg.equals(pkg);",
        'return this.pkg.equals(pkg) || (this == TelegramWeb && "org.telegram.messenger.tvp".equals(pkg));')
scope = project / "app/src/main/resources/META-INF/xposed/scope.list"
if scope.exists():
    scope.write_text(scope.read_text().rstrip() + "\norg.telegram.messenger.tvp\n")

gradle = project / "app/build.gradle"
source_version = re.search(r'^\s*versionName "([^"]+)"', gradle.read_text(), re.MULTILINE)
if not source_version or source_version[1] != info["module_tag"].removeprefix("v"):
    raise SystemExit("TeleVip source version does not match the release tag")
replace(gradle, "    compileSdk 36\n", '    compileSdk 36\n    buildToolsVersion "36.0.0"\n')
replace(gradle, "        release {\n            if (hasReleaseSigning)",
        '        release {\n            buildConfigField "boolean", "IS_DEV_BUILD", "false"\n'
        '            if (hasReleaseSigning)')

replace(gradle, '        testInstrumentationRunner "androidx.test.runner.AndroidJUnitRunner"',
        """        buildConfigField "int", "TELEGRAM_API_ID", System.getenv("TELEGRAM_API_ID") ?: "0"
        buildConfigField "String", "TELEGRAM_API_HASH",
                groovy.json.JsonOutput.toJson(System.getenv("TELEGRAM_API_HASH") ?: "")

        testInstrumentationRunner "androidx.test.runner.AndroidJUnitRunner"
""".rstrip())

updater = java / "updater/UpdateManager.java"
replacement = Path("patches/UpdateManager.java").read_text()
updater.write_text(replacement.replace("@BUILD_CODE@", str(info["version_code"]))
                   .replace("@TELEGRAM_VERSION@", info["telegram_version"])
                   .replace("@MODULE_TAG@", info["module_tag"]))

for name in ("UpdateDialog.java", "UpdateInstaller.java", "UpdateSettings.java"):
    (java / "updater" / name).write_text((Path("patches") / name).read_text())

settings = java / "settings/ui/CreditsSheet.java"
replace(settings, "import com.magiii.televipnext.Configs.ConfigPreferences;\n", "")
replace(settings, "import com.magiii.televipnext.updater.UpdateManager;",
        "import com.magiii.televipnext.updater.UpdateManager;\n"
        "import com.magiii.televipnext.updater.UpdateSettings;")
replace(settings, """        // Row 2: Auto-Check & Download Updates
        card.addView(createDivider(activity, p));
        boolean autoEnabled = !ConfigPreferences.contains(Keys.AutoUpdateCheck)
                || ConfigPreferences.getBoolean(Keys.AutoUpdateCheck);
        card.addView(createSwitchRow(
                activity, p, Keys.AutoUpdateCheck, Keys.AutoUpdateCheck + "Desc",
                autoEnabled, next -> ConfigPreferences.putBoolean(Keys.AutoUpdateCheck, next)));""",
        """        card.addView(createDivider(activity, p));
        card.addView(UpdateSettings.intervalRow(activity, p));""")
replace(settings, "        card.addView(checkRow);",
        "        checkRow.setLayoutDirection(View.LAYOUT_DIRECTION_LTR);\n"
        "        UpdateSettings.addCheckIcon(checkRow, p, rtl);\n"
        "        card.addView(checkRow);")
replace(settings, "                }\n\n                populateContributorsEntrySlot(\n",
        """                }

                LinearLayout repositoryCard = new LinearLayout(activity);
                repositoryCard.setOrientation(LinearLayout.VERTICAL);
                repositoryCard.setBackground(UiDesign.createCardDrawable(p, dp(activity, p.cardRadiusDp)));
                repositoryCard.setClipToOutline(true);
                repositoryCard.addView(createSectionHeaderRow(activity, p, mediumTf,
                        UpdateSettings.repositorySectionTitle(), p.accentBlue, UiDesign.ICON_CODE));
                repositoryCard.addView(createDivider(activity, p));
                repositoryCard.addView(UpdateSettings.repositoryRow(activity, p));
                LinearLayout.LayoutParams repositoryLp = new LinearLayout.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                repositoryLp.topMargin = dp(activity, 12);
                content.addView(repositoryCard, repositoryLp);

                populateContributorsEntrySlot(
""")

tools_settings = java / "settings/ui/SettingsActivity.java"
replace(tools_settings, "import com.magiii.televipnext.updater.UpdateManager;",
        "import com.magiii.televipnext.updater.UpdateManager;\n"
        "import com.magiii.televipnext.updater.UpdateSettings;")
replace(tools_settings,
        "            card.addView(buildTextItemContainer(actions.get(i), p, i == 0));",
        """            ConfigItem action = actions.get(i);
            card.addView(buildTextItemContainer(action, p, i == 0));
            if (Keys.DeveloperChannel.equals(action.getKey())) {
                card.addView(createHairlineDivider(p));
                card.addView(UpdateSettings.repositoryRow(context, p));
            }""")

ui = java / "settings/ui/UiDesign.java"
replace(ui, "    public static final int ICON_BACKUP = 19;",
        "    public static final int ICON_BACKUP = 19;\n"
        "    public static final int ICON_CLOCK = 20;")
replace(ui, "                        case ICON_UPDATE: {",
        """                        case ICON_CLOCK: {
                            stroke.setStrokeWidth(2.0f);
                            c.drawCircle(12f, 12f, 8f, stroke);
                            c.drawLine(12f, 7f, 12f, 12f, stroke);
                            c.drawLine(12f, 12f, 16f, 14f, stroke);
                            break;
                        }
                        case ICON_UPDATE: {""")

hooks = java / "HookEntry.java"
(java / "TelegramClientIdentity.java").write_text(Path("patches/TelegramClientIdentity.java").read_text())
replace(hooks, "        Utils.sourceDir = appInfo != null ? appInfo.sourceDir : null;",
        "        Utils.sourceDir = appInfo != null ? appInfo.sourceDir : null;\n"
        "        TelegramClientIdentity.install(classLoader);")
hooks.write_text(re.sub(r"(?m)^[ \t]+UpdateManager\.init\((?:app|act)\);\n", "",
                        hooks.read_text()))

# A bundled module is updated by replacing the host APK.
receiver = java / "updater/ModuleReplacedReceiver.java"
if receiver.exists():
    replace(project / "app/src/main/AndroidManifest.xml", """        <receiver
            android:name=".updater.ModuleReplacedReceiver"
            android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>

""", "")
    receiver.unlink()
    replace(java / "updater/ModuleSnapshot.java",
            "emitted by {@link ModuleReplacedReceiver}", "emitted by the module replacement receiver")

replace(hooks, '        HMethod.hookMethod(Activity.class, "onResume", new BaseMethodHook() {',
        """        HMethod.hookMethod(Activity.class, "onPause", new BaseMethodHook() {
            @Override
            protected void beforeMethod(MethodHookParam param) {
                if (param.thisObject instanceof Activity) {
                    UpdateManager.onTelegramPaused((Activity) param.thisObject);
                }
            }
        });

        HMethod.hookMethod(Activity.class, "onResume", new BaseMethodHook() {""")

replace(hooks, "                Activity act = (Activity) param.thisObject;\n                Class<?> launchCls",
        "                Activity act = (Activity) param.thisObject;\n"
        "                UpdateManager.onActivityResumed(act);\n"
        "                Class<?> launchCls")
