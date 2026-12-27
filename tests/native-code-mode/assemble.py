"""Assemble a verified, standalone Native distribution from a marketplace checkout."""
from pathlib import Path, PurePosixPath
from hashlib import sha256
import argparse
import json
import re

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
KIT = HERE / "kit"
SHARED = frozenset({
    "installation-1.0.11.json",
    "evidence/runtime-112-installed.json",
    "verification/compare_live.py", "verification/compare_release_111.py",
    "verification/check_api7.mjs", "verification/resolve_api7.mjs",
    "evidence/live-pairs-110.json", "evidence/live-pairs-111.json",
    "evidence/summary-live-pairs-111.json", "evidence/sdk-direct-111.json",
})
MANIFEST = "d4cee567228314884d987ce5bcbf4d60652105a8f55d6ed06eb694894a13bb1e"


def checked(base, name, digest, restore_links=False):
    path = (base / name).resolve(strict=True)
    if not path.is_relative_to(base) or not path.is_file():
        raise ValueError(name)
    data = path.read_bytes()
    if restore_links:
        prefix = b"../" if name.startswith("docs/") else b""
        data = data.replace(b"](" + prefix + b"../../../plugins/", b"](" + prefix + b"plugins/")
        if name.startswith("docs/"):
            for record in SHARED:
                if record.startswith("evidence/"):
                    ref = record.encode("ascii") + b")"
                    data = data.replace(b"](../../" + ref, b"](../" + ref)
    if sha256(data).hexdigest() != digest:
        raise ValueError("Файл не совпадает с описью — " + name)
    return data


def collect():
    index = checked(KIT, "SHA256SUMS.txt", MANIFEST)
    files = {"SHA256SUMS.txt": index}
    seen = {"sha256sums.txt"}
    for line in index.decode("utf-8").splitlines():
        digest, name = line.split("  ", 1)
        p = PurePosixPath(name)
        if (not re.fullmatch("[a-f0-9]{64}", digest) or not p.parts or p.is_absolute()
                or ".." in p.parts or p.as_posix() != name or "\\" in name or ":" in name
                or name.casefold() in seen):
            raise ValueError("Некорректная запись в описи")
        seen.add(name.casefold())
        if name == ".agents/plugins/marketplace.json":
            data = checked(KIT, "local-catalog.json", digest)
        elif name in SHARED:
            data = checked(HERE, name, digest)
        elif name.startswith("plugins/native-code-mode/"):
            data = checked(REPO, name, digest)
        else:
            data = checked(KIT, name, digest, name.endswith(".md"))
        files[name] = data
    if not SHARED.issubset(files):
        raise ValueError("В описи отсутствуют материалы сравнения версий")
    return files


def main():
    parser = argparse.ArgumentParser(description="Проверить и собрать Native для Windows x64.")
    parser.add_argument("destination", type=Path, help="Новая папка вне репозитория")
    target = parser.parse_args().destination.resolve()
    if target.is_relative_to(REPO):
        parser.error("Выберите новую папку вне рабочей копии маркетплейса")
    files = collect()
    version = json.loads(files["plugins/native-code-mode/plugin.json"])["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+(?:-rc\.\d+)?", version):
        raise ValueError("Неверная версия в манифесте Native")
    if json.loads(files["plugins/native-code-mode/.codex-plugin/plugin.json"])["version"] != version:
        raise ValueError("Разные версии в манифестах Native")
    target.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        out = target / name
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as fp:
            fp.write(data)
        if out.read_bytes() != data:
            raise OSError("Ошибка записи — " + name)
    print(f"Native {version}. Проверено файлов", len(files))
    print(target)


if __name__ == "__main__":
    main()
