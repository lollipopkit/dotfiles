# dotfiles

个人配置仓库，覆盖 git、fish、tmux、ghostty、nvim、Claude Code、Antigravity (agy)、Pi（Codex 配置已移除）。

## 目录结构

| 路径 | 用途 | 软链目标 |
| --- | --- | --- |
| `.gitconfig` | git 全局配置 | `~/.gitconfig` |
| `.gitignore_global` | git 全局忽略规则 | `~/.gitignore_global` |
| `.tmux.conf` | tmux 配置 | `~/.tmux.conf` |
| `claude/settings.json` | Claude Code 配置 | `~/.claude/settings.json` |
| `claude/statusline-command.sh` | Claude Code 状态栏脚本 | `~/.claude/statusline-command.sh` |
| `claude/CLAUDE.global.md` | Claude Code 全局用户指令 | `~/.claude/CLAUDE.md` |
| `agy/settings.json` | Antigravity CLI 配置 | `~/.gemini/antigravity-cli/settings.json` |
| `agy/statusline-command.sh` | Antigravity CLI 状态栏脚本 | `~/.gemini/antigravity-cli/statusline-command.sh` |
| `agy/AGENTS.global.md` | Antigravity 全局用户指令 | `~/.gemini/GEMINI.md`、`~/.gemini/config/AGENTS.md` |
| `agy/mcp_config.json` | Antigravity 全局 MCP 配置 | `~/.gemini/config/mcp_config.json` |
| `agy/hooks.json` | Antigravity 全局生命周期 Hook 配置 | `~/.gemini/config/hooks.json` |
| `agy/load-claude-memory.py` | 共享 Claude 记忆与 `CLAUDE.md` 桥接脚本 | `~/.gemini/config/load-claude-memory.py` |
| `pi/AGENTS.global.md` | Pi 全局用户指令 | `~/.pi/agent/AGENTS.md` |
| `pi/settings.json` | Pi 配置（packages 插件列表、默认模型与 UI 设置） | `~/.pi/agent/settings.json` |
| `pi/extensions/subagent/config.json` | Pi pi-subagents 插件配置 | `~/.pi/agent/extensions/subagent/config.json` |
| `bin/gcloud-op` | 从 1Password 取凭证运行 gcloud 的包装脚本 | `~/.local/bin/gcloud-op` |
| `fish/config.fish` | fish shell 配置 | `~/.config/fish/config.fish` |
| `fish/fish_plugins` | fisher 插件列表 | `~/.config/fish/fish_plugins` |
| `ghostty/config.ghostty` + `ghostty/themes/*` | Ghostty 终端配置与主题 | `~/.config/ghostty/` |
| `nvim/` | Neovim 配置（lazy.nvim） | `~/.config/nvim` |

## 一键安装 / 初始化新主机

```bash
curl -fsSL https://raw.githubusercontent.com/lollipopkit/dotfiles/main/bootstrap.sh | bash
```

`bootstrap.sh` 会把仓库 clone 到 `~/proj/dotfiles`（已存在则 `git pull --ff-only` 更新），再执行 `install.sh`。可通过环境变量自定义：

```bash
# 自定义 clone 目录 / 仓库地址
DOTFILES_DIR=~/dotfiles DOTFILES_REPO_URL=git@github.com:lollipopkit/dotfiles.git \
  curl -fsSL https://raw.githubusercontent.com/lollipopkit/dotfiles/main/bootstrap.sh | bash

# 透传 install.sh 参数，用 `bash -s --` 传参
curl -fsSL https://raw.githubusercontent.com/lollipopkit/dotfiles/main/bootstrap.sh | bash -s -- --bootstrap=fish,nvim
```

## 注意事项

- `claude/CLAUDE.global.md`、`agy/AGENTS.global.md`、`pi/AGENTS.global.md` 没有直接叫 `CLAUDE.md` / `AGENTS.md`：仓库的 `.gitignore_global` 全局忽略了所有名为 `CLAUDE.md`、`AGENTS.md`、`GEMINI.md` 的文件（各项目里生成的规则文件不应入库），所以全局指令改用 `*.global.md` 存放，避免被忽略。
- `claude/settings.json`、`agy/settings.json`、`pi/settings.json` 会在应用运行时被直接写回（model 选择、trustedWorkspaces、插件状态、marketplaces 等），软链后这些写入会直接落在仓库文件里，记得定期 `git diff` / `git status` 确认是否需要提交。
- Pi 的 `auth.json`（密钥）、`models-store.json`（运行时模型缓存）、`npm/`（插件安装目录，由 `pi/settings.json` 的 `packages` 声明自动装配）、`install/`、`sessions/`、`missions/`、`pi-subagents/last-seen-version.json` 都是本机运行时状态，不入 dotfiles、不建软链；换机时只链上表几项，Pi 会按 `packages` 自行安装插件。Pi 若新增 `keybindings.json`/`mcp.json`/`models.json`/`SYSTEM.md`/`APPEND_SYSTEM.md` 等用户级配置，同样按「仓库存源文件 + `install.sh` 软链」的方式迁入 `pi/` 目录。
- fish、nvim 的详细说明分别见 [`fish/README.md`](fish/README.md)、[`nvim/README.md`](nvim/README.md)。
