package com.magiii.televipnext.core.config;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

final class LegacySettingsMigration {
    private static final String APPLIED = "TeleVipBuildMigratedV2";

    private LegacySettingsMigration() {}

    static void apply() {
        Map<String, Object> prefs = ConfigPreferences.getAllSnapshot();
        if (prefs.isEmpty() || Boolean.TRUE.equals(prefs.get(APPLIED))) return;
        Map<String, Object> writes = new LinkedHashMap<>();
@RENAMED_SETTINGS@
        Object upload = prefs.get("UploadSpeed");
        if (upload instanceof Boolean && !prefs.containsKey("UploadSpeedInt")) {
            writes.put("UploadSpeedInt", (Boolean) upload ? 1 : 0);
        }
        writes.put(APPLIED, true);
        ConfigPreferences.applyBatch(writes, Collections.emptySet());
    }

    private static void copyBoolean(Map<String, Object> prefs, Map<String, Object> writes,
                                    String oldKey, String newKey) {
        Object value = prefs.get(oldKey);
        if (value instanceof Boolean && !prefs.containsKey(newKey)) writes.put(newKey, value);
    }
}
