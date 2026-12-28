"""Generate two pinned Highlight.js grammars from Native's installed, locked dependency, offline."""
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/native-code-mode"
INDEX = {
    "julia": "1192ca8b6736617102704a047dc5986fad33118fc9334c08a9a147ac8d1ec43a",
    "matlab": "acf783cdc473a6626ea4883417f09cf10ce77270d9e69f7f74ed878751a288d9",
}


def generate(dep, root=PLUGIN):
    """No JavaScript runs during extraction. No access to user projects."""
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    pkg = Path(dep) / "node/node_modules/highlight.js"
    engine, = (root / "native-releases").iterdir()
    lock = json.loads((root / "packages/native/analysis/package-lock.json.lock").read_bytes())
    expected = lock["packages"]["node_modules/highlight.js"]
    assert expected["version"] == json.loads((pkg / "package.json").read_bytes())["version"] == "11.13.0"
    assert expected["integrity"].startswith("sha512-")
    assert (pkg / "LICENSE").read_bytes() == (engine / "highlight-license.txt").read_bytes()
    output = [
        "/*! Highlight.js 11.13.0 language definitions. BSD-3-Clause, see highlight-license.txt. */",
        ";(function(hljs){",
    ]
    for name, sig in INDEX.items():
        data = (pkg / f"lib/languages/{name}.js").read_bytes()
        assert hashlib.sha256(data).hexdigest() == sig
        grammar, ending = data.decode("utf-8").rsplit("module.exports =", 1)
        assert ending.strip() == name + ";"
        grammar = "\n".join(line.rstrip() for line in grammar.splitlines() if not line.lstrip().startswith("//"))
        assert not re.search(r"</script|\b(?:import|require|eval|fetch|Function)\s*\(", grammar, re.I)
        output += [grammar.strip(), f"hljs.registerLanguage('{name}', {name});"]
    output.append(r"""hljs.registerLanguage('octave', core => {
  const def = matlab(core);
  def.name = 'Octave';
  def.keywords.keyword += ' endif endwhile endswitch endfor endfunction end_try_catch end_unwind_protect unwind_protect unwind_protect_cleanup until do';
  def.contains.unshift(core.COMMENT('^\\s*#\\{\\s*$', '^\\s*#\\}\\s*$'), core.COMMENT('#', '$'));
  return def;
});
})(hljs);""")
    return engine / "highlight-scientific.js", ("\n".join(output) + "\n").encode("utf-8")


if __name__ == "__main__":
    target, product = generate(Path(sys.argv[1]).resolve(strict=True))
    if sys.argv[2:] == ["--build"]:
        assert target.resolve() == target and target.is_relative_to(PLUGIN)
        with target.open("xb") as dest:
            dest.write(product)
    assert target.read_bytes() == product
    print(target.name, len(product), hashlib.sha256(product).hexdigest())
