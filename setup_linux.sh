#!/usr/bin/env bash
# Nome antigo, mantido por compatibilidade. O instalador e o instalar-tcc.sh.
exec bash "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/instalar-tcc.sh" "$@"
