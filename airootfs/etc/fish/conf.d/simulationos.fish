# SimulationOS - fish, the default shell.
#
# For every user (root included). Your own settings go in
# ~/.config/fish/config.fish, which runs after this file and wins; to turn
# a part of this off, erase it there (functions -e mkcd, abbr -e top, ...).

set -gx EDITOR nvim
set -gx VISUAL nvim
fish_add_path -g --path $HOME/.local/bin
test -d $HOME/go/bin; and fish_add_path -g --path --append $HOME/go/bin

status is-interactive; or return

set -g fish_greeting

# ---------------------------------------------------------------- fast start
# Each tool's shell integration is generated once and cached, and only
# regenerated when the tool itself is updated: running five "init" commands
# for every new terminal is what makes shells feel slow.
function __simos_init --description 'source a cached "tool init" script'
    set -l bin (command -s $argv[1]); or return
    set -l dir (set -q XDG_CACHE_HOME; and echo $XDG_CACHE_HOME; or echo $HOME/.cache)/fish-init
    set -l file $dir/$argv[1].fish
    if not test -s $file; or test $bin -nt $file
        command mkdir -p $dir
        $argv[2..] >$file 2>/dev/null; or begin
            command rm -f $file
            return
        end
    end
    source $file
end
__simos_init starship starship init fish --print-full-init   # prompt (~/.config/starship.toml)
__simos_init zoxide zoxide init fish                           # z DIR: jump to a frequent directory
__simos_init fzf fzf --fish                                    # Ctrl+T files, Alt+C directories
__simos_init atuin atuin init fish --disable-up-arrow          # Ctrl+R: full history search
__simos_init direnv direnv hook fish                           # per-project .envrc
__simos_init mise mise activate fish                           # per-project tool versions
functions -e __simos_init

# ------------------------------------------------------------------- colours
# The SimulationOS palette (kitty, Waybar, wofi share it).
set -g fish_color_normal d7e3f4
set -g fish_color_command 7fdcff --bold
set -g fish_color_keyword cba6f7
set -g fish_color_param d7e3f4
set -g fish_color_option b4befe
set -g fish_color_quote a6e3c1
set -g fish_color_redirection fab387
set -g fish_color_end fab387
set -g fish_color_operator fab387
set -g fish_color_escape f5a3ba
set -g fish_color_error f38ba8
set -g fish_color_comment 5d708c --italics
set -g fish_color_autosuggestion 5d708c
set -g fish_color_valid_path --underline
set -g fish_color_selection --background=253450
set -g fish_color_search_match --background=253450
set -g fish_pager_color_prefix 7fdcff --bold
set -g fish_pager_color_completion d7e3f4
set -g fish_pager_color_description 5d708c
set -g fish_pager_color_progress 0d1626 --background=7fdcff
set -g fish_pager_color_selected_background --background=253450

set -gx BAT_THEME ansi
set -gx MANPAGER "sh -c 'col -bx | bat -l man -p'"
set -gx MANROFFOPT -c
set -gx FZF_DEFAULT_OPTS '--height 60% --layout reverse --border rounded --color=fg:#d7e3f4,bg+:#253450,hl:#7fdcff,hl+:#7fdcff,pointer:#fab387,marker:#a6e3c1,prompt:#fab387,border:#5d708c,info:#5d708c'
set -gx FZF_DEFAULT_COMMAND 'fd --type f --hidden --exclude .git'
set -gx FZF_CTRL_T_COMMAND $FZF_DEFAULT_COMMAND
set -gx FZF_ALT_C_COMMAND 'fd --type d --hidden --exclude .git'
set -gx FZF_CTRL_T_OPTS "--preview 'bat --color=always --line-range :200 {}'"
set -gx FZF_ALT_C_OPTS "--preview 'eza -T -L 2 --color=always {}'"

# ------------------------------------------------------------------- listing
alias ls 'eza --color=always --group-directories-first --icons=auto'
alias l 'eza --color=always --group-directories-first --icons=auto'
alias la 'eza -al --color=always --group-directories-first --icons=auto'
alias ll 'eza -l --color=always --group-directories-first --icons=auto'
alias lt 'eza -aT --color=always --group-directories-first --icons=auto'

# ------------------------------------------------------------------- general
alias grep 'grep --colour=auto'
alias diff 'diff --color=auto'
alias ip 'ip -color=auto'
alias df 'df -h'
alias du 'du -h'
alias free 'free -m'
alias mkdir 'mkdir -pv'
alias c clear
alias n nvim
alias fs fastfetch
alias reload 'exec fish'
alias now 'date "+%Y-%m-%d %H:%M:%S"'
alias ports 'ss -tulpn'
alias .. 'cd ..'
alias ... 'cd ../..'
alias .... 'cd ../../..'
abbr -a -- - 'cd -'

# Ask before overwriting, or before deleting more than three files.
alias cp 'cp -i'
alias mv 'mv -i'
alias ln 'ln -i'
alias rm 'rm -I'

# !! = last command, !$ = last argument
function __simos_last_cmd; echo $history[1]; end
abbr -a !! --position anywhere --function __simos_last_cmd
function __simos_last_arg
    set -l t (string split -n ' ' -- $history[1])
    echo $t[-1]
end
abbr -a '!$' --position anywhere --function __simos_last_arg

# ----------------------------------------------- abbreviations (expand as you type)
# packages
abbr -a in 'sudo pacman -S'
abbr -a re 'sudo pacman -Rs'
abbr -a up simos-update
abbr -a search 'pacman -Ss'
abbr -a belong 'pacman -Qo'
abbr -a orphans 'pacman -Qtd'
abbr -a paclog 'tail -n 50 /var/log/pacman.log'
# systemd and logs
abbr -a sc 'sudo systemctl'
abbr -a scs 'systemctl status'
abbr -a scr 'sudo systemctl restart'
abbr -a scu 'systemctl --user'
abbr -a failed 'systemctl --failed'
abbr -a jc 'journalctl -xeu'
abbr -a jf 'journalctl -f'
abbr -a errors 'journalctl -p 3 -xb'
# git
abbr -a gs 'git status'
abbr -a ga 'git add'
abbr -a gc 'git commit -m'
abbr -a gco 'git checkout'
abbr -a gsw 'git switch'
abbr -a gb 'git branch'
abbr -a gd 'git diff'
abbr -a gds 'git diff --staged'
abbr -a gl 'git log --oneline --graph --decorate -20'
abbr -a gp 'git push'
abbr -a gpl 'git pull --rebase'
abbr -a lg lazygit
# containers
abbr -a dc 'docker compose'
abbr -a ld lazydocker
# system
abbr -a top btop
abbr -a disks duf
abbr -a big 'dust -n 20'
abbr -a y yazi

# ----------------------------------------------------------------- functions
function paths --description 'show PATH, one entry per line'
    printf '%s\n' $PATH
end

function mkcd --description 'make a directory and enter it'
    command mkdir -p -- $argv[1]; and cd -- $argv[1]
end

function bak --description 'timestamped copy of a file'
    for f in $argv
        command cp -a -- $f $f.bak-(date +%Y%m%d-%H%M%S)
    end
end

function psg --description 'find a process'
    ps aux | grep -v grep | grep -i -- $argv
end

function fe --description 'fuzzy-find a file and edit it'
    set -l f (fzf --query "$argv" --preview 'bat --color=always {}')
    and $EDITOR $f
end

function rgf --description 'search file contents, pick a match, open it'
    set -l hit (rg --line-number --no-heading --smart-case -- "$argv" | fzf)
    and set -l p (string split -m2 : -- $hit)
    and $EDITOR +$p[2] $p[1]
end

function pkgs --description 'browse and install packages'
    set -l p (pacman -Slq | fzf --multi --preview 'pacman -Si {}')
    and sudo pacman -S $p
end

function serve --description 'serve this directory on localhost'
    set -q argv[1]; or set argv 8000
    python -m http.server --bind 127.0.0.1 $argv[1]
end

function extract --description 'extract almost anything'
    for f in $argv
        if not test -f $f
            echo "extract: $f is not a file" >&2
            return 1
        end
        switch $f
            case '*.tar.bz2' '*.tbz2' '*.tar.gz' '*.tgz' '*.tar.xz' '*.txz' '*.tar.zst' '*.tar'
                tar xf $f
            case '*.bz2'
                bunzip2 $f
            case '*.gz'
                gunzip $f
            case '*.zst'
                unzstd $f
            case '*.zip'
                unzip $f
            case '*.7z' '*.rar'
                7z x $f
            case '*'
                echo "extract: unsupported archive $f" >&2
                return 1
        end
    end
end

# ------------------------------------------------- a short summary, once per session
if not set -q SIMOS_FETCH_SHOWN; and isatty stdout; and test (tput cols 2>/dev/null; or echo 0) -ge 70
    set -gx SIMOS_FETCH_SHOWN 1
    command -q fastfetch; and fastfetch
end
