# Maintenance recipes for this chezmoi source directory.
#
# These operate on the repository, not on the home directory, so `justfile` and
# `bump.py` are listed in .chezmoiignore and never land in $HOME. The logic
# lives in bump.py; this recipe only gives it a shorter name.

default:
    @just --list

#   just bump --dry-run                  what every pin would do, changing nothing
#   just bump                            every pin, newest stable release
#   just bump kanata --allow-unstable    newest prerelease or tag instead
#   just bump zmx --version 0.8.0        an exact version
# Update pins: every pin by default, or name some. See ./bump.py --help.
bump *args:
    @./bump.py {{args}}
