# Maintainer: Jürg Rechsteiner <info@computer-experte.ch>
pkgname=virenscanner
pkgver=2.0.0
pkgrel=1
pkgdesc='Graphical front end for ClamAV (PyQt6)'
arch=('any')
url='https://computer-experte.ch'
license=('GPL-3.0-only')
depends=('python' 'python-pyqt6' 'qt6-svg' 'clamav')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
optdepends=('polkit: password prompt for updates and system-wide scans (pkexec)'
            'libnotify: desktop notification after scans'
            'xdg-utils: open the quarantine folder in the file manager'
            'cronie: scheduled scans on systems without systemd'
            'msmtp-mta: e-mail reports for scheduled scans (any sendmail provider works)')
# Quellpaket erzeugen:  make sdist  &&  cp dist/virenscanner-*.tar.gz packaging/arch/
# Danach Prüfsumme aktualisieren:  updpkgsums
# Für das AUR stattdessen eine feste URL eintragen, z. B.
#   source=("$pkgname-$pkgver.tar.gz::https://example.org/virenscanner-$pkgver.tar.gz")
source=("$pkgname-$pkgver.tar.gz")
sha256sums=('dadc754428696a17e1606b6e6545cff8e7e016d5d3c25cc0c47fde4e0374331a')

build() {
  cd "$pkgname-$pkgver"
  python -m build --wheel --no-isolation
}

check() {
  cd "$pkgname-$pkgver"
  # Nur Logik-Tests (Attrappen statt GUI); die GUI-Smoke-Tests brauchen ein Display.
  VIRENSCAN_TEST_STUBS=1 python -m unittest discover -s tests -t .
}

package() {
  cd "$pkgname-$pkgver"
  python -m installer --destdir="$pkgdir" dist/*.whl
  # Menüeintrag, Icon, AppStream-Metainfo und Rechtsklick-Menü (Dolphin, Nemo)
  make install-data DESTDIR="$pkgdir" PREFIX=/usr
  # GPL-3.0-only ist eine allgemeine Lizenz: Arch liefert den Text im Paket "licenses".
}
