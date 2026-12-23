# Presenton 与 Sub2API 部署说明

本派生项目基于 `presenton/presenton`，保留 Apache-2.0、LICENSE、NOTICE 和上游版权声明。公开仓库只包含 Presenton 侧改动，Sub2API 的通用授权代码在独立仓库发布。服务器环境文件、真实模型目录、密钥和数据不进仓库。

## 认证

启用 `SUB2API_ORIGIN` 和 `SUB2API_SECRET` 后，Presenton 不提供本地注册或密码登录。未登录访问会进入 Sub2API 的统一登录页，授权码通过一次性 handoff 兑换，Presenton 只保存 Sub2API 用户主体、授权 grant 和自己的工作区数据。退出时会撤销 Sub2API grant 并清除 Presenton 会话。

Sub2API 必须登记 `presenton=https://ppt.aicodeme.xyz`，并将回调路径固定为 `/api/v1/auth/sub2api/callback`。Canvas 使用独立的 `canvas` application 标识。

## 模型调用

Presenton 每个请求根据当前用户 grant 获取其可用分组和专用 Key，动态设置 OpenAI 兼容网关地址。`SUB2API_GROUP_ID` 可选，用于指定默认分组，`SUB2API_MODEL` 和 `SUB2API_IMAGE_MODEL` 可选，用于固定模型。未配置图片模型时，图片生成会被明确禁用，不会回退到共享管理员 Key。

## 生产部署

生产机目录建议使用 `/opt/aicodeme/presenton`。将 `.env.example` 复制为 `.env`，填入服务器专用 `SUB2API_SECRET`，再执行：

```bash
docker compose -f compose.production.yml pull
docker compose -f compose.production.yml up -d
```

宿主机 Nginx 使用 `deploy/nginx/ppt.aicodeme.xyz.conf`，代理到 `127.0.0.1:3120`。外层配置保留 100 MB 上传上限和 600 秒读取超时。配置变更后先运行 `nginx -t`，通过后再 reload。

## GitHub Actions

推送 `main` 会构建 GHCR 的 amd64/arm64 镜像，并通过 SSH 更新服务器上的镜像版本文件。Actions 使用独立受限 SSH 密钥 PRODUCTION_SSH_KEY、已核对的主机公钥 PRODUCTION_KNOWN_HOSTS 和当次工作流的只读拉取令牌，Sub2API secret 和 `.env` 永远不进入仓库或日志。部署失败时保留上一镜像 SHA，可把 `PRESENTON_IMAGE` 改回上一版本执行回滚。
