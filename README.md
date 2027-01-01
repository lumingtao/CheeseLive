# CheeseLive · Fusion 奶酪纹理
MIT 开源的 Autodesk Fusion Python 附加模块。为平面和凸圆柱面生成随机凹坑或通孔，支持预览、骰子换样、数量上限及计数。

## 安装
下载 Releases 的 CheeseLiveV5.zip，完整解压。停止旧版后覆盖 CheeseLiveV5 文件夹。按 Shift+S 添加该目录并启动，进入实体 → 创建 → 奶酪纹理。先用设计副本试验。激活目标组件，选择同一实体的 1–8 个外表面。确认后生成静态副本并隐藏原件。回退时间线后可点亮原件旁的眼睛。

## 注意
余厚为抽样估算，打印前复核切片和截面。请避开筋位、安装柱和接缝。尚未在 Fusion 桌面实测。
启动时后台向 GitHub 查询 lumingtao/CheeseLive，网络不可用时静默跳过。不上传模型。仅经确认后下载新版并核对 GitHub 的 SHA-256，替换前在用户主目录备份。文件替换异常会尝试恢复，断电或新版运行异常需手动覆盖备份。更新后重启 Fusion。
维护者发布时同步修改 update.py 与 manifest 的版本号，创建 v主.次.补丁 标签的 GitHub Release，附上包含 CheeseLiveV5 目录的 CheeseLiveV5.zip。
