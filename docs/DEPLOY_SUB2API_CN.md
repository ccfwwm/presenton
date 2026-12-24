# Presenton 与 Sub2API 部署说明

本派生项目基于 `presenton/presenton`，保留 Apache-2.0、LICENSE、NOTICE 和上游版权声明。公开仓库只包含 Presenton 侧改动，Sub2API 的通用授权代码在独立仓库发布。服务器环境文件、真实模型目录、密钥和数据不进仓库。

## 认证

启用 `SUB2API_ORIGIN` 和 `SUB2API_SECRET` 后，Presenton 不提供本地注册或密码登录。未登录访问会进入 Sub2API 的统一登录页，授权码通过一次性 handoff 兑换，Presenton 只保存 Sub2API 用户主体、授权 grant 和自己的工作区数据。退出时会撤销 Sub2API grant 并清除 Presenton 会话。

Sub2API 必须登记 `presenton=https://ppt.aicodeme.xyz`，并将回调路径固定为 `/api/v1/auth/sub2api/callback`。Canvas 使用独立的 `canvas` application 标识。

从设置页退出会清除词元PPT会话，撤销本应用的授权，并跳到 Sub2API 退出当前登录。画布有独立的授权，在共享设备上也需要从画布退出。Sub2API v1.5.7 用户从登录页面转为注册后，如果进入控制台，可点击「词元PPT」重新发起授权。

## 模型调用

生成页「高级设置」和账号设置共用同一份偏好。对话和生图分别先选分组，再选择组内模型。首次使用时优先匹配 0.3 倍的默认对话模型和每张 0.04 的同步生图分组，未匹配时使用授权目录中的首个可用选项。已保存的选择失去授权时，请重新选择可用分组和模型。

后端根据 Sub2API 授权目录中的平台和模型决定协议。Claude 使用 Messages，Gemini 使用 generateContent 或 streamGenerateContent，OpenAI 兼容分组使用 Chat Completions。图片支持同步 Images、媒体任务和 Gemini 生图。媒体任务每 4 秒查询一次，600 秒内未完成会停止等待，不会自动重新提交。

保存和生成时均核对分组与模型，使用当前用户的分组专用 Key。Gemini 对话和生图可以使用不同分组。浏览器只接收模型信息和非敏感的运行配置。没有可用对话模型时返回 403，没有可用生图模型时禁用生图，不会回退到共享管理员 Key。

在任一入口选择模型和档位后，等页面显示「模型设置已保存」，下次生成或发起编辑时就会使用新设置。保存失败时可直接重试。生成页的语气、篇幅等其他选项仍需点「保存」。

「思考档位」在支持的对话模型上默认选「高」，适用于智能生成、标准生成和编辑助手。旧版未指定的档位按新默认值处理。手动选择的有效档位会保留，包括新版的「自动」。切换到不支持原档位的模型时优先选「高」，无法调节时由模型决定。

生图参数与对话档位相互独立。同步 GPT Image 默认画质为「高」。2.5 和 2.6 的 Flare、Sunburst 还可选「极高」和「最高」。2.6 可单独选择构图推理强度。异步媒体使用各渠道通用的「中」「高」两档。Gemini 3.1 Flash Image、3 Pro Image 和 Nano Banana 2.1 可选择 1K、2K、4K，默认 1K。更高画质或分辨率可能增加耗时和费用，实际支持范围与计费取决于分组。

Claude Messages 请求默认使用临时提示词缓存。编辑助手分别标记固定系统指令和最近一轮内容，动态检索的记忆只随当次提问发送。GPT 请求使用稳定的缓存键，编辑助手按演示文稿区分，其他生成按工作区区分。缓存由上游管理，无需安装 CLI 或保存用户的 CLI 登录凭据。首轮、短提示或前缀变化时可能没有命中。在 Sub2API 用量记录中分别查看缓存创建和读取的词元数，首次写入也可能计费。

智能编辑多页文稿时，助手会先读取概览，再逐页读取、生成所需素材和保存。对话中断后，输入框会恢复待核对的指令。已确认保存的页面会在续写提示里标明，重新发送前请检查已完成的工作，避免重复生成。

## 生产部署

Cloudflare 为 `ppt` 设置指向宿主机公网 IPv4 的 A 记录，使用仅 DNS（灰云）和自动 TTL。由宿主机提供 HTTPS，先确认 DNS 解析并为域名签发证书，证书路径应与 Nginx 模板一致。

生产机目录使用 `/opt/aicodeme/presenton`。放入 `compose.production.yml`，新建持久化目录 `app_data`。首次安装时将 `.env.example` 复制为权限 600 的 `.env`，设置公开地址、Sub2API 地址、两端约定的应用密钥和 `PRESENTON_IMAGE=ghcr.io/ccfwwm/presenton:<完整提交SHA>`。不要覆盖现有环境文件。手动初始化时在该目录执行以下命令，私有镜像需要预先登录 GHCR。

```bash
docker compose -f compose.production.yml pull
docker compose -f compose.production.yml up -d
```

宿主机 Nginx 使用 `deploy/nginx/ppt.aicodeme.xyz.conf`，代理到 `127.0.0.1:3120`。外层配置保留 100 MB 上传上限和 600 秒读取超时。配置变更后先运行 `nginx -t`，通过后再 reload。

## GitHub Actions

推送 `main` 会构建 amd64 和 arm64 镜像，合并为 GHCR 多架构镜像，发布提交 SHA 和 latest 标签。部署使用完整提交 SHA。

1. 在宿主机创建权限为 700 的 `/opt/aicodeme/presenton/release`，将仓库的 `deploy/deploy.sh` 以 LF 换行、权限 700 安装为该目录下的 `deploy.sh`。确保宿主机具有 Docker Compose、flock、jq、curl 和 zstd。
2. 为本仓库单独生成 SSH 密钥对。将下面这一行中的占位公钥替换后追加到部署账号的 `authorized_keys`。保留其他公钥。工作流目前连接宿主机的 root 账号，端口为 20438。

   ```text
   restrict,command="/opt/aicodeme/presenton/release/deploy.sh" ssh-ed25519 <部署公钥>
   ```

3. 将独立私钥写入 GitHub Actions secret `PRODUCTION_SSH_KEY`。通过可信通道核对主机指纹后，将含端口的 known_hosts 记录写入 `PRODUCTION_KNOWN_HOSTS`。工作流通过标准输入提供短期拉取令牌。生产环境文件和 Sub2API 密钥只保留在服务器。
4. 工作流只发送提交 SHA。变更 Compose、部署脚本、Nginx 模板时，需同步更新宿主机上的相应文件。发布脚本在替换容器前暂停 Presenton 并备份数据，因此发布时 PPT 可能短暂不可用。画布由独立的 Compose 项目管理。

## 健康检查与回滚

检查回环端口和 HTTPS 的 `/api/v1/auth/status`，匿名访问应返回 `external_auth=true`、`authenticated=false`。成功后核对 `release/current-image.env` 的镜像 SHA。失败时脚本自动恢复上一份环境配置和镜像。

如需主动回滚，在宿主机执行 `/opt/aicodeme/presenton/release/deploy.sh <前一版本的40位提交SHA>`。事先核对 `presenton-rollback:<SHA>` 与原 GHCR 标签指向同一镜像。镜像回滚不会覆盖工作区。如果数据库迁移不向后兼容，先保留当前数据，再停服并从同一批次的备份恢复数据库和文件。常规发布备份在 `release/<时间戳>.<随机后缀>/` 下，包含环境配置、Compose、Nginx 和 `app_data.tar.zst`，仅允许管理员读取。
