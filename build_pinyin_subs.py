#!/usr/bin/env python3
r"""
Cyberpunk 2077 Mandarin Pinyin Subtitle Builder (All 3 Modes + Tone-Mark Font Patch)
Generates 3 standalone .archive subtitle mods plus a tone-mark font patch into
.\built_archives\ and installs your chosen mode into <Cyberpunk 2077>\archive\pc\mod\
without modifying any vanilla game archives.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
from itertools import groupby
from pathlib import Path

from pronunciation import pronounce

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

FONT_ARCHIVE_STEM = "!cp2077_0_pinyin_font"
TARGET_FNT_NAME = "arudjingxiheig30_db.fnt"
TARGET_FNT_REL_DIR = Path("base") / "gameplay" / "gui" / "fonts" / "foreign" / "chinese" / "jing_xi_heig"
PINYIN_TONE_VOWELS = "āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü"

MODES = {
    "1": "!cp2077_sub_1_pinyin_en",
    "2": "!cp2077_sub_2_hanzi_pinyin_en",
    "3": "!cp2077_sub_3_hanzi_pinyin",
}

MODE_LABELS = {
    "1": "Mode 1: Pinyin + English",
    "2": "Mode 2: Hanzi + Pinyin + English",
    "3": "Mode 3: Hanzi + Pinyin",
}

COMMON_GAME_DIRS = [
    Path(r"C:\Program Files (x86)\Steam\steamapps\common\Cyberpunk 2077"),
    Path(r"D:\SteamLibrary\steamapps\common\Cyberpunk 2077"),
    Path(r"E:\SteamLibrary\steamapps\common\Cyberpunk 2077"),
    Path(r"F:\SteamLibrary\steamapps\common\Cyberpunk 2077"),
    Path(r"C:\Program Files (x86)\GOG Galaxy\Games\Cyberpunk 2077"),
    Path(r"C:\Program Files\Epic Games\Cyberpunk 2077"),
]

# Linux / SteamOS (Steam Deck, Legion Go S, ...): native and Flatpak Steam roots
LINUX_STEAM_ROOTS = [
    Path("~/.local/share/Steam"),
    Path("~/.steam/steam"),
    Path("~/.var/app/com.valvesoftware.Steam/.local/share/Steam"),
]
# Heroic Games Launcher (GOG / Epic) install records, native and Flatpak
HEROIC_CONFIG_DIRS = [
    Path("~/.config/heroic"),
    Path("~/.var/app/com.heroicgameslauncher.hgl/config/heroic"),
]
HEROIC_INSTALL_RECORDS = [
    Path("gog_store/installed.json"),
    Path("legendaryConfig/legendary/installed.json"),
]

SCRIPT_DIR = Path(__file__).resolve().parent
IS_WINDOWS = os.name == "nt"
# How to re-run this tool, for messages shown to the user
RUN_CMD = "python build_pinyin_subs.py" if IS_WINDOWS else "./steamos.sh"

COMMON_FONTS = [
    Path(r"C:\Windows\Fonts\Dengb.ttf"),
    Path(r"C:\Windows\Fonts\Deng.ttf"),
    SCRIPT_DIR / "fonts" / "NotoSansSC-Bold.ttf",  # created by steamos.sh
]

# Cyberpunk inline markup patterns
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
HANZI_RE = re.compile(r"[\u4e00-\u9fff]+")
PROTECT_RE = re.compile(
    r"<<<[^<>]*>>>|<Rich\b[^<>]*>|<Input\b[^<>]*>|<Image\b[^<>]*>|</>"
    r"|<kiroshi\b[^<>]*/>|<mothertongue\b[^<>]*/>"
    r"|\{[^{}\r\n]+\}|\\[nrt]|https?://[^\s<>]+",
    re.IGNORECASE,
)
KIROSHI_PART_RE = re.compile(
    r'<kiroshi\s+l="(?:\\.|[^"\\])*"\s+o="(?:\\.|[^"\\])*"'
    r'\s+t="(?:\\.|[^"\\])*"\s+b="(?:\\.|[^"\\])*"\s+a="(?:\\.|[^"\\])*"\s*/>'
)
MOTHERTONGUE_PART_RE = re.compile(
    r'<mothertongue\s+l="(?:\\.|[^"\\])*"\s+m="(?:\\.|[^"\\])*"'
    r'\s+b="(?:\\.|[^"\\])*"\s+a="(?:\\.|[^"\\])*"\s*/>'
)
ATTR_RE = re.compile(r'(\s+)([lotmba])="((?:\\.|[^"\\])*)"')

PUNCT_MAP = str.maketrans(
    {
        "，": ", ",
        "。": ". ",
        "！": "! ",
        "？": "? ",
        "、": ", ",
        "：": ": ",
        "；": "; ",
        "（": "(",
        "）": ") ",
        "【": "[",
        "】": "] ",
        "《": '"',
        "》": '"',
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "—": "-",
        "…": "...",
        "～": "~",
        "「": '"',
        "」": '"',
        "『": '"',
        "』": '"',
        "·": " ",
        "　": " ",
    }
)
VOWEL_INITIALS = set("aoeāáǎàōóǒòēéěè")


def linux_game_dirs() -> list[Path]:
    """Cyberpunk 2077 candidates from every Steam library (incl. SD cards) and Heroic."""
    found: list[Path] = []
    for root in LINUX_STEAM_ROOTS:
        root = root.expanduser()
        libraries = [root]
        vdf = root / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            text = vdf.read_text(encoding="utf-8", errors="replace")
            libraries += [Path(m) for m in re.findall(r'"path"\s+"([^"]+)"', text)]
        found += [lib / "steamapps" / "common" / "Cyberpunk 2077" for lib in libraries]

    for config_dir in HEROIC_CONFIG_DIRS:
        for record in HEROIC_INSTALL_RECORDS:
            path = config_dir.expanduser() / record
            if path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                found += [Path(json.loads(m)) for m in re.findall(r'"install_path"\s*:\s*("(?:\\.|[^"\\])*")', text)]
    return found


def find_game_dir(cli_arg: str | None) -> Path:
    if cli_arg:
        p = Path(cli_arg).expanduser().resolve()
        if (p / "archive" / "pc" / "content").is_dir():
            return p
        sys.exit(f"[ERROR] Invalid Cyberpunk 2077 folder: {p}")
    for candidate in COMMON_GAME_DIRS if IS_WINDOWS else linux_game_dirs():
        if (candidate / "archive" / "pc" / "content").is_dir():
            return candidate
    sys.exit(
        "[ERROR] Could not auto-detect Cyberpunk 2077 folder.\n"
        f'Pass it explicitly: {RUN_CMD} --game "<path to>/steamapps/common/Cyberpunk 2077"'
    )


def find_wolvenkit(cli_arg: str | None, script_dir: Path) -> Path:
    # The Linux release is run through `dotnet`: its zip does not keep the executable bit.
    exe = "WolvenKit.CLI.exe" if IS_WINDOWS else "WolvenKit.CLI.dll"
    candidates = []
    if cli_arg:
        p = Path(cli_arg).expanduser()
        candidates.append(p / exe if p.is_dir() else p)
    candidates.extend([script_dir / "WolvenKit" / exe, script_dir / exe])
    which = shutil.which("WolvenKit.CLI.exe") or shutil.which("WolvenKit.CLI")
    if which:
        candidates.append(Path(which))
    for c in candidates:
        if c.is_file():
            return c.resolve()
    package = "WolvenKit.Console" if IS_WINDOWS else "WolvenKit.ConsoleLinux"
    sys.exit(
        f"[ERROR] {exe} not found.\n"
        f"Unzip {package} into {script_dir / 'WolvenKit'} or pass --wkit <path>."
    )


def wkit_command(wkit: Path) -> list[str]:
    if wkit.suffix.lower() != ".dll":
        return [str(wkit)]
    local = SCRIPT_DIR / ".dotnet" / "dotnet"  # created by steamos.sh
    dotnet = str(local) if local.is_file() else shutil.which("dotnet")
    if not dotnet:
        sys.exit("[ERROR] .NET runtime not found. Run ./steamos.sh, which sets it up for you.")
    return [dotnet, str(wkit)]


def run_wkit(wkit: Path, args: list[str], label: str) -> None:
    print(f"  -> WolvenKit: {label}", flush=True)
    proc = subprocess.run(
        [*wkit_command(wkit), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        print(proc.stdout[-2500:])
        print(proc.stderr[-2500:])
        sys.exit(f"[ERROR] WolvenKit failed during: {label} (exit {proc.returncode})")


def unbundle_subtitles(
    wkit: Path, archive_path: Path, corpus: str, lang_tag: str, work_root: Path
) -> Path | None:
    """Unbundle one language archive and keep ONLY localization/<lang_tag>/subtitles."""
    tmp_dir = work_root / "u"
    if tmp_dir.exists():
        shutil.rmtree(tmp_dir)
    tmp_dir.mkdir(parents=True, exist_ok=True)

    run_wkit(
        wkit,
        ["unbundle", str(archive_path), "-o", str(tmp_dir), "-v", "Minimal"],
        f"unbundle {corpus}/{archive_path.name}",
    )

    sub_dir = tmp_dir / corpus / "localization" / lang_tag / "subtitles"
    if not sub_dir.is_dir():
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None

    # Keep paths short to avoid Windows MAX_PATH issues
    tag_short = "zh" if lang_tag == "zh-cn" else "en"
    dest_root = work_root / "src" / f"{tag_short}_{corpus}"
    if dest_root.exists():
        shutil.rmtree(dest_root)
    dest_sub = dest_root / corpus / "localization" / lang_tag / "subtitles"
    dest_sub.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(sub_dir), str(dest_sub))
    shutil.rmtree(tmp_dir, ignore_errors=True)

    # Remove top-level subtitles.json index map (localizationPersistenceSubtitleMap)
    idx_map = dest_sub / "subtitles.json"
    if idx_map.is_file():
        idx_map.unlink()

    return dest_root


def prepare_serialized_corpus(wkit: Path, game_dir: Path, work_root: Path, clean: bool) -> list[str]:
    """Unbundle + serialize ZH (zh-cn) and EN (en-us) subtitles once into w/s."""
    ser_root = work_root / "s"
    marker = ser_root / ".ready.json"
    if marker.is_file() and not clean:
        info = json.loads(marker.read_text(encoding="utf-8"))
        print(f"[CACHE] Reusing serialized subtitles ({', '.join(info['corpora'])}). Use --clean to re-extract.")
        return info["corpora"]

    if work_root.exists():
        shutil.rmtree(work_root)
    ser_root.mkdir(parents=True, exist_ok=True)

    corpora_found: list[str] = []
    corpus_dirs = [
        ("base", game_dir / "archive" / "pc" / "content"),
        ("ep1", game_dir / "archive" / "pc" / "ep1"),
    ]

    for corpus, arch_dir in corpus_dirs:
        if not arch_dir.is_dir():
            continue
        en_arch = arch_dir / "lang_en_text.archive"
        if not en_arch.is_file():
            if corpus == "base":
                sys.exit(f"[ERROR] Missing {en_arch}")
            continue

        zh_src = None
        for zh_name in (
            "lang_zh-cn_text.archive",
            "lang_zh_text.archive",
            "lang_cn_text.archive",
            "lang_zh_cn_text.archive",
        ):
            cand = arch_dir / zh_name
            if cand.is_file():
                zh_src = unbundle_subtitles(wkit, cand, corpus, "zh-cn", work_root)
                if zh_src is not None:
                    print(f"[OK] Found Simplified Chinese (zh-cn) subtitles in {corpus}/{zh_name}", flush=True)
                    break
        if zh_src is None:
            if corpus == "base":
                sys.exit(
                    "[ERROR] Could not find Simplified Chinese (zh-cn) subtitle archive in archive/pc/content.\n"
                    "Make sure Steam Language for Cyberpunk 2077 is set to Simplified Chinese and downloaded."
                )
            print(f"[WARN] Skipping {corpus}: no zh-cn archive found.")
            continue

        en_src = unbundle_subtitles(wkit, en_arch, corpus, "en-us", work_root)
        if en_src is None:
            sys.exit(f"[ERROR] Could not extract en-us subtitles from {en_arch}")

        for tag_short, lang_tag, src_root in (("zh", "zh-cn", zh_src), ("en", "en-us", en_src)):
            run_wkit(
                wkit,
                ["convert", "serialize", str(src_root), "-v", "Minimal"],
                f"serialize {corpus} {lang_tag} subtitles",
            )
            out_dir = ser_root / f"{tag_short}_{corpus}"
            out_dir.mkdir(parents=True, exist_ok=True)
            count = 0
            for sidecar in src_root.rglob("*.json.json"):
                rel = sidecar.relative_to(src_root)
                target = out_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(sidecar), str(target))
                count += 1
            print(f"[OK] Serialized {count} {corpus}/{lang_tag} subtitle files", flush=True)

        corpora_found.append(corpus)

    shutil.rmtree(work_root / "src", ignore_errors=True)
    marker.write_text(json.dumps({"corpora": corpora_found}), encoding="utf-8")
    return corpora_found


class PinyinConverter:
    def __init__(self, tone_style: str) -> None:
        import jieba
        from pypinyin import Style, lazy_pinyin
        from pypinyin.contrib.tone_convert import to_tone3

        jieba.setLogLevel(logging.WARNING)
        self.jieba = jieba
        self.lazy_pinyin = lazy_pinyin
        self.tone_style = tone_style
        self.to_tone3 = to_tone3
        self.style = Style.TONE

    def _read(self, tokens: list[str]) -> list[list[str]]:
        """Syllables of each token; words next to each other are read together."""
        readings: list[list[str]] = []
        for is_hanzi, group in groupby(tokens, key=lambda token: bool(HANZI_RE.fullmatch(token))):
            words = list(group)
            found = [self.lazy_pinyin(word, style=self.style, v_to_u=False, errors="default") for word in words]
            syllables = [syllable for word in found for syllable in word]
            if is_hanzi and len(syllables) == sum(map(len, words)):
                found = pronounce(words, syllables)
            readings += found
        return readings

    def _chunk_to_pinyin(self, chunk: str) -> str:
        if not CJK_RE.search(chunk):
            return chunk
        parts: list[str] = []
        tokens = [token for token in self.jieba.cut(chunk) if token]
        for token, syllables in zip(tokens, self._read(tokens)):
            if CJK_RE.search(token):
                if self.tone_style == "numbers":
                    clean = [self.to_tone3(s).replace("ü", "v") for s in syllables if s]
                    parts.append(" ".join(clean))
                else:
                    word = ""
                    for idx, syl in enumerate(syllables):
                        if idx > 0 and syl and syl[0].lower() in VOWEL_INITIALS:
                            word += "'" + syl
                        else:
                            word += syl
                    parts.append(word)
            else:
                parts.append(token.translate(PUNCT_MAP))

        out = ""
        for p in parts:
            if not p:
                continue
            if not out:
                out = p
            elif p[0] in ",.!?;:)]}\"'" or out[-1] in "([{\"' -\n":
                out += p
            else:
                out += " " + p
        out = re.sub(r" {2,}", " ", out)
        out = re.sub(r" +([,.!?;:])", r"\1", out)
        return out.strip()

    def convert(self, text: str) -> str:
        if not text or not CJK_RE.search(text):
            return text
        lines = text.split("\n")
        out_lines = []
        for line in lines:
            tokens: list[str] = []
            last = 0
            for m in PROTECT_RE.finditer(line):
                if m.start() > last:
                    tokens.append(self._chunk_to_pinyin(line[last : m.start()]))
                tokens.append(m.group(0))
                last = m.end()
            if last < len(line):
                tokens.append(self._chunk_to_pinyin(line[last:]))
            out_lines.append("".join(tokens))
        return "\n".join(out_lines)


def _escape_attr(s: str) -> str:
    return s.replace('"', "'").replace("\n", " / ")


def _parse_attrs(tag: str) -> dict[str, str]:
    return {m.group(2): m.group(3) for m in ATTR_RE.finditer(tag)}


def _format_plain(zh: str, py: str, en: str, mode: str, sep: str = "\n") -> str:
    if mode == "1":  # Pinyin + English
        return f"{py}{sep}{en}" if en else py
    if mode == "2":  # Hanzi + Pinyin + English
        return f"{zh}{sep}{py}{sep}{en}" if en else f"{zh}{sep}{py}"
    if mode == "3":  # Hanzi + Pinyin
        return f"{zh}{sep}{py}"
    raise ValueError(f"Unknown mode: {mode}")


def _transform_kiroshi_tag(zh_tag: str, en_tag: str | None, en_fallback: str, mode: str, conv: PinyinConverter) -> str:
    en_attrs = _parse_attrs(en_tag) if en_tag else {}

    def repl_k(m: re.Match[str]) -> str:
        sp, name, val = m.group(1), m.group(2), m.group(3)
        if name in ("l", "o") or not val:
            return m.group(0)
        py = conv.convert(val)
        en_val = en_attrs.get(name, "") if en_attrs else (en_fallback if name == "t" else "")
        combined = _escape_attr(_format_plain(val, py, en_val, mode, sep=" / "))
        return f'{sp}{name}="{combined}"'

    return ATTR_RE.sub(repl_k, zh_tag)


def _transform_mothertongue_tag(zh_tag: str, en_tag: str | None, en_fallback: str, mode: str, conv: PinyinConverter) -> str:
    en_plain = ""
    if en_tag:
        ea = _parse_attrs(en_tag)
        en_plain = f"{ea.get('b', '')}{ea.get('m', '')}{ea.get('a', '')}".strip()
    elif en_fallback:
        en_plain = en_fallback

    def repl_m(m: re.Match[str]) -> str:
        sp, name, val = m.group(1), m.group(2), m.group(3)
        if name in ("l", "m"):
            return m.group(0)
        if name == "b":
            if not val:
                return m.group(0)
            py = conv.convert(val)
            rep = py if mode == "1" else f"{val} ({py})"
            return f'{sp}b="{_escape_attr(rep)}"'
        if name == "a":
            py = conv.convert(val) if val else ""
            base_a = py if mode == "1" else (f"{val} ({py})" if val else "")
            if mode in ("1", "2") and en_plain:
                combined = f"{base_a} / {en_plain}" if base_a else f" / {en_plain}"
            else:
                combined = base_a
            return f'{sp}a="{_escape_attr(combined)}"'
        return m.group(0)

    return ATTR_RE.sub(repl_m, zh_tag)


def format_line(zh: str, en: str, mode: str, conv: PinyinConverter) -> str:
    if not zh:
        return zh

    # Handle one or more <kiroshi .../> directives
    if "<kiroshi" in zh:
        zh_matches = list(KIROSHI_PART_RE.finditer(zh))
        if zh_matches:
            en_tags = [m.group(0) for m in KIROSHI_PART_RE.finditer(en)] if "<kiroshi" in en else []
            out: list[str] = []
            last = 0
            for idx, m in enumerate(zh_matches):
                if m.start() > last:
                    out.append(conv.convert(zh[last : m.start()]))
                en_tag = en_tags[idx] if idx < len(en_tags) else None
                en_fb = en if (not en_tags and len(zh_matches) == 1) else ""
                out.append(_transform_kiroshi_tag(m.group(0), en_tag, en_fb, mode, conv))
                last = m.end()
            if last < len(zh):
                out.append(conv.convert(zh[last:]))
            return "".join(out)

    # Handle one or more <mothertongue .../> directives
    if "<mothertongue" in zh:
        zh_matches = list(MOTHERTONGUE_PART_RE.finditer(zh))
        if zh_matches:
            en_tags = [m.group(0) for m in MOTHERTONGUE_PART_RE.finditer(en)] if "<mothertongue" in en else []
            out = []
            last = 0
            for idx, m in enumerate(zh_matches):
                if m.start() > last:
                    out.append(conv.convert(zh[last : m.start()]))
                en_tag = en_tags[idx] if idx < len(en_tags) else None
                en_fb = en if (not en_tags and len(zh_matches) == 1) else ""
                out.append(_transform_mothertongue_tag(m.group(0), en_tag, en_fb, mode, conv))
                last = m.end()
            if last < len(zh):
                out.append(conv.convert(zh[last:]))
            return "".join(out)

    # Normal dialogue line
    py = conv.convert(zh)
    return _format_plain(zh, py, en, mode, sep="\n")


def _entry_key(entry: dict) -> tuple | str | None:
    sid = entry.get("stringId")
    if sid not in (None, "", 0, "0"):
        return str(sid)
    pk = entry.get("primaryKey", "")
    sk = entry.get("secondaryKey", "")
    if pk or sk:
        return (str(pk), str(sk))
    return None


def build_mode_archive(
    mode: str,
    wkit: Path,
    work_root: Path,
    built_dir: Path,
    corpora: list[str],
    conv: PinyinConverter,
) -> tuple[Path, list[tuple[str, str]], int, int]:
    archive_stem = MODES[mode]
    # Keep staging folder name 1 char ('p') so Windows MAX_PATH is never hit
    stage_dir = work_root / "p"
    if stage_dir.exists():
        shutil.rmtree(stage_dir)
    stage_dir.mkdir(parents=True, exist_ok=True)

    ser_root = work_root / "s"
    samples: list[tuple[str, str]] = []
    files_written = 0
    lines_transformed = 0

    for corpus in corpora:
        zh_corpus = ser_root / f"zh_{corpus}"
        en_corpus = ser_root / f"en_{corpus}"

        for zh_file in sorted(zh_corpus.rglob("*.json.json")):
            zh_doc = json.loads(zh_file.read_text(encoding="utf-8"))
            root_data = (
                zh_doc.get("Data", {})
                .get("RootChunk", {})
                .get("root", {})
                .get("Data", {})
            )
            if root_data.get("$type") != "localizationPersistenceSubtitleEntries":
                continue

            rel_zh = zh_file.relative_to(zh_corpus)
            rel_en = Path(*("en-us" if p == "zh-cn" else p for p in rel_zh.parts))
            en_file = en_corpus / rel_en

            en_map: dict = {}
            if en_file.is_file():
                en_doc = json.loads(en_file.read_text(encoding="utf-8"))
                en_entries = (
                    en_doc.get("Data", {})
                    .get("RootChunk", {})
                    .get("root", {})
                    .get("Data", {})
                    .get("entries", [])
                )
                for e in en_entries:
                    k = _entry_key(e)
                    if k is not None:
                        en_map[k] = e

            zh_entries = root_data.get("entries", [])
            file_changed = False
            for entry in zh_entries:
                k = _entry_key(entry)
                en_entry = en_map.get(k, {}) if k is not None else {}
                for field in ("femaleVariant", "maleVariant"):
                    zh_val = entry.get(field)
                    if not zh_val:
                        continue
                    en_val = (
                        en_entry.get(field)
                        or en_entry.get("femaleVariant")
                        or en_entry.get("maleVariant")
                        or ""
                    )
                    new_val = format_line(zh_val, en_val, mode, conv)
                    if new_val != zh_val:
                        entry[field] = new_val
                        file_changed = True
                        lines_transformed += 1
                        if len(samples) < 3 and 6 <= len(zh_val) <= 28 and "<" not in zh_val and en_val:
                            samples.append((zh_val, new_val))

            if not file_changed:
                continue

            out_sidecar = stage_dir / rel_zh
            out_sidecar.parent.mkdir(parents=True, exist_ok=True)
            out_sidecar.write_text(
                json.dumps(zh_doc, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
            files_written += 1

    print(f"[Mode {mode}] Transformed {lines_transformed:,} lines across {files_written:,} files -> deserializing to CR2W...", flush=True)
    run_wkit(
        wkit,
        ["convert", "deserialize", str(stage_dir), "-v", "Minimal"],
        f"deserialize mode {mode}",
    )

    rebuilt_count = 0
    for sidecar in list(stage_dir.rglob("*.json.json")):
        binary = sidecar.with_name(sidecar.name.removesuffix(".json"))
        if not binary.is_file() or binary.read_bytes()[:4] != b"CR2W":
            sys.exit(f"[ERROR] Deserialization failed or corrupt CR2W: {binary}")
        sidecar.unlink()
        rebuilt_count += 1

    built_dir.mkdir(parents=True, exist_ok=True)
    raw_packed = built_dir / "p.archive"
    if raw_packed.exists():
        raw_packed.unlink()

    run_wkit(
        wkit,
        ["pack", str(stage_dir), "-o", str(built_dir), "-v", "Minimal"],
        f"pack {archive_stem}.archive ({rebuilt_count:,} files)",
    )

    if not raw_packed.is_file():
        sys.exit(f"[ERROR] Expected packed archive missing: {raw_packed}")

    out_archive = built_dir / f"{archive_stem}.archive"
    if out_archive.exists():
        out_archive.unlink()
    raw_packed.rename(out_archive)

    shutil.rmtree(stage_dir, ignore_errors=True)
    return out_archive, samples, files_written, lines_transformed


def ttf_cmap(data: bytes) -> set[int]:
    """Return Unicode codepoints supported by a TrueType/OpenType (.ttf/.otf) font."""
    if len(data) < 12 or data[:4] not in (b"\x00\x01\x00\x00", b"true", b"OTTO"):
        return set()
    num_tables = struct.unpack(">H", data[4:6])[0]
    cmap_off = None
    for i in range(num_tables):
        off = 12 + i * 16
        if off + 16 > len(data):
            break
        tag, _, toff, _ = struct.unpack(">4sIII", data[off : off + 16])
        if tag == b"cmap":
            cmap_off = toff
            break
    if cmap_off is None or cmap_off + 4 > len(data):
        return set()

    _, nsub = struct.unpack(">HH", data[cmap_off : cmap_off + 4])
    chars: set[int] = set()
    for i in range(nsub):
        rec_off = cmap_off + 4 + i * 8
        if rec_off + 8 > len(data):
            break
        _, _, sub_off = struct.unpack(">HHI", data[rec_off : rec_off + 8])
        pos = cmap_off + sub_off
        if pos + 2 > len(data):
            continue
        fmt = struct.unpack(">H", data[pos : pos + 2])[0]
        if fmt == 4 and pos + 14 <= len(data):
            seg_count = struct.unpack(">H", data[pos + 6 : pos + 8])[0] // 2
            end_off = pos + 14
            start_off = pos + 16 + 2 * seg_count
            if start_off + 2 * seg_count > len(data):
                continue
            ends = struct.unpack(f"> {seg_count}H".replace(" ", ""), data[end_off : end_off + 2 * seg_count])
            starts = struct.unpack(f"> {seg_count}H".replace(" ", ""), data[start_off : start_off + 2 * seg_count])
            for s, e in zip(starts, ends):
                if s <= e < 0xFFFF:
                    chars.update(range(s, e + 1))
        elif fmt == 12 and pos + 16 <= len(data):
            ngroups = struct.unpack(">I", data[pos + 12 : pos + 16])[0]
            for g in range(ngroups):
                goff = pos + 16 + g * 12
                if goff + 12 > len(data):
                    break
                s, e, _ = struct.unpack(">III", data[goff : goff + 12])
                chars.update(range(s, min(e + 1, 0x30000)))
    return chars


def find_font(cli_arg: str | None) -> Path:
    if cli_arg:
        p = Path(cli_arg).expanduser().resolve()
        if not p.is_file():
            sys.exit(f"[ERROR] Font file not found: {p}")
        if p.suffix.lower() == ".ttc":
            sys.exit("[ERROR] .ttc font collections are not supported by WolvenKit. Pass a standalone .ttf font (e.g. Dengb.ttf or NotoSansSC-Bold.ttf).")
        return p
    for cand in COMMON_FONTS:
        if cand.is_file():
            return cand.resolve()
    sys.exit(
        f"[ERROR] Could not auto-detect a CJK + Pinyin tone-mark .ttf font (tried {', '.join(str(f) for f in COMMON_FONTS)}).\n"
        "Pass a .ttf font with --font <path> (e.g. NotoSansSC-Bold.ttf), or use --tones numbers --no-font."
    )


def build_font_archive(
    wkit: Path,
    game_dir: Path,
    work_root: Path,
    built_dir: Path,
    font_path: Path,
) -> Path:
    """Replace Cyberpunk's Simplified Chinese subtitle font (arudjingxiheig30_db.fnt)
    with a .ttf font containing all 25 Pinyin tone-mark vowels + full Hanzi."""
    engine_arc = game_dir / "archive" / "pc" / "content" / "basegame_1_engine.archive"
    if not engine_arc.is_file():
        sys.exit(f"[ERROR] Missing {engine_arc} (needed to build tone-mark font patch).")

    cmap = ttf_cmap(font_path.read_bytes())
    if cmap:
        missing = [c for c in PINYIN_TONE_VOWELS if ord(c) not in cmap]
        if missing:
            print(f"[WARN] Font {font_path.name} is missing Pinyin tone glyphs: {''.join(missing)}", flush=True)
        else:
            print(f"[OK] Verified {font_path.name} covers all 25 Pinyin tone vowels", flush=True)
    else:
        print(f"[WARN] Could not parse cmap for {font_path.name}; continuing anyway.", flush=True)

    stage = work_root / "f"
    if stage.exists():
        shutil.rmtree(stage)
    orig_dir = stage / "o"
    raw_dir = stage / "r"
    pack_dir = stage / "p"
    out_dir = stage / "out"
    for d in (orig_dir, raw_dir, pack_dir, out_dir):
        d.mkdir(parents=True, exist_ok=True)

    run_wkit(
        wkit,
        ["unbundle", str(engine_arc), "-o", str(orig_dir), "-w", f"*{TARGET_FNT_NAME}", "-v", "Minimal"],
        f"unbundle {TARGET_FNT_NAME}",
    )
    orig_matches = list(orig_dir.rglob(TARGET_FNT_NAME))
    if not orig_matches:
        sys.exit(f"[ERROR] Could not find {TARGET_FNT_NAME} inside {engine_arc}")

    rel_fnt_dir = pack_dir / TARGET_FNT_REL_DIR
    rel_fnt_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(orig_matches[0], rel_fnt_dir / TARGET_FNT_NAME)

    raw_ttf = raw_dir / f"{Path(TARGET_FNT_NAME).stem}.ttf"
    shutil.copy2(font_path, raw_ttf)

    run_wkit(
        wkit,
        ["import", str(raw_ttf), "-o", str(rel_fnt_dir), "-k"],
        f"import {font_path.name} -> {TARGET_FNT_NAME}",
    )
    run_wkit(
        wkit,
        ["pack", str(pack_dir), "-o", str(out_dir), "-v", "Minimal"],
        f"pack {FONT_ARCHIVE_STEM}.archive",
    )

    packed = next(out_dir.glob("*.archive"), None)
    if packed is None:
        sys.exit(f"[ERROR] Expected packed font archive missing in {out_dir}")

    built_dir.mkdir(parents=True, exist_ok=True)
    out_archive = built_dir / f"{FONT_ARCHIVE_STEM}.archive"
    if out_archive.exists():
        out_archive.unlink()
    shutil.move(str(packed), str(out_archive))
    shutil.rmtree(stage, ignore_errors=True)
    return out_archive


def activate_mode(choice: str, game_dir: Path, built_dir: Path, install_font: bool = True) -> bool:
    mod_dir = game_dir / "archive" / "pc" / "mod"
    mod_dir.mkdir(parents=True, exist_ok=True)

    try:
        for stem in MODES.values():
            existing = mod_dir / f"{stem}.archive"
            if existing.exists():
                existing.unlink()

        font_mod_dst = mod_dir / f"{FONT_ARCHIVE_STEM}.archive"
        if choice == "off":
            if font_mod_dst.exists():
                font_mod_dst.unlink()
            print(f"[OK] Removed all Pinyin subtitle + font mods from {mod_dir}")
            return True

        src = built_dir / f"{MODES[choice]}.archive"
        if not src.is_file():
            sys.exit(f"[ERROR] {src} not found. Run without --use first to build all 3 archives.")

        dst = mod_dir / src.name
        shutil.copy2(src, dst)
        print(f"[ACTIVE] Installed {MODE_LABELS[choice]} -> {dst}")

        font_src = built_dir / f"{FONT_ARCHIVE_STEM}.archive"
        if install_font and font_src.is_file():
            # Linux does not lock files in use: replace instead of overwriting in place
            font_mod_dst.unlink(missing_ok=True)
            shutil.copy2(font_src, font_mod_dst)
            print(f"[ACTIVE] Installed tone-mark font patch -> {font_mod_dst}")
        elif not install_font and font_mod_dst.exists():
            font_mod_dst.unlink()
            print(f"[OK] Removed tone-mark font patch ({font_mod_dst.name})")
        return True
    except PermissionError as exc:
        print(f"[LOCKED] Cyberpunk 2077 is currently running and locking {mod_dir} ({exc}).")
        print(f"         All rebuilt archives are saved in {built_dir}.")
        print(f"         Close Cyberpunk 2077, then run: {RUN_CMD} --use {choice}")
        return False


def main() -> None:
    ap = argparse.ArgumentParser(description="Build & switch Cyberpunk 2077 Mandarin Pinyin subtitle mods.")
    ap.add_argument("--game", help="Path to Cyberpunk 2077 install directory")
    ap.add_argument("--wkit", help="Path to WolvenKit.CLI.exe / WolvenKit.CLI.dll on Linux (or folder containing it)")
    ap.add_argument(
        "--tones",
        choices=("marks", "numbers"),
        default="marks",
        help="Tone display: 'marks' (nǐ hǎo, default with font patch) or 'numbers' (ni3 hao3, ASCII-safe)",
    )
    ap.add_argument(
        "--font",
        help="Path to a .ttf font with CJK + Pinyin tone marks (defaults to Dengb.ttf / Deng.ttf on Windows, Noto Sans SC Bold on SteamOS)",
    )
    ap.add_argument(
        "--no-font",
        action="store_true",
        help="Skip building/installing the tone-mark font patch (useful with --tones numbers)",
    )
    ap.add_argument(
        "--use",
        choices=("1", "2", "3", "off"),
        default=None,
        help="Activate mode 1 (Pinyin+EN), 2 (Hanzi+Pinyin+EN), 3 (Hanzi+Pinyin), or 'off'",
    )
    ap.add_argument("--rebuild", action="store_true", help="Force rebuild of all .archive packs")
    ap.add_argument("--clean", action="store_true", help="Re-extract & re-serialize game archives from scratch")
    args = ap.parse_args()

    script_dir = SCRIPT_DIR
    work_root = script_dir / "w"
    built_dir = script_dir / "built_archives"
    game_dir = find_game_dir(args.game)

    need_font = (args.tones == "marks") and not args.no_font
    all_subs_built = all((built_dir / f"{stem}.archive").is_file() for stem in MODES.values())
    font_built = (built_dir / f"{FONT_ARCHIVE_STEM}.archive").is_file()

    if args.use and not args.rebuild and not args.clean and not args.font:
        if args.use == "off" or (all_subs_built and (not need_font or font_built)):
            activate_mode(args.use, game_dir, built_dir, install_font=need_font)
            return

    wkit = find_wolvenkit(args.wkit, script_dir)
    print(f"[INFO] Game:      {game_dir}")
    print(f"[INFO] WolvenKit: {wkit}")
    print(f"[INFO] Tones:     {args.tones}")

    if need_font and (args.rebuild or args.clean or args.font or not font_built):
        font_path = find_font(args.font)
        print(f"[INFO] Font:      {font_path}")
        font_arc = build_font_archive(wkit, game_dir, work_root, built_dir, font_path)
        size_mb = font_arc.stat().st_size / (1024 * 1024)
        print(f"[DONE] {font_arc.name} ({size_mb:.1f} MB)", flush=True)

    corpora = prepare_serialized_corpus(wkit, game_dir, work_root, clean=args.clean)
    conv = PinyinConverter(args.tones)

    for mode in ("1", "2", "3"):
        out_archive, samples, fcount, lcount = build_mode_archive(
            mode, wkit, work_root, built_dir, corpora, conv
        )
        size_mb = out_archive.stat().st_size / (1024 * 1024)
        print(f"[DONE] {out_archive.name} ({size_mb:.1f} MB | {fcount:,} files | {lcount:,} lines)", flush=True)
        if samples:
            orig, rendered = samples[0]
            print("       Sample: " + orig + "  ==>\n       " + rendered.replace("\n", "\n       "), flush=True)

    activate_mode(args.use or "1", game_dir, built_dir, install_font=need_font)
    print(f"\nAll 3 modes are ready in {built_dir}! Switch anytime with:")
    print(f"  {RUN_CMD} --use 1    # Pinyin + English")
    print(f"  {RUN_CMD} --use 2    # Hanzi + Pinyin + English")
    print(f"  {RUN_CMD} --use 3    # Hanzi + Pinyin")
    print(f"  {RUN_CMD} --use off  # Back to vanilla")


if __name__ == "__main__":
    main()
