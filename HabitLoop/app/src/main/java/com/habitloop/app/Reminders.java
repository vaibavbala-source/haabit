package com.habitloop.app;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.Calendar;
import java.util.HashSet;
import java.util.Set;

/** One daily alarm per habit that has a time; each alarm re-arms the next one when it fires. */
public class Reminders extends BroadcastReceiver {
    private static final String PREF = "reminders", CHANNEL = "habits", ACTION = "com.habitloop.REMIND";
    private static final String TIMER = "com.habitloop.TIMER", TIMER_CHANNEL = "timer";

    /** Pomodoro end alarm; when <= 0 cancels it. setWindow needs no exact-alarm permission and fires within a minute. */
    static void timer(Context c, long when, String title, String body) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        Intent i = new Intent(c, Reminders.class).setAction(TIMER).setData(Uri.parse("habit://timer"))
                .putExtra("name", title).putExtra("cue", body);
        PendingIntent pi = PendingIntent.getBroadcast(c, 1, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.cancel(pi);
        if (when > System.currentTimeMillis()) am.setWindow(AlarmManager.RTC_WAKEUP, when, 60_000L, pi);
    }

    static void save(Context c, String json) {
        c.getSharedPreferences(PREF, 0).edit().putString("list", json).apply();
    }

    static synchronized void scheduleAll(Context c) {
        AlarmManager am = c.getSystemService(AlarmManager.class);
        SharedPreferences p = c.getSharedPreferences(PREF, 0);
        for (String id : p.getStringSet("ids", new HashSet<>())) am.cancel(intent(c, id, "", ""));
        Set<String> ids = new HashSet<>();
        try {
            JSONArray a = new JSONArray(p.getString("list", "[]"));
            for (int i = 0; i < a.length(); i++) {
                JSONObject h = a.getJSONObject(i);
                String id = h.getString("id");
                long when = next(h);
                if (when < 0) continue;
                // inexact-while-idle needs no special permission; may fire a few minutes late
                am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, when, intent(c, id, h.optString("name"), h.optString("cue")));
                ids.add(id);
            }
        } catch (JSONException ignored) { }
        p.edit().putStringSet("ids", ids).apply();
    }

    static long next(JSONObject h) throws JSONException {
        String[] t = h.getString("time").split(":");
        Set<Integer> days = new HashSet<>();
        JSONArray d = h.optJSONArray("days");
        if (d != null) for (int i = 0; i < d.length(); i++) days.add(d.getInt(i));
        Calendar c = Calendar.getInstance();
        c.set(Calendar.HOUR_OF_DAY, Integer.parseInt(t[0]));
        c.set(Calendar.MINUTE, Integer.parseInt(t[1]));
        c.set(Calendar.SECOND, 0);
        c.set(Calendar.MILLISECOND, 0);
        for (int i = 0; i < 8; i++) {
            // JS days: 0 = Sunday; Calendar: 1 = Sunday
            if (c.getTimeInMillis() > System.currentTimeMillis()
                    && (days.isEmpty() || days.contains(c.get(Calendar.DAY_OF_WEEK) - 1))) return c.getTimeInMillis();
            c.add(Calendar.DAY_OF_YEAR, 1);
        }
        return -1;
    }

    private static PendingIntent intent(Context c, String id, String name, String cue) {
        Intent i = new Intent(c, Reminders.class).setAction(ACTION)
                .setData(Uri.parse("habit://" + Uri.encode(id)))
                .putExtra("name", name).putExtra("cue", cue);
        return PendingIntent.getBroadcast(c, 0, i, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    @Override
    public void onReceive(Context c, Intent in) {
        if (TIMER.equals(in.getAction())) {
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel(TIMER_CHANNEL, "Focus timer", NotificationManager.IMPORTANCE_HIGH));
            PendingIntent open = PendingIntent.getActivity(c, 0, new Intent(c, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
            nm.notify(4242, new Notification.Builder(c, TIMER_CHANNEL)
                    .setSmallIcon(R.drawable.ic_stat).setColor(0xFFFF2E6E)
                    .setContentTitle(in.getStringExtra("name")).setContentText(in.getStringExtra("cue"))
                    .setContentIntent(open).setAutoCancel(true).build());
            return;
        }
        if (ACTION.equals(in.getAction())) {
            NotificationManager nm = c.getSystemService(NotificationManager.class);
            nm.createNotificationChannel(new NotificationChannel(CHANNEL, "Habit reminders", NotificationManager.IMPORTANCE_DEFAULT));
            PendingIntent open = PendingIntent.getActivity(c, 0, new Intent(c, MainActivity.class), PendingIntent.FLAG_IMMUTABLE);
            String name = in.getStringExtra("name"), cue = in.getStringExtra("cue");
            Notification n = new Notification.Builder(c, CHANNEL)
                    .setSmallIcon(R.drawable.ic_stat)
                    .setColor(0xFFFF2E6E)
                    .setContentTitle(name)
                    .setContentText((cue == null ? "" : cue + " · ") + "even the mini version counts")
                    .setContentIntent(open)
                    .setAutoCancel(true)
                    .build();
            nm.notify(String.valueOf(in.getData()).hashCode(), n);
        }
        scheduleAll(c); // after a reminder, boot, or app update: arm the next ones
    }
}
