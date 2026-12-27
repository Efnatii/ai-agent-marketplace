"""Install a deterministic local response fixture for a single black-box test.
No provider request. The ID ensures parity with the direct Terra selection tests."""
from pathlib import Path
import sys,runpy,local_host
directory=Path(__file__).resolve().parent
local_host.MODEL='gpt-6.1-terra'
entry=Path(sys.argv[1]).resolve(strict=True)
allowed={'real_routes133','child133','auto130','cli_lifecycle130','first_install131','known_packages130',
         'formats131','new_packages130','expanded133','scope133'}
if not __debug__ or entry.parent!=directory or entry.stem not in allowed or entry.suffix!='.py':
    raise ValueError('Expected one of the included acceptance tests')
sys.argv=sys.argv[1:]
runpy.run_path(str(entry),run_name='__main__')
