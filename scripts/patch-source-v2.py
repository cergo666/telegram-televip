#!/usr/bin/env python3
"""Adapt the TeleVip Next 2.x source tree for the bundled client."""

import hashlib
import json
import re
import sys
from pathlib import Path


def replace(path, original, replacement):
    text = path.read_text()
    if text.count(original) != 1:
        raise SystemExit(f"Patch context changed in {path}: {original.splitlines()[0]}")
    path.write_text(text.replace(original, replacement))


root = Path(sys.argv[1])
info = json.loads(Path("build/build-info.json").read_text())
java = root / "app/src/main/java/com/magiii/televipnext"

# R8 names below are specific to the official Web APK at this exact digest.
# Repackaging changes the package ID, but keeps these Java class and method names.
with Path("build/Telegram.apk").open("rb") as apk:
    web_1350 = hashlib.file_digest(apk, "sha256").hexdigest() == (
        "6c14dc1eaea56bb7bd042ec89b97cec667a442caffb85225686c2e8be6e59be9"
    )

renames = {
    "language": "core.i18n",
    "Configs": "core.config",
    "application.ApplicationLoaderHook": "core.utils.HostApplicationContext",
    "base.BaseMethodHook": "xposed.BaseMethodHook",
    "settings.ui.UiDesign": "design.uikit.UiDesign",
    "virtuals.ActionBar.Theme": "telegram.virtuals.actionbar.Theme",
    "utils.Utils": "core.utils.Utils",
}


# Older installations and the existing first-install preset use the 1.x keys.
renamed_settings = {
    "SaveEditsHistory": "EditHistory",
    "SecretMediaSave": "KeepDisappearingMedia",
    "ShowMediaFileSize": "MediaFileSize",
    "LocalPremiumStatus": "LocalPremium",
    "RemovesContentSaving": "UnlockContentSaving",
}
reworked_settings = {
    "PreventMedia", "ChristmasMode", "DisableChannelSwipeBack",
    "ShowMutualContactBadge", "ShowTimeSeconds",
}


def update_preset(preset):
    if preset["format"] == "televip_settings":
        preset["format"] = "televipnext_settings"
    settings = preset["settings"]
    for old, new in renamed_settings.items():
        if old in settings:
            settings[new] = settings.pop(old)
    if "UploadSpeed" in settings:
        settings["UploadSpeedInt"] = int(settings.pop("UploadSpeed"))
    for key in reworked_settings:
        settings.pop(key, None)
    return preset


def install_settings_migration():
    pairs = "\n".join(f'        copyBoolean(prefs, writes, "{old}", "{new}");'
                      for old, new in renamed_settings.items())
    template = Path("patches/LegacySettingsMigration.java").read_text()
    (java / "core/config/LegacySettingsMigration.java").write_text(
        template.replace("@RENAMED_SETTINGS@", pairs))


def install_source(name, directory):
    text = Path("patches", name).read_text()
    for original, new in renames.items():
        text = text.replace("com.magiii.televipnext." + original, "com.magiii.televipnext." + new)
    text = text.replace("ApplicationLoaderHook.getApplicationContext()", "HostApplicationContext.getApplicationContext()")
    text = text.replace("UpdateManager", "RepositoryUpdater")
    if name == "UpdateManager.java":
        name = "RepositoryUpdater.java"
        for key in ("version_code", "telegram_version", "module_tag"):
            token = "BUILD_CODE" if key == "version_code" else key.upper()
            text = text.replace(f"@{token}@", str(info[key]))
    elif name == "FirstInstallDefaults.java":
        preset = json.loads(Path("presets/first-install.json").read_text())
        if not isinstance(preset.get("settings"), dict) or not preset["settings"] or preset.get("includes_api_keys") is not False:
            raise SystemExit("Invalid first-install preset settings or API key flag")
        preset = update_preset(preset)
        text = text.replace("@FIRST_INSTALL_PRESET@", json.dumps(json.dumps(preset, ensure_ascii=False)))
        text = text.replace("@FIRST_INSTALL_SETTING_COUNT@", str(len(preset["settings"])))
    elif name == "UpdateSettings.java":
        text = text.replace("import com.magiii.televipnext.design.uikit.UiDesign;",
                            "import com.magiii.televipnext.design.uikit.UiDesign;\n"
                            "import com.magiii.televipnext.design.components.UiVectorIcons;")
        text = text.replace("UiDesign.ICON_", "UiVectorIcons.ICON_").replace("UiDesign.UiIcons.", "UiDesign.")
    (java / directory / name).write_text(text)


for patch in ("UpdateManager.java", "UpdateDialog.java", "UpdateInstaller.java", "UpdateSettings.java"):
    install_source(patch, "updater")
install_source("FirstInstallDefaults.java", "core/config")
install_source("TelegramClientIdentity.java", "")
install_settings_migration()

dialog = java / "updater/UpdateDialog.java"
replace(dialog, "import android.app.AlertDialog;", "import android.app.Dialog;")
replace(dialog, "import com.magiii.televipnext.design.uikit.UiDesign;",
        "import com.magiii.televipnext.design.uikit.UiDesign;\n"
        "import com.magiii.televipnext.design.uikit.UiDialog;")
replace(dialog, "    private AlertDialog dialog;", """    private Dialog dialog;
    private TextView positive;
    private TextView negative;""")
replace(dialog, "active != null && active.dialog.isShowing()",
        "active != null && active.dialog != null && active.dialog.isShowing()")
replace(dialog, "        if (active != null) active.dialog.dismiss();",
        "        if (active != null && active.dialog != null) active.dialog.dismiss();")
replace(dialog, """        int theme = palette.light ? android.R.style.Theme_Material_Light_Dialog_Alert
                : android.R.style.Theme_Material_Dialog_Alert;
""", "")
replace(dialog, """        dialog = new AlertDialog.Builder(activity, theme)
                .setTitle(russian ? "Доступно обновление" : "Update available")
                .setView(body)
                .setNegativeButton(android.R.string.cancel, null)
                .setPositiveButton(russian ? "Скачать и установить" : "Download and install", null)
                .show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(palette.accentBlue);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> RepositoryUpdater.downloadOrInstall(activity, release));""",
        """        LinearLayout actions = new LinearLayout(activity);
        actions.setGravity(android.view.Gravity.END);
        negative = actionButton();
        negative.setOnClickListener(v -> dialog.dismiss());
        actions.addView(negative);
        positive = actionButton();
        positive.setOnClickListener(v -> RepositoryUpdater.downloadOrInstall(activity, release));
        actions.addView(positive);
        body.addView(actions);
        dialog = new UiDialog.Builder(activity)
                .setPalette(palette)
                .setTitle(russian ? "Доступно обновление" : "Update available")
                .setScrollableView(body)
                .show();
        if (dialog == null) {
            active = null;
            return;
        }""")
replace(dialog, """    private void updateControls() {""",
        """    private TextView actionButton() {
        TextView button = text("", 14, palette.accentBlue, true, 0);
        button.setGravity(android.view.Gravity.CENTER);
        button.setPadding(dp(9), 0, dp(9), 0);
        button.setMinHeight(dp(48));
        button.setBackground(UiDesign.createRowRipple(palette.ripple));
        return button;
    }

    private void updateControls() {""")
replace(dialog, "        TextView positive = dialog.getButton(AlertDialog.BUTTON_POSITIVE);\n", "")
replace(dialog, "dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setText", "negative.setText")

update_settings = java / "updater/UpdateSettings.java"
replace(update_settings, "import android.app.AlertDialog;", "import android.app.Dialog;")
replace(update_settings, "import com.magiii.televipnext.design.uikit.UiDesign;",
        "import com.magiii.televipnext.design.uikit.UiDesign;\n"
        "import com.magiii.televipnext.design.uikit.UiDialog;")
replace(update_settings, """        int theme = palette.light ? android.R.style.Theme_Material_Light_Dialog_Alert
                : android.R.style.Theme_Material_Dialog_Alert;
        row.setOnClickListener(v -> new AlertDialog.Builder(activity, theme)
                .setTitle(title)
                .setSingleChoiceItems(options, selection(), (dialog, index) -> {
                    RepositoryUpdater.setCheckIntervalHours(HOURS[index]);
                    summary.setText(options[index]);
                    dialog.dismiss();
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show());""",
        """        row.setOnClickListener(v -> {
            LinearLayout choices = new LinearLayout(activity);
            choices.setOrientation(LinearLayout.VERTICAL);
            Dialog[] chooser = new Dialog[1];
            for (int i = 0; i < options.length; i++) {
                final int index = i;
                TextView option = text(activity,
                        i == selection() ? palette.accentBlue : palette.textPrimary, options[i], 15);
                option.setMinHeight(dp(activity, 44));
                option.setGravity(Gravity.CENTER_VERTICAL);
                option.setBackground(UiDesign.createRowRipple(palette.ripple));
                option.setOnClickListener(view -> {
                    RepositoryUpdater.setCheckIntervalHours(HOURS[index]);
                    summary.setText(options[index]);
                    if (chooser[0] != null) chooser[0].dismiss();
                });
                choices.addView(option);
            }
            chooser[0] = new UiDialog.Builder(activity).setPalette(palette).setTitle(title)
                    .setScrollableView(choices)
                    .setNegativeButton(activity.getText(android.R.string.cancel), null)
                    .show();
        });""")

gradle = root / "app/build.gradle"
source_version = re.search(r'^\s*versionName "([^"]+)"', gradle.read_text(), re.MULTILINE)
if not source_version or source_version[1] != info["module_tag"].removeprefix("v"):
    raise SystemExit("TeleVip source version does not match the release tag")
replace(gradle, "    compileSdk 36\n", '    compileSdk 36\n    buildToolsVersion "36.0.0"\n')
replace(gradle, '        buildConfigField "boolean", "IS_DEV_BUILD", "${isReleaseDevBuild}"',
        '''        buildConfigField "boolean", "IS_DEV_BUILD", "false"
        buildConfigField "int", "TELEGRAM_API_ID", System.getenv("TELEGRAM_API_ID") ?: "0"
        buildConfigField "String", "TELEGRAM_API_HASH",
                groovy.json.JsonOutput.toJson(System.getenv("TELEGRAM_API_HASH") ?: "")''')

welcome = java / "settings/ui/WelcomeGate.java"
for color in ("0xFF28A8EA", "0xFF34C759", "0xFFFF9F0A"):
    replace(welcome, f"                    {color},\n                    true));",
            f"                    {color},\n                    false));")
has_pending_joins = "boolean hasPendingJoins()" in welcome.read_text()
if not has_pending_joins:
    replace(welcome, "            return activeCount() > 0;",
            "            return isAllAlreadyJoined() || !pendingJoinTargets().isEmpty();")

welcome_test = root / ("app/src/test/java/com/magiii/televipnext/"
                       "settings/ui/WelcomeGateTest.java")
replace(welcome_test, """    public void communitySelectionModel_defaultsSelectAllTargets() {
        WelcomeGate.CommunitySelectionModel model = WelcomeGate.CommunitySelectionModel.createDefault();
        assertEquals(3, model.size());""",
        """    public void communitySelectionModel_selectsTargetsOnlyAfterOptIn() {
        WelcomeGate.CommunitySelectionModel model = WelcomeGate.CommunitySelectionModel.createDefault();
        assertEquals(3, model.size());
        assertEquals(0, model.activeCount());
        assertFalse(model.isMasterChecked());
        assertTrue(model.pendingJoinTargets().isEmpty());
        assertTrue(model.toggleMaster(false));""")
replace(welcome_test, """        assertTrue(model.toggleEntry(1, false));
        assertEquals(2, model.activeCount());
        assertEquals("@televipnext, @televipnext_assets", model.pendingHandlesSummary());""",
        """        assertTrue(model.toggleEntry(1, false));
        assertEquals(1, model.activeCount());
        assertEquals("@televipnext_chat", model.pendingHandlesSummary());""")
replace(welcome_test, """        assertFalse(model.toggleEntry(0, false));
        assertEquals(3, model.activeCount());""",
        """        assertFalse(model.toggleEntry(0, false));
        assertEquals(1, model.activeCount());
        assertFalse(model.isMasterChecked());
        assertTrue(model.pendingJoinTargets().isEmpty());
        assertTrue(model.toggleMaster(false));
        assertEquals(3, model.activeCount());""")

if has_pending_joins:
    for test_name in (
        "masterUnchecksWhenAlreadyMemberAndUnjoinedDeselected",
        "uncheckingRemainingChildrenUnchecksMaster",
        "asyncMembershipArrivalDoesNotRecheckDeselectedMaster",
    ):
        setup = (f"    public void communitySelectionModel_{test_name}() {{\n"
                 "        WelcomeGate.CommunitySelectionModel model = WelcomeGate.CommunitySelectionModel.createDefault();")
        replace(welcome_test, setup, setup + "\n        assertTrue(model.toggleMaster(false));")

descriptions = {
    "en": "Hide recurring language prompts and repeated Contacts permission requests",
    "ru": "Скрытие окна выбора языка и повторных запросов доступа к контактам",
}
for bundle in sorted((root / "app/src/main/assets/lang").glob("*.json")):
    translations = json.loads(bundle.read_text())
    description = descriptions.get(bundle.stem)
    if description is None:
        description = (translations["SuppressLanguagePopup"] + " · "
                       + translations["QuietContactsNag"])
    text = bundle.read_text()
    updated, count = re.subn(r'^([ \t]*"HidePromptsDesc": )"(?:[^"\\]|\\.)*"',
                             lambda match: match[1] + json.dumps(description, ensure_ascii=False),
                             text, flags=re.MULTILINE)
    if count != 1:
        raise SystemExit(f"Patch context changed in {bundle}: HidePromptsDesc")
    bundle.write_text(updated)

config = java / "core/config/ConfigManager.java"
replace(config, "        ConfigPreferences.init();\n        load();",
        "        ConfigPreferences.init();\n        FirstInstallDefaults.apply();\n"
        "        LegacySettingsMigration.apply();\n        load();")
replace(config, "        childrenHidePrompts.add(hideUpdateApp);", "")
replace(java / "core/config/ConfigPreferences.java", 'PREFS_NAME = "TeleVipNext";', 'PREFS_NAME = "TeleVip";')

hide = java / "features/system/HideUpdateApp.java"
replace(hide, '''        return XposedCompat.isEmbeddedMode()
                || (ConfigManager.hideUpdateApp != null && ConfigManager.hideUpdateApp.isEnable());''',
        "        return true;")
replace(hide, "            XposedCompat.hookMethod(checkMethod, SUPPRESS_HOOK);",
        '            XposedCompat.hookMethod(checkMethod, SUPPRESS_HOOK);\n'
        '            android.util.Log.i("TeleVipBuild", "Telegram updater hook installed");')
if web_1350:
    replace(hide, 'launchCls, Obfuscate.getMethodName("LaunchActivity", "checkAppUpdate"));',
            'launchCls, "A");')
    replace(hide, 'ClassLoad.getClass(ClassNames.TL_HELP_APP_UPDATE, Utils.classLoader, false);\n'
            '        if (tlAppUpdateCls != null) {',
            'ReflectHelper.findClassIfExists("gxc", Utils.classLoader);\n'
            '        if (tlAppUpdateCls != null) {')
    replace(hide, 'String showName = Obfuscate.getMethodName("LaunchActivity", "showUpdateActivity");',
            'String showName = "N0";')
startup = java / "TeleVipNext.java"
replace(startup, "import com.magiii.televipnext.core.config.ConfigManager;",
        "import com.magiii.televipnext.core.config.ConfigManager;\n"
        "import com.magiii.televipnext.features.system.HideUpdateApp;")
replace(startup, "import com.magiii.televipnext.telegram.obfuscate.ObfuscationManager;",
        "import com.magiii.televipnext.telegram.obfuscate.ObfuscationManager;\n"
        "import com.magiii.televipnext.telegram.obfuscate.Obfuscate;\n"
        "import com.magiii.televipnext.core.utils.Utils;")
sign_in_request = '"tdd"' if web_1350 else (
    'Obfuscate.getClassName("org.telegram.tgnet.TLRPC$TL_auth_sendCode")'
)
resolver_step = '        if (!runSafe("ObfuscationManager.initRuntimeResolver", ObfuscationManager::initRuntimeResolver)) failed++;'
replace(startup, resolver_step, resolver_step + "\n"
        f"        TelegramClientIdentity.installSignIn(Utils.classLoader, {sign_in_request});")
updater_hook = "HideUpdateApp.init();"
if "boolean isTeleVipPaused()" in config.read_text():
    updater_hook = "if (!ConfigManager.isTeleVipPaused()) " + updater_hook
startup_config = '        if (!runSafe("ConfigManager.loadAndRead", ConfigManager::loadAndRead)) failed++;'
replace(startup, startup_config, startup_config + "\n        " + updater_hook)

client = java / "telegram/clients/ClientManager.java"
replace(client, "return this.pkg.equals(pkg);",
        'return this.pkg.equals(pkg) || (this == TelegramWeb && "org.telegram.messenger.tvp".equals(pkg));')
scope = root / "app/src/main/resources/META-INF/xposed/scope.list"
scope.write_text(scope.read_text().rstrip() + "\norg.telegram.messenger.tvp\n")

hooks = java / "HookEntry.java"
replace(hooks, "import com.magiii.televipnext.updater.UpdateManager;",
        "import com.magiii.televipnext.updater.RepositoryUpdater;")
replace(hooks, "        Utils.sourceDir = appInfo != null ? appInfo.sourceDir : null;",
        "        Utils.sourceDir = appInfo != null ? appInfo.sourceDir : null;\n"
        "        TelegramClientIdentity.installConnection(classLoader);")
for line in ("                    UpdateManager.init(app);\n", "                UpdateManager.init(act);\n"):
    replace(hooks, line, "")
replace(hooks, "                            UpdateManager.onTelegramResumed(act);",
        "                            RepositoryUpdater.onActivityResumed(act);\n"
        "                            RepositoryUpdater.onTelegramResumed(act);")
replace(hooks, '        Method resumeMethod = ReflectHelper.findMethodInHierarchy(launchClass, "onResume");',
        '''        HMethod.hookMethod(Activity.class, "onPause", new BaseMethodHook() {
            @Override
            protected void beforeMethod(MethodHookParam param) {
                if (param.thisObject instanceof Activity) {
                    RepositoryUpdater.onTelegramPaused((Activity) param.thisObject);
                }
            }
        });
        Method resumeMethod = ReflectHelper.findMethodInHierarchy(launchClass, "onResume");''')

if web_1350:
    install_source("NetworkResumeCheck.java", "")
    pause_call = "                    RepositoryUpdater.onTelegramPaused((Activity) param.thisObject);"
    replace(hooks, pause_call, pause_call + "\n"
            "                    if (launchClass.isInstance(param.thisObject)) NetworkResumeCheck.onPaused();")
    resume_call = "                            RepositoryUpdater.onTelegramResumed(act);"
    replace(hooks, resume_call, resume_call + "\n"
            "                            NetworkResumeCheck.onResumed(act);")

for relative in ("settings/ui/SettingsActivity.java", "settings/ui/SettingsSearchOverlayController.java",
                 "settings/SettingsController.java", "settings/about/CreditsSheet.java"):
    file = java / relative
    file.write_text(file.read_text().replace("UpdateManager", "RepositoryUpdater")
                     .replace("RepositoryUpdater.onTeleVipNextOpened", "RepositoryUpdater.onTeleVipOpened"))

credits = java / "settings/about/CreditsSheet.java"
replace(credits, "import com.magiii.televipnext.updater.RepositoryUpdater;",
        "import com.magiii.televipnext.updater.RepositoryUpdater;\n"
        "import com.magiii.televipnext.updater.UpdateSettings;")
for line in ("                RepositoryUpdater.setActiveCreditsDialog(dialog);\n",
             "                    RepositoryUpdater.setActiveCreditsDialog(null);\n"):
    replace(credits, line, "")
replace(credits, "        card.addView(checkRow);",
        "        UpdateSettings.addCheckIcon(checkRow, p, rtl);\n        card.addView(checkRow);")
start = "        // Row 3: Auto-Check & Download Updates"
end = "        card.addView(autoUpdateRow);"
text = credits.read_text()
replace(credits, text[text.index(start):text.index(end) + len(end)], '''        card.addView(UiSheetComponents.createDivider(activity, p));
        View intervalRow = UpdateSettings.intervalRow(activity, p);
        ui.bind(intervalRow, OPT_AUTO_UPDATE_CHECK);
        card.addView(intervalRow);''')
replace(credits, "RepositoryUpdater.getCachedOrLatestRelease()", "RepositoryUpdater.getLatestRelease()")
replace(credits, "            if (rel != null && !TextUtils.isEmpty(rel.changelog)) {",
        "            String notes = rel == null ? \"\" : rel.getChangelogText();\n"
        "            if (!TextUtils.isEmpty(notes)) {")
replace(credits, "formatChangelogSnippet(rel.changelog)", "formatChangelogSnippet(notes)")
replace(credits, "rel.tag, rel.changelog", "rel.tag, notes")
replace(credits, '''            pillTv.setText(XposedCompat.isEmbeddedMode()
                    ? Translator.get(Keys.UpdateOpenAssetsChannelAction)
                    : (Translator.get(Keys.UpdateInstallAction) + " " + info.tag));''',
        '            pillTv.setText(Translator.get(Keys.UpdateInstallAction) + " " + info.tag);')
contributors = """                    CreditsItemRenderer.populateContributorsEntrySlot(
                            contribSlot, activity, sheet, p, mediumTf, boldTf,"""
replace(credits, contributors,
        """                    LinearLayout repositoryCard = new LinearLayout(activity);
                    repositoryCard.setOrientation(LinearLayout.VERTICAL);
                    repositoryCard.setBackground(UiDesign.createCardDrawable(p, UiSheetComponents.dp(activity, p.cardRadiusDp)));
                    repositoryCard.addView(UpdateSettings.repositoryRow(activity, p));
                    LinearLayout.LayoutParams repositoryLp = new LinearLayout.LayoutParams(
                            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
                    repositoryLp.topMargin = UiSheetComponents.dp(activity, 12);
                    content.addView(repositoryCard, repositoryLp);

""" + contributors)

icons = java / "design/components/UiVectorIcons.java"
replace(icons, "    public static final int ICON_PALETTE = 20;",
        "    public static final int ICON_PALETTE = 20;\n    public static final int ICON_CLOCK = 21;")
clock = '''                    case ICON_CLOCK:
                        path1.addCircle(12f, 12f, 8f, Path.Direction.CW);
                        path2.moveTo(12f, 7f);
                        path2.lineTo(12f, 12f);
                        path2.lineTo(16f, 14f);
                        break;
'''
replace(icons, "                    case ICON_CODE:\n                        path1.moveTo(8.5f, 7.5f);",
        clock + "                    case ICON_CODE:\n                        path1.moveTo(8.5f, 7.5f);")
replace(icons, "                    case ICON_UPDATE:\n                        stroke.setStrokeWidth(2.1f);",
        """                    case ICON_CLOCK:
                        c.drawPath(path1, stroke);
                        c.drawPath(path2, stroke);
                        break;
                    case ICON_UPDATE:
                        stroke.setStrokeWidth(2.1f);""")

settings = java / "settings/ui/SettingsActivity.java"
replace(settings, "import com.magiii.televipnext.updater.RepositoryUpdater;",
        "import com.magiii.televipnext.updater.RepositoryUpdater;\n"
        "import com.magiii.televipnext.updater.UpdateSettings;")
replace(settings, """        }
    }

    private void ensureAllTabsBuilt()""",
        """        }
        if (tabIndex == TAB_TOOLS) {
            View repository = UpdateSettings.repositoryRow(context, p);
            repository.setBackground(UiDesign.createCardDrawable(p, dp(p.cardRadiusDp)));
            pageCol.addView(repository, marginLp(hMargin, 0, hMargin, bMargin));
        }
    }

    private void ensureAllTabsBuilt()""")

manifest = root / "app/src/main/AndroidManifest.xml"
replace(manifest, '''        <receiver
            android:name=".updater.ModuleReplacedReceiver"
            android:exported="false">
            <intent-filter>
                <action android:name="android.intent.action.MY_PACKAGE_REPLACED" />
            </intent-filter>
        </receiver>

''', "")
