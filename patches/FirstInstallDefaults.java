package com.magiii.televipnext.Configs;

import android.content.Context;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.util.Log;

import com.magiii.televipnext.application.ApplicationLoaderHook;
import com.magiii.televipnext.features.filters.MessageFilterConfig;
import com.magiii.televipnext.features.translator.TranslatorConfig;

import java.util.Map;

final class FirstInstallDefaults {
    private static final String PRESET = @FIRST_INSTALL_PRESET@;

    private static final int SETTINGS_COUNT = @FIRST_INSTALL_SETTING_COUNT@;

    private FirstInstallDefaults() {}

    static void apply() {
        Map<String, Object> preferences = ConfigPreferences.getAllSnapshot();
        if (!preferences.isEmpty()) return;
        Context context = ApplicationLoaderHook.getApplicationContext();
        try {
            PackageInfo host = context.getPackageManager().getPackageInfo(context.getPackageName(), 0);
            if (host.firstInstallTime == 0 || host.firstInstallTime != host.lastUpdateTime) return;

            SettingsBackupCodec.ParseResult preset = SettingsBackupCodec.parseFromJson(PRESET);
            if (!preset.validFormat || preset.hasApiKeys) {
                Log.e("TeleVipBuild", "Bundled settings preset is invalid");
                return;
            }
            if (preset.flatSettings.size() != SETTINGS_COUNT
                    || preset.messageFilters == null || preset.translator == null) {
                Log.w("TeleVipBuild", "Bundled preset includes unsupported settings");
            }
            SettingsBackupCodec.ApplyPlan plan = SettingsBackupCodec.buildApplyPlan(preset, preferences, false);
            if (ConfigPreferences.applyBatch(plan.valuesToWrite, plan.keysToRemove)) {
                MessageFilterConfig.reloadFromPrefs();
                TranslatorConfig.reloadFromPrefs();
                Log.i("TeleVipBuild", "First-install settings applied");
            }
        } catch (PackageManager.NameNotFoundException failure) {
            Log.w("TeleVipBuild", "Cannot check package installation time", failure);
        }
    }
}
