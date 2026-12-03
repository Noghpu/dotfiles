if type -q fzf
    set -gx FZF_DEFAULT_OPTS \
        '--color=bg+:#313244,bg:#1e1e2e,spinner:#f5e0dc,hl:#f38ba8' \
        '--color=fg:#cdd6f4,header:#f38ba8,info:#cba6f7,pointer:#f5e0dc' \
        '--color=marker:#b4befe,fg+:#cdd6f4,prompt:#cba6f7,hl+:#f38ba8' \
        '--color=selected-bg:#45475a,border:#6c7086,label:#cdd6f4'

    status is-interactive; or return

    # Regenerate when the fzf binary is newer than the cache, so upgrades
    # pick up the matching key-binding script.
    set -l cache $__fish_cache_dir/fzf_init.fish
    if not test -r $cache; or test (path mtime (command -s fzf)) -gt (path mtime $cache)
        fzf --fish >$cache
    end
    source $cache
end
