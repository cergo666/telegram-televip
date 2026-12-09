package com.magiii.televipnext.updater;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.content.res.Resources;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.BulletSpan;
import android.view.View;
import android.view.ViewGroup;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import com.magiii.televipnext.settings.ui.UiDesign;
import com.magiii.televipnext.virtuals.ActionBar.Theme;

import org.json.JSONArray;
import org.json.JSONObject;

final class UpdateDialog {
    private final Activity activity;
    private final UpdateManager.ReleaseInfo release;
    private final UiDesign.Palette palette;
    private final boolean russian;
    private final UpdateManager.Listener listener = (state, latest) -> updateControls();
    private AlertDialog dialog;
    private LinearLayout progressPanel;
    private ProgressBar progress;
    private TextView progressLabel;
    private static UpdateDialog active;

    private UpdateDialog(Activity activity, UpdateManager.ReleaseInfo release) {
        this.activity = activity;
        this.release = release;
        palette = UiDesign.Palette.of(Theme.isLight());
        russian = "ru".equals(Resources.getSystem().getConfiguration().getLocales().get(0).getLanguage());
    }

    static void show(Activity activity, UpdateManager.ReleaseInfo release) {
        if (active != null && active.dialog.isShowing() && active.activity == activity
                && active.release.tag.equals(release.tag)
                && active.release.apkDigest.equals(release.apkDigest)) return;
        if (active != null) active.dialog.dismiss();
        active = new UpdateDialog(activity, release);
        active.show();
    }

    private void show() {
        ScrollView scroll = new ScrollView(activity) {
            @Override
            protected void onMeasure(int widthSpec, int heightSpec) {
                int limit = Math.round(getResources().getDisplayMetrics().heightPixels * 0.60f);
                int parentLimit = View.MeasureSpec.getMode(heightSpec) == View.MeasureSpec.UNSPECIFIED
                        ? limit : View.MeasureSpec.getSize(heightSpec);
                super.onMeasure(widthSpec, View.MeasureSpec.makeMeasureSpec(
                        Math.min(limit, parentLimit), View.MeasureSpec.AT_MOST));
            }
        };
        scroll.setFillViewport(false);
        LinearLayout content = column();
        content.setPadding(dp(20), dp(12), dp(20), dp(8));
        scroll.addView(content);
        fill(content);

        int theme = palette.light ? android.R.style.Theme_Material_Light_Dialog_Alert
                : android.R.style.Theme_Material_Dialog_Alert;
        LinearLayout body = column();
        body.addView(scroll);
        progressPanel = column();
        progressPanel.setPadding(dp(20), dp(6), dp(20), dp(8));
        progressLabel = text("", 14, palette.textSecondary, false, 4);
        progressPanel.addView(progressLabel);
        progress = new ProgressBar(activity, null, android.R.attr.progressBarStyleHorizontal);
        progress.setProgressTintList(ColorStateList.valueOf(palette.accentBlue));
        progressPanel.addView(progress, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, dp(8)));
        body.addView(progressPanel);

        dialog = new AlertDialog.Builder(activity, theme)
                .setTitle(russian ? "Доступно обновление" : "Update available")
                .setView(body)
                .setNegativeButton(android.R.string.cancel, null)
                .setPositiveButton(russian ? "Скачать и установить" : "Download and install", null)
                .show();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(palette.accentBlue);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                .setOnClickListener(v -> UpdateManager.downloadOrInstall(activity, release));
        dialog.setOnDismissListener(window -> {
            UpdateManager.removeListener(listener);
            if (active == this) active = null;
        });
        UpdateManager.addListener(listener);
        updateControls();
    }

    private void updateControls() {
        UpdateManager.ReleaseInfo latest = UpdateManager.getLatestRelease();
        boolean current = latest != null && latest.tag.equals(release.tag)
                && latest.apkDigest.equals(release.apkDigest);
        boolean downloading = current && UpdateManager.getState() == UpdateManager.State.DOWNLOADING;
        boolean downloaded = current && UpdateManager.isDownloaded(release);
        progressPanel.setVisibility(downloading || downloaded ? View.VISIBLE : View.GONE);
        progress.setProgress(downloaded ? 100 : UpdateManager.downloadPercent());
        if (downloading) {
            progressLabel.setText((russian ? "Загрузка обновления" : "Downloading update")
                    + " · " + UpdateManager.downloadPercent() + "%");
        } else if (downloaded) {
            progressLabel.setText(russian ? "Файл проверен и готов к установке" : "File verified and ready to install");
        }
        TextView positive = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        positive.setEnabled(current && !downloading);
        positive.setText(downloaded ? (russian ? "Установить" : "Install")
                : (russian ? "Скачать и установить" : "Download and install"));
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setText(downloading
                ? (russian ? "Скрыть" : "Hide") : activity.getText(android.R.string.cancel));
    }

    private void fill(LinearLayout content) {
        JSONObject notes = release.changelog;
        String version = notes == null ? release.tag : String.format(
                "Telegram %s  ·  TeleVip %s  ·  %s", notes.optString("telegram_version"),
                notes.optString("module_tag"), release.tag);
        content.addView(text(version, 16, palette.textPrimary, true, 8));
        if (UpdateManager.PARALLEL_PACKAGE.equals(activity.getPackageName())) {
            content.addView(text(russian ? "Клон приложения" : "App clone",
                    13, palette.textSecondary, false, 8));
        }

        JSONArray sections = notes == null ? null : notes.optJSONArray("sections");
        if (sections == null || sections.length() == 0) {
            content.addView(githubLink(russian ? "Заметки к релизу на GitHub"
                    : "Release details on GitHub"));
            return;
        }

        content.addView(githubLink("GitHub"));
        for (int i = 0; i < sections.length(); i++) {
            JSONObject section = sections.optJSONObject(i);
            if (section != null) content.addView(sectionView(section));
        }
    }

    private View sectionView(JSONObject section) {
        LinearLayout card = column();
        card.setPadding(dp(14), dp(12), dp(14), dp(5));
        card.setBackground(UiDesign.createCardDrawable(palette, dp(14)));
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        layout.bottomMargin = dp(10);
        card.setLayoutParams(layout);
        String name;
        switch (section.optString("component")) {
            case "telegram": name = "Telegram Web"; break;
            case "televip": name = "TeleVip Next"; break;
            default: name = russian ? "Сборка" : "Build";
        }
        TextView header = text((name + " " + section.optString("version")).trim(), 16,
                palette.textPrimary, true, 8);
        header.setAccessibilityHeading(true);
        card.addView(header);

        JSONArray groups = section.optJSONArray("groups");
        if (groups == null || groups.length() == 0) {
            card.addView(text(russian ? "Заметки к этой версии не найдены."
                    : "No notes found for this version.", 14, palette.textSecondary, false, 8));
            return card;
        }
        for (int i = 0; i < groups.length(); i++) {
            JSONObject group = groups.optJSONObject(i);
            if (group == null) continue;
            String title = localized(group.optJSONObject("title"));
            if (!title.isEmpty()) card.addView(text(title, 13, palette.accentBlue, true, 6));
            JSONArray items = group.optJSONArray("items");
            if (items == null) continue;
            for (int j = 0; j < items.length(); j++) {
                String line = localized(items.optJSONObject(j));
                if (line.isEmpty()) continue;
                SpannableString bullet = new SpannableString(line);
                bullet.setSpan(new BulletSpan(dp(6), palette.accentBlue, dp(2)),
                        0, bullet.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                card.addView(text(bullet, 14, palette.textPrimary, false, 8));
            }
        }
        return card;
    }

    private TextView githubLink(String label) {
        TextView link = text(label, 14, palette.accentBlue, true, 12);
        link.setMinHeight(dp(48));
        link.setGravity(android.view.Gravity.CENTER_VERTICAL);
        link.setOnClickListener(view -> open(UpdateManager.releasePage(release.tag)));
        return link;
    }

    private String localized(JSONObject text) {
        if (text == null) return "";
        String original = text.optString("en");
        return russian ? text.optString("ru", original) : original;
    }

    private LinearLayout column() {
        LinearLayout row = new LinearLayout(activity);
        row.setOrientation(LinearLayout.VERTICAL);
        return row;
    }

    private TextView text(CharSequence label, int sizeSp, int color, boolean bold, int spaceBelow) {
        TextView view = new TextView(activity);
        view.setText(label);
        view.setTextSize(sizeSp);
        view.setTextColor(color);
        view.setLineSpacing(dp(2), 1f);
        if (bold) view.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        view.setPadding(0, 0, 0, dp(spaceBelow));
        return view;
    }

    private int dp(int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private void open(String address) {
        try {
            activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(address)));
        } catch (ActivityNotFoundException ignored) {
            Toast.makeText(activity, address, Toast.LENGTH_LONG).show();
        }
    }
}
