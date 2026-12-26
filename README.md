# Cyberpunk 2077 Mandarin Pinyin Subtitles

Learn Mandarin while playing **Cyberpunk 2077** (+ *Phantom Liberty*) with real tone-mark Pinyin subtitles stacked alongside English and/or Hanzi.

![In-game Pinyin + English subtitles](assets/preview.jpg)

## Features

- **Real Pinyin tone marks** (`wǒ shì jǐzhōu qián huílái de.`) with automatic tone-mark font patching
- **3 switchable modes** built at once (~109,000 lines across base game + *Phantom Liberty*):
  1. **Mode 1:** Pinyin + English *(default)*
  2. **Mode 2:** Hanzi + Pinyin + English
  3. **Mode 3:** Hanzi + Pinyin
- **Word-segmented Pinyin** via `jieba` + `pypinyin` (with proper syllable apostrophes like `Xi'an`, spoken tone changes for 不 and 一, and corrections for characters with several readings such as 得, 地, 长 and 只)
- **Markup-safe:** preserves `<kiroshi>`, `<mothertongue>`, `<Rich>`, `<Input>`, and other inline Cyberpunk tags
- **Windows and SteamOS:** Steam Deck, Legion Go S and other x86-64 Linux PCs, with a one-command setup
- **Non-destructive:** installs standalone `.archive` files into `archive\pc\mod\` and never modifies vanilla game archives

## Why a font patch is included

Cyberpunk 2077 renders Simplified Chinese subtitles with a single font (`arudjingxiheig30_db.fnt`) that is missing **19 of the 25 Pinyin tone-mark vowels** (`ā á ǎ à ē ě è ī ǐ ì ō ǒ ū ǔ ǖ ǘ ǚ ǜ ü`), which normally causes tone-marked letters to render as blank gaps.

This builder automatically packs a lightweight font override (`!cp2077_0_pinyin_font.archive`) using your local Windows **DengXian Bold** (`C:\Windows\Fonts\Dengb.ttf`) — or any `.ttf` font you pass via `--font` (such as [Noto Sans SC](https://fonts.google.com/noto/specimen/Noto+Sans+SC)) — covering all 25 tone vowels + full Hanzi while leaving English UI menus untouched.

On SteamOS / Linux, where DengXian is not available, `steamos.sh` downloads **Noto Sans SC** (SIL Open Font License) and uses its Bold weight instead.

## Prerequisites (Windows)

> On a Steam Deck or another SteamOS / Linux device? Skip to [SteamOS / Linux](#steamos--linux-steam-deck-legion-go-s-).

1. **Cyberpunk 2077 (PC)** with **Simplified Chinese** language files downloaded:
   - **Steam:** Right-click Cyberpunk 2077 → *Properties* → *General* → set Language to **Simplified Chinese** briefly so Steam downloads `lang_zh-cn_text.archive` (and optional Mandarin voice acting). You can keep UI/Interface in English in-game afterward.
2. **Python 3.10+**
3. **[WolvenKit.CLI (Console)](https://github.com/WolvenKit/WolvenKit/releases)** — download the `WolvenKit.Console-*.zip` release and unzip it into a `WolvenKit\` subfolder next to `build_pinyin_subs.py` (or pass `--wkit <path>`).

## Quick Start (Windows)

```powershell
git clone https://github.com/0xroshii/cp2077-pinyin-subtitles.git
cd cp2077-pinyin-subtitles
pip install -r requirements.txt

# Unzip WolvenKit.Console into .\WolvenKit\, then build all 3 modes + font patch:
python build_pinyin_subs.py
```

By default this builds:
- `built_archives/!cp2077_0_pinyin_font.archive` — tone-mark font patch
- `built_archives/!cp2077_sub_1_pinyin_en.archive` — Mode 1: Pinyin + English
- `built_archives/!cp2077_sub_2_hanzi_pinyin_en.archive` — Mode 2: Hanzi + Pinyin + English
- `built_archives/!cp2077_sub_3_hanzi_pinyin.archive` — Mode 3: Hanzi + Pinyin

and activates **Mode 1** in `<Cyberpunk 2077>\archive\pc\mod\`.

## SteamOS / Linux (Steam Deck, Legion Go S, ...)

1. In Steam, download the game's **Simplified Chinese** files: Cyberpunk 2077 → *Properties* → *General* → *Language*.
2. Switch to **Desktop Mode** (Steam button → *Power* → *Switch to Desktop*) and open **Konsole**.
3. Run:

```bash
git clone https://github.com/0xroshii/cp2077-pinyin-subtitles.git
cd cp2077-pinyin-subtitles
./steamos.sh
```

4. Return to Gaming Mode and apply the [in-game settings](#in-game-settings) below.

The first run downloads everything it needs (Python packages, the .NET runtime, WolvenKit and the font) into this folder. It needs no `sudo`, leaves the read-only system partition alone, and needs no Proton or launch-option changes. The game is found automatically in Steam libraries, including on an SD card, and in Heroic (GOG / Epic).

`steamos.sh` takes the same options as `build_pinyin_subs.py`:

```bash
./steamos.sh --use 2      # Hanzi + Pinyin + English
./steamos.sh --use off    # Uninstall (back to vanilla)
./steamos.sh --clean      # Re-extract after a game patch
./steamos.sh --game "/path/to/Cyberpunk 2077"
```

To remove the tool completely, run `./steamos.sh --use off` and delete the folder.

## In-Game Settings

In Cyberpunk 2077 (**Settings → Language**):
- **Subtitles:** `Simplified Chinese` *(this activates the modded subtitle track)*
- **Interface (Menus):** `English` *(or Chinese if you want full immersion)*
- **Voiceover / Audio:** `Simplified Chinese` *(great for listening practice)* or `English`

## Switching Modes & Options

Once built, switching modes takes ~1 second (make sure Cyberpunk 2077 is closed):

```powershell
python build_pinyin_subs.py --use 1    # Pinyin + English
python build_pinyin_subs.py --use 2    # Hanzi + Pinyin + English
python build_pinyin_subs.py --use 3    # Hanzi + Pinyin
python build_pinyin_subs.py --use off  # Uninstall (back to vanilla)
```

### Additional CLI Flags

```powershell
# Specify a custom Cyberpunk 2077 install directory
python build_pinyin_subs.py --game "D:\Games\Cyberpunk 2077"

# Specify a custom WolvenKit.CLI.exe path
python build_pinyin_subs.py --wkit "C:\Tools\WolvenKit\WolvenKit.CLI.exe"

# Use a custom .ttf font (must support CJK + Pinyin tone marks, e.g. NotoSansSC-Bold.ttf)
python build_pinyin_subs.py --font "C:\Fonts\NotoSansSC-Bold.ttf"

# Use numbered tones (ni3 hao3) without replacing any game font
python build_pinyin_subs.py --tones numbers --no-font --rebuild

# Re-extract fresh subtitles after a Cyberpunk 2077 patch
python build_pinyin_subs.py --clean
```

## Note on Game Assets & Fonts

This repository contains **only the open-source builder script** — no copyrighted Cyberpunk 2077 localization files, WolvenKit binaries, or proprietary fonts are distributed here. Everything is generated locally from your own legally owned copy of the game and your local font.

## License

[MIT](LICENSE)
