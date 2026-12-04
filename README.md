<p align="center">
  <img src="assets/icone.png" alt="RealTime Screen Translator icon" width="128">
</p>

<h1 align="center">RealTime Screen Translator</h1>

<p align="center">
  A real-time screen translator for Windows, built for video games.<br>
  Place the overlay over any text, click once, and read it in your language.
</p>

<p align="center">
  <img alt="Windows 10 | 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-3776AB">
  <img alt="License GPLv3" src="https://img.shields.io/badge/License-GPLv3-blue">
</p>

It captures the part of the screen under a transparent window, reads the text with OCR (Optical Character Recognition) and translates it into over 80 languages. It works with games, images, videos, documents and any other text that cannot be copied.

## 🌟 Features

- **Translate any part of the screen:** a transparent window stays on top of the game; drag it over the text and click once.
- **Automatic mode:** click **Auto** (or press **Ctrl+Alt+A**) and the app reads the area by itself whenever the text changes. It waits for text that appears letter by letter to finish, ignores small blinking icons, and never sends the same line to the translation service twice.
- **Global hotkeys:** translate, turn the automatic mode on or off, show or hide the window, and clear it without leaving the game (**Ctrl+Alt+T**, **Ctrl+Alt+A**, **Ctrl+Alt+H** and **Ctrl+Alt+L** by default; change them in the settings). The game keeps the keyboard focus.
- **Invisible to screen capture:** the window stays out of screenshots, recordings and streams, so the app reads the game behind it without hiding the window first (Windows 10 version 2004 or newer). Turn it off in the settings to show the translation on a stream.
- **OCR measured on real game screenshots**, with the results and the limits published below: [RapidOCR](https://github.com/RapidAI/RapidOCR), running PaddleOCR's PP-OCRv6 models on the CPU, reads Chinese, Japanese and 40 Latin-script languages, English included. EasyOCR reads the other scripts, with GPU acceleration (NVIDIA CUDA) when available.
- **Cleans up the OCR output:** separates words that the OCR glued together (`DMGto` → `DMG to`, `ofincoming` → `of incoming`) before translating.
- **Keeps the layout of the text:** titles, paragraphs, menu options and effect lines stay on their own lines in the translation, while sentences that only wrapped to fit the box are translated as a whole. Side-by-side panels, character sheets and grids are read one column at a time, and menu buttons and tabs on the same line become separate items.
- **80+ languages** for translation.
- **Choose your translation engine:** the official Azure, DeepL and Google Cloud APIs with your own key (all three have a free monthly tier), or one of two offline engines that need no account: Argos Translate (light and fast) or Hy-MT2 (usually better, but slower; an optional 1.16 GB download).
- **Automatic fallback:** if the chosen engine fails or hits its limit, the app tries your other engines that have a key, then Argos. If you chose an offline engine, the text never leaves your PC.
- **Translation cache:** every translated line is saved on your PC (up to 100,000 lines, about 20 MB) and is not sent to the service again, even after you close the app. This saves the free tier of your keys. A line translated by a fallback engine is saved under that engine's name, never as if the chosen engine had translated it. Turn the cache off or clear it in the settings.
- **Lives in the system tray:** show or hide the overlay at any time without closing the app.

## 🎮 How to use

1. Open the app. The overlay window appears on top of everything.
2. The first time, the app asks how to translate: the free Azure tier (recommended), offline, or another key you already have.
3. Drag it over the text you want to translate. Use the bottom-right corner to resize it.
4. Click **Traduzir Área** (Translate Area), or press **Ctrl+Alt+T** in the game. The translation appears inside the overlay. For dialogue, turn on **Auto** (**Ctrl+Alt+A**): each new line is translated as soon as it appears.
5. Click **⚙️** to change the languages, the translation engine, the translation cache and the hotkeys.

The tray icon shows or hides the overlay and closes the app.

> The interface is currently in Brazilian Portuguese.

## 🌐 Translation engines

| Engine                         | Account needed | Free tier                               | Notes                                                       |
| :----------------------------- | :------------- | :-------------------------------------- | :---------------------------------------------------------- |
| **Microsoft Azure Translator** | Yes            | 2 million characters/month (F0 plan)    | Largest free quota of the official APIs                     |
| **DeepL**                      | Yes            | 500,000 characters/month (API Free)     | Free keys end in `:fx`                                      |
| **Google Cloud Translation**   | Yes            | 500,000 characters/month (US$10 credit) | Requires billing enabled; set a budget alert                |
| **Offline (Hy-MT2)**           | No             | Unlimited                               | Optional 1.16 GB download, in the settings; usually better than Argos, but slower; about 2 GB of RAM while it is the chosen engine; 31 languages |
| **Offline (Argos Translate)**  | No             | Unlimited                               | No internet after the first download of each language pair (66 MB for English → Portuguese, 285 MB for Spanish → English); lower quality |

The settings screen has the sign-up link for each service, a field for the key and a **Testar** (Test) button.

- **Fallback order:** the engine you chose → your other engines with a key → Argos. If you chose an offline engine, only offline engines are used: Hy-MT2 → Argos, or just Argos. Hy-MT2 is never a fallback for the other engines.
- **Hy-MT2 stays on your PC:** the app downloads the exact files it was tested with, from Tencent's and llama.cpp's official pages, and checks their SHA-256. The model runs in a local server that only accepts requests with a password the app creates each time it opens. It runs at a lower priority than the game and closes when you switch engines or close the app, even if the app crashes. How it works and how it was tested is in [docs/hymt2-no-app.md](docs/hymt2-no-app.md) (in Portuguese).
- **Fixes for every engine:** lines without letters (`???`, `65`, `7/12`) are never sent to be translated, and a final period that is not in the original is removed. Both rules were measured on 1,300 lines before going into the app.
- **No unofficial engines:** the free Google Translate bridge (the website, used without an API) was removed on 27/11/2026. It is not an official API, and Google blocks whole networks with a captcha.
- **Monthly usage and cost guard:** the settings screen shows how much of the free tier you used this month. DeepL reports it officially through its API; for Azure and Google Cloud, which don't report usage through the key, the app counts the characters it sends from your PC. With **"Parar ao chegar no limite grátis do mês"** on (the default), the app stops using Azure and Google Cloud when the next text would go past the free tier, and uses the fallback engines until the month changes.
- **Extra protection on Google Cloud:** set a daily character quota in the Cloud Console (around 16,000 per day ≈ 500,000 per month). Past it, Google refuses instead of charging, and the app falls back automatically.
- **Your keys stay on your PC:** they are saved in `%APPDATA%\RealTimeScreenTranslator\config.json`, encrypted with Windows DPAPI (only your Windows account on that PC can read them), and are only sent to the service they belong to.
- **Hotkeys, window and cache options** are saved in `%APPDATA%\RealTimeScreenTranslator\preferencias.json`, in plain text: they are not secret.
- **The translation cache stays on your PC:** it is saved in `%LOCALAPPDATA%\RealTimeScreenTranslator\cache\traducoes.sqlite3` and holds the text of the games you translate. **Memória de traduções** (Translation memory), in the settings, shows how many lines it holds, turns it off, and deletes it. Deleting rebuilds the file, so the deleted text does not stay on the disk. How it works is in [docs/cache-de-traducoes.md](docs/cache-de-traducoes.md) (in Portuguese).
- **Updates keep your settings:** installing a new version over an old one keeps your keys and the translation cache. Uninstalling asks whether to delete your settings and keys, and always deletes the Hy-MT2 download and the translation cache.

## 🚀 Getting started

### Prerequisites

- Windows 10 or 11 (64-bit)
- Optional: an NVIDIA GPU, which speeds up the languages read by EasyOCR (Cyrillic, Arabic, Korean, Devanagari, Thai...)

### Installer

There is no public release yet. When there is, the installer `RealTimeScreenTranslator_Setup.exe` will be available on the [Releases](https://github.com/Daniel-S-Carneiro/RealTime-Screen-Translator/releases) page.

### GPU acceleration (NVIDIA)

The installer includes the CPU version of PyTorch, which works on any PC and keeps the installer under the 2 GB limit of NSIS. On PCs with an NVIDIA graphics card, the installer then offers to download PyTorch with CUDA (about 2.5 GB) from the official PyTorch site.

- You can skip it and download it later from the tray icon (**Ativar aceleração por GPU**).
- An interrupted download resumes where it stopped, and the file is checked against the SHA-256 published by PyTorch.
- Without it, the app works normally on the CPU.
- English, Chinese, Japanese and the Latin-script languages don't use the GPU: RapidOCR on the CPU is already faster than EasyOCR on an entry-level GPU.

### Run from source

Requires [Python 3.12](https://www.python.org/downloads/).

```bash
git clone https://github.com/Daniel-S-Carneiro/RealTime-Screen-Translator.git
cd RealTime-Screen-Translator
python -m venv env
env\Scripts\activate
pip install -r requirements.txt
python main.py
```

- The RapidOCR models come inside the `rapidocr` package. Languages read by EasyOCR download their model the first time they are used.
- For GPU acceleration of the EasyOCR languages, replace PyTorch with its CUDA build:

  ```bash
  pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
  ```

### Run the tests

The automated tests cover the text layout rules (with simulated OCR boxes in several languages), the automatic mode, the translation engines, the translation cache and the documents: links, dates and current numbers. They need no screenshots and run in about 10 seconds:

```bash
env\Scripts\python.exe -m unittest -v
```

### Check the code

Every script that is created or edited goes through Pylint and Pyright, the engine behind Pylance. This command checks the whole codebase. Pyright is installed once with `npm ci --prefix ferramentas`:

```bash
env\Scripts\python.exe ferramentas\verificar_codigo.py
```

The rule, and the real bug that led to it, are in [docs/verificacao-de-codigo.md](docs/verificacao-de-codigo.md) (in Portuguese).

### Build the installer

The installer is built from a separate environment, `env_build`, with the CPU version of PyTorch (the one on PyPI), so the CUDA libraries stay out of it:

```bash
python -m venv env_build
env_build\Scripts\pip install -r requirements.txt
```

Then `build_instaler.cmd` builds the app folder with PyInstaller and the installer with [NSIS](https://nsis.sourceforge.io/), which must be installed.

## 📊 OCR accuracy

The OCR pipeline is measured by a benchmark that runs the same code the app uses on screenshots with a hand-written transcription.

**On the 90 screenshots used to tune the app** (measured on 26/11/2026):

| Measure                                    | Result                  |
| :----------------------------------------- | :---------------------- |
| Character error rate (CER)                 | **4.09%**               |
| Word error rate (WER)                      | **7.86%**               |
| Line breaks found / correct                | **90.3% / 92.0%**       |
| Text lines that reach the translator whole | **549 of 671 (81.8%)**  |
| Time per screenshot (CPU only)             | **about 1 s**           |

CER and WER are the average of the screenshots, so each one has the same weight, short or long. The rules were chosen on these same screenshots, so these numbers don't show how the app does on new games.

**On new games, the app did not pass the first test.** On 24/11/2026, the rules were measured once on 50 screenshots from 5 games they had never seen, against limits set before the screenshots were collected:

| Measure                                    | Required     | Result                  |
| :----------------------------------------- | :----------- | :---------------------- |
| Characters right, in any line order        | 93% or more  | **92.3%**               |
| Text lines that reach the translator whole | 75% or more  | **190 of 290 (65.5%)**  |

It also missed the third limit, which compares each type of screen with the 90 screenshots. Nine fixes came out of those errors. With them, the same 50 screenshots went to 219 of 290 whole lines (75.5%), but this is not a new test, because the fixes were made from these screenshots. A second round, with games that no fix has seen, has not been collected yet. The full results are in [docs/resultados-validacao.md](docs/resultados-validacao.md), and the current state of the project is in [docs/estado-atual.md](docs/estado-atual.md) (both in Portuguese).

The 90 screenshots are 87 from 11 games (Undertale, Persona 4 Golden, Fallout: New Vegas, Morrowind, Mass Effect, EVE Online and others) and 3 public examples. Before the switch from EasyOCR to RapidOCR, the same benchmark gave a CER of 10.24% and a WER of 22.30%, at 3.0 s per screenshot on an NVIDIA MX350. Reading character sheets and grids column by column took RapidOCR from a CER of 7.81% to 4.87%, a second reading of small boxes, which drops garbage read on tiny signs, took it to 4.27%, and re-reading the quantity cells that the detector skips in inventory lists, while dropping icons read as letters, took it to 4.21%. The nine fixes after the first test took it to 4.09%. The results for each game and screenshot, as of 19/11/2026, are in [docs/resultados-benchmark.md](docs/resultados-benchmark.md) (with EasyOCR: [docs/resultados-benchmark-easyocr.md](docs/resultados-benchmark-easyocr.md)), and the comparison between OCR engines is in [docs/comparacao-motores-ocr.md](docs/comparacao-motores-ocr.md), all in Portuguese. See [benchmark/README.md](benchmark/README.md) to run it and to add your own screenshots.

The case study [docs/estudo-de-caso-ocr.md](docs/estudo-de-caso-ocr.md) (in Portuguese) tells how the pipeline got here, including the mistakes along the way. Fifteen layout and reading problems were taken to other AIs (ChatGPT, Grok, DeepSeek, Mistral, Qwen, and at first Copilot and Gemini), and every answer was measured on the project's screenshots before anything changed in the app. From 17 to 19/11/2026, the first eight took the text lines that reach the translator whole from 78.5% to 81.5% of the 90 screenshots, and the line breaks found from 89% to 92%. The other seven came from the errors of the first test and led to seven of the nine fixes. Those percentages can't be compared with today's, because 12 transcriptions were corrected on 25/11/2026. With today's transcriptions for both versions, the nine fixes took the whole lines from 525 to 549 of 671, and no screenshot ended with fewer whole lines. The round-by-round report is in [docs/consulta-outras-ias.md](docs/consulta-outras-ias.md) (in Portuguese).

## 📚 Documents

All the documents are in Portuguese, and [docs/README.md](docs/README.md) lists each one with its dates. [docs/estado-atual.md](docs/estado-atual.md) has what the app does today and the current numbers. The automated tests compare it with this README.

## 🛠️ Technology stack

The project is written in **Python** and uses these libraries for image processing, OCR, translation and the user interface.

| Component             | Technology                                                                                                  |
| :-------------------- | :---------------------------------------------------------------------------------------------------------- |
| **Interface (GUI)**   | [PySide6](https://pypi.org/project/PySide6/) (Qt)                                                           |
| **Screen capture**    | [MSS](https://pypi.org/project/mss/)                                                                        |
| **OCR**               | [RapidOCR](https://pypi.org/project/rapidocr/) ([PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) models on [ONNX Runtime](https://onnxruntime.ai/)), [EasyOCR](https://pypi.org/project/easyocr/) & [PyTorch](https://pytorch.org/) for the other scripts, [OpenCV](https://pypi.org/project/opencv-python-headless/) |
| **Text cleanup**      | [pyspellchecker](https://pypi.org/project/pyspellchecker/)                                                  |
| **Translation**       | The official REST APIs, via [Requests](https://pypi.org/project/requests/); offline, [Argos Translate](https://github.com/argosopentech/argos-translate) and [Hy-MT2](https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF) on [llama.cpp](https://github.com/ggml-org/llama.cpp) |
| **Offline translation** | [Argos Translate](https://pypi.org/project/argostranslate/)                                               |
| **Distribution**      | [PyInstaller](https://www.pyinstaller.org/)                                                                 |
| **Installer**         | [NSIS](https://nsis.sourceforge.io/)                                                                        |

Every library and program the project has used or tested, and why each one stayed or left, is in [docs/bibliotecas-e-ferramentas.md](docs/bibliotecas-e-ferramentas.md) (in Portuguese).

## 🙏 Credits

The offline translation models that the app downloads through Argos Translate are derived from OPUS-MT, by the University of Helsinki (Jörg Tiedemann and Santhosh Thottingal, "OPUS-MT — Building open translation services for the World", EAMT 2020), and licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Hy-MT2 1.8B, the optional offline model, is by Tencent (Copyright (C) 2026 Tencent) and licensed under the [Apache License 2.0](https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF/blob/main/LICENSE.txt). It runs on [llama.cpp](https://github.com/ggml-org/llama.cpp) ([MIT License](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)), which comes with the LLVM OpenMP library (Apache License 2.0 with LLVM Exceptions).

## 📄 License

This project is licensed under the GNU General Public License v3.0 (GPLv3). This ensures that the software remains free and open source. Anyone can modify and distribute it, provided that the modified source code is also made publicly available under the same license.

The license of every library, model and translation service the app uses, and what that allows when distributing or selling the app, is in [docs/licencas.md](docs/licencas.md) (in Portuguese).
