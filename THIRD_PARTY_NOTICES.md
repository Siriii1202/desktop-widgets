# Third-party notices

This project is MIT licensed. Dependencies retain their own licenses. Versions below
were reviewed from installed metadata against uv.lock on 2026-12-02 (Windows).
This release distributes our Python source, wheel and sdist; it does not bundle
third-party DLLs, executables, user images or calendar data. uv installs dependencies
separately from their distributions. Copied license/NOTICE texts are in docs/licenses.

| Dependency | Version | License |
| --- | --- | --- |
| PySide6_Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| certifi | 2026.11.20 | MPL-2.0 |
| charset-normalizer | 3.5.3 | MIT |
| click | 8.5.1 | BSD-3-Clause |
| icalendar | 7.3.2 | BSD-2-Clause |
| idna | 3.20 | BSD-3-Clause |
| pillow | 12.3.0 | MIT-CMU |
| python-dateutil | 2.9.0.post0 | Apache-2.0 OR BSD-3-Clause |
| recurring-ical-events | 3.8.2 | LGPL-3.0-or-later |
| requests | 2.34.2 | Apache-2.0 |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| six | 1.17.0 | MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| tzlocal | 5.4.5 | MIT |
| urllib3 | 2.8.0 | MIT |
| winrt-Windows.Foundation | 3.2.1 | MIT |
| winrt-Windows.Foundation.Numerics | 3.2.1 | MIT |
| winrt-Windows.System | 3.2.1 | MIT |
| winrt-Windows.UI.Composition | 3.2.1 | MIT |
| winrt-Windows.UI.Composition.Desktop | 3.2.1 | MIT |
| winrt-Windows.UI.Composition.Interop | 3.2.1 | MIT |
| winrt-runtime | 3.2.1 | MIT |
| x-wr-timezone | 2.0.1 | LGPL-3.0-or-later |

## Qt / PySide

Only PySide6-Essentials and shiboken6 are required; unused Addons, PDF and WebEngine
packages are excluded. We use the LGPL-3.0 option for Qt Core, Gui, Widgets and
Network, with separate, replaceable shared libraries; Qt is not modified or statically
linked. QtTest is used during development. The installed distribution metadata offers
LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; its commercial reference notice is
preserved, and is not the license selected by this project.

Qt source and module license information: https://code.qt.io/cgit/pyside/pyside-setup.git/
and https://doc.qt.io/qtforpython-6/licenses.html . LGPL text:
https://www.gnu.org/licenses/lgpl-3.0.html . A future bundled executable needs a
separate distribution review (including replacement/relinking and source obligations).

## Other dependencies and assets

recurring-ical-events and x-wr-timezone use LGPL-3.0-or-later; certifi uses MPL-2.0.
Their dependencies are installed independently, unmodified. Requests' NOTICE is
included alongside its Apache license. The tzdata distribution includes its Apache
notice and describes the public-domain IANA database in its LICENSE.

The winrt-* packages originate from https://github.com/pywinrt/pywinrt (MIT).
Their wheels declare MIT but contain no license text. The upstream v3.2.1 MIT
license is copied in docs/licenses/upstream/pywinrt-MIT.txt. LGPL/GPL reference
texts are also included in docs/licenses/upstream (Qt/SPDX sources).
The four-square application icon is original project artwork; no external art is
included. User-selected photos are private runtime data and are excluded.

Development/build tools (not bundled): uv (MIT OR Apache-2.0), pytest (MIT),
Ruff (MIT), pre-commit (MIT), Hatchling (MIT). Exact versions are in uv.lock.
