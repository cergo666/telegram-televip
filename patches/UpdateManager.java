package com.magiii.televipnext.updater;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.widget.Toast;

import com.magiii.televipnext.Configs.ConfigPreferences;
import com.magiii.televipnext.language.Keys;
import com.magiii.televipnext.language.Translator;
import com.magiii.televipnext.utils.Utils;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.Locale;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.File;
import java.io.InputStream;
import java.lang.ref.WeakReference;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.net.ssl.HttpsURLConnection;

public final class UpdateManager {
    public enum State {
        IDLE, CHECKING, READY_TO_INSTALL, UP_TO_DATE, ERROR,
        DOWNLOADING, INSTALLED_NEEDS_RESTART
    }

    public static final class ReleaseInfo {
        public final String tag;

        final long buildCode;
        final String apkUrl;
        final long apkSize;
        final String apkDigest;
        final JSONObject changelog;

        private ReleaseInfo(String tag, long buildCode, String apkUrl, long apkSize,
                            String apkDigest, JSONObject changelog) {
            this.tag = tag;
            this.buildCode = buildCode;
            this.apkUrl = apkUrl;
            this.apkSize = apkSize;
            this.apkDigest = apkDigest;
            this.changelog = changelog;
        }
        public String getChangelogText() {
            JSONArray sections = changelog == null ? null : changelog.optJSONArray("sections");
            if (sections == null) return "";
            boolean russian = "ru".equals(Locale.getDefault().getLanguage());
            StringBuilder notes = new StringBuilder();
            for (int i = 0; i < sections.length(); i++) {
                JSONObject section = sections.optJSONObject(i);
                if (section == null) continue;
                JSONArray groups = section.optJSONArray("groups");
                if (groups == null) continue;
                for (int j = 0; j < groups.length(); j++) {
                    JSONObject group = groups.optJSONObject(j);
                    JSONArray items = group == null ? null : group.optJSONArray("items");
                    if (items == null) continue;
                    for (int k = 0; k < items.length(); k++) {
                        JSONObject item = items.optJSONObject(k);
                        if (item == null) continue;
                        String english = item.optString("en");
                        String line = russian ? item.optString("ru", english) : english;
                        if (!line.isEmpty()) notes.append("- ").append(line).append('\n');
                    }
                }
            }
            return notes.toString();
        }
    }

    public interface Listener {
        void onUpdateStateChanged(State state, ReleaseInfo release);
    }

    private static final String PROJECT = "cergo666/telegram-televip";
    private static final String RELEASES = "https://github.com/" + PROJECT + "/releases/";
    static final String WEB_PACKAGE = "org.telegram.messenger.web";
    static final String PARALLEL_PACKAGE = "org.telegram.messenger.tvp";
    private static final Pattern APK_NAME =
            Pattern.compile("Telegram-[0-9.]+-TeleVip-[0-9.]+-build-([0-9]+)-(web|clone)\\.apk");
    private static final int BUILD_CODE = @BUILD_CODE@;
    private static final Pattern TAG = Pattern.compile("build-([1-9][0-9]{0,9})");
    static final String CHECK_HOURS_KEY = "ReleaseCheckHours";
    private static final String LAST_CHECK_KEY = "lastCheckTime";
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final ArrayList<WeakReference<Listener>> LISTENERS = new ArrayList<>();
    private static State state = State.IDLE;
    private static ReleaseInfo latest;
    private static WeakReference<Activity> foreground = new WeakReference<>(null);
    private static final Runnable AUTO_CHECK = UpdateManager::scheduleAutoCheck;
    private static String notifiedTag;
    private static boolean manualCheck;
    private static File downloaded;
    private static String downloadedDigest;
    private static int percent;
    private static WeakReference<Activity> installPermissionScreen = new WeakReference<>(null);

    private UpdateManager() {}

    public static State getState() { return state; }
    public static ReleaseInfo getLatestRelease() { return latest; }

    public static String getCurrentVersionTag() {
        return "@TELEGRAM_VERSION@ + TeleVip @MODULE_TAG@ · @BUILD_CODE@";
    }

    public static void addListener(Listener listener) {
        removeListener(listener);
        LISTENERS.add(new WeakReference<>(listener));
    }

    public static void removeListener(Listener listener) {
        LISTENERS.removeIf(reference -> reference.get() == null || reference.get() == listener);
    }

    public static String projectPage() {
        return "https://github.com/" + PROJECT;
    }

    public static void onTelegramResumed(Activity activity) {
        foreground = new WeakReference<>(activity);
        scheduleAutoCheck();
    }

    public static void onTelegramPaused(Activity activity) {
        if (foreground.get() == activity) {
            foreground.clear();
            MAIN.removeCallbacks(AUTO_CHECK);
        }
    }

    public static void onTeleVipOpened(Activity activity) {
        if (foreground.get() == activity) scheduleAutoCheck();
    }

    static int checkIntervalHours() {
        if (ConfigPreferences.contains(Keys.AutoUpdateCheck)
                && !ConfigPreferences.getBoolean(Keys.AutoUpdateCheck)) return 0;
        int hours = ConfigPreferences.getInt(CHECK_HOURS_KEY);
        switch (hours) {
            case 3: case 6: case 12: case 24: return hours;
            default: return 1;
        }
    }

    static void setCheckIntervalHours(int hours) {
        if (hours > 0) ConfigPreferences.putInt(CHECK_HOURS_KEY, hours);
        ConfigPreferences.putBoolean(Keys.AutoUpdateCheck, hours > 0);
        scheduleAutoCheck();
    }

    private static SharedPreferences history(Context context) {
        return context.getSharedPreferences("TeleVipReleaseChecks", Context.MODE_PRIVATE);
    }

    private static void scheduleAutoCheck() {
        MAIN.removeCallbacks(AUTO_CHECK);
        Activity activity = foreground.get();
        if (activity == null || activity.isFinishing() || activity.isDestroyed() ||
                state == State.CHECKING || state == State.DOWNLOADING) return;

        int interval = checkIntervalHours();
        if (interval == 0) return;
        long elapsed = System.currentTimeMillis() - history(activity).getLong(LAST_CHECK_KEY, 0);
        long remaining = TimeUnit.HOURS.toMillis(interval) - elapsed;
        if (elapsed < 0 || remaining <= 0) {
            check(activity, false);
        } else {
            MAIN.postDelayed(AUTO_CHECK, remaining);
        }
    }

    public static void onCheckRowClicked(Context context) {
        Activity activity = context instanceof Activity ? (Activity) context : Utils.getCurrentActivity();
        check(activity, true);
    }

    private static void setState(State value, ReleaseInfo release) {
        state = value;
        latest = release;
        notifyListeners();
    }

    private static void notifyListeners() {
        LISTENERS.removeIf(reference -> reference.get() == null);
        for (WeakReference<Listener> reference : new ArrayList<>(LISTENERS)) {
            Listener listener = reference.get();
            if (listener != null) listener.onUpdateStateChanged(state, latest);
        }
    }

    private static void check(Activity activity, boolean manual) {
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) return;
        if (state == State.DOWNLOADING || (manual && latest != null && isDownloaded(latest))) {
            if (manual) UpdateDialog.show(activity, latest);
            return;
        }
        if (state == State.CHECKING) {
            manualCheck |= manual;
            return;
        }
        manualCheck = manual;
        MAIN.removeCallbacks(AUTO_CHECK);
        history(activity).edit().putLong(LAST_CHECK_KEY, System.currentTimeMillis()).apply();
        setState(State.CHECKING, null);
        Log.i("TeleVipBuild", "Checking GitHub Releases for build " + BUILD_CODE);
        String packageName = activity.getPackageName();
        WeakReference<Activity> screen = new WeakReference<>(activity);
        new Thread(() -> {
            try {
                ReleaseInfo release = fetchRelease(packageName);
                Log.i("TeleVipBuild", release == null ? "Build is current" : "Found " + release.tag);
                MAIN.post(() -> finish(screen, release, false));
            } catch (Exception failure) {
                Log.w("TeleVipBuild", "Release check failed", failure);
                MAIN.post(() -> finish(screen, null, true));
            }
        }, "TeleVip release check").start();
    }

    private static ReleaseInfo fetchRelease(String packageName) throws Exception {
        JSONObject manifest = readJson(RELEASES + "latest/download/update-manifest.json");
        String tag = manifest.getString("tag");
        Matcher matcher = TAG.matcher(tag);
        if (!matcher.matches()) throw new IOException("Unexpected release tag");
        long code = Long.parseLong(matcher.group(1));
        if (code <= BUILD_CODE) return null;

        String kind;
        if (PARALLEL_PACKAGE.equals(packageName)) {
            kind = "clone";
        } else if (WEB_PACKAGE.equals(packageName)) {
            kind = "web";
        } else {
            throw new IOException("Unknown package for update: " + packageName);
        }

        JSONObject apk = manifest.getJSONObject("apks").getJSONObject(packageName);
        String name = apk.getString("name");
        Matcher variant = APK_NAME.matcher(name);
        long size = apk.getLong("size");
        String digest = apk.getString("sha256");
        if (!variant.matches() || !Long.toString(code).equals(variant.group(1))
                || !kind.equals(variant.group(2)) || size <= 0 || size > UpdateInstaller.MAX_SIZE
                || !digest.matches("[a-f0-9]{64}")) {
            throw new IOException("Invalid update metadata for " + packageName);
        }

        String base = RELEASES + "download/" + tag + "/";
        JSONObject changelog = null;
        try {
            JSONObject candidate = readJson(base + "changelog.json");
            if (tag.equals(candidate.optString("tag"))) changelog = candidate;
        } catch (Exception failure) {
            Log.w("TeleVipBuild", "Changelog unavailable for " + tag, failure);
        }
        return new ReleaseInfo(tag, code, base + name, size, digest, changelog);
    }

    private static JSONObject readJson(String address) throws Exception {
        URL endpoint = new URL(address);
        HttpsURLConnection connection = (HttpsURLConnection) endpoint.openConnection();
        connection.setInstanceFollowRedirects(true);
        connection.setConnectTimeout(10_000);
        connection.setReadTimeout(10_000);
        connection.setRequestProperty("Accept", "application/json");
        try {
            int status = connection.getResponseCode();
            if (status != 200) throw new IOException("GitHub response " + status);
            try (InputStream input = connection.getInputStream();
                 ByteArrayOutputStream contents = new ByteArrayOutputStream()) {
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    contents.write(buffer, 0, count);
                    if (contents.size() > 262_144) throw new IOException("Release JSON is too large");
                }
                return new JSONObject(new String(contents.toByteArray(), StandardCharsets.UTF_8));
            }
        } finally {
            connection.disconnect();
        }
    }

    static String releasePage(String tag) {
        return RELEASES + "tag/" + tag;
    }

    static int downloadPercent() { return percent; }

    static boolean isDownloaded(ReleaseInfo release) {
        return downloaded != null && downloaded.isFile()
                && release.apkDigest.equals(downloadedDigest)
                && downloaded.getName().equals(release.tag + ".apk");
    }

    static void downloadOrInstall(Activity activity, ReleaseInfo release) {
        if (state == State.DOWNLOADING || latest == null || !latest.tag.equals(release.tag)
                || !latest.apkDigest.equals(release.apkDigest)) return;
        if (isDownloaded(release)) {
            requestInstall(activity);
            return;
        }

        percent = 0;
        MAIN.removeCallbacks(AUTO_CHECK);
        setState(State.DOWNLOADING, release);
        Context context = activity.getApplicationContext();
        WeakReference<Activity> screen = new WeakReference<>(activity);
        new Thread(() -> {
            try {
                File apk = UpdateInstaller.download(context, release, progress -> MAIN.post(() -> {
                    percent = progress;
                    notifyListeners();
                }));
                MAIN.post(() -> {
                    downloaded = apk;
                    downloadedDigest = release.apkDigest;
                    setState(State.READY_TO_INSTALL, release);
                    Activity current = screen.get();
                    if (current != null && foreground.get() != null
                            && !current.isFinishing() && !current.isDestroyed()) requestInstall(current);
                    scheduleAutoCheck();
                });
            } catch (Exception failure) {
                Log.w("TeleVipBuild", "APK download failed", failure);
                MAIN.post(() -> {
                    setState(State.READY_TO_INSTALL, release);
                    UpdateSettings.toast(context, "Не удалось скачать обновление", "Could not download update");
                    scheduleAutoCheck();
                });
            }
        }, "TeleVip APK download").start();
    }

    private static void requestInstall(Activity activity) {
        try {
            if (!activity.getPackageManager().canRequestPackageInstalls()) {
                installPermissionScreen = new WeakReference<>(activity);
                activity.startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        Uri.parse("package:" + activity.getPackageName())));
                return;
            }
            UpdateInstaller.install(activity, downloaded);
        } catch (RuntimeException failure) {
            installPermissionScreen.clear();
            Log.w("TeleVipBuild", "Could not open Android installer", failure);
            UpdateSettings.toast(activity, "Не удалось открыть установщик", "Could not open the installer");
        }
    }

    public static void onActivityResumed(Activity activity) {
        if (installPermissionScreen.get() != activity) return;
        installPermissionScreen.clear();
        if (latest != null && isDownloaded(latest)
                && activity.getPackageManager().canRequestPackageInstalls()) requestInstall(activity);
    }

    private static void finish(WeakReference<Activity> screen, ReleaseInfo release, boolean error) {
        boolean manual = manualCheck;
        manualCheck = false;
        setState(error ? State.ERROR : release == null ? State.UP_TO_DATE : State.READY_TO_INSTALL, release);
        scheduleAutoCheck();
        Activity activity = screen.get();
        if (activity == null || activity.isFinishing() || activity.isDestroyed()) return;
        if (release != null && (manual || !release.tag.equals(notifiedTag))) {
            notifiedTag = release.tag;
            UpdateDialog.show(activity, release);
        } else if (manual && release == null) {
            Toast.makeText(activity, Translator.get(error ? Keys.UpdateCheckFailed : Keys.UpdateUpToDate),
                    Toast.LENGTH_SHORT).show();
        }
    }

}
