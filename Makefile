PREFIX  ?= /usr
DESTDIR ?=
PYTHON  ?= python3

.PHONY: install install-data uninstall test sdist

# Installiert das Python-Paket samt Startskript "virenscanner" sowie Menüeintrag und Icon.
install:
	$(PYTHON) -m pip install --no-deps --no-build-isolation --root "$(DESTDIR)/" --prefix "$(PREFIX)" .
	$(MAKE) install-data

install-data:
	install -Dm644 data/virenscanner.desktop "$(DESTDIR)$(PREFIX)/share/applications/virenscanner.desktop"
	install -Dm644 virenscan_app/resources/virenscanner.svg "$(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/virenscanner.svg"
	install -Dm644 data/ch.computer_experte.virenscanner.metainfo.xml "$(DESTDIR)$(PREFIX)/share/metainfo/ch.computer_experte.virenscanner.metainfo.xml"
	# Rechtsklick-Menü: Dolphin (KDE) und Nemo (Cinnamon). Nautilus/Caja: virenscanner --install-integration
	install -d "$(DESTDIR)$(PREFIX)/share/kio/servicemenus" "$(DESTDIR)$(PREFIX)/share/nemo/actions"
	sed 's#@EXEC@#virenscanner#g' virenscan_app/resources/filemanager/dolphin.desktop.in > "$(DESTDIR)$(PREFIX)/share/kio/servicemenus/virenscanner-scan.desktop"
	sed 's#@EXEC@#virenscanner#g' virenscan_app/resources/filemanager/nemo.nemo_action.in > "$(DESTDIR)$(PREFIX)/share/nemo/actions/virenscanner.nemo_action"
	chmod 644 "$(DESTDIR)$(PREFIX)/share/kio/servicemenus/virenscanner-scan.desktop" "$(DESTDIR)$(PREFIX)/share/nemo/actions/virenscanner.nemo_action"

uninstall:
	-$(PYTHON) -m pip uninstall -y virenscanner
	rm -f "$(DESTDIR)$(PREFIX)/share/applications/virenscanner.desktop"
	rm -f "$(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/virenscanner.svg"
	rm -f "$(DESTDIR)$(PREFIX)/share/metainfo/ch.computer_experte.virenscanner.metainfo.xml"
	rm -f "$(DESTDIR)$(PREFIX)/share/kio/servicemenus/virenscanner-scan.desktop" "$(DESTDIR)$(PREFIX)/share/nemo/actions/virenscanner.nemo_action"

test:
	$(PYTHON) -m unittest discover -s tests -t .

# Quellpaket für Distributionspakete (packaging/arch/PKGBUILD erwartet es neben sich)
sdist:
	$(PYTHON) -c "from setuptools import build_meta as b; print(b.build_sdist('dist'))"
