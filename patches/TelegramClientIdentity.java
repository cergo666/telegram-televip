package com.magiii.televipnext;

import android.util.Log;

import com.magiii.televipnext.base.BaseMethodHook;
import com.magiii.televipnext.xposed.XposedCompat;

import java.lang.reflect.Field;
import java.lang.reflect.Method;

final class TelegramClientIdentity {
    private static final String TAG = "TeleVipBuild";

    private TelegramClientIdentity() {}

    static void install(ClassLoader loader) {
        installConnection(loader);
        installSignIn(loader, "org.telegram.tgnet.TLRPC$TL_auth_sendCode");
    }

    static void installConnection(ClassLoader loader) {
        if (BuildConfig.TELEGRAM_API_ID == 0) return;
        try {
            Class<?> connections =
                    Class.forName("org.telegram.tgnet.ConnectionsManager", false, loader);
            Method init = connections.getDeclaredMethod("init", int.class, int.class, int.class,
                    String.class, String.class, String.class, String.class, String.class,
                    String.class, String.class, String.class, String.class,
                    int.class, long.class, boolean.class, boolean.class);
            XposedCompat.hookMethod(init, new BaseMethodHook() {
                @Override
                protected void beforeMethod(MethodHookParam param) {
                    param.args[2] = BuildConfig.TELEGRAM_API_ID;
                    Log.i(TAG, "Registered Telegram API identity configured");
                }
            });
        } catch (ReflectiveOperationException | RuntimeException failure) {
            Log.e(TAG, "Telegram connection identity hook unavailable", failure);
        }
    }

    static void installSignIn(ClassLoader loader, String requestName) {
        if (BuildConfig.TELEGRAM_API_ID == 0) return;
        try {
            Class<?> request = Class.forName(requestName, false, loader);
            Class<?> serialization =
                    Class.forName("org.telegram.tgnet.OutputSerializedData", false, loader);
            Method serialize = request.getDeclaredMethod("serializeToStream", serialization);
            Field apiId = request.getField("api_id");
            Field apiHash = request.getField("api_hash");
            Field settings = request.getField("settings");
            Field allowFirebase = settings.getType().getField("allow_firebase");

            XposedCompat.hookMethod(serialize, new BaseMethodHook() {
                @Override
                protected void beforeMethod(MethodHookParam param) {
                    try {
                        apiId.setInt(param.thisObject, BuildConfig.TELEGRAM_API_ID);
                        apiHash.set(param.thisObject, BuildConfig.TELEGRAM_API_HASH);
                        // Firebase SMS attestation is only supported for official clients.
                        allowFirebase.setBoolean(settings.get(param.thisObject), false);
                    } catch (IllegalAccessException failure) {
                        throw new IllegalStateException("Could not configure Telegram sign-in", failure);
                    }
                }
            });
            Log.i(TAG, "Telegram sign-in hook installed");
        } catch (ReflectiveOperationException | RuntimeException failure) {
            Log.e(TAG, "Telegram sign-in hooks unavailable", failure);
        }
    }
}
