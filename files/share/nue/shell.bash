case $- in *i*)
    PS1='nue% '
    # f7 types a few random words at the prompt
    nue_words() {
        local list=/usr/local/share/nue/words.txt i words=
        [ -n "${nue_word_list+x}" ] || { [ -r "$list" ] && mapfile -t nue_word_list < "$list"; }
        [ "${#nue_word_list[@]}" -gt 0 ] || return 0
        for i in 1 2 3 4 5 6; do words+="${nue_word_list[RANDOM % ${#nue_word_list[@]}]} "; done
        READLINE_LINE="${READLINE_LINE:0:READLINE_POINT}$words${READLINE_LINE:READLINE_POINT}"
        READLINE_POINT=$((READLINE_POINT + ${#words}))
    }
    bind -x '"\e[18~": nue_words' 2>/dev/null
    # the reference types fastfetch. nue's own fetch answers to that name unless the real one is installed
    alias fastfetch=fetch
    ;;
esac
