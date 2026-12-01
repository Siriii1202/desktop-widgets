# Outlook 连接说明

组件直接连接微软 Microsoft Graph，不复用 ChatGPT 的 Outlook 连接。
仅读取日历基本信息，不请求日历写入权限，也不会修改或发送任何日程。

## 首次准备

独立桌面应用需要自己的 Microsoft 应用注册。这个步骤涉及你的微软账户及应用设置，需由你本人完成。

1. 在 [Microsoft Entra 管理中心](https://entra.microsoft.com/) 打开“应用注册”并新建注册。
2. 账户类型选择同时支持组织账户和个人 Microsoft 账户的类型；组织租户可能限制自行注册或授权。
3. 在应用“身份验证”的高级设置中允许公共客户端流（device code flow）。本应用不需要客户端密钥。
4. 在“API 权限”中添加 Microsoft Graph 的**委托权限** `Calendars.ReadBasic`。
5. 复制“应用（客户端）ID”。不要复制或创建客户端密钥。
6. 将应用 ID 填入组件管理窗口的 Outlook 页面，点击“保存并连接微软账户”。
7. 根据窗口显示，在 `https://microsoft.com/devicelogin` 输入临时代码，自行登录和授权。
8. 连接后可以读取日历列表，选择要显示的日历，或保留默认日历。

## 刷新规则

- 启动后刷新；默认每 5 分钟刷新；也可以手动点击“刷新”。
- 每 30 秒检查日期，跨天或休眠恢复后切换当天内容。
- 全天事件排在前面，其余日程按时间排列。
- 网络失败保留当天已有缓存，并标明上次更新时间；不会把失败显示成“没有日程”。
- 断开连接会移除本地账户令牌及显示的日程缓存。

## 登录数据

令牌缓存写入本地数据目录的 `tokens.bin`，使用 Windows DPAPI 保护。
这个文件不能放入 Git 或发送给别人。应用 ID 本身是公开标识，不是密码。

## 当前验证状态

日期处理和日程筛选有自动测试；真实账户连接必须在你完成应用注册和本人授权后验收。
当前执行环境网络受限，不能据此宣称真实同步成功。

## 官方参考

- [设备代码授权流程](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-device-code)
- [当天日程视图接口](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview)
- [日历列表接口](https://learn.microsoft.com/en-us/graph/api/user-list-calendars)
