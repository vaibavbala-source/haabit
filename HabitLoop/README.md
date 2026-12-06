# Habit Loop

A habit tracker and to-do app built on habit psychology: cue-based plans, two-minute versions, per-habit streaks with shields, a focus timer, a 5x3 home-screen widget, 11 themes, and a PC app that syncs with your phone over Wi-Fi.

## Get the apps (no Android Studio needed)
1. Upload everything in this folder to a GitHub repository (keep the `.github` folder).
2. The **Actions** tab builds both apps automatically (about 5–8 minutes).
3. Open **Releases → latest**:
   - on your phone, tap `HabitLoop.apk` to install the Android app;
   - on your Windows PC, download `HabitLoop-PC.exe` and run it.

## Sync phone and PC
1. Run `HabitLoop-PC.exe`. A small window shows a **PC address** and **pairing code**, and Habit Loop opens in its own window.
2. On the phone: Today → gear icon → **Sync with PC**, type the address and code, tap **Pair & sync**.
3. Keep both on the same Wi-Fi. Changes sync both ways within seconds while the PC app is running.
   If Windows asks about network access, allow it on **private networks**.

PC data is stored in `%APPDATA%\HabitLoop` with a daily backup kept for 14 days.
Run from source instead of the .exe: `python pc/habitloop_pc.py` (Python 3.9+, standard library only).

## Where things live
- `app/src/main/assets/index.html` — the whole app UI and logic (used by both phone and PC)
- `app/src/main/java/.../` — Android host, reminders, widget
- `pc/habitloop_pc.py` — PC program and sync server; `pc/test_merge.py` — sync merge tests
