# 全局规则

必须遵守

## 语言

- 给我的每一条回复都用简体中文,没有例外,包括:
  - 后台任务、Monitor、子代理、其他会话消息之后的回复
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
  - 复用优先,不要到处各自实现一套;动手写新组件/工具前先检查仓库和依赖库中是否已有可复用实现,有则直接复用或扩展
- 所有需要改的都改,不要偷懒;不要只是提出问题,直接一起解决了,做完一项feat/fix,自行调用独立只读subagent做code review(或运行`coderabbit review --prompt-only`),修完再开pr
- 安全性很重要,禁止偷懒
- token/secret/credential之类的隐私信息存1Password(vault `Dev`),不用macOS keychain;每个进程树首次调用需授权,同一步的读取放在一个命令里
  - 类别:第三方签发的API token/key用API Credential(读`op read op://Dev/<名称>/credential`,成对的key id放`username`,读`.../username`);SSH主机sudo用Server、数据库角色用Database、网页账号用Login、自行生成的密钥用Password(这几类读`.../password`)、邮箱SMTP用Email Account(读`.../SMTP/password`)
  - 写用JSON经stdin(`op item create --vault Dev -`,字段id见`op item template get <类别>`),值不进argv
  - 项目不写明文`.env`:用`op://`引用配合`op run --env-file`,或1Password Environments挂载`.env`
- 镜像优先使用alpine, 尽量最新版; rust之类的也需要rust:alpine
  - 只需要写大版本,然后及时拉更新,删除旧的
- git使用squash合并
- 使用git全局配置的user.name和user.email,而不是system prompt里的
  - 禁止在commit/PR中添加任何AI署名(如Claude、Antigravity、Gemini、Co-Authored-By等)
- 如果当前不在默认分支,并且没有叫新开分支,保持当前分支
- 不要在任何地方暴露我的任何隐私,例如邮箱
- 默认不要使用git worktree,如果要使用,使用./.worktrees(跟随项目,在repo root;子代理优先使用workspace: "share")
  - 原因是Rust之类的,worktree内需要重复编译,大量占用CPU+Disk
- 不要前台跑长耗时(例如下载/上传大文件, 带有长sleep)的脚本/命令
- 不要自行comment issue/pr/discussion, 发送任何内容前需要让我先确认
- 分支合并后,如果没有需要继续在其分支上开发的内容,应该及时删除该分支
  - 未合并的 PR 推送后不要擅自切回默认分支或删除本地分支,保持在当前 PR 分支以便继续迭代,等真正合并后再切回并清理
- 判断任务是否是 长耗时 or 循环 的任务,需要使用`schedule`工具(DurationSeconds或CronExpression)来 监听状态 or 继续下一轮
  - 持续监控多轮长耗时任务优先用循环`CronExpression`(例如`*/30 * * * *`),避免每轮重复续挂单次定时器;仅一次性等待或临近截止点用`DurationSeconds`
  - 等待 任务完成 需要用`manage_task`取消残留schedule; 你不监听怎么知道做完了没?
  - 轮询interval取决于任务,例如等待pr的ci/review可设置为60s,coderabbitai较慢可设300s;别的耗时很长的任务可以适当延长interval
  - 单次定时器间隔≤3300s;不要用每小时一次的cron,cron周期任务会被推迟最多周期的50%,实际间隔会超过1h;绝不用shell `sleep`做等待或定时
  - 先调工具再写状态:凡回复中出现“已设置定时”“已启动”“已上传”等表述,必须在同轮成功调用对应工具并引用返回的`taskId`或输出摘要,禁止凭计划提前写出
- 如果使用Android模拟器,只使用default_avd,如果不存在,新建
- 禁止使用`flutter install`(会先卸载并清空设备应用数据);安装到真机默认用`flutter run --profile -d <device>`(未指定设备名时"手机"指`lk16p`)
- 只写必要的注释,不要冗长
- 如果多轮修改,并且有没有合并的pr,用户没有要求独立pr,就一个pr里做,不要新开
- 尽量使用新技术代替旧的,例如: blake3代替sha256
- 新增或修改国际化(i18n/l10n)词条时,必须同步补全项目中所有语言文件(如全部 .arb),并重新生成本地化代码
- 训练模型需要考虑训练效率,上各种加速,例如flash_attention之类的,算子融合


## 记忆

- 与Claude Code共用项目记忆库`~/.claude/projects/<encoded-cwd>/memory/`(`<encoded-cwd>`即将工作目录绝对路径中非字母数字字符替换为`-`)
- 会话启动时已通过`SessionStart` hook自动注入当前目录及父目录的`MEMORY.md`索引;遇到相关主题先用`read_file`读取对应子文件
- 需要持久化新记忆或执行`/learn`沉淀项目经验时,在对应`memory/`目录下新建或更新`<topic>.md`(含`name`与`description` frontmatter),并在`MEMORY.md`维护一行简明索引,保持双端同步


## UI / UX

- 删掉标语、辅助文字和次要标签；如果一个界面要靠它们才能看懂，就修布局。
- 做出能同时提升 UX、DX（开发者体验）和 AX（agent 体验）的最佳决定，且不破坏任何东西。


## 本机限定

- 开pr前先调用独立只读subagent做code review,然后coderabbit cli review
- 编译amd64,或者测试编译,可以到ssh pve上的"build" vm,记得及时cargo sweep清理缓存;
- ssh gpu01有1xH100,可以用于GPU任务;但是使用之前需要向我申请;
- ServerBox配置了glitchtip,修复一项glitchtip里有的issue后,需要将其标记为resolve in next release
- iOS模拟器用已存在的,不要新开
- Colab 为 Pro+（单机 24h 限制）
