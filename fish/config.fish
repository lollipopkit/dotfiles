# Homebrew 未把自己写进 PATH 时(新机器首次装完),按已知安装位置探测并加载
if test -x /opt/homebrew/bin/brew
    eval (/opt/homebrew/bin/brew shellenv)
else if test -x /usr/local/bin/brew
    eval (/usr/local/bin/brew shellenv)
else if test -x /home/linuxbrew/.linuxbrew/bin/brew
    eval (/home/linuxbrew/.linuxbrew/bin/brew shellenv)
end

if test (uname) = Darwin
    fish_add_path /Applications/Xcode.app/Contents/Developer/usr/bin
end
fish_add_path ~/.local/bin
fish_add_path ~/go/bin
fish_add_path /usr/local/go/bin
fish_add_path ~/env/flutter/bin
fish_add_path ~/.bun/bin
fish_add_path ~/.cargo/bin
fish_add_path ~/.pub-cache/bin

set -x SHELL (status fish-path)
set -x TZ Asia/Singapore
set -x LC_ALL en_US.UTF-8
set -x EDITOR vim
#set -x DOCKER_HOST unix:///run/user/1000/docker.sock
# PIMM_API_KEY: read from 1Password by the functions that use it (claude, pi), not at every shell's
# start, which would ask 1Password to authorize each new terminal.
set -x PIMM_BASE_URL "https://cpa.lolli.tech/v1"

# 无显示器 / 无头环境下,让需要打开浏览器的工具改为直接打印链接
set -l headless 0
if test (uname) = Linux
    if not set -q DISPLAY; and not set -q WAYLAND_DISPLAY
        set headless 1
    end
else if set -q SSH_CONNECTION
    set headless 1
end
if test $headless = 1
    set -x BROWSER echo
end
set -x FIC $HOME/.config/fish/config.fish
set -x FIH $HOME/.local/share/fish/fish_history
set -gx NVM_DIR $HOME/.nvm
set -gx BUN_INSTALL "$HOME/.bun"
# macOS TCC blocks terminals from reading 1Password's group container, so `op` can't detect the app integration
set -gx OP_BIOMETRIC_UNLOCK_ENABLED true
# SSH keys live in 1Password; launchd's ssh-agent may win the race at login
set -gx SSH_AUTH_SOCK "$HOME/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"
# rclone.conf is encrypted; its password is in 1Password
set -gx RCLONE_PASSWORD_COMMAND "op read --no-newline op://Dev/rclone-config/password"
if test -f ~/.config/op/plugins.sh
    source ~/.config/op/plugins.sh
end

set -g fish_greeting
set -g sponge_successful_exit_codes 0 130 255
set -g sponge_purge_only_on_exit true
set -g hydro_symbol_prompt '>'
set -g hydro_symbol_git_dirty '!'

alias dps 'docker ps -a --format "table {{printf \"%-15.15s %-15.15s %-30.30s %-15.15s\" .ID .Names .Image .Status}}"'
alias dcp 'docker compose'
alias ulog 'journalctl --user -u'
alias uctl 'systemctl --user'
alias dp 'dart pub'
alias drbb 'dart run build_runner build --delete-conflicting-outputs'
alias scpr 'rsync -P --rsh=ssh'
alias fl_build 'dart run fl_build'

if not command -q npm
    nvm use lts >/dev/null
end

function ccpxy -d "Claude Code with Profile-based models"
    # By default, pass all args through to claude
    set -l profile ""
    set -l claude_args $argv

    # If the first arg is not an option, treat it as the profile
    if test (count $argv) -ge 1
        if not string match -qr '^-{1,2}' -- $argv[1]
            set profile $argv[1]
            set claude_args $argv[2..-1]
        end
    end

    set -l use_pimm 1
    set -l model ""

    switch "$profile"
        case "muse"
            set model 'muse-ember-1.1'
        case "ds"
            set model 'deepseek-v4.1-flash'
        case "dsf"
            set model 'deepseek-v4.1-flash-fast'
        case "glmf"
            set model 'glm-5.3-flash'
        case "glm"
            set model 'glm-5.3'
        case "luna"
            set model 'gpt-6-luna'
        case "cyber"
            set use_pimm 0
            set -l rp_key (op read --no-newline op://Dev/orca-cyber-api/credential)
            or begin
                echo "No 1Password item Dev/orca-cyber-api"
                return 1
            end
            set -fx ANTHROPIC_BASE_URL 'https://api.orcarouter.ai/'
            set -fx ANTHROPIC_AUTH_TOKEN $rp_key
            set model 'orca/orcacyber-glm-5.3-flash'
        case "c"
            # pass
        case "*"
            echo "Unknown profile: $profile"
            return 1
    end

    if test $use_pimm -eq 1
        # Anthropic SDK 会自行追加 /v1/messages,base URL 不能带 /v1
        set -fx ANTHROPIC_BASE_URL (string replace -r '/v1/?$' '' -- $PIMM_BASE_URL)
        set -fx PIMM_API_KEY (__pimm_api_key); or return 1
        set -fx ANTHROPIC_AUTH_TOKEN $PIMM_API_KEY
    end

    if test -n "$model"
        set -fx ANTHROPIC_DEFAULT_FABLE_MODEL $model
        set -fx ANTHROPIC_DEFAULT_OPUS_MODEL $model
        set -fx ANTHROPIC_DEFAULT_SONNET_MODEL $model
        set -fx ANTHROPIC_DEFAULT_HAIKU_MODEL $model
        set -fx CLAUDE_CODE_MAX_CONTEXT_TOKENS 1000000
    end

    claude $claude_args
end

function __pimm_api_key -d "Print PIMM_API_KEY, reading it from 1Password when unset"
    if set -q PIMM_API_KEY
        echo -n $PIMM_API_KEY
        return
    end
    op read --no-newline op://Dev/pimm-api-key/credential
    or begin
        echo "No 1Password item Dev/pimm-api-key" >&2
        return 1
    end
end

function pi -d "Run pi with PIMM_API_KEY from 1Password"
    set -fx PIMM_API_KEY (__pimm_api_key); or return 1
    command pi $argv
end

function gcloud -d "Run gcloud with credentials from 1Password"
    command gcloud-op $argv
end
