#!/bin/bash
# Staro ime. Jedina prava skripta je ocisti_i_pokreni.sh
if [ -z "${BASH_VERSION:-}" ]; then
    exec /bin/bash "$0" "$@"
fi
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec /bin/bash "$HERE/ocisti_i_pokreni.sh" "$@"
