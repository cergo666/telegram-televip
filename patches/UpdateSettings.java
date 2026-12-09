package com.magiii.televipnext.updater;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.res.Resources;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.magiii.televipnext.language.Translator;
import com.magiii.televipnext.settings.ui.UiDesign;

public final class UpdateSettings {
    private static final int[] HOURS = {1, 3, 6, 12, 24, 0};

    private UpdateSettings() {}

    public static View intervalRow(Activity activity, UiDesign.Palette palette) {
        String title = localized("Интервал автопроверки", "Automatic check interval");
        String[] options = isRussian()
                ? new String[]{"Раз в час", "Раз в 3 часа", "Раз в 6 часов", "Раз в 12 часов",
                    "Раз в сутки", "Отключена"}
                : new String[]{"Every hour", "Every 3 hours", "Every 6 hours", "Every 12 hours",
                    "Daily", "Off"};
        TextView summary = text(activity, palette.textSecondary, options[selection()], 13);
        View row = row(activity, palette, title, summary, UiDesign.ICON_CLOCK, palette.accentBlue);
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

    public static String repositorySectionTitle() {
        return localized("Сборки и обновления", "Builds and updates");
    }

    public static View repositoryRow(Context context, UiDesign.Palette palette) {
        TextView summary = text(context, palette.textSecondary, "cergo666/telegram-televip", 13);
        View row = row(context, palette, localized("Репозиторий сборки", "Build repository"),
                summary, UiDesign.ICON_CODE, Color.rgb(52, 199, 89));
        row.setOnClickListener(v -> {
            try {
                context.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(UpdateManager.projectPage())));
            } catch (RuntimeException failure) {
                Toast.makeText(context, UpdateManager.projectPage(), Toast.LENGTH_LONG).show();
            }
        });
        return row;
    }

    public static void addCheckIcon(LinearLayout row, UiDesign.Palette palette, boolean rtl) {
        ImageView icon = icon(row.getContext(), palette, palette.accentBlue, UiDesign.ICON_UPDATE);
        LinearLayout.LayoutParams layout = iconLayout(row.getContext());
        if (rtl) {
            layout.leftMargin = dp(row.getContext(), 12);
            row.addView(icon, layout);
        } else {
            layout.rightMargin = dp(row.getContext(), 12);
            row.addView(icon, 0, layout);
        }
    }

    static void toast(Context context, String russian, String english) {
        Toast.makeText(context, localized(russian, english), Toast.LENGTH_LONG).show();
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

    private static String localized(String russian, String english) {
        return isRussian() ? russian : english;
    }

    private static View row(Context context, UiDesign.Palette palette, String title,
                            TextView summary, int iconType, int badgeColor) {
        LinearLayout row = new LinearLayout(context);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setLayoutDirection(Translator.isRtl() ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPaddingRelative(dp(context, 16), dp(context, 11), dp(context, 16), dp(context, 11));
        row.setMinimumHeight(dp(context, 52));
        row.setBackground(UiDesign.createRowRipple(palette.ripple));

        LinearLayout.LayoutParams badge = iconLayout(context);
        badge.setMarginEnd(dp(context, 12));
        row.addView(icon(context, palette, badgeColor, iconType), badge);

        LinearLayout labels = new LinearLayout(context);
        labels.setOrientation(LinearLayout.VERTICAL);
        TextView label = text(context, palette.textPrimary, title, 15.5f);
        label.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        labels.addView(label);
        summary.setPadding(0, dp(context, 2), 0, 0);
        labels.addView(summary);
        row.addView(labels, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        return row;
    }

    private static TextView text(Context context, int color, String value, float size) {
        TextView text = new TextView(context);
        text.setText(value);
        text.setTextColor(color);
        text.setTextSize(size);
        text.setGravity(Gravity.START);
        return text;
    }

    private static ImageView icon(Context context, UiDesign.Palette palette, int color, int type) {
        ImageView icon = new ImageView(context);
        icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        icon.setImageDrawable(UiDesign.UiIcons.badgeDrawable(palette, color, dp(context, 9), type, Color.WHITE));
        return icon;
    }

    private static LinearLayout.LayoutParams iconLayout(Context context) {
        return new LinearLayout.LayoutParams(dp(context, 32), dp(context, 32));
    }

    private static int dp(Context context, int value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }
}
