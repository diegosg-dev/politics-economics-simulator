# Mandate

A political-economy simulator, packaged as a Windows app that updates itself.

## Install

Download `Mandate-win-Setup.exe` from the [latest release](https://github.com/diegosg-dev/politics-economics-simulator/releases/latest) and run it once. It adds Desktop and Start menu shortcuts. Uninstall from Windows Settings like any other app.

## Updates

Pushing or merging to `main` runs the tests and publishes a new release. The app checks for releases when it opens and every hour, downloads in the background, and installs when you close it. The new version replaces the old one.

The app reads releases using this PC's GitHub CLI login (`gh auth login`) if there is one. A login is required only while the repository is private. No token is stored in the app. If an update check fails, the sidebar says so and `%LOCALAPPDATA%\MandateData\mandate.log` has the details.

## Develop

Use Python 3.12.

```powershell
python -m pip install -r requirements-dev.txt
python -m src.desktop.main              # desktop window, updates off
python -m uvicorn src.web.app:app       # in a browser
python -m pytest tests
.\desktop\build.ps1                     # unpackaged app in dist\Mandate
```

Design documents are in [docs](docs/README.md).

## License

Proprietary, all rights reserved. The source is visible but not open source; no use, copying, modification or distribution is allowed without written permission. See [LICENSE](LICENSE).
