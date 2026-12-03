status is-interactive; or return

if type -q jj
    abbr --add --description='Move the nearest bookmark up to @-' tug --command jj 'bookmark move --from "heads(::@- & bookmarks())" --to @-'
end
