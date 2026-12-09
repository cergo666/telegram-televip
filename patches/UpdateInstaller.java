package com.magiii.televipnext.updater;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;

import androidx.core.content.FileProvider;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.function.IntConsumer;

import javax.net.ssl.HttpsURLConnection;

final class UpdateInstaller {
    static final long MAX_SIZE = 512L * 1024 * 1024;

    private UpdateInstaller() {}

    static File download(Context context, UpdateManager.ReleaseInfo release, IntConsumer progress)
            throws Exception {
        File directory = new File(context.getFilesDir(), "cache/televip-updates");
        Files.createDirectories(directory.toPath());
        File apk = new File(directory, release.tag + ".apk");
        File[] interrupted = directory.listFiles((dir, name) -> name.matches("download-[0-9]+\\.apk"));
        if (interrupted != null) {
            for (File old : interrupted) old.delete();
        }
        File temporary = File.createTempFile("download-", ".apk", directory);
        try {
            transfer(release, temporary, progress);
            validatePackage(context, release.buildCode, temporary);
            Files.move(temporary.toPath(), apk.toPath(), StandardCopyOption.REPLACE_EXISTING);
            File[] oldApks = directory.listFiles((dir, name) ->
                    name.matches("build-[0-9]+\\.apk") && !apk.getName().equals(name));
            if (oldApks != null) {
                for (File old : oldApks) old.delete();
            }
            return apk;
        } finally {
            temporary.delete();
        }
    }

    private static void transfer(UpdateManager.ReleaseInfo release, File destination,
                                 IntConsumer progress) throws Exception {
        HttpsURLConnection connection = (HttpsURLConnection) new URL(release.apkUrl).openConnection();
        connection.setConnectTimeout(15_000);
        connection.setReadTimeout(30_000);
        connection.setInstanceFollowRedirects(true);
        connection.setRequestProperty("Accept-Encoding", "identity");
        MessageDigest sha256 = MessageDigest.getInstance("SHA-256");
        try {
            if (connection.getResponseCode() != 200) {
                throw new IOException("APK download returned HTTP " + connection.getResponseCode());
            }
            int percent = 0;
            long total = 0;
            try (InputStream input = connection.getInputStream();
                 FileOutputStream output = new FileOutputStream(destination)) {
                byte[] buffer = new byte[64 * 1024];
                int read;
                while ((read = input.read(buffer)) != -1) {
                    total += read;
                    if (total > release.apkSize) throw new IOException("APK exceeds expected size");
                    output.write(buffer, 0, read);
                    sha256.update(buffer, 0, read);
                    int next = (int) Math.min(99, total * 100 / release.apkSize);
                    if (next != percent) {
                        progress.accept(next);
                        percent = next;
                    }
                }
            }
            if (total != release.apkSize || !release.apkDigest.equals(hex(sha256.digest()))) {
                throw new IOException("APK checksum or size does not match the release");
            }
        } finally {
            connection.disconnect();
        }
    }

    private static String hex(byte[] digest) {
        char[] result = new char[digest.length * 2];
        for (int i = 0; i < digest.length; i++) {
            result[i * 2] = Character.forDigit((digest[i] >> 4) & 15, 16);
            result[i * 2 + 1] = Character.forDigit(digest[i] & 15, 16);
        }
        return new String(result);
    }

    @SuppressWarnings("deprecation")
    private static void validatePackage(Context context, long buildCode, File apk) throws Exception {
        PackageManager manager = context.getPackageManager();
        PackageInfo installed = manager.getPackageInfo(context.getPackageName(), PackageManager.GET_SIGNATURES);
        PackageInfo update = manager.getPackageArchiveInfo(apk.getPath(), PackageManager.GET_SIGNATURES);
        if (update == null || !installed.packageName.equals(update.packageName)
                || versionCode(update) != buildCode || versionCode(update) <= versionCode(installed)
                || installed.signatures == null || installed.signatures.length == 0
                || !Arrays.equals(installed.signatures, update.signatures)) {
            throw new IOException("APK is not an update signed for " + installed.packageName);
        }
    }

    @SuppressWarnings("deprecation")
    private static long versionCode(PackageInfo info) {
        return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
    }

    static void install(Activity activity, File apk) {
        Uri uri = FileProvider.getUriForFile(activity, activity.getPackageName() + ".provider", apk);
        Intent intent = new Intent(Intent.ACTION_VIEW);
        intent.setDataAndType(uri, "application/vnd.android.package-archive");
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        activity.startActivity(intent);
    }
}
