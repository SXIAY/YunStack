# CentOS7 LNMP 平台搭建实训操作文档

> 适用专业：大专计算机应用 / 云计算 / 网络运维
> 建议课时：3 课时（实操为主）
> 系统环境：CentOS 7（单机部署全部组件）
> 实训机器：192.168.203.48（主机名 `lnmp-server`）
> 文档版本：2026-12 修订版

---

## 目录

- [一、实训环境](#一实训环境)
- [二、实训目标](#二实训目标)
- [三、前置准备](#三前置准备)
- [四、任务1：安装并启动 Nginx](#四任务1安装并启动-nginx)
- [五、任务2：安装并初始化 MariaDB](#五任务2安装并初始化-mariadb)
- [六、任务3：建库建应用账号](#六任务3建库建应用账号)
- [七、任务4：安装 PHP-FPM 并让 Nginx 转交 PHP](#七任务4安装-php-fpm-并让-nginx-转交-php)
- [八、任务5：phpinfo 验证 PHP 解析](#八任务5phpinfo-验证-php-解析)
- [九、任务6：数据库连接测试页](#九任务6数据库连接测试页)
- [十、任务7：建表并写一个好看的新闻列表页](#十任务7建表并写一个好看的新闻列表页)
- [十一、任务8：权限设置与 403/500 排错（重点）](#十一任务8权限设置与-403500-排错重点)
- [十二、任务9（拓展）：家乡介绍页面](#十二任务9拓展家乡介绍页面)
- [十三、常见故障排查对照表](#十三常见故障排查对照表)
- [十四、完整清理](#十四完整清理)
- [十五、实训思考题](#十五实训思考题)
- [十六、提交要求与评分标准](#十六提交要求与评分标准)

---

## 一、实训环境

| 项目 | 说明 |
|---|---|
| 操作系统 | CentOS 7（L = Linux） |
| Web 服务器 | Nginx 1.20（N，来自 EPEL 源） |
| 数据库 | MariaDB 5.5（M，CentOS7 默认替代 MySQL） |
| 脚本语言 | PHP-FPM 5.4 + php-mysql 扩展（P） |
| 实训 IP | 192.168.203.48（单机，所有组件装在同一个机器） |
| 网站根目录 | `/usr/share/nginx/html` |
| 虚拟主机目录 | `/etc/nginx/conf.d/` |

**LNMP 一次请求的流转（本课必须理解的模型）：**

```text
浏览器请求 http://192.168.203.48/news.php
        ↓
Nginx 收到请求，判断是 .php 结尾
        ↓
通过 fastcgi 把请求转给 php-fpm（127.0.0.1:9000）
        ↓
php-fpm 执行 PHP 代码，需要数据就去连 MariaDB（3306）
        ↓
php-fpm 把生成的 HTML 交回 Nginx
        ↓
Nginx 返回给浏览器
```

> 关键结论：**Nginx 自己不解析 PHP**。它只负责"接客 + 判断类型"，遇到 .php 就转交给 php-fpm。这跟 LAMP 里 Apache 自己加载 PHP 模块是完全不同的架构，也是本课最容易出错的地方。

---

## 二、实训目标

1. 理解 LNMP 四个组件的分工，说清一次 PHP 请求经过哪几个进程
2. 会安装启动 Nginx，知道网站根目录、主配置文件、虚拟主机目录的位置
3. 会安装 MariaDB，完成安全初始化，建库建独立应用账号
4. 会安装 PHP-FPM 与 php-mysql 扩展，会配置 Nginx 的 fastcgi 转发
5. 能写出 phpinfo 页面验证 PHP 解析，能写数据库连接页验证全链路打通
6. 能写一个带样式的新闻列表页，从数据库读数据渲染到网页
7. **掌握网站目录权限的正确设置方法，能独立定位 403 / 500 / 502 的成因**
8. 能独立排查"PHP 源码被下载""502 Bad Gateway""中文乱码"等高频故障

---

## 三、前置准备

### 3.1 关闭防火墙与 SELinux

```bash
# 1. 停止防火墙并取消开机自启
systemctl stop firewalld
systemctl disable firewalld

# 2. 临时关闭 SELinux（立即生效，重启失效）
setenforce 0

# 3. 确认状态
getenforce
```

**参数逐条解释：**

| 命令片段 | 含义 |
|---|---|
| `systemctl` | CentOS7 的服务管理命令（system control），统一管理所有 systemd 服务 |
| `stop` | 立即停止服务，本次开机内有效 |
| `disable` | 取消开机自启，下次重启不再启动 |
| `setenforce` | SELinux 的开关命令，`0` = permissive（只记录不拦截），`1` = enforcing（强制拦截） |
| `getenforce` | 查询当前 SELinux 状态，输出 `Permissive` 或 `Enforcing` |

> `setenforce 0` 只是临时关闭，重启后恢复 enforcing。要永久关闭需改 `/etc/selinux/config`：
> ```bash
> sed -i 's/^SELINUX=enforcing/SELINUX=disabled/' /etc/selinux/config
> ```
> `sed -i` 的 `-i` 表示直接改原文件（in-place），`s/旧/新/` 是替换语法，`^` 表示行首。

> **教学提醒**：SELinux 是本次实训 403 报错的头号元凶之一。建议第一轮先关掉跑通流程，第二轮再打开 SELinux 专门体验一次因上下文标签不对导致的 403（见第十一章 11.6）。

### 3.2 修改主机名

```bash
hostnamectl set-hostname lnmp-server

# 刷新当前会话的提示符（否则还是显示旧名字）
bash
```

| 参数 | 含义 |
|---|---|
| `hostnamectl` | 主机名与时区管理命令 |
| `set-hostname` | 子命令，设置主机名，后跟新名字 |
| `bash` | 重新启动一个 shell 进程，让新的提示符生效 |

主机名规则：只能用字母、数字、减号，不能有中文、空格、下划线。

### 3.3 确认 yum 源可用

```bash
yum repolist
```

| 参数 | 含义 |
|---|---|
| `yum` | CentOS 的软件包管理器 |
| `repolist` | 列出当前启用的软件仓库（repository list）及其包数量 |

输出能看到 `base`、`updates`、`extras` 三行且有包数量，说明源正常。如果全是 0 或报错，说明网络或源配置有问题，后面的安装都会失败。

---

## 四、任务1：安装并启动 Nginx

### 4.1 安装

```bash
# 1. 先装 EPEL 扩展源（CentOS7 官方源里没有 nginx）
yum install -y epel-release

# 2. 安装 nginx
yum install -y nginx

# 3. 启动并设置开机自启
systemctl start nginx
systemctl enable nginx

# 4. 查看运行状态
systemctl status nginx
```

**参数解释：**

| 命令片段 | 含义 |
|---|---|
| `install` | yum 的安装子命令 |
| `-y` | 对安装过程中的所有确认提示自动回答 yes，不用人工回车 |
| `epel-release` | 软件包名，装上它相当于导入 EPEL 仓库地址与 GPG 公钥 |
| `systemctl start` | 立即启动服务 |
| `systemctl enable` | 设为开机自启（本质是在 `/etc/systemd/system/multi-user.target.wants/` 下建软链接） |
| `systemctl status` | 查看服务状态，`active (running)` 为正常，`failed` 为失败 |

> 若 `systemctl status nginx` 显示 `failed`，直接看它下面红色那几行的报错原因，通常是 80 端口被占用（比如之前装过 httpd 并启动着）。

### 4.2 认识 Nginx 的目录结构

| 路径 | 作用 |
|---|---|
| `/etc/nginx/nginx.conf` | 主配置文件（全局设置、worker 用户、日志格式） |
| `/etc/nginx/conf.d/*.conf` | 虚拟主机配置目录，**本站点配置写这里** |
| `/usr/share/nginx/html/` | 默认网站根目录（Apache 是 `/var/www/html/`，别混） |
| `/var/log/nginx/access.log` | 访问日志 |
| `/var/log/nginx/error.log` | 错误日志，**排错第一现场** |
| `/usr/sbin/nginx` | 主程序 |

```bash
# 查看主配置里的运行用户与日志格式
grep -nE '^user|log_format|access_log' /etc/nginx/nginx.conf
```

| 参数 | 含义 |
|---|---|
| `-n` | 显示行号（number） |
| `-E` | 使用扩展正则表达式（extended regexp），这样 `^user\|log_format` 里的 `\|` 才是"或" |
| `^user` | `^` 表示行首，匹配以 user 开头的行 |

预期看到：

```
user nginx;
log_format  main  '$remote_addr - $remote_user [$time_local] "$request" ' ... ;
access_log  /var/log/nginx/access.log  main;
```

> 记住 `user nginx;` 这一行，第十一章讲权限时全靠它。

### 4.3 写一个好看的静态首页

先看一个"能看"的页面长什么样。把默认首页替换成下面这份带样式的版本：

```bash
cat > /usr/share/nginx/html/index.html <<'EOF'
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LNMP 实训站点</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    min-height: 100vh;
    display: flex;
    align-items: center;
    justify-content: center;
    font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
    background: linear-gradient(135deg, #0D1326 0%, #1B2A5C 100%);
    color: #E8EEFF;
  }
  .card {
    width: 680px;
    max-width: 92vw;
    padding: 56px 48px;
    background: rgba(255, 255, 255, 0.06);
    border: 1px solid rgba(120, 160, 255, 0.25);
    border-radius: 16px;
    backdrop-filter: blur(8px);
    box-shadow: 0 18px 50px rgba(0, 0, 0, 0.35);
  }
  .tag {
    display: inline-block;
    padding: 6px 14px;
    font-size: 13px;
    letter-spacing: 1px;
    color: #9FC0FF;
    border: 1px solid rgba(120, 160, 255, 0.4);
    border-radius: 20px;
    margin-bottom: 22px;
  }
  h1 {
    font-size: 44px;
    font-weight: 700;
    line-height: 1.3;
    background: linear-gradient(90deg, #FFFFFF 0%, #7FB0FF 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
  }
  .line {
    width: 64px;
    height: 4px;
    margin: 26px 0;
    background: #2563EB;
    border-radius: 2px;
  }
  p.desc {
    font-size: 16px;
    line-height: 1.9;
    color: #B8C6E8;
  }
  .meta {
    margin-top: 34px;
    padding-top: 22px;
    border-top: 1px solid rgba(120, 160, 255, 0.18);
    display: flex;
    gap: 48px;
    font-size: 14px;
    color: #8496C4;
  }
  .meta b { color: #DCE6FF; font-weight: 600; }
</style>
</head>
<body>
  <div class="card">
    <div class="tag">LNMP 环境已就绪</div>
    <h1>Nginx 静态站点部署成功</h1>
    <div class="line"></div>
    <p class="desc">
      本页面由 Nginx 直接返回静态文件，不经过 PHP 处理。<br>
      若你需要访问动态页面，请把请求交给 php-fpm。
    </p>
    <div class="meta">
      <div>服务器：<b>192.168.203.48</b></div>
      <div>站点根目录：<b>/usr/share/nginx/html</b></div>
    </div>
  </div>
</body>
</html>
EOF
```

**这份页面用到的手法是"可迁移的"，后面每个页都可以复用：**

| 设计手法 | 作用 |
|---|---|
| `linear-gradient` 深色渐变背景 | 比纯白底有质感，投影时不刺眼 |
| 半透明卡片 + `border-radius` | 把内容收在一个视觉容器里，视觉焦点集中 |
| `backdrop-filter: blur` | 毛玻璃效果，让卡片和背景有层次 |
| 标题用 `background-clip: text` | 做渐变文字，避免整页只有一个纯色标题 |
| `max-width: 92vw` + `flex` 居中 | 换分辨率不会错位，手机上也能看 |
| 分隔线 + 底部信息栏 | 用小元素代替大段文字堆叠 |

### 4.4 语法检查与重载

```bash
# 检查配置语法
nginx -t

# 重载配置（不中断现有连接）
systemctl reload nginx
```

| 参数 | 含义 |
|---|---|
| `nginx -t` | test，只检查配置文件语法是否正确，**不会真的加载**；输出 `syntax is ok` + `test is successful` 才算通过 |
| `reload` | 平滑重载：读取新配置、启动新 worker、优雅退出旧 worker，**用户正在访问的连接不会断** |
| `restart` | 重启：整个服务停掉再起来，**会有短暂中断**（生产环境改配置优先用 reload） |

> 常见坑：只改了 `conf.d/*.conf` 却忘记 `nginx -t` 和 `reload`，然后一直认为"配置没生效"。**改配置的三步固定动作：改文件 → `nginx -t` → `systemctl reload nginx`。**

### 4.5 验证

浏览器访问 `http://192.168.203.48`，应看到深色渐变卡片页面。

命令行验证（不打开浏览器也行）：

```bash
curl -I http://192.168.203.48
```

| 参数 | 含义 |
|---|---|
| `curl` | 命令行 HTTP 客户端 |
| `-I` | 大写字母 i，表示只取响应头（HEAD 请求），不下载正文 |

预期看到 `HTTP/1.1 200 OK` 和 `Server: nginx/1.20.1`。

---

## 五、任务2：安装并初始化 MariaDB

### 5.1 安装与启动

```bash
# 1. 安装服务端与客户端
yum install -y mariadb-server mariadb

# 2. 启动并设置开机自启
systemctl start mariadb
systemctl enable mariadb

# 3. 确认状态
systemctl status mariadb
```

| 包名 | 作用 |
|---|---|
| `mariadb-server` | 数据库服务端，提供 `mysqld` 进程，监听 3306 |
| `mariadb` | 客户端工具，提供 `mysql` 命令 |

> 只装 `mariadb-server` 也能跑数据库，但你没有 `mysql` 命令可用，所以两个都要装。这是学生最常漏的一步（后面会报 `mysql: command not found`）。

### 5.2 安全初始化

```bash
mysql_secure_installation
```

交互过程按下面选择：

| 提示 | 你该输入 | 含义 |
|---|---|---|
| `Enter current password for root` | 直接回车 | 新装的 root 还没有密码 |
| `Set root password? [Y/n]` | `Y` | 是否设置 root 密码 |
| `New password:` | `123456` | 实训统一密码（生产环境不要这么简单） |
| `Re-enter new password:` | `123456` | 再输一遍确认 |
| `Remove anonymous users? [Y/n]` | `Y` | 删除匿名用户，否则任何人都能空账号连库 |
| `Disallow root login remotely? [Y/n]` | `Y` | 禁止 root 远程登录，降低被爆破风险 |
| `Remove test database? [Y/n]` | `Y` | 删掉自带的 test 库 |
| `Reload privilege tables now? [Y/n]` | `Y` | 刷新权限表，让前面的改动立即生效 |

> `mysql_secure_installation` 是 MariaDB 自带的安全加固脚本，做的是"删匿名用户、禁 root 远程、删测试库、设密码"这几件标准动作。生产环境这一步必做。

### 5.3 登录验证

```bash
mysql -u root -p
```

| 参数 | 含义 |
|---|---|
| `mysql` | 数据库客户端命令 |
| `-u root` | user，指定登录用户为 root |
| `-p` | password，**后面不跟密码时会在下一行提示输入**，这样密码不会留在命令历史里 |

进入 `MariaDB [(none)]>` 提示符后：

```sql
SHOW DATABASES;
EXIT;
```

| SQL | 含义 |
|---|---|
| `SHOW DATABASES;` | 列出当前所有数据库 |
| `EXIT;` | 退出客户端（也可以按 Ctrl+D） |

> 注意两点：SQL 语句**结尾必须带分号**，不带分号会一直等你继续输入；`-p` 和密码之间有空格、有写法差异，`-p123456` 是直接给密码（会进命令历史），`-p` 单写是交互输入（更安全）。

---

## 六、任务3：建库建应用账号

> 为什么不用 root 给 PHP 用？root 拥有数据库所有权限，一旦网页代码被注入，整个数据库实例就沦陷。业务程序必须用最小权限的独立账号。

```bash
mysql -u root -p
```

```sql
-- 1. 创建数据库，建库时就指定字符集，避免后面中文乱码
CREATE DATABASE testdb DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

-- 2. 创建应用账号，仅允许本机登录
CREATE USER 'lampuser'@'localhost' IDENTIFIED BY 'Lnmpuser@123456';

-- 3. 把 testdb 库的全部权限授予这个账号
GRANT ALL PRIVILEGES ON testdb.* TO 'lampuser'@'localhost';

-- 4. 刷新权限表，让授权立即生效
FLUSH PRIVILEGES;

-- 5. 确认结果
SHOW GRANTS FOR 'lampuser'@'localhost';

EXIT;
```

**逐句解释：**

| SQL 片段 | 含义 |
|---|---|
| `CREATE DATABASE testdb` | 新建名为 testdb 的数据库 |
| `DEFAULT CHARACTER SET utf8mb4` | 设置库的默认字符集为 utf8mb4，能存中文和 emoji；不写则可能继承 latin1，导致乱码 |
| `COLLATE utf8mb4_general_ci` | 排序规则，`_ci` 表示不区分大小写（case insensitive） |
| `CREATE USER 'lampuser'@'localhost'` | 建账号，`@` 后面是**允许从哪台机器登录**，`localhost` 表示只能本机 |
| `IDENTIFIED BY 'Lnmpuser@123456'` | 设置登录密码 |
| `GRANT ALL PRIVILEGES ON testdb.*` | 授予权限，`testdb.*` 表示"testdb 库下的所有表"；生产环境应只给 `SELECT,INSERT,UPDATE,DELETE` |
| `FLUSH PRIVILEGES` | 刷新内存中的权限表，让 GRANT 立即生效（某些版本会自动生效，但写上最稳） |
| `SHOW GRANTS FOR ...` | 查看某账号被授予了哪些权限，用于自查 |

**验证新账号能登录、能看到 testdb：**

```bash
mysql -u lampuser -pLnmpuser@123456 -e "SHOW DATABASES;"
```

| 参数 | 含义 |
|---|---|
| `-e` | execute，直接执行引号里的 SQL 后退出，适合脚本和快速验证 |

---

## 七、任务4：安装 PHP-FPM 并让 Nginx 转交 PHP

### 7.1 安装

```bash
# 安装 php-fpm 与数据库扩展
yum install -y php-fpm php-mysql

# 查看 PHP 版本
php-fpm -v

# 启动并设置开机自启
systemctl start php-fpm
systemctl enable php-fpm
systemctl status php-fpm
```

| 包名 | 作用 |
|---|---|
| `php-fpm` | FastCGI 进程管理器，独立运行在后台，监听 9000 端口，专门执行 PHP 代码 |
| `php-mysql` | PHP 的 MySQL/MariaDB 扩展，提供 `mysql_*`、`mysqli_*` 函数；**不装它，PHP 一定连不上库** |

| 参数 | 含义 |
|---|---|
| `php-fpm -v` | `-v` 是 version，输出版本号（CentOS7 默认 5.4.x） |
| `status php-fpm` | 查看 php-fpm 状态，正常应为 `active (running)` |

> 90% 的"数据库连不上"都是漏装 `php-mysql`。装完 php-fpm 一定要 `php -m | grep mysql` 确认扩展加载了。
>
> ```bash
> php-fpm -m | grep -i mysql
> ```
> `-m` 列出已加载的模块，`grep -i` 的 `-i` 表示忽略大小写。

### 7.2 确认 php-fpm 的监听地址

```bash
grep -nE '^listen|^user|^group' /etc/php-fpm.d/www.conf
```

预期看到：

```
user = apache
group = apache
listen = 127.0.0.1:9000
```

| 配置项 | 含义 |
|---|---|
| `listen` | php-fpm 监听的地址与端口，Nginx 要按这个地址去连它 |
| `user` / `group` | **php-fpm 执行 PHP 代码时用的系统身份**，CentOS7 默认是 `apache` |

> 这个 `user = apache` 是本章的重点：它意味着**读网页文件的是 apache 用户**，而 Nginx 的 worker 是 `nginx` 用户。两个身份都要有读权限，否则页面就是 403 或 500。详见第十一章。

### 7.3 配置 Nginx 把 .php 请求转给 php-fpm

```bash
vim /etc/nginx/conf.d/php.conf
```

写入：

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html index.php;

    location ~ \.php$ {
        fastcgi_pass   127.0.0.1:9000;
        fastcgi_index  index.php;
        fastcgi_param  SCRIPT_FILENAME  $document_root$fastcgi_script_name;
        include        fastcgi_params;
    }
}
```

**每一行的作用（这段必须逐行讲透）：**

| 指令 | 含义 |
|---|---|
| `server { }` | 定义一个虚拟主机（一个站点） |
| `listen 80` | 监听 80 端口 |
| `server_name _;` | 域名占位符。`_` 表示"没有匹配到任何具体域名时用它"，即默认站点；用 IP 直接访问也会落到这里 |
| `root /usr/share/nginx/html;` | 站点根目录，请求 `/a.html` 实际读 `/usr/share/nginx/html/a.html` |
| `index index.html index.php;` | 首页文件名顺序：先找 index.html，没有就找 index.php |
| `location ~ \.php$ { }` | 匹配规则，`~` 表示正则匹配，`\.php$` 表示以 `.php` 结尾的 URI 走这个块 |
| `fastcgi_pass 127.0.0.1:9000;` | **核心**：把 PHP 请求转给本机 9000 端口的 php-fpm，这个地址必须和 www.conf 的 `listen` 一致 |
| `fastcgi_index index.php;` | 当请求以 `/` 结尾时，默认补上 index.php |
| `fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;` | **最容易漏的一行**：传给 PHP-FPM **要执行的 PHP 文件完整路径**。`$document_root` 是 root 的值，`$fastcgi_script_name` 是请求的 URI，拼起来才是真实路径 |
| `include fastcgi_params;` | 引入 Nginx 自带的 fastcgi 参数文件（含 `QUERY_ST/RING`、`REQUEST_METHOD` 等标准变量） |

> 两个高频错误：
> 1. **漏写 `SCRIPT_FILENAME`** → php-fpm 报 `Primary script unknown`，Nginx 返回 404 或空白页。
> 2. **没写 `location ~ \.php$`** → Nginx 把 .php 当普通文件返回，浏览器**直接下载源码**（既能看到代码，又完全执行不了）。

检查并重载：

```bash
nginx -t
systemctl reload nginx
```

---

## 八、任务5：phpinfo 验证 PHP 解析

```bash
cat > /usr/share/nginx/html/phpinfo.php <<'EOF'
<?php
phpinfo();
?>
EOF
```

| 写法 | 含义 |
|---|---|
| `<?php` | PHP 代码开始标记，Nginx 靠 `.php` 后缀 + location 规则把它交给 php-fpm |
| `phpinfo()` | PHP 内置函数，输出当前 PHP 的全部配置信息（版本、扩展、路径、环境变量） |

浏览器访问 `http://192.168.203.48/phpinfo.php`。

**三种结果的诊断：**

| 现象 | 原因 | 处理 |
|---|---|---|
| 出现紫粉色大表格 | 正常 | 往下找 `mysql` / `mysqli` 模块段，确认扩展已加载 |
| 浏览器弹下载框 / 显示源码 | Nginx 没配 fastcgi 转发 | 检查 `/etc/nginx/conf.d/php.conf` 是否存在，`nginx -t && systemctl reload nginx` |
| `502 Bad Gateway` | php-fpm 没启动或端口不对 | `systemctl start php-fpm`；核对 `www.conf` 的 listen 与 `fastcgi_pass` 是否一致 |

> 安全提醒：phpinfo 会把服务器路径、PHP 版本、扩展全暴露给外网，**上线前必须删除**：
> ```bash
> rm -f /usr/share/nginx/html/phpinfo.php
> ```

---

## 九、任务6：数据库连接测试页

这是 LNMP 全链路打通的判定页。

```bash
vim /usr/share/nginx/html/db-test.php
```

```php
<?php
header('Content-Type: text/html; charset=utf-8');

// 1. 连接数据库：主机、账号、密码
$link = mysql_connect('localhost', 'lampuser', 'Lnmpuser@123456');
if (!$link) {
    die('数据库连接失败：' . mysql_error());
}

// 2. 选择数据库
mysql_select_db('testdb', $link);

// 3. 设置连接字符集，防止中文乱码
mysql_query("SET NAMES utf8mb4");

// 4. 查询一次，验证真的能读到数据
$res = mysql_query('SELECT 1 AS ok');
$row = mysql_fetch_array($res);

echo '<p>查询测试值：' . $row['ok'] . '</p>';
echo '<p>LNMP 环境打通成功</p>';

mysql_close($link);
?>
```

**逐行解释：**

| 代码 | 作用 |
|---|---|
| `header('Content-Type: text/html; charset=utf-8')` | 告诉浏览器"这是 UTF-8 的网页"，不加容易出现中文问号 |
| `mysql_connect(主机, 账号, 密码)` | 建立数据库连接，返回连接资源；失败返回 false |
| `mysql_select_db('testdb', $link)` | 选中要操作的库 |
| `mysql_query("SET NAMES utf8mb4")` | 设置**连接层**字符集，必须与库/表一致，否则中文会乱码 |
| `mysql_query('SELECT 1 AS ok')` | 执行 SQL，这里查一个常量 1 并起别名 ok，只为证明链路通 |
| `mysql_fetch_array($res)` | 从结果集取一行，返回关联数组 |
| `mysql_close($link)` | 关闭连接，释放资源 |

> `mysql_*` 系列是 PHP5 的旧扩展，PHP7 已移除。本实训用 CentOS7 自带的 PHP5.4，所以能用；但如果以后换 PHP7+ 环境，必须改成 `mysqli_*` 或 PDO。这一点要跟学生讲清楚，避免形成错误习惯。

访问 `http://192.168.203.48/db-test.php`，看到"打通成功"即完成。

**失败时按顺序排查：**

1. `systemctl status mariadb` —— 数据库起来没有
2. `php -m | grep -i mysql` —— php-mysql 扩展装了没有
3. `mysql -u lampuser -pLnmpuser@123456 -e "show databases;"` —— 账号密码权限对不对
4. `systemctl status php-fpm` —— php-fpm 活着没有
5. `tail -20 /var/log/nginx/error.log` —— Nginx 侧的真实报错

| 参数 | 含义 |
|---|---|
| `tail -20` | 显示文件最后 20 行，日志排错最常用 |

---

## 十、任务7：建表并写一个好看的新闻列表页

### 10.1 建表插数据

```bash
mysql -u root -p
```

```sql
USE testdb;

CREATE TABLE news (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    author VARCHAR(50) DEFAULT '匿名',
    content TEXT,
    create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO news (title, author, content) VALUES
('LNMP 环境搭建完成', '张三', 'Nginx + PHP-FPM + MariaDB 已全部打通。'),
('Nginx 与 Apache 的区别', '李四', 'Nginx 用事件驱动，高并发下内存占用更低。'),
('PHP-FPM 是什么', '王五', 'PHP 的 FastCGI 进程管理器，独立于 Web 服务器运行。');

SELECT id, title, author, create_time FROM news;
EXIT;
```

| 字段/语法 | 含义 |
|---|---|
| `id INT AUTO_INCREMENT PRIMARY KEY` | 自增主键，每插一行自动 +1，保证唯一 |
| `VARCHAR(100)` | 变长字符串，最多 100 个字符 |
| `TEXT` | 长文本类型，适合存正文 |
| `DEFAULT '匿名'` | 插入时不写这个字段就用默认值 |
| `DEFAULT CURRENT_TIMESTAMP` | 默认取当前时间 |
| `ENGINE=InnoDB` | 存储引擎，支持事务和行锁，生产默认选它 |
| `DEFAULT CHARSET=utf8mb4` | 表级字符集，与库保持一致 |
| `SELECT id, title, ...` | 只查需要的列，比 `SELECT *` 更清晰也更高效 |

### 10.2 写带样式的列表页

```bash
vim /usr/share/nginx/html/news.php
```

```php
<?php
header('Content-Type: text/html; charset=utf-8');

// ===== 1. 连接数据库 =====
$link = mysql_connect('localhost', 'lampuser', 'Lnmpuser@123456');
if (!$link) {
    die('连接失败：' . mysql_error());
}
mysql_select_db('testdb', $link);
mysql_query("SET NAMES utf8mb4");

// ===== 2. 查询数据 =====
$result = mysql_query("SELECT id, title, author, content, create_time FROM news ORDER BY id DESC");
if (!$result) {
    die('查询失败：' . mysql_error());
}

// ===== 3. 先把数据取到数组里，再渲染页面 =====
$rows = array();
while ($r = mysql_fetch_assoc($result)) {
    $rows[] = $r;
}
mysql_close($link);
?>
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>新闻列表 | LNMP 实训</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    font-family: "Microsoft YaHei", "PingFang SC", sans-serif;
    background: #F2F4F8;
    color: #23293D;
    padding: 48px 24px 72px;
  }
  .wrap { max-width: 860px; margin: 0 auto; }

  header {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    padding-bottom: 18px;
    border-bottom: 3px solid #2563EB;
    margin-bottom: 34px;
  }
  header h1 { font-size: 32px; letter-spacing: 1px; }
  header span { font-size: 14px; color: #7A869E; }

  .item {
    background: #FFFFFF;
    border-radius: 10px;
    padding: 26px 28px;
    margin-bottom: 18px;
    border-left: 4px solid #2563EB;
    box-shadow: 0 2px 10px rgba(20, 40, 80, 0.06);
    transition: transform .2s, box-shadow .2s;
  }
  .item:hover {
    transform: translateY(-3px);
    box-shadow: 0 10px 24px rgba(20, 40, 80, 0.12);
  }
  .item h2 { font-size: 20px; margin-bottom: 12px; color: #0D1326; }
  .item p  { font-size: 15px; line-height: 1.85; color: #55617C; }
  .item .info {
    margin-top: 16px;
    font-size: 13px;
    color: #8A94AC;
    display: flex;
    gap: 22px;
  }
  .empty {
    padding: 60px 0;
    text-align: center;
    color: #8A94AC;
    background: #FFF;
    border-radius: 10px;
  }
  footer { margin-top: 40px; text-align: center; font-size: 13px; color: #98A2B8; }
</style>
</head>
<body>
<div class="wrap">

  <header>
    <h1>新闻列表</h1>
    <span>共 <?php echo count($rows); ?> 条 · 数据来自 MariaDB</span>
  </header>

  <?php if (count($rows) == 0): ?>
    <div class="empty">暂无新闻数据</div>
  <?php else: ?>
    <?php foreach ($rows as $row): ?>
      <div class="item">
        <h2><?php echo htmlspecialchars($row['title']); ?></h2>
        <p><?php echo htmlspecialchars($row['content']); ?></p>
        <div class="info">
          <span>作者：<?php echo htmlspecialchars($row['author']); ?></span>
          <span>发布时间：<?php echo $row['create_time']; ?></span>
        </div>
      </div>
    <?php endforeach; ?>
  <?php endif; ?>

  <footer>CentOS7 LNMP 实训 · 192.168.203.48</footer>
</div>
</body>
</html>
```

浏览器访问 `http://192.168.203.48/news.php`，应看到三张带蓝色左边条的新闻卡片。

**这段代码里值得讲的技术点：**

| 写法 | 为什么这样写 |
|---|---|
| 先 `while` 把数据取到 `$rows` 数组，再输出 HTML | 避免"查询和渲染混在一起"；先取数据的好处是可以在页头显示总条数 |
| `$rows[] = $r` | PHP 数组追加语法，等价于 `array_push` |
| `htmlspecialchars()` | 把 `< > & "` 转义成实体，**防止数据库内容里的 HTML 标签破坏页面**（XSS 防护基础） |
| `foreach ($rows as $row)` | 循环输出，比 `while + mysql_fetch` 更清晰 |
| `if/else` + `endforeach` 模板写法 | PHP 与 HTML 混排的可读写法，比一堆 `echo '<div>'` 好维护 |
| `ORDER BY id DESC` | 让最新一条排在最前 |
| `count($rows)` | 统计数组元素个数，用于"共 N 条" |
| `:hover` + `translateY` | 鼠标悬停时卡片轻微上浮，提升交互质感 |

> 另一个可讲的点：`ORDER BY` 是 SQL 层排序，比取出来再用 PHP 排序高效得多。这类"能在数据库做的就别拿到 PHP 做"的思维要早点建立。

### 10.3 中文乱码的完整处理

如果页面上中文显示为 `???`，按下面四层逐步排查（缺一层都可能乱码）：

**第 1 层：数据库服务端默认字符集**

```bash
# 查看服务端字符集
mysql -u root -p -e "SHOW VARIABLES LIKE 'character_set%';"
```

若 `character_set_server` 是 `latin1`，改配置文件：

```bash
vim /etc/my.cnf
```

```ini
[mysqld]
character-set-server=utf8mb4
collation-server=utf8mb4_general_ci

[client]
default-character-set=utf8mb4

[mysql]
default-character-set=utf8mb4
```

```bash
systemctl restart mariadb
```

| 段落 | 作用 |
|---|---|
| `[mysqld]` | 服务端配置，作用于 mysqld 进程 |
| `character-set-server` | 服务端默认字符集，新建库/表不指定时继承它 |
| `[client]` | 客户端通用配置，影响命令行连接时的字符集 |
| `[mysql]` | 只作用于 `mysql` 命令行工具的配置 |

**第 2 层：库和表的字符集**

```sql
ALTER DATABASE testdb CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
ALTER TABLE news CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
```

| 语法 | 含义 |
|---|---|
| `ALTER DATABASE ... CHARACTER SET` | 改库的默认字符集（只影响之后新建的表） |
| `ALTER TABLE ... CONVERT TO` | 把已有表的**数据和结构一起转换**，这才是真正修复旧表 |

> **重要提醒**：如果数据已经存成 `???`，字符集转换**救不回来**，因为问号是写入时就丢掉了原始字节。必须 `DELETE FROM news;` 后重新插入。

**第 3 层：PHP 连接字符集**

```php
mysql_query("SET NAMES utf8mb4");
```

**第 4 层：PHP 输出与 HTML 声明**

```php
header('Content-Type: text/html; charset=utf-8');
```

```html
<meta charset="utf-8">
```

> 记忆口诀：**库表要 utf8mb4、连接要 SET NAMES、输出要 header、页面要 meta**。四层任缺一层都可能出问号。

---

## 十一、任务8：权限设置与 403/500 排错（重点）

> 这一章是 LNMP 相比 LAMP 最容易翻车的地方。因为 **Nginx 和 php-fpm 是两个不同用户身份的进程**，权限必须同时满足两边。

### 11.1 先搞清楚"谁在替你读文件"

| 进程 | 运行身份 | 负责什么 | 受什么权限约束 |
|---|---|---|---|
| Nginx master | `root` | 启动、绑定 80/443 端口 | 不受普通权限约束 |
| Nginx worker | `nginx` | **接收请求、读取静态文件（html/css/js/图片）** | 受文件 rwx 权限约束 |
| php-fpm | `apache`（CentOS7 默认） | **执行 .php 代码、读取 PHP 文件** | 受文件 rwx 权限约束 |
| MariaDB | `mysql` | 读写数据文件 | 受自身目录权限约束 |

**两条命令看清现场：**

```bash
# 看 Nginx 进程身份
ps aux | grep nginx

# 看 php-fpm 配置里指定的身份
grep -nE '^user|^group' /etc/php-fpm.d/www.conf
```

| 参数 | 含义 |
|---|---|
| `ps aux` | 列出系统所有进程；`a` 所有用户的进程，`u` 显示用户与资源占用，`x` 包含无终端的进程 |
| `grep nginx` | 过滤出包含 nginx 的行 |

正常输出会是：

```
root   1234 ... nginx: master process /usr/sbin/nginx
nginx  1235 ... nginx: worker process
```

> **关键认知**：`chmod 000` 对一个由 root 运行的进程是无效的，因为 root 无视普通 rwx 权限位。所以"我把权限设成 000，还是能访问"这种现象，根因往往是**读文件的进程本身就是 root**。反过来，如果 worker 是 nginx 用户，权限位就真实生效。

### 11.2 文件与目录应该怎么设

**标准做法：**

```bash
# 1. 目录属主给 nginx（php-fpm 若是 apache 身份，则需两组都能读）
chown -R nginx:nginx /usr/share/nginx/html

# 2. 目录 755、文件 644
find /usr/share/nginx/html -type d -exec chmod 755 {} \;
find /usr/share/nginx/html -type f -exec chmod 644 {} \;
```

| 命令 | 含义 |
|---|---|
| `chown -R nginx:nginx 路径` | 改变属主与属组；`-R` 递归（recursive），连子目录子文件一起改；`用户:组` 用冒号分隔 |
| `find ... -type d` | `-type d` 只匹配**目录** |
| `find ... -type f` | `-type f` 只匹配**普通文件** |
| `-exec chmod 755 {} \;` | 对每个找到的对象执行 chmod；`{}` 代表当前找到的路径，`\;` 是命令结束标记 |
| `chmod 755` | 属主 rwx、属组 rx、其他 rx |
| `chmod 644` | 属主 rw、属组 r、其他 r |

**为什么目录必须是 755（必须有 x）？**

目录的 `x` 权限含义是"**能不能进入这个目录**"，没有 x 就进不去，里面的文件权限再对也读不到。这是学生最容易只改文件权限、忘了改目录权限的地方。

```bash
# 用 namei 一眼看出哪一层断了
namei -l /usr/share/nginx/html/news.php
```

| 参数 | 含义 |
|---|---|
| `namei` | 逐级显示路径每一层的权限与属主 |
| `-l` | 以长格式（ls -l 风格）显示 |

输出示例：

```
drwxr-xr-x root root /
drwxr-xr-x root root /usr
drwxr-xr-x root root /usr/share
drwxr-xr-x root root /usr/share/nginx
drwxr-xr-x nginx nginx /usr/share/nginx/html
-rw-r--r-- nginx nginx /usr/share/nginx/html/news.php
```

**每一层都要有 `x`（对 others 或对 nginx 用户），任一层缺 x 就 403。** `namei -l` 是排查 403 最快的手段。

**以一个普通用户身份模拟测试：**

```bash
# 用 nginx 用户去读这个文件，模拟 worker 的真实处境
sudo -u nginx cat /usr/share/nginx/html/news.php

# 用 apache 用户去读，模拟 php-fpm 的真实处境
sudo -u apache cat /usr/share/nginx/html/news.php
```

| 参数 | 含义 |
|---|---|
| `sudo -u 用户名 命令` | 以指定用户身份执行命令；`-u` 就是 user |
| `cat 文件` | 输出文件内容，能读出来说明该用户有这个权限 |

哪一条报 `Permission denied`，就说明哪个进程缺权限。

### 11.3 需要单独给权限的四个位置

| 位置 | 为什么需要 | 设置命令 |
|---|---|---|
| `/var/log/nginx/` | Nginx 要写访问日志、错误日志 | `chown -R nginx:nginx /var/log/nginx` |
| `/var/lib/php/session/` | PHP 会话文件目录，php-fpm 要写 | `chown -R apache:apache /var/lib/php/session`（改了 php-fpm 用户则同步改） |
| 上传目录（如 `html/uploads`） | 网页要往里写文件 | `chown -R apache:apache .../uploads && chmod 775` |
| `/tmp` | PHP 上传临时文件、session 可能用它 | `chmod 1777 /tmp`（`1` 是粘滞位 sticky bit） |

> `chmod 1777` 的 `1` 是**粘滞位**：任何用户都能写这个目录，但只能删自己的文件。`/tmp` 就是这么设的。

### 11.4 如果要把 php-fpm 身份改成 nginx（推荐统一）

CentOS7 默认 php-fpm 跑 `apache`，而 Nginx 跑 `nginx`，两套身份容易乱。统一成 nginx 更清晰：

```bash
vim /etc/php-fpm.d/www.conf
```

```ini
user = nginx
group = nginx

; 如果用 socket 方式通信，还要指定 socket 的属主
listen.owner = nginx
listen.group = nginx
listen.mode = 0660
```

```bash
# 改完必须一起改 session 目录属主，否则登录态、验证码会失效
chown -R nginx:nginx /var/lib/php/session

systemctl restart php-fpm
systemctl reload nginx
```

| 配置 | 含义 |
|---|---|
| `user` / `group` | php-fpm 干活时的系统身份 |
| `listen.owner` | socket 文件属主，**Nginx 要能连这个 socket，属主就得是 nginx** |
| `listen.mode = 0660` | socket 权限，`0660` 表示只有属主和属组可读写 |
| `; 开头` | PHP-FPM 配置用分号作为注释符 |

> 教学取舍：**第一轮实训不必改**，用默认 apache 身份跑通即可；但要让学生知道"两个身份"这件事存在，并会用它排查 403/500。第二轮再统一身份。

### 11.5 403 / 500 / 502 的成因对照（排错核心表）

| 状态码 | 含义 | 在 LNMP 里的常见成因 |
|---|---|---|
| **403 Forbidden** | 服务器拒绝提供内容 | ① 目录缺 `x` 权限（最常见）② 文件缺 `r` 权限 ③ 属主/属组与进程身份不匹配 ④ SELinux 上下文不对 ⑤ 目录里没有 index 文件且禁止列目录 ⑥ `deny` 规则拦截 |
| **404 Not Found** | 文件不存在 | ① 路径写错 ② `root` 配错 ③ `SCRIPT_FILENAME` 拼错导致 php-fpm 找不到脚本 |
| **500 Internal Server Error** | PHP 执行出错 | ① PHP 语法错误 ② `php-mysql` 没装 ③ session 目录不可写 ④ 文件属主是 root 且权限 600 |
| **502 Bad Gateway** | Nginx 连不上 php-fpm | ① php-fpm 没启动 ② `fastcgi_pass` 与 `listen` 不一致 ③ socket 属主不对（用 socket 通信时） |
| **504 Gateway Timeout** | php-fpm 超时 | 脚本执行太久，或数据库查询卡死 |

**排错固定顺序：**

```text
1. 先看状态码是什么 —— 403/404/500/502 成因完全不同
2. 403 → namei -l 逐层看权限 → sudo -u nginx cat 实测 → getenforce 看 SELinux
3. 500 → tail /var/log/nginx/error.log 和 /var/log/php-fpm/www-error.log
4. 502 → systemctl status php-fpm → 核对 listen 与 fastcgi_pass
5. 404 → 核对 root 路径与 SCRIPT_FILENAME
```

| 日志路径 | 内容 |
|---|---|
| `/var/log/nginx/error.log` | Nginx 侧错误，403/404/502 的真实原因常在这里 |
| `/var/log/nginx/access.log` | 每次访问的 IP、时间、请求、状态码 |
| `/var/log/php-fpm/www-error.log` | PHP 代码层面的报错（语法错、警告） |

```bash
# 实时跟踪错误日志（改配置后边访问边看）
tail -f /var/log/nginx/error.log
```

| 参数 | 含义 |
|---|---|
| `-f` | follow，持续跟踪文件新增内容，按 Ctrl+C 退出 |

### 11.6 故意制造一次 403（实验设计）

**做法：把目录的 x 权限去掉**

```bash
# 建测试目录和首页
mkdir -p /usr/share/nginx/html/test403
echo '<h1>403 测试页面</h1>' > /usr/share/nginx/html/test403/index.html
chown -R nginx:nginx /usr/share/nginx/html/test403

# 去掉"其他人"的进入权限（755 → 700）
chmod 700 /usr/share/nginx/html/test403

ls -ld /usr/share/nginx/html/test403
```

配置一个监听 8083 的站点：

```nginx
server {
    listen 8083;
    server_name _;
    root /usr/share/nginx/html/test403;
    index index.html;
}
```

```bash
nginx -t && systemctl reload nginx
curl -I http://192.168.203.48:8083
```

**预期：`HTTP/1.1 403 Forbidden`。**

**为什么？** 目录变成 `drwx------`（属主 nginx，其他人无任何权限）。虽然属主是 nginx 且 worker 也跑 nginx，理论上能进——**注意这里有个前提**：`chmod 700` 后属主仍有 rwx，nginx 用户能进。所以如果 worker 是 nginx 且目录属主是 nginx，**仍然能访问**，不会 403。

**要做成必 403，正确改法是让"读文件的身份"不在属主里：**

```bash
# 属主保持 root，权限 700 → nginx 用户作为"其他人"进不去
chown -R root:root /usr/share/nginx/html/test403
chmod 700 /usr/share/nginx/html/test403
chmod 644 /usr/share/nginx/html/test403/index.html

curl -I http://192.168.203.48:8083     # 403 ← 正确结果
sudo -u nginx ls /usr/share/nginx/html/test403   # Permission denied ← 实证
```

**如果还是能访问，按这个顺序查：**

1. `grep '^user' /etc/nginx/nginx.conf` —— worker 是不是 `nginx`；若是 `root`，权限位对它无效，永远出不来 403
2. `ps aux | grep nginx` —— 确认 worker 真实身份
3. `systemctl reload nginx` 是否执行过
4. `getenforce` —— SELinux 是否拦截或放行
5. 确认改的是**目录**权限，不是只改了 `index.html`

> 这一节的核心教学价值：让学生亲手体会"**权限约束的是进程身份，不是文件本身**"。root 进程读文件不受 rwx 限制，这是 403 实验做不出来时最常被忽略的前提。

### 11.7 SELinux 导致的 403

即使权限全对，SELinux 开着也可能 403。检查：

```bash
getenforce
ls -Zd /usr/share/nginx/html
```

| 参数 | 含义 |
|---|---|
| `ls -Z` | 显示文件/目录的 SELinux 安全上下文（`-Z` 专用于 SELinux 标签） |
| `-d` | 只显示目录本身，不列其内容 |

正常应为 `httpd_sys_content_t`。修正：

```bash
# 给网站目录打上正确的 SELinux 标签
chcon -R -t httpd_sys_content_t /usr/share/nginx/html

# 若要做上传目录，需要可写标签
chcon -R -t httpd_sys_rw_content_t /usr/share/nginx/html/uploads

# PHP 需要通过网络连数据库时
setsebool -P httpd_can_network_connect_db 1
```

| 命令 | 含义 |
|---|---|
| `chcon` | change context，临时修改 SELinux 上下文（重启后可能被重置） |
| `-R` | 递归 |
| `-t` | 指定 type（类型标签） |
| `setsebool -P` | 设置 SELinux 布尔开关；`-P` 表示持久化（persistent），重启保留 |

> `chcon` 是临时改，`semanage fcontext` 才是永久改。实训阶段用 `chcon` 够用，但要告诉学生这个区别。

### 11.8 本章实训任务

1. 用 `namei -l` 检查 `news.php` 的每一层权限，截图保存
2. 用 `sudo -u nginx cat` 和 `sudo -u apache cat` 分别测试能否读取 `news.php`，记录结果差异
3. 故意把 `news.php` 改成 `600 root:root`，观察页面变成 403 还是 500，记录日志原文
4. 恢复正确权限（`644 nginx:nginx`），页面恢复正常
5. 在 8083 端口做一次 403 实验，写清"为什么会 403"和"为什么之前设 000 还能访问"

---

## 十二、任务9（拓展）：家乡介绍页面

结合前面学的建库、建表、查询、样式渲染，做一个完整的小站点。

### 12.1 建库建表

```bash
mysql -u root -p
```

```sql
CREATE DATABASE hometown DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;

GRANT ALL PRIVILEGES ON hometown.* TO 'lampuser'@'localhost';
FLUSH PRIVILEGES;

USE hometown;

CREATE TABLE intro (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    subtitle VARCHAR(150),
    content TEXT NOT NULL,
    image VARCHAR(200),
    sort_order INT DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO intro (title, subtitle, content, image, sort_order) VALUES
('橘子洲头', '湘江之上的城市名片', '橘子洲位于湘江中心，是长沙最具代表性的地标之一，青年毛泽东艺术雕塑矗立洲头。', 'juzizhou.jpg', 1),
('岳麓书院', '千年学府，弦歌不绝', '创建于北宋开宝九年，是中国四大书院之一，门联"惟楚有材，于斯为盛"闻名天下。', 'yuelu.jpg', 2),
('太平老街', '一条街吃遍长沙', '保留了明清街巷格局，臭豆腐、糖油粑粑、口味虾是这里的招牌。', 'taiping.jpg', 3);

SELECT id, title, sort_order FROM intro ORDER BY sort_order;
EXIT;
```

### 12.2 写页面

```bash
vim /usr/share/nginx/html/hometown.php
```

```php
<?php
header('Content-Type: text/html; charset=utf-8');

$link = mysql_connect('localhost', 'lampuser', 'Lnmpuser@123456');
if (!$link) die('连接失败：' . mysql_error());
mysql_select_db('hometown', $link);
mysql_query("SET NAMES utf8mb4");

$result = mysql_query("SELECT * FROM intro ORDER BY sort_order ASC");
if (!$result) die('查询失败：' . mysql_error());

$list = array();
while ($r = mysql_fetch_assoc($result)) $list[] = $r;
mysql_close($link);
?>
<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>我的家乡 · 长沙</title>
<style>
  * { margin:0; padding:0; box-sizing:border-box; }
  body {
    font-family:"Microsoft YaHei","PingFang SC",sans-serif;
    background:#0D1326; color:#DCE6FF;
  }
  .hero {
    height:320px;
    display:flex; flex-direction:column;
    align-items:center; justify-content:center;
    background:linear-gradient(135deg,#0D1326 0%,#1B3A7A 100%);
  }
  .hero h1 { font-size:52px; letter-spacing:6px; }
  .hero p  { margin-top:16px; font-size:15px; color:#9FB4DC; letter-spacing:2px; }
  .list { max-width:1000px; margin:-60px auto 80px; padding:0 24px; }
  .card {
    display:flex; gap:28px;
    background:#FFFFFF; color:#23293D;
    border-radius:14px; overflow:hidden;
    margin-bottom:22px;
    box-shadow:0 12px 32px rgba(0,0,0,.25);
  }
  .card .txt { flex:1; padding:30px 32px; }
  .card h2 { font-size:24px; color:#0D1326; }
  .card h3 { margin-top:8px; font-size:14px; font-weight:400; color:#2563EB; letter-spacing:1px; }
  .card p  { margin-top:16px; font-size:15px; line-height:1.9; color:#55617C; }
  .num {
    font-size:46px; font-weight:700; color:#E6ECFA;
    align-self:flex-start; padding:26px 0 0 30px;
  }
  footer { text-align:center; padding:0 0 48px; font-size:13px; color:#6C7BA0; }
</style>
</head>
<body>

<div class="hero">
  <h1>长沙</h1>
  <p>山水洲城 · 星城夜色</p>
</div>

<div class="list">
<?php foreach ($list as $i => $row): ?>
  <div class="card">
    <div class="num"><?php echo sprintf('%02d', $i + 1); ?></div>
    <div class="txt">
      <h2><?php echo htmlspecialchars($row['title']); ?></h2>
      <h3><?php echo htmlspecialchars($row['subtitle']); ?></h3>
      <p><?php echo htmlspecialchars($row['content']); ?></p>
    </div>
  </div>
<?php endforeach; ?>
</div>

<footer>数据来源：家乡介绍表 hometown.intro · 由 LNMP 动态渲染</footer>
</body>
</html>
```

访问 `http://192.168.203.48/hometown.php`。

**新增知识点：**

| 写法 | 含义 |
|---|---|
| `sprintf('%02d', $i + 1)` | 格式化输出，`%02d` 表示整数补零到两位，得到 `01`、`02` |
| `foreach ($list as $i => $row)` | 同时取**下标**和值，用下标生成序号 |
| `ORDER BY sort_order ASC` | 按自定义排序字段升序，比按 id 排序更可控 |
| 负 margin `-60px` | 把内容卡片上移压住 hero 区，形成视觉层次 |
| `flex: 1` | 让文字区自动占满剩余宽度，序号区固定宽度 |

### 12.3 若想显示真实图片

把图片放进网站目录，`image` 字段写相对路径即可：

```bash
mkdir -p /usr/share/nginx/html/hometown-img
# 上传图片到该目录后
chown -R nginx:nginx /usr/share/nginx/html/hometown-img
```

页面中把卡片改成带 `<img>`：

```php
<img src="hometown-img/<?php echo $row['image']; ?>" alt="<?php echo $row['title']; ?>"
     style="width:240px;height:100%;object-fit:cover;">
```

| 参数 | 含义 |
|---|---|
| `src` | 图片相对路径，相对于网站根目录 |
| `object-fit: cover` | 图片铺满容器并裁掉多余部分，不变形 |
| `alt` | 图片无法显示时的替代文字，也用于无障碍 |

> 图片不显示时检查：文件是否真的在目录里（`ls`）、属主是否 nginx、浏览器是否 404（看 access.log 的状态码）。

---

## 十三、常见故障排查对照表

| 现象 | 可能原因 | 排查命令 / 修复 |
|---|---|---|
| 浏览器打不开页面、一直转圈 | nginx 没启动 / 防火墙没关 | `systemctl status nginx`；`systemctl stop firewalld` |
| 访问 .php 变成下载源码 | 没有 `location ~ \.php$` 转发块 | 检查 `/etc/nginx/conf.d/php.conf`，`nginx -t` 后 `reload` |
| 502 Bad Gateway | php-fpm 没起 / 端口不匹配 | `systemctl start php-fpm`；核对 `listen` 与 `fastcgi_pass` |
| 403 Forbidden | 目录缺 x / 属主不对 / SELinux | `namei -l 路径`；`sudo -u nginx cat 文件`；`getenforce` |
| 404 Not Found | root 路径错 / SCRIPT_FILENAME 漏写 | 看 `error.log`；补 `fastcgi_param SCRIPT_FILENAME ...` |
| 500 Internal Server Error | PHP 语法错 / php-mysql 缺失 / session 不可写 | `tail /var/log/php-fpm/www-error.log`；`php -m \| grep mysql` |
| 页面空白无输出 | PHP 报错被屏蔽 | `vim /etc/php.ini` 设 `display_errors = On`，`systemctl restart php-fpm` |
| 数据库连接失败 | mariadb 停了 / 扩展没装 / 账号密码错 | `systemctl status mariadb`；`php -m \| grep mysql`；`mysql -u lampuser -p` |
| `mysql: command not found` | 只装了 server 没装 client | `yum install -y mariadb` |
| 中文显示 `???` | 四层字符集有不一致 | 见 10.3 四层排查法 |
| 页面在浏览器正常，curl 却 403 | User-Agent 被规则拦 / 目录权限 | `curl -A "Mozilla/5.0" 地址` 验证 |

> `curl -A` 的 `-A` 是 user-agent，用来模拟浏览器；有些防护规则会针对 UA 做限制，这是排查"浏览器能开、命令行走不通"的技巧。

---

## 十四、完整清理

```bash
# 1. 停服务
systemctl stop nginx
systemctl stop php-fpm
systemctl stop mariadb
systemctl disable nginx
systemctl disable php-fpm
systemctl disable mariadb

# 2. 删除测试页面（生产环境千万别留 phpinfo）
rm -f /usr/share/nginx/html/phpinfo.php
rm -f /usr/share/nginx/html/db-test.php

# 3. 恢复防火墙（生产环境必须开）
systemctl start firewalld
systemctl enable firewalld
firewall-cmd --permanent --add-service=http
firewall-cmd --reload
```

| 参数 | 含义 |
|---|---|
| `firewall-cmd --permanent` | 规则写入永久配置 |
| `--add-service=http` | 按服务名放行，http 对应 80 端口 |
| `--reload` | 重载规则使永久配置生效 |

---

4. 

