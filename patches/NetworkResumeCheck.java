package com.magiii.televipnext;

import android.app.Activity;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.Log;

import com.magiii.televipnext.telegram.virtuals.messenger.UserConfig;

final class NetworkResumeCheck {
    private static final String TAG = "TeleVipBuild";
    private static final long MIN_SUSPEND_MS = 1_000;
    private static final long CHECK_DELAY_MS = 10_000;
    private static final long NO_PAUSE = Long.MIN_VALUE;
    // ConnectionsManager state values in the verified Telegram Web 13.5.0 APK.
    private static final int CONNECTING = 1;
    private static final int CONNECTING_TO_PROXY = 4;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());

    private static long pauseClockOffset = NO_PAUSE;
    private static Runnable pendingCheck;

    private NetworkResumeCheck() {}

    static void onPaused() {
        pauseClockOffset = suspendTime();
        if (pendingCheck != null) {
            MAIN.removeCallbacks(pendingCheck);
            pendingCheck = null;
        }
    }

    static void onResumed(Activity activity) {
        long offsetBeforePause = pauseClockOffset;
        pauseClockOffset = NO_PAUSE;
        if (offsetBeforePause == NO_PAUSE || suspendTime() - offsetBeforePause < MIN_SUSPEND_MS) return;

        pendingCheck = () -> {
            pendingCheck = null;
            if (!activity.isFinishing() && !activity.isDestroyed()) recheckConnection(activity);
        };
        MAIN.postDelayed(pendingCheck, CHECK_DELAY_MS);
    }

    private static long suspendTime() {
        return SystemClock.elapsedRealtime() - SystemClock.uptimeMillis();
    }

    private static void recheckConnection(Activity activity) {
        try {
            Class<?> type = Class.forName("org.telegram.tgnet.ConnectionsManager", false,
                    activity.getClassLoader());
            Object manager = type.getMethod("getInstance", int.class)
                    .invoke(null, UserConfig.getSelectedAccount());
            int state = (int) type.getMethod("getConnectionState").invoke(manager);
            if (state == CONNECTING || state == CONNECTING_TO_PROXY) {
                type.getMethod("checkConnection").invoke(manager);
                Log.i(TAG, "Requested a network recheck after device sleep");
            }
        } catch (ReflectiveOperationException | RuntimeException error) {
            Log.w(TAG, "Could not recheck Telegram network after device sleep", error);
        }
    }
}
