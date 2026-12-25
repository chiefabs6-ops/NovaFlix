import sys

import xbmc

# Before the slow imports: Kodi tells a script that it is being stopped only through a Monitor that is there by then,
# and its screen stands still until the script has ended (DEC-068).
STOPPED = xbmc.Monitor()

from resources.lib import router  # noqa: E402

if __name__ == "__main__":
    router.dispatch(sys.argv, STOPPED)
