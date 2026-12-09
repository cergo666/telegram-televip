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
replace(java / "Configs/ConfigManager.java", "        items.add(hideUpdateApp);\n", "")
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

(java / "updater/UpdateDialog.java").write_text(Path("patches/UpdateDialog.java").read_text())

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
        card.addView(UpdateSettings.intervalRow(activity, p));
        card.addView(createDivider(activity, p));
        card.addView(UpdateSettings.repositoryRow(activity, p,
                () -> openUrl(activity, UpdateManager.projectPage(), null)));""")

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

(java / "updater/UpdateSettings.java").write_text(Path("patches/UpdateSettings.java").read_text())
