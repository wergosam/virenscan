#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
# SPDX-FileCopyrightText: Jürg Rechsteiner
"""
Linux Virenscanner – Startskript.

Dünner Launcher: die eigentliche Logik liegt im Paket virenscan_app/.
Aufruf weiterhin wie gewohnt:

    python3 virenscan.py

Voraussetzung: der Ordner virenscan_app/ liegt im selben Verzeichnis
wie dieses Skript (so wie beim Entpacken/Kopieren geliefert).
"""
from virenscan_app.main import main

if __name__ == "__main__":
    main()
