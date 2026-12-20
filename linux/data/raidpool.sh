#!/bin/sh
# RAIDPool für Linux starten
export PYTHONPATH=/usr/lib/raidpool${PYTHONPATH:+:$PYTHONPATH}
exec python3 -m raidpool_linux "$@"
