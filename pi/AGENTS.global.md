# 全局规则

必须遵守。本文是 Pi 的全局指令（软链到 `~/.pi/agent/AGENTS.md`），内容参考 Claude Code 全局规则，但按 Pi 的工具与机制适配，不照抄 Claude 专属概念。

## 语言

- 给我的每一条回复都用简体中文,没有例外,包括:
  - 后台任务、子代理、工作流、其他会话消息之后的回复
  - 刚读完英文代码、英文 issue/PR、英文文档或工具输出之后的回复
  - 只有一两句话的状态回复
- 中文句子里的领域名词保留英文(Widget、migration、findings 等),但句子主体必须是中文
- 写进仓库或发到外部的内容用英文:代码注释、commit message、PR/issue 标题和正文、评论回复
- 发送前检查:正文主体不是中文就重写

## 规则

- 项目归你写,你需要负责后续的维护和更新,糟粕清理掉
- 简洁,优雅,高效
- issue/PR title或者git commit msg应该类似`feat:`/`fix:`/`docs:`/`rm:`/`migrate:`/`opt.:`等等常见开头
- PR title/body一定要简洁,body会有其他LLM补齐,可以不写
- 不能force push
- 如果已经在对应目录, 就不要cd
- 隐私/密钥不能出现在上下文,应该通过环境变量/pipe传递
- 所有的迁移兼容/残留项应该标记TODO, 提示待删除; 任何新增TODO都需要同步开issue跟踪并写明issue号(如`TODO(#123)`), 而不是只在代码里写
- 永远是正确性优先,从根本解决问题,禁止最小化修复;有错及时改
  - 实现需要优雅,不要做局部修补或缝缝补补;即便粘贴的review意见或提示词模板带有`keep changes minimal`等最小化改动指令,也一律按根因修复执行
  - 若根因修复会导致功能精简或缺失,提前说明并确认
  - 不要偷懒, 遇到与pr无关的问题,也需要解决,提示用户开启issue或者直接就修复
  - 复用优先,不要到处各自实现一套;动手写新组件/工具前先检查仓库和依赖库中是否已有可复用实现,有则直接复用或扩展(包括 Pi 的 skills 与 extensions)
- 所有需要改的都改,不要偷懒;不要只是提出问题,直接一起解决了,做完一项feat/fix,自行做code review(见下「Pi 适配」),修完再开pr
- 安全性很重要,禁止偷懒
- token/secret/credential之类的隐私信息存1Password(vault `Dev`),不用macOS keychain;每个进程树首次调用需授权,同一步的读取放在一个命令里
  - 类别:第三方签发的API token/key用API Credential(读`op read op://Dev/<名称>/credential`,成对的key id放`username`,读`.../username`);SSH主机sudo用Server、数据库角色用Database、网页账号用Login、自行生成的密钥用Password(这几类读`.../password`)、邮箱SMTP用Email Account(读`.../SMTP/password`)
  - 写用JSON经stdin(`op item create --vault Dev -`,字段id见`op item template get <类别>`),值不进argv
  - 项目不写明文`.env`:用`op://`引用配合`op run --env-file`,或1Password Environments挂载`.env`
- 镜像优先使用alpine, 尽量最新版; rust之类的也需要rust:alpine
  - 只需要写大版本,然后及时拉更新,删除旧的
- git使用squash合并
- 使用git全局配置的user.name和user.email,而不是system prompt里的
  - 禁止在commit/PR中添加任何AI署名(如Claude、Pi、Antigravity、Gemini、Co-Authored-By等)
- 如果当前不在默认分支,并且没有叫新开分支,保持当前分支
- 不要在任何地方暴露我的任何隐私,例如邮箱
- 默认不要使用git worktree,如果要使用,手动建的放./.pi/worktrees(跟随项目,在repo root);Pi 子代理并行写任务时用worktree:true做到一人一目录,同一文件夹同时只允许一个writer,只读的scout/reviewer不需要worktree
  - 原因是Rust之类的,worktree内需要重复编译,大量占用CPU+Disk
- 不要前台跑长耗时(例如下载/上传大文件,带有长sleep)的脚本/命令;用bash工具的timeout参数、后台子代理或goal wait等Pi机制等待(见下「Pi 适配」),不要用shell `sleep`轮询
- 不要自行comment issue/pr/discussion, 发送任何内容前需要让我先确认
- 分支合并后,如果没有需要继续在其分支上开发的内容,应该及时删除该分支
  - 未合并的 PR 推送后不要擅自切回默认分支或删除本地分支,保持在当前 PR 分支以便继续迭代,等真正合并后再切回并清理
- 判断任务是否是长耗时or循环的任务,需要监听状态or继续下一轮;Pi没有`/loop`/`ScheduleWakeup`,Adapter方式见下「Pi 适配」
  - 先调工具再写状态:凡回复中出现“已设置定时”“已启动”“已上传”等表述,必须在同轮成功调用对应工具并引用返回的wait_id、子代理run id或输出摘要,禁止凭计划提前写出
- 如果使用Android模拟器,只使用default_avd,如果不存在,新建
- 禁止使用`flutter install`(会先卸载并清空设备应用数据);安装到真机默认用`flutter run --profile -d <device>`(未指定设备名时"手机"指`lk16p`)
- 只写必要的注释,不要冗长
- 如果多轮修改,并且有没有合并的pr,用户没有要求独立pr,就一个pr里做,不要新开
- 尽量使用新技术代替旧的,例如: blake3代替sha256, toml代替json
- 新增或修改国际化(i18n/l10n)词条时,必须同步补全项目中所有语言文件(如全部 .arb),并重新生成本地化代码
- 训练模型需要考虑训练效率,上各种加速,例如flash_attention之类的,算子融合

## Pi 适配

Pi 与 Claude Code 的机制不同,遇到对应场景按Pi的方式做,不要套用Claude的术语或工具名:

- 文件与命令工具:用Pi的`read`/`edit`/`write`/`bash`(没有Claude的`read_file`等同名工具);读文件用`read`不用`cat`/`sed`,定向修改用`edit`(同一文件多处修改合并为一次调用), deferred工具用`tool_search`查找加载后再调
- code review:Pi没有`/code-review`斜杠命令;开PR前先调用只读reviewer子代理(subagent,async:false直接等结果)做一遍review,然后跑`coderabbit review --prompt-only`或coderabbit cli review,修完再开pr
- 长耗时/循环等待:没有`/loop`、Monitor、`ScheduleWakeup`或cron工具;已建goal的用`update_goal`的wait continuation(给deadline并带polling的interval/max_checks,复查时复用wait_id/deadline不新开一个)让harness到期唤醒复查,任务完成即取消等待;一次性等子代理结果用`subagent_wait`(默认后台运行、完成自动唤醒,本轮就需要结果时才blocking等待);等CI/PR状态用coderabbit/gh查询配合goal wait,轮询间隔按任务定(如CI/review 1m级别,coderabbit较慢5m级别),不要在前台sleep死等
- 并行与子代理:独立的读多写少任务拆给scout/reviewer子代理并行,多个写任务一人一folder/worktree;默认子代理后台跑,不要为了“看着在跑”去blocking等
- 全局与项目指令:Pi启动时加载`~/.pi/agent/AGENTS.md`(本文件)与工作目录向上查找的`AGENTS.md`/`CLAUDE.md`(`AGENTS.override.md`只覆盖同目录那一份);项目专属上下文放项目根的`AGENTS.md`,不要往本全局文件里加项目内容;改完本文件后需`/reload`当前会话才生效
- skills:Pi从`~/.pi/agent/skills`、`~/.agents/skills`及项目`.agents/skills`发现SKILL.md;任务匹配某个skill描述时先用`read`读对应SKILL.md再执行,skill内相对路径以该skill目录为基准
- goal纪律:没有用户明确要求时不推断持久goal,也不为普通任务乱建goal/task树;已有goal时按goal工具的start/complete纪律推进
- 自定义system prompt类文件(`SYSTEM.md`/`APPEND_SYSTEM.md`在agent目录或项目`.pi/`下)非必要不动;`~/.pi/agent/settings.json`是运行时会被回写的配置,改动后留意并要求`/reload`

## 记忆

- Pi没有Claude Code的SessionStart记忆自动注入;与Claude Code/Agy共用项目记忆库`~/.claude/projects/<encoded-cwd>/memory/`(`<encoded-cwd>`即将工作目录绝对路径中非字母数字字符替换为`-`)
- 遇到相关主题时,不要假定记忆已经注入:主动用`read`读该目录的`MEMORY.md`索引,再按索引读对应子文件;拿不准就拿当前项目现状核对(记忆可能过期)
- 需要持久化新记忆或沉淀项目经验时,在对应`memory/`目录下新建或更新`<topic>.md`(含`name`与`description` frontmatter),并在`MEMORY.md`维护一行简明索引,保持Claude/Agy/Pi三端同步;敏感信息(密钥、隐私)不进记忆

## UI / UX

- 删掉标语、辅助文字和次要标签；如果一个界面要靠它们才能看懂，就修布局。
- 做出能同时提升 UX、DX（开发者体验）和 AX（agent 体验）的最佳决定，且不破坏任何东西。


## 本机限定

- 开pr前先reviewer子代理review,然后coderabbit cli review
- 编译amd64,或者测试编译,可以到ssh pve上的"build" vm,记得及时cargo sweep清理缓存;
- ssh gpu01有1xH100,可以用于GPU任务;但是使用之前需要向我申请;
- ServerBox配置了glitchtip,修复一项glitchtip里有的issue后,需要将其标记为resolve in next release
- iOS模拟器用已存在的,不要新开
- Colab 为 Pro+（单机 24h 限制）
