# 拾语 · EchoMemo

Windows 本地聊天记录管理工具。Vue 3 与 WebView2 提供桌面界面，Python 管理解析队列、搜索、断点续读和导出。Chatlog Alpha 作为固定版本的 Git 子模块提供本地数据接口。

## 致谢

特别感谢 [waawei/chatlog_alpha](https://github.com/waawei/chatlog_alpha) 的作者和贡献者。拾语通过 Chatlog Alpha 的本地接口读取会话列表和历史消息，明文数据库解析也参考了项目中的 MessageV4 消息结构。感谢你们公开源码，让拾语能够在此基础上实现本地检索、排队解析和多格式导出。

## 使用

运行根目录的 EchoMemo.exe。左侧勾选会话后加入队列，任务完成后停止。再次读取需要手动点击「重新解析」。如果本地服务不可用，仍可浏览和导出已有存档。

打开已保存的会话，点击「导出」，选择 TXT、CSV、JSON、HTML 或 Markdown。默认导出整个会话。输入搜索条件后可选择导出所有匹配记录，范围不限于当前页。CSV 可用 Excel 打开，公式前缀会被转义。媒体仅保留已有文本或类型标记。

## 从源码构建

在 Windows 上准备 Python 3.11、Node.js、WebView2 和 Git。递归克隆以取得两个组件。

```powershell
git clone --recurse-submodules https://github.com/mao328/EchoMemo.git
cd EchoMemo
cd wx_reader
npm.cmd ci
python -m pip install --target .deps pywebview==6.2.1
python -m pip install pyinstaller==6.18.0
python -m unittest test_queue test_export
powershell -NoProfile -File build.ps1
```

桌面端优先连接本机 127.0.0.1 的 5030 端口。可复用已有的 Chatlog Alpha 服务，或将单独构建、已配置 HTTP 服务的组件放到 chatlog_alpha/bin/chatlog-alpha.exe。未包含第三方二进制、密钥或用户配置。上游组件的许可参见其 LICENSE。

## 隐私

仅处理有权访问的记录。wx_reader/parsed 内的消息、网页和临时断点均为明文。不同账号的相同会话 ID 共用存档路径，切换账号前请分开保存。不要公开存档、导出文件、运行日志或数据库。桌面端不会把消息上传到 GitHub。
