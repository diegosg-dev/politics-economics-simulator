# Mandate

A political-economy simulator, packaged as a Windows app that updates itself.

## Install

Download `Mandate-win-Setup.exe` from the [latest release](https://github.com/diegosg-dev/politics-economics-simulator/releases/latest) and run it once. It adds Desktop and Start menu shortcuts. Uninstall from Windows Settings like any other app.

## Updates

Pushing or merging to `main` runs the tests and publishes a new release. The app checks for releases when it opens and every hour, downloads in the background, and installs when you close it. The new version replaces the old one.

The app reads releases using this PC's GitHub CLI login (`gh auth login`) if there is one. A login is required only while the repository is private. No token is stored in the app. If an update check fails, the sidebar says so and `%LOCALAPPDATA%\MandateData\mandate.log` has the details.

## Playing

You govern from **Your desk**. Write a decision in your own words, in English or Spanish. The office turns it into measures and tells you what it could not do. You can then ask for a two-year forecast and choose how to pass it. Forecasts are ranges: about one time in five, reality lands outside. Votes and court rulings can surprise you too. Each month the desk shows what happened, and how much of it your decisions caused.

### Connecting an AI model

Optional. Select **Connect an AI model** on the desk and choose Google Gemini, OpenAI, Anthropic or a local model such as Ollama. The model reads what you write, plays the people you talk to, and writes the monthly press. It never sets an economic figure. Without one, the built-in reader and writers do these jobs.

The key is saved only on your computer, in `%LOCALAPPDATA%\MandateData\ai.json`, as plain text that your Windows account can read. What you write and the state of the game are sent to the provider you choose, which may charge for use.

## Develop

Use Python 3.12.

```powershell
python -m pip install -r requirements-dev.txt
python -m src.desktop.main              # desktop window, updates off
python -m uvicorn src.web.app:app       # in a browser
python -m pytest tests
.\desktop\build.ps1                     # unpackaged app in dist\Mandate
```

How a decision travels through the code:

| Step | File |
|---|---|
| Words to measures | `src/game/translator.py`, `src/game/instruments.py` |
| Looking ahead | `src/game/foresight.py` |
| Routes, votes, measured effects | `src/game/decisions.py` |
| Crises and pledges | `src/game/dilemmas.py` |
| AI connection and prose | `src/dmaster/` |
| The page | `src/web/desk_api.py`, `src/web/static/desk.js` |

Set `DMASTER_FORCE_OFFLINE=1` to keep the AI off, and `MANDATE_DATA_DIR` to keep test settings away from your own.

Design documents are in [docs](docs/README.md).

## License

Proprietary, all rights reserved. The source is visible but not open source; no use, copying, modification or distribution is allowed without written permission. See [LICENSE](LICENSE).
