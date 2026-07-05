#!/usr/bin/env python3
"""
Vollständige Definition aller möglichen Cache-Einträge.

Format je Eintrag: (key, label, relative_path_in_cache_or_None, always_show)
  always_show=True  → wird immer angezeigt (kein Existenz-Check nötig)
  always_show=False → nur anzeigen wenn Pfad existiert

Die Labels bestehen fast ausschliesslich aus Eigennamen (Firefox, Chrome, …)
und technischen Pfadangaben und werden daher bewusst NICHT übersetzt – sie
sind in beiden Sprachen identisch lesbar. Übersetzt werden nur die
Gruppenüberschriften (siehe GROUP_KEYS / lang/*.json unter "cache_group.*").
"""
from pathlib import Path

ALL_CACHE_DEFS: list[tuple[str, str, "Path | None", bool]] = [
    # ── Allgemein ──────────────────────────────────────────────
    ("general",   "Allgemeiner Cache  (~/.cache,  ohne Browser)",
     None,                                                           True),
    ("trash",     "Papierkorb  (~/.local/share/Trash)",
     Path.home()/".local/share/Trash",                              True),
    ("thumbs",    "Thumbnail-Cache  (~/.cache/thumbnails)",
     Path.home()/".cache/thumbnails",                               True),
    # ── Browser ────────────────────────────────────────────────
    ("firefox",   "🌐  Firefox  (~/.cache/mozilla)",
     Path.home()/".cache/mozilla",                                  False),
    ("firefox_snap","🌐  Firefox (Snap)  (~/snap/firefox)",
     Path.home()/"snap/firefox/common/.cache",                      False),
    ("chrome",    "🌐  Google Chrome  (~/.cache/google-chrome)",
     Path.home()/".cache/google-chrome",                            False),
    ("chromium",  "🌐  Chromium  (~/.cache/chromium)",
     Path.home()/".cache/chromium",                                 False),
    ("chromium_snap","🌐  Chromium (Snap)  (~/snap/chromium)",
     Path.home()/"snap/chromium/common/.cache",                     False),
    ("edge",      "🌐  Microsoft Edge  (~/.cache/microsoft-edge)",
     Path.home()/".cache/microsoft-edge",                           False),
    ("brave",     "🌐  Brave  (~/.cache/BraveSoftware)",
     Path.home()/".cache/BraveSoftware",                            False),
    ("opera",     "🌐  Opera  (~/.cache/opera)",
     Path.home()/".cache/opera",                                    False),
    ("operagx",   "🌐  Opera GX  (~/.cache/opera-gx)",
     Path.home()/".cache/opera-gx",                                 False),
    ("vivaldi",   "🌐  Vivaldi  (~/.cache/vivaldi)",
     Path.home()/".cache/vivaldi",                                  False),
    ("librewolf", "🌐  LibreWolf  (~/.cache/librewolf)",
     Path.home()/".cache/librewolf",                                False),
    ("zen",       "🌐  Zen Browser  (~/.cache/zen)",
     Path.home()/".cache/zen",                                      False),
    ("waterfox",  "🌐  Waterfox  (~/.cache/waterfox)",
     Path.home()/".cache/waterfox",                                 False),
    ("palemoon",  "🌐  Pale Moon  (~/.cache/moonchild productions)",
     Path.home()/".cache/moonchild productions",                    False),
    ("falkon",    "🌐  Falkon  (~/.cache/falkon)",
     Path.home()/".cache/falkon",                                   False),
    ("midori",    "🌐  Midori  (~/.cache/midori)",
     Path.home()/".cache/midori",                                   False),
    ("epiphany",  "🌐  GNOME Web (Epiphany)  (~/.cache/epiphany)",
     Path.home()/".cache/epiphany",                                 False),
    ("tor",       "🌐  Tor Browser  (~/.cache/torbrowser)",
     Path.home()/".cache/torbrowser",                               False),
    ("qutebrowser","🌐  qutebrowser  (~/.cache/qutebrowser)",
     Path.home()/".cache/qutebrowser",                              False),
    ("nyxt",      "🌐  Nyxt  (~/.cache/nyxt)",
     Path.home()/".cache/nyxt",                                     False),
    # ── Entwickler-Tools ──────────────────────────────────────
    ("vscode",    "💻  VS Code  (~/.config/Code/Cache)",
     Path.home()/".config/Code/Cache",                              False),
    ("vscodium",  "💻  VSCodium  (~/.config/VSCodium/Cache)",
     Path.home()/".config/VSCodium/Cache",                          False),
    ("jetbrains", "💻  JetBrains IDEs  (~/.cache/JetBrains)",
     Path.home()/".cache/JetBrains",                                False),
    ("pip",       "🐍  pip  (~/.cache/pip)",
     Path.home()/".cache/pip",                                      False),
    ("npm",       "📦  npm  (~/.npm/_cacache)",
     Path.home()/".npm/_cacache",                                   False),
    ("yarn",      "📦  Yarn  (~/.cache/yarn)",
     Path.home()/".cache/yarn",                                     False),
    ("gradle",    "☕  Gradle  (~/.gradle/caches)",
     Path.home()/".gradle/caches",                                  False),
    ("maven",     "☕  Maven  (~/.m2/repository)",
     Path.home()/".m2/repository",                                  False),
    ("cargo",     "🦀  Cargo/Rust  (~/.cargo/registry)",
     Path.home()/".cargo/registry",                                 False),
    ("go",        "🐹  Go  (~/.cache/go-build)",
     Path.home()/".cache/go-build",                                 False),
    ("docker",    "🐋  Docker  (~/.docker)",
     Path.home()/".docker",                                         False),
    # ── Paket-Manager ─────────────────────────────────────────
    ("flatpak",   "📦  Flatpak  (~/.var/app – Cache)",
     Path.home()/".var/app",                                        False),
    ("snap",      "📦  Snap  (~/snap – Cache)",
     Path.home()/"snap",                                            False),
    # ── Kommunikation & Multimedia ────────────────────────────
    ("zoom",      "📹  Zoom  (~/.zoom)",
     Path.home()/".zoom",                                           False),
    ("teams",     "📹  MS Teams  (~/.config/Microsoft/Microsoft Teams)",
     Path.home()/".config/Microsoft/Microsoft Teams",               False),
    ("discord",   "💬  Discord  (~/.config/discord/Cache)",
     Path.home()/".config/discord/Cache",                           False),
    ("slack",     "💬  Slack  (~/.config/Slack/Cache)",
     Path.home()/".config/Slack/Cache",                             False),
    ("spotify",   "🎵  Spotify  (~/.cache/spotify)",
     Path.home()/".cache/spotify",                                  False),
    # ── Gaming ────────────────────────────────────────────────
    ("steam",     "🎮  Steam  (~/.steam/steam/appcache)",
     Path.home()/".steam/steam/appcache",                           False),
    ("lutris",    "🎮  Lutris  (~/.cache/lutris)",
     Path.home()/".cache/lutris",                                   False),
    ("heroic",    "🎮  Heroic Games  (~/.cache/heroic)",
     Path.home()/".cache/heroic",                                   False),
]

# key -> interner Gruppenschlüssel (Überschrift kommt aus lang/*.json: "cache_group.<key>")
GROUP_KEYS = {
    "general": "general", "trash": "general", "thumbs": "general",
    "firefox": "browser", "firefox_snap": "browser",
    "chrome": "browser", "chromium": "browser", "chromium_snap": "browser",
    "edge": "browser", "brave": "browser", "opera": "browser",
    "operagx": "browser", "vivaldi": "browser", "librewolf": "browser",
    "zen": "browser", "waterfox": "browser", "palemoon": "browser",
    "falkon": "browser", "midori": "browser", "epiphany": "browser",
    "tor": "browser", "qutebrowser": "browser", "nyxt": "browser",
    "vscode": "dev", "vscodium": "dev",
    "jetbrains": "dev", "pip": "dev",
    "npm": "dev", "yarn": "dev",
    "gradle": "dev", "maven": "dev",
    "cargo": "dev", "go": "dev", "docker": "dev",
    "flatpak": "pm", "snap": "pm",
    "zoom": "comm", "teams": "comm",
    "discord": "comm", "slack": "comm",
    "spotify": "comm",
    "steam": "gaming", "lutris": "gaming",
    "heroic": "gaming",
}

# Anzeigereihenfolge der Gruppen, aufgeteilt auf zwei Spalten
LEFT_GROUPS  = ["general", "browser", "comm"]
RIGHT_GROUPS = ["dev", "pm", "gaming"]
