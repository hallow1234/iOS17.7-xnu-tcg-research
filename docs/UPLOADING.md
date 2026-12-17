# GitHub 上传教程（小白版）

> 目标：把整理好的 `OSS-REPO-CANDIDATE` 文件夹传成一个 GitHub 仓库。
> 全程不用记命令也能做（方法一），想更专业用方法二。
> 路径统一用环境变量写法：`%USERPROFILE%` = 你的用户目录（在资源管理器地址栏输入它就能打开）。

---

## 上传前先做 3 件事

### 1. 确认 LICENSE（已配好，通常无需改）
仓库已经自带双许可，直接上传即可：
- 根目录 `LICENSE` → **MIT**（覆盖 `tools/` 代码）
- `docs/LICENSE-DOCS.md` → **CC BY 4.0**（覆盖文档，署名即可）

两者都允许商用、只需署名。
**建仓库时不要勾 GitHub 的 license 选项**——仓库已有 LICENSE 文件，重复勾选会冲突。
想改成 CC BY-NC（仅非商用）或 Apache-2.0，先告诉代理改，再上传。

### 2. 确认里面没有隐私
已经做了：独立审计 488 处脱敏、0 残留。审计记录（脱敏报告、文件清单、
许可决策记录）保存在仓库外的 `OSS-AUDIT-INTERNAL` 目录，**不会上传**——
你想复核时去那里看，不用放进 GitHub。

### 3. 决定仓库名和简介
建议名字：`ios177-xnu-tcg-research`
简介（可直接抄）：
> Research archive: booting real iPadOS 17.7.11 XNU on Windows/x86 with QEMU TCG. Falsifiable records, not a working VM.

---

## 方法一：网页直接上传（最简单，推荐新手）

不用装任何软件，鼠标点一点就行。

1. **注册/登录**：打开 `https://github.com`，Sign up（已有账号就 Sign in）。

2. **新建仓库**：点右上角 `+` → `New repository`。
   - Repository name：填 `ios177-xnu-tcg-research`
   - Description：填上面的简介
   - 选 **Public**（公开，别人能看）
   - **不要**勾选 "Add a README file"（我们自带 README）
   - Add a license：**不要勾选**（仓库已自带 LICENSE 文件）
   - 点 `Create repository`

3. **上传文件**：
   - 在新页面点 `uploading an existing file`（或 `Add file` → `Upload files`）
   - 打开资源管理器，进入：
     `%USERPROFILE%\..\..\apple\active\OSS-REPO-CANDIDATE`
     （实际就是 `$PROJECT\OSS-REPO-CANDIDATE`）
   - **全选里面的内容**（`Ctrl+A`），拖进网页上传框
     ⚠️ 注意：把**里面的文件**拖进去，不是把整个文件夹拖进去
   - 等待上传完成（HANDOVER.md 有 2.5MB，稍慢）

4. **提交**：页面底部 `Commit changes` → 再点一次 `Commit changes`。

5. **完成**：刷新页面，看到 README 渲染出来就成功了。

---

## 方法二：Git 命令行（推荐，方便以后更新）

### 第 0 步：装 Git
去 `https://git-scm.com/download/win` 下载安装，一路默认下一步。
装完后在任意文件夹空白处右键 → `Open Git Bash here` 能打开黑窗口就对了。

### 第 1 步：配置身份（只做一次）
在 Git Bash 里输入（换成你自己的）：
```bash
git config --global user.name "你的GitHub用户名"
git config --global user.email "你的邮箱"
```

### 第 2 步：建仓库（网页上做）
同方法一第 1、2 步，建一个**空仓库**（不勾 README、不勾 license 也行），
建完页面会显示一串类似 `https://github.com/你的用户名/ios177-xnu-tcg-research.git` 的地址，复制它。

### 第 3 步：进目录、初始化、上传
在 Git Bash 里逐行输入（每行输完按回车）：

```bash
# 进入候选仓库目录
cd $PROJECT/OSS-REPO-CANDIDATE

# 初始化（把这个文件夹变成 git 仓库）
git init

# 把所有文件加入待提交区
git add .

# 提交（写一个说明）
git commit -m "Initial research archive import"

# 连接远程仓库（贴你复制的地址）
git remote add origin https://github.com/你的用户名/ios177-xnu-tcg-research.git

# 推送上传
git branch -M main
git push -u origin main
```

### 第 4 步：首次推送要登录
`git push` 时会弹窗要 GitHub 账号密码。注意：
- 用户名填 GitHub 用户名
- **密码不能填账号密码**，要填 **Personal Access Token（个人访问令牌）**

生成令牌（一次性）：
1. GitHub 右上角头像 → Settings → Developer settings
2. Personal access tokens → Tokens (classic) → Generate new token
3. 勾 `repo` 权限，设个有效期，生成后**复制那串字符**（只显示一次）
4. 粘贴到 git 的密码框

---

## 常见报错处理

| 报错 | 原因 | 解决 |
|---|---|---|
| `fatal: not a git repository` | 没 `git init` 或目录不对 | 先 `cd` 到正确目录再 `git init` |
| `remote: Repository not found` | 仓库地址写错/没登录 | 核对 origin 地址；`git remote -v` 查看 |
| `Support for password authentication was removed` | 用了账号密码 | 改用 Personal Access Token |
| `failed to push some refs` | 远程仓库有本地没有的文件 | 先 `git pull --rebase origin main` 再 push |
| `filename too long` | Windows 路径太长 | Git Bash 里 `git config --global core.longpaths true` |
| 网页上传卡住/失败 | 文件太大或网络 | 改用方法二命令行；或分批上传 |

---

## 上传后检查清单

- [ ] README 正常显示（不是一堆乱码）
- [ ] `docs/` 下的链接能点开（README-GUIDE、GLOSSARY、VALUE 等）
- [ ] LICENSE 文件在
- [ ] 没有个人路径/隐私（搜一下你的用户名和标识符，确认为 0）
- [ ] 仓库简介写清楚"是研究档案，不是能用的 iOS VM"

---

## 高级：用 GitHub Desktop（不想用命令行又想以后方便更新）

1. 下载 `https://desktop.github.com` 安装登录
2. `File` → `Add Local Repository` → 选 `OSS-REPO-CANDIDATE` 目录
3. 填 Commit 说明 → `Commit to main`
4. 点 `Publish repository` → 选 Public → 完成

以后改了文件，Desktop 会自动列出变更，点一下 Commit + Push 就更新了。

---

## 一句话总结

- 只想传一次 → **方法一**（网页拖拽），5 分钟搞定。
- 以后还要更新 → **方法二**（Git 命令）或 GitHub Desktop。
- LICENSE 已配好无需动，**无隐私**已审计通过；上传后按检查清单确认一遍即可。
