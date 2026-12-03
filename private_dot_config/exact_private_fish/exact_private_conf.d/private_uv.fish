status is-interactive; or return

if type -q uv
    abbr --add --description='nvim in the uv project environment' uvim uv run nvim
    abbr --add --description='uv run' uvr uv run
end
