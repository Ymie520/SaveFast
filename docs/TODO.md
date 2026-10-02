# 开发进度

本文档记录当前源码能力、离线验证结果和仍需真实环境确认的事项。

## 已完成

- [x] 多平台解析、清晰度选择、视频/音频下载、字幕导出与内嵌
- [x] YouTube 通过通用 yt-dlp 解析、下载和字幕读取链路接入
- [x] AI 总结、完整字幕落盘、Markdown 导出、思维导图、流式问答和任务中心
- [x] SQLite 账号、用户名或邮箱登录、Argon2 密码哈希、HttpOnly 会话、邮箱验证、密码找回和登录限流
- [x] 只读管理员后台：用户、有效会话、权限、每日用量和订阅状态
- [x] `job_owners` 数据库权威任务归属，跨账号任务统一隐藏为 404
- [x] Stripe 一次性 CNY 支付：Plus ¥19/30 天，Pro ¥49/30 天，不自动续费
- [x] Stripe 服务端 Price 金额、币种、一次性类型、用户、方案和订单金额校验
- [x] 签名 Webhook、事件去重、支付状态确认、事件乱序下的订单幂等处理
- [x] 全额退款撤销对应会员权益；部分退款保留权益并记录退款金额
- [x] 北京时间每日功能次数：免费 5/5/1/1/5，Plus 30/30/5/5/30，Pro 100/100/15/15/100
- [x] 解析成功扣次、下载任务创建成功扣次；总结、导图、问答在实际启动前扣次
- [x] 解析预留失败释放；重复 request key 不重复执行或扣次；SQLite 事务保证并发不超限
- [x] 账号中心每日五项用量展示、动态套餐额度、支付结果轮询和导航账号入口

## 已执行的本地验证

- [x] `scripts/billing_test.py`：三档额度、并发原子限制、幂等、订单支付、重复 Webhook、部分退款、全额退款
- [x] `scripts/regression_test.py`：解析超时、删除竞态、字幕文件识别、健康状态和输入校验
- [x] `scripts/summary_smoke_test.py`：总结创建、取字幕、模型调用、时间回填、落盘、取消、失败、重试相关链路
- [x] `scripts/qa_mindmap_test.py`：问答流式输出、会话落盘、导图缓存、结构裁剪和并发幂等
- [x] `scripts/owner_isolation_test.py`：任务列表、详情、取消、删除、文件、SSE、总结、问答和导图归属隔离
- [x] `scripts/auth_test.py`：注册、登录、会话、邮箱验证、密码找回和限流
- [x] `.venv\Scripts\python.exe -m compileall -q backend scripts`
- [x] `.venv\Scripts\python.exe -m pip check`
- [x] `frontend` 的 `npm run typecheck`
- [x] `frontend` 的 `npm run build:all`
- [x] 重启 8000 端口后确认 `/api/health`、`/openapi.json`、`/api/billing/plans` 和未登录 401 保护；`ffmpeg` 与 `ffprobe` 均可用

## 仍需用户手动配置或真实测试

- [ ] 邮件：本地配置 Mailpit，或配置真实 SMTP，测试验证邮件、重发邮件和密码找回邮件
- [ ] Stripe：配置 `STRIPE_SECRET_KEY`、CNY 一次性 `STRIPE_PRICE_PLUS`、`STRIPE_PRICE_PRO` 和 `STRIPE_WEBHOOK_SECRET`
- [ ] 本地 Stripe CLI：`stripe listen --forward-to http://127.0.0.1:8000/api/billing/webhook`
- [ ] 使用 Stripe 测试卡完成真实 Checkout：成功卡 `4242 4242 4242 4242`，3DS 卡 `4000 0025 0000 3155`，失败卡 `4000 0000 0000 9995`
- [ ] 确认测试付款后的 Webhook、账号权益、再次购买限制、部分退款和全额退款
- [ ] 正式部署：真实域名、HTTPS、正式 Webhook、正式密钥和商户 CNY 支持
- [ ] 真实平台解析、字幕、下载和模型接口验证

## 产品边界与后续工作

- [ ] 字幕翻译、节点展开/折叠、批量处理和管理后台仍未实现
- [ ] 没有平台字幕时不使用 ASR 语音转写，不会生成 AI 解读
- [ ] 会员每日次数按北京时间刷新，未使用次数不结转；结果查看、文件领取和字幕导出不扣次
- [ ] `/summary/<任务ID>` 保持 `noindex`

## 配置示例

```dotenv
STRIPE_SECRET_KEY=sk_test_...
STRIPE_PRICE_PLUS=price_...
STRIPE_PRICE_PRO=price_...
STRIPE_WEBHOOK_SECRET=whsec_...
PUBLIC_BASE_URL=http://127.0.0.1:5173
COOKIE_SECURE=false
```
