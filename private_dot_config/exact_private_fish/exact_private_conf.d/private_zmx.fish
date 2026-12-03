status is-interactive; or return

if type -q zmx
    abbr --add --description=zmx mx zmx
    if test -n "$ZMX_SESSION"
        abbr --add --description='Detach from the zmx session' detach zmx detach
    end
end
