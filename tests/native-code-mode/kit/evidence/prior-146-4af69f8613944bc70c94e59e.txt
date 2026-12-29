"""Reuse the established event checks, with the actual version and fresh profile."""
from harness129 import Audit as Previous,check,root,load,digest,install,MODEL,pack,make
from pathlib import Path
import re
class Audit(Previous):
    def __init__(self,label,name):
        check(__debug__ and re.fullmatch(r'pilot[0-9]+|(?:stable|accept|ready|ship|clean|field|remote|local)146',label) and re.fullmatch('[a-z0-9-]+',name),'Use a separate marketplace test home')
        self.folder=root/'work'/('mp-'+label)
        self.work=self.folder/'Задания'
        self.home=self.folder/'codex'
        self.packs=self.home/'packages/native'
        version=load(root/'plugins/native-code-mode/plugin.json')['version']
        check(re.fullmatch(r'1\.0\.46(?:-rc\.\d+)?',version),'Use a verified 1.0.46 build')
        self.installed=self.home/'plugins/cache/efnatii-ai-agent-marketplace/native-code-mode'/version
        for p in (self.home,self.work,self.packs,self.installed):
            check(p.resolve(strict=True)==p and p.is_relative_to(root/'work'),'Test home must be local and unlinked')
        check(not(self.home/'auth.json').exists(),'No credentials in the test home')
        self.cli=install.prepare.resolve_tools()/'codex.exe'
        self.config=self.home/'config.toml'
        self.before=digest(self.config)
        self.attempt=self.folder/name
        self.attempt.mkdir()
        self.trace=self.attempt/'progress.json'
        self.log=dict(version=version,inventory=digest(root/'inventory.json'),cli=digest(self.cli),
                      harness=digest(__file__),fixture=digest(root/'tests/local_host.py'),inference=False,
                      endpoint='loopback',speed='standard',model=MODEL,connections=[],rows=[],calls=0,shell=0)
        self.validate()
