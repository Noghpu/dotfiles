status is-interactive; or return

if type -q zoxide
    # Regenerate when the zoxide binary is newer than the cache.
    set -l cache $__fish_cache_dir/zoxide_init.fish
    if not test -r $cache; or test (path mtime (command -s zoxide)) -gt (path mtime $cache)
        zoxide init fish >$cache
    end
    source $cache
end
