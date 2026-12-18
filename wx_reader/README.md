# 微信记录离线解析

## Windows 统一入口

双击项目根目录的 WeixinQueue.exe，打开「拾光」桌面窗口。请保留同目录下的 chatlog_alpha/bin/chatlog-alpha.exe。入口先检查本地接口，连接被拒且进程不存在时会打开 Chatlog Alpha 正常菜单。若服务未就绪，窗口会重试 30 次。关闭查看器不会关闭 Chatlog Alpha。构建成功后仅保留 WeixinQueue.exe，清理根目录里已知的旧版入口。

## 多会话队列

在左侧勾选会话后点「加入解析队列」，也可打开其他会话点「加入候补」。任务按勾选顺序串行处理，重复提交会被忽略。展开顶部队列可查看进度、移出候补或停止单个会话。每次提交只执行一轮，队列清空后停止。停止操作会等待当前接口请求结束。退出程序会清空待办，已保存记录保留。中断的手动解析会在会话目录留下明文 progress.sqlite，再次加入队列会续读，成功保存后清除临时文件。请勿同时在两个窗口同步同一会话。

## 使用 Chatlog Alpha 本地服务

也可双击「启动解析.cmd」。窗口从 127.0.0.1:5030 获取最多 5000 个会话。选中一个后点击「解析并保存」，手动解析按时间段重新核对全量历史并与本地合并，保留本地独有的记录。窗口内按时间倒序显示记录，每页 60 条，支持搜索发送人、日期和消息内容。点击文件夹图标可查看本地存档。需要补查早期消息时点击「重新解析」。窗口不执行密钥提取或数据库解密。

输出位于 parsed 下按会话 ID 哈希命名的子目录。请勿在同步期间切换账号。不同账号的同一会话 ID 共用输出位置。JSON 和 HTML 均为本地明文。

## 命令行文件模式

在项目根目录用 Python 3.11 运行。输出目录中的 index.html 和 messages.json 会在再次运行时更新，均含明文聊天内容，请妥善保管。

```powershell
python wx_reader/reader.py all_chat.txt --merge-json all_chat.json -o wx_reader/parsed
python wx_reader/reader.py all_chat.json -o wx_reader/parsed/json_only
python wx_reader/reader.py "D:\exports\message_0.db" -o wx_reader/parsed/db0
```

仅合并同一会话的 TXT 和 JSON。按时间、发送人、正文逐条匹配，保留重复发送次数。正文中形似消息头的行可能被误拆。TXT 缺失的字段不会自动推断。

数据库模式只读打开单个明文 SQLite 文件，参考 chatlog_alpha 的 MessageV4 和 Name2Id。含 Zstandard 压缩消息时需安装依赖（python -m pip install zstandard）。时间按北京时间显示。媒体消息保留原始文本或 XML，不导出媒体文件。程序不连接微信，不解密，不自动同步。


## 桌面版构建

在 wx_reader 目录使用 Node.js、Python 3.11 和 Windows WebView2 运行时。前端使用 Vue 3 和 Vite，桌面桥接由 pywebview 提供。构建完成后运行上层目录的 WeixinQueue.exe。

~~~powershell
npm.cmd ci
python -m pip install --target .deps pywebview==6.2.1
python -m pip install pyinstaller==6.18.0
powershell -NoProfile -File build.ps1
~~~


