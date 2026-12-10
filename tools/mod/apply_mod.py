#!/usr/bin/env python3
"""Apply the Telegram-mod patches to a Telegram-Android checkout.

Run from the repository root:  python3 tools/mod/apply_mod.py

Every edit asserts its anchor appears exactly the expected number of times,
so an upstream change stops the build loudly instead of shipping an app that
silently lost one of the requested features.
"""
import os
import pathlib
import re
import struct
import sys

root = pathlib.Path.cwd()
if not (root / "TMessagesProj").is_dir():
    sys.exit("run this from the Telegram-Android repository root")


def patch(rel, pairs):
    p = root / rel
    text = p.read_text(encoding="utf-8")
    for old, new, count in pairs:
        found = text.count(old)
        if found != count:
            sys.exit("PATCH FAILED in %s: expected %d occurrence(s) of %r, found %d"
                     % (rel, count, old[:80], found))
        text = text.replace(old, new)
    p.write_text(text, encoding="utf-8")
    print("patched " + rel)


# 1. Arabic only: force the app language to Arabic at startup, whatever the
#    system language is. values-ar ships in the repo, so the strings are local.
patch("TMessagesProj/src/main/java/org/telegram/messenger/LocaleController.java", [(
    "            if (currentInfo == null && systemDefaultLocale.getLanguage() != null) {",
    "            // MOD(arabic-only): lock the app to Arabic\n"
    "            LocaleInfo forcedArabic = getLanguageFromDict(\"ar\");\n"
    "            if (forcedArabic != null) {\n"
    "                currentInfo = forcedArabic;\n"
    "                override = true;\n"
    "            }\n"
    "            if (currentInfo == null && systemDefaultLocale.getLanguage() != null) {",
    1,
)])

# 2. Arabic only: drop the language row from Settings so it cannot be switched.
patch("TMessagesProj/src/main/java/org/telegram/ui/SettingsActivity.java", [(
    "        items.add(SettingCell.Factory.of(10, IconBackgroundColors.PURPLE.top, "
    "IconBackgroundColors.PURPLE.bottom, R.drawable.settings_language, "
    "getString(R.string.SettingsLanguage), LocaleController.getCurrentLanguageName()));",
    "        // MOD(arabic-only): language row removed, the app is locked to Arabic",
    1,
)])

# 3. iOS-leaning look: the default accent (theme id 99, the first entry of the
#    "Blue" theme) becomes iOS system blue, and the outgoing bubble becomes
#    iMessage blue instead of the stock light green.
patch("TMessagesProj/src/main/java/org/telegram/ui/ActionBar/Theme.java", [
    ("0xFF5890C5", "0xFF007AFF", 1),
    ("0xFFB8E18D", "0xFF0B93F6", 1),
])

# 4. Faster downloads: free accounts are capped at 2 parallel connections while
#    premium accounts get the full pool. Give every account the full pool.
patch("TMessagesProj/src/main/java/org/telegram/messenger/FileLoadOperation.java", [(
    "downloadConnectionsCount = premium ? ConnectionsManager.DownloadConnectionsCount : 2;",
    "downloadConnectionsCount = ConnectionsManager.DownloadConnectionsCount; // MOD: full connection pool",
    1,
)])

# 5. Lighter build: arm64 only (his phone), and ship only Arabic plus the
#    default English resource set instead of every built-in locale.
patch("TMessagesProj_App/build.gradle", [
    ('abiFilters "armeabi-v7a", "arm64-v8a", "x86", "x86_64"', 'abiFilters "arm64-v8a"', 2),
    ('localeFilters += ["zz"]', 'localeFilters += ["ar", "zz"]', 1),
])

# 6. iOS-leaning look: iMessage palette in the default theme asset. Only keys
#    that already exist are rewritten, so the theme file stays valid.
theme_path = root / "TMessagesProj/src/main/assets/bluebubbles.attheme"


def signed32(argb):
    return str(struct.unpack("<i", struct.pack("<I", argb))[0])


wanted = {
    "chat_outBubble": 0xFF0B93F6,
    "chat_outBubbleSelected": 0xFF0A84FF,
    "chat_inBubble": 0xFFE9E9EB,
    "chat_inBubbleSelected": 0xFFDEDEE3,
    "chat_wallpaper": 0xFFF7F7FA,
    "chat_wallpaper_gradient_to": 0xFFEDEDF2,
    "chat_messageTextOut": 0xFFFFFFFF,
}
lines = theme_path.read_text(encoding="utf-8").splitlines()
seen = set()
out = []
for line in lines:
    if "=" in line:
        key = line.split("=", 1)[0].strip()
        if key in wanted:
            out.append("%s=%s" % (key, signed32(wanted[key])))
            seen.add(key)
            continue
    out.append(line)
theme_path.write_text("\n".join(out) + "\n", encoding="utf-8")
print("theme keys rewritten: " + ", ".join(sorted(seen)))
missing = sorted(set(wanted) - seen)
if missing:
    # These color keys exist in Theme.java but the stock asset never overrides
    # them, so append them; the theme loader matches keys by name.
    with theme_path.open("a", encoding="utf-8") as fh:
        for key in missing:
            fh.write("%s=%s\n" % (key, signed32(wanted[key])))
    print("theme keys appended: " + ", ".join(missing))

# 7. Optional: use a real Telegram api_id/api_hash supplied by the build. The
#    official source hardcodes api_id 4 (Telegram Desktop's published id), which
#    Telegram can refuse at login with API_ID_PUBLISHED_FLOOD.
api_id = os.environ.get("TELEGRAM_API_ID", "").strip()
api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
if api_id or api_hash:
    if not api_id.isdigit():
        sys.exit("TELEGRAM_API_ID must be all digits, got %r" % api_id)
    if not re.fullmatch(r"[0-9a-f]{32}", api_hash):
        sys.exit("TELEGRAM_API_HASH must be 32 lowercase hex characters")
    patch("TMessagesProj/src/main/java/org/telegram/messenger/BuildVars.java", [
        ("public static int APP_ID = 4;",
         "public static int APP_ID = %s; // MOD: real app credential" % api_id, 1),
        ('public static String APP_HASH = "014b35b6184100b085b0d0572f9b5103";',
         'public static String APP_HASH = "%s"; // MOD: real app credential' % api_hash, 1),
    ])
else:
    print("no TELEGRAM_API_ID/TELEGRAM_API_HASH set; keeping upstream api_id 4")

print("all patches applied")
