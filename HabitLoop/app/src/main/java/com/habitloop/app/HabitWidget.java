package com.habitloop.app;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.text.SpannableString;
import android.text.style.StrikethroughSpan;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** 5x3 home-screen widget: live clock + date, habit ring and top streak, next 3 habits, next task. */
public class HabitWidget extends AppWidgetProvider {
    private static final String PREF = "widget";
    private static final int[] ROW = {R.id.r1, R.id.r2, R.id.r3};
    private static final int[] DOT = {R.id.d1, R.id.d2, R.id.d3};
    private static final int[] NAME = {R.id.n1, R.id.n2, R.id.n3};
    private static final int[] STREAK = {R.id.s1, R.id.s2, R.id.s3};

    static void save(Context c, String json) {
        c.getSharedPreferences(PREF, 0).edit().putString("data", json).apply();
        refresh(c);
    }

    static void refresh(Context c) {
        AppWidgetManager m = AppWidgetManager.getInstance(c);
        int[] ids = m.getAppWidgetIds(new ComponentName(c, HabitWidget.class));
        if (ids.length > 0) m.updateAppWidget(ids, build(c));
    }

    @Override
    public void onUpdate(Context c, AppWidgetManager m, int[] ids) {
        m.updateAppWidget(ids, build(c));
    }

    private static int color(String hex, int fallback) {
        try { return Color.parseColor(hex); } catch (RuntimeException e) { return fallback; }
    }

    static RemoteViews build(Context c) {
        JSONObject d;
        try { d = new JSONObject(c.getSharedPreferences(PREF, 0).getString("data", "{}")); }
        catch (JSONException e) { d = new JSONObject(); }
        // "oneplus" = translucent ColorOS-style glass that follows system light/dark mode; otherwise app theme colour
        boolean glass = "oneplus".equals(d.optString("style"));
        RemoteViews v = new RemoteViews(c.getPackageName(), glass ? R.layout.widget_oneplus : R.layout.widget);
        v.setOnClickPendingIntent(R.id.root, PendingIntent.getActivity(c, 1, new Intent(c, MainActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT));
        // after midnight, yesterday's ticks must not show as done until the app is opened again
        boolean fresh = new SimpleDateFormat("yyyy-MM-dd", Locale.US).format(new Date()).equals(d.optString("date"));
        int theme = color(d.optString("color", "#FF2E6E"), 0xFFFF2E6E);
        if (!glass) {
            v.setInt(R.id.bg, "setColorFilter", theme);
            v.setTextColor(R.id.tlabel, theme);
        } else {
            // k = slider 0..100. Keep these formulas in step with glassFx() in index.html (the settings preview).
            int k = Math.max(0, Math.min(100, d.optInt("k", 60)));
            boolean frosted = "blur".equals(d.optString("fx"));
            v.setInt(R.id.bg, "setImageAlpha", frosted ? 150 + k : 235 - k * 21 / 10);
            v.setViewVisibility(R.id.frost, frosted ? View.VISIBLE : View.GONE);
            v.setViewVisibility(R.id.sheen, frosted ? View.VISIBLE : View.GONE);
            if (frosted) v.setInt(R.id.frost, "setImageAlpha", 20 + k * 8 / 10);
        }

        int total = d.optInt("total"), done = fresh ? d.optInt("done") : 0;
        v.setProgressBar(R.id.ring, Math.max(total, 1), done, false);
        v.setTextViewText(R.id.ringTxt, done + "/" + total);
        int streak = d.optInt("streak");
        v.setTextViewText(R.id.streakN, String.valueOf(streak));
        v.setTextViewText(R.id.streakL, streak == 1 ? "day top streak" : "days top streak");
        v.setTextViewText(R.id.focus, fresh ? d.optInt("focus") + "m focus · Lv " + d.optInt("level", 1) : "Tap to start today");

        JSONArray hs = d.optJSONArray("habits");
        int shown = 0;
        for (int i = 0; i < ROW.length; i++) {
            JSONObject h = hs == null ? null : hs.optJSONObject(i);
            if (h == null) { v.setViewVisibility(ROW[i], View.GONE); continue; }
            shown++;
            boolean ok = fresh && h.optBoolean("d");
            int s = h.optInt("s");
            v.setViewVisibility(ROW[i], View.VISIBLE);
            SpannableString name = new SpannableString(h.optString("n"));
            if (ok) name.setSpan(new StrikethroughSpan(), 0, name.length(), 0);
            v.setTextViewText(NAME[i], name);
            if (!glass) v.setTextColor(NAME[i], ok ? 0x99FFFFFF : 0xFFFFFFFF); // glass keeps its light/dark resource colour
            v.setTextViewText(STREAK[i], s > 0 ? s + "d" : "");
            v.setImageViewResource(DOT[i], ok ? R.drawable.widget_done : R.drawable.widget_dot);
            v.setInt(DOT[i], "setColorFilter", ok ? 0 : color(h.optString("c"), 0xFFFFFFFF));
        }
        if (shown == 0) {
            v.setViewVisibility(ROW[0], View.VISIBLE);
            v.setTextViewText(NAME[0], total == 0 && hs == null ? "Add a habit in the app" : "No habits today");
            v.setTextViewText(STREAK[0], "");
            v.setImageViewResource(DOT[0], R.drawable.widget_dot);
            v.setInt(DOT[0], "setColorFilter", 0x80FFFFFF);
        }

        JSONArray ts = d.optJSONArray("tasks");
        JSONObject t = ts == null ? null : ts.optJSONObject(0);
        int left = d.optInt("left");
        if (t == null) {
            v.setTextViewText(R.id.tlabel, "TASKS");
            v.setTextViewText(R.id.ttitle, "Nothing due — nice!");
        } else {
            v.setTextViewText(R.id.tlabel, (t.optBoolean("f") ? "DO FIRST" : "NEXT TASK") + (left > 1 ? "  ·  " + (left - 1) + " MORE" : ""));
            v.setTextViewText(R.id.ttitle, t.optString("t"));
        }
        return v;
    }
}
