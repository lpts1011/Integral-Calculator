# Third-party parts

Integral Studio as a whole is under the GNU General Public License, version 3 (`LICENSE`). These parts keep their own licenses. "Site" is the website, "app" the Mac app.

| Part | Where | License | Text here | Source |
|---|---|---|---|---|
| SymPy, as `python/solving` | both | BSD-3-Clause | `solving_bsd_license.txt`, `solving_authors.txt` | https://github.com/sympy/sympy |
| Giac | site | GPL-3.0-or-later | `giac_web_gpl_notice.txt` | see the notice |
| Giac and its libraries | app | GPL-3.0-or-later and others | `giac_gpl_notice.txt` | see the notice |
| FriCAS | site, app | BSD-3-Clause | `fricas_web_bsd_license.txt`, `fricas_bsd_license.txt` | https://github.com/fricas/fricas |
| ECL | site, app | LGPL-2.1-or-later | `ecl_lgpl_license.txt`, `ecl_lgpl_notice.txt` | https://gitlab.com/embeddable-common-lisp/ecl |
| MathLive | both | MIT | `mathlive_mit_license.txt` | https://github.com/arnog/mathlive |
| Pyodide 314.0.8, unchanged | both | MPL-2.0 | `mpl-2.0.txt` | https://github.com/pyodide/pyodide/tree/314.0.8 |
| Python | both | PSF-2.0 | `python_license.txt` | https://www.python.org/downloads/source/ |
| NumPy | both | BSD-3-Clause and others | `numpy_bsd_license.txt` | https://github.com/numpy/numpy |
| SciPy | both | BSD-3-Clause and others | `scipy_license.txt` | https://github.com/scipy/scipy |
| Matplotlib | both | Matplotlib license | `matplotlib_license.txt` | https://github.com/matplotlib/matplotlib |
| mpmath | both | BSD-3-Clause | `mpmath_license.txt` | https://github.com/mpmath/mpmath |
| Pillow | both | MIT-CMU | `pillow_license.txt` | https://github.com/python-pillow/Pillow |
| Qt 6 and PySide6, unchanged | app | LGPL-3.0 | `lgpl-3.0.txt` | https://download.qt.io/official_releases/ |
| Qt WebEngine, with Chromium | app | LGPL-3.0, BSD-3-Clause and others | `lgpl-3.0.txt` | https://doc.qt.io/qt-6/qtwebengine-licensing.html |

The Pyodide wheels for the small packages that Matplotlib needs (contourpy, cycler, fontTools, kiwisolver, packaging, pyparsing, python-dateutil, pytz, six) hold their own license files.

The code from IntegralCanvas and Integral Calculator Web was published under the MIT License (`IntegralCanvas.txt`).

In the app, Qt's libraries are separate files under `Contents/Frameworks`, so that they can be replaced by a modified version.
