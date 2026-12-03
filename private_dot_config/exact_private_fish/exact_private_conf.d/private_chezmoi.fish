status is-interactive; or return

if type -q chezmoi
    abbr -a --description=chezmoi cm chezmoi
    abbr -a --description='Re-add, stage, and commit all chezmoi changes' cmca "chezmoi re-add . && chezmoi git add . && chezmoi git commit -- -a -m 'update'"
end
