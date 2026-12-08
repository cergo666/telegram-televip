package com.magiii.televipnext.updater;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.res.Resources;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.magiii.televipnext.settings.ui.UiDesign;

public final class UpdateSettings {
    private static final int[] HOURS = {1, 3, 6, 12, 24, 0};

    private UpdateSettings() {}

    public static View intervalRow(Activity activity, UiDesign.Palette palette) {
        boolean russian = isRussian();
        String title = russian ? "Интервал автопроверки" : "Automatic check interval";
        String[] options = russian
                ? new String[]{"Раз в час", "Раз в 3 часа", "Раз в 6 часов", "Раз в 12 часов",
                    "Раз в сутки", "Отключена"}
                : new String[]{"Every hour", "Every 3 hours", "Every 6 hours", "Every 12 hours",
                    "Daily", "Off"};
        int selected = selection();
        LinearLayout row = row(activity, palette, title);
        TextView summary = summary(row, palette, options[selected]);
        int theme = palette.light ? android.R.style.Theme_Material_Light_Dialog_Alert
                : android.R.style.Theme_Material_Dialog_Alert;
        row.setOnClickListener(v -> new AlertDialog.Builder(activity, theme)
                .setTitle(title)
                .setSingleChoiceItems(options, selection(), (dialog, index) -> {
                    UpdateManager.setCheckIntervalHours(HOURS[index]);
                    summary.setText(options[index]);
                    dialog.dismiss();
                })
                .setNegativeButton(android.R.string.cancel, null)
                .show());
        return row;
    }

    public static View repositoryRow(Activity activity, UiDesign.Palette palette, Runnable open) {
        LinearLayout row = row(activity, palette,
                isRussian() ? "Репозиторий сборки" : "Build repository");
        summary(row, palette, "cergo666/telegram-televip");
        row.setOnClickListener(v -> open.run());
        return row;
    }

    private static int selection() {
        int hours = UpdateManager.checkIntervalHours();
        for (int i = 0; i < HOURS.length; i++) {
            if (HOURS[i] == hours) return i;
        }
        return 0;
    }

    private static boolean isRussian() {
        return "ru".equals(Resources.getSystem().getConfiguration().getLocales().get(0).getLanguage());
    }

    private static LinearLayout row(Activity activity, UiDesign.Palette palette, String title) {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.VERTICAL);
        int horizontal = dp(activity, 16);
        int vertical = dp(activity, 11);
        row.setPadding(horizontal, vertical, horizontal, vertical);
        row.setMinimumHeight(dp(activity, 52));
        row.setBackground(UiDesign.createRowRipple(palette.ripple));

        TextView label = new TextView(activity);
        label.setText(title);
        label.setTextSize(15.5f);
        label.setTextColor(palette.textPrimary);
        row.addView(label);
        return row;
    }

    private static TextView summary(LinearLayout row, UiDesign.Palette palette, String text) {
        TextView summary = new TextView(row.getContext());
        summary.setPadding(0, dp(row.getContext(), 2), 0, 0);
        summary.setText(text);
        summary.setTextSize(12.5f);
        summary.setTextColor(palette.textSecondary);
        row.addView(summary);
        return summary;
    }

    private static int dp(Context context, int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
