# CentOS7 Nginx 服务实训操作文档

> 适用专业：大专计算机应用 / 云计算 / 网络运维
> 建议课时：2 课时（实操为主）
> 系统环境：CentOS 7

![image-20261107112358028](CentOS7 Nginx服务实训操作文档.assets/image-20261107112358028.png)

## 一、实训环境

| 角色 | 主机名 | IP 地址 | 说明 |
|---|---|---|---|
| Nginx 服务端 | nginx-server | 192.168.203.46 | 运行 nginx 服务，被访问 |
| 测试客户端 | nginx-client | 192.168.203.47 | 浏览器 / curl 访问测试 |

> 虚拟机网络：NAT 模式，并关闭 VMware 虚拟网络编辑器自带的 DHCP，两台机器使用静态 IP。

---

## 二、实训目标

1. 掌握 Nginx 的安装、启动、停止、重载等日常服务管理命令
2. 理解 Nginx 主配置文件结构，掌握 server 块与 listen、server_name、root、index 指令
3. 独立完成修改默认首页、修改监听端口、location 路径匹配
4. 搭建两种虚拟主机：基于端口、基于域名
5. 会看 access.log 与 error.log，能独立排查 404、403 故障
6. 理解 hosts 本地域名解析的作用
7. 会做 Nginx 基础安全优化：隐藏版本号、自定义错误页、禁止访问备份文件

---

## 三、前置准备（两台机器都要做）

### 3.1 服务端 192.168.203.46

```bash
# 1. 修改主机名（重新登录后生效）
hostnamectl set-hostname nginx-server

# 2. 关闭防火墙
systemctl stop firewalld
systemctl disable firewalld

# 3. 临时关闭 SELinux（实训环境便于排错，生产环境不建议关闭）
setenforce 0
getenforce     # 返回 Permissive 表示已关闭

# 4. 测试与客户端连通性
ping -c 3 192.168.203.47
```

### 3.2 客户端 192.168.203.47

```bash
hostnamectl set-hostname nginx-client

systemctl stop firewalld
systemctl disable firewalld

ping -c 3 192.168.203.46
```

> 两台机器必须能互相 ping 通，否则后面所有测试都会失败。

---

## 四、实训任务1：Nginx 安装与基础服务管理

**操作位置**：服务端 192.168.203.46

### 4.1 安装

```bash
# 步骤1：安装 epel 扩展源（CentOS7 官方源不含 nginx）
yum install -y epel-release
# -y：自动确认，不再手动输入 y

# 步骤2：安装 nginx
yum install -y nginx

# 步骤3：查看版本，确认安装成功
nginx -v
# -v：version，只输出版本号
# 预期输出：nginx version: nginx/1.20.x
```

### 4.2 服务管理

```bash
# 启动 nginx
systemctl start nginx

# 设置开机自启
systemctl enable nginx

# 查看运行状态
systemctl status nginx
# 看到 active (running) 绿色字样表示正常运行

# 停止服务
systemctl stop nginx

# 重启服务（会断开已有连接）
systemctl restart nginx

# 平滑重载配置（推荐，不中断访问）
systemctl reload nginx
```

### 4.3 配置语法检查

```bash
nginx -t
# -t：test，检查配置文件语法
# 成功输出：
# nginx: configuration file /etc/nginx/nginx.conf test is successful
```

> **重要习惯**：任何一次修改配置之后，都必须先 `nginx -t`，确认没问题再 reload。不检查直接 reload，配置写错会导致服务直接挂掉、网站全部无法访问。

### 4.4 验证

客户端 192.168.203.47 打开浏览器访问：

```
http://192.168.203.46
```

✅ 看到 Nginx 默认欢迎页（Welcome to nginx!），说明安装成功。

---

## 五、实训任务2：修改默认网站首页

**操作位置**：服务端 192.168.203.46

默认网站根目录：`/usr/share/nginx/html/`

```bash
# 步骤1：备份原有首页（改坏了能恢复）
cp /usr/share/nginx/html/index.html /usr/share/nginx/html/index.html.bak

# 步骤2：写入自定义首页
# 中文乱码
<head>
<meta charset="utf-8">
</head>


cat > /usr/share/nginx/html/index.html <<'EOF'
<h1>欢迎访问 Nginx 默认站点</h1>
<p>服务器 IP：192.168.203.46</p>
<p>实训内容：修改默认首页</p>
EOF

# 步骤3：确认文件内容
cat /usr/share/nginx/html/index.html

# 步骤4：语法检查 + 重载
nginx -t
systemctl reload nginx
```

> 说明：只改网页文件、不改配置，理论上不重启也会生效；但实训中统一执行 reload，养成规范习惯。

### 验证

客户端刷新浏览器（按 Ctrl+F5 强制刷新，避免浏览器缓存旧页面）。

✅ 显示自己写的网页内容，任务完成。

### 恢复命令（可选）

```bash
cp /usr/share/nginx/html/index.html.bak /usr/share/nginx/html/index.html
```

---

## 六、实训任务3：修改 Nginx 监听端口

**操作位置**：服务端 192.168.203.46

目标：把默认 80 端口改成 8090。

```bash
# 步骤1：编辑主配置文件
vim /etc/nginx/nginx.conf

# 找到 server 块里的这一行：
listen 80;
# 修改为：
listen 8090;

# 步骤2：语法检查
nginx -t

# 步骤3：平滑重载
systemctl reload nginx
```

### 验证

客户端浏览器访问：

```
http://192.168.203.46:8090
```

✅ 能正常打开网页
❌ 访问 `http://192.168.203.46`（不带端口）打不开

> **高频坑**：端口不是 80 时，URL 后面必须加 `:端口号`，否则连不上。

### 恢复命令

```bash
vim /etc/nginx/nginx.conf
# 改回 listen 80;
nginx -t
systemctl reload nginx
```

---

### 开启日志功能

```
[root@ssh-server html]# mkdir -p /usr/share/nginx/logs
[root@ssh-server html]# systemctl restart nginx
```

![image-20261115113212060](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115113212060.png)

![image-20261107162154922](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107162154922.png)

```
[root@ssh-server html]# tail -f /usr/share/nginx/logs/access.log 
192.168.203.1 - - [07/Nov/2026:16:23:11 +0800] "GET /images/Default.png HTTP/1.1" 304 0 "-" "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0.0.0 Safari/537.36 Edg/157.0.0.0" "-"
```



## 七、实训任务4：location 路径匹配

**操作位置**：服务端 192.168.203.46

### 页面访问配置示例

需求：访问根路径 `/` 显示首页，访问 `/images/` 显示图片目录页面。

```bash
# 步骤1：创建 images 子目录
mkdir -p /usr/share/nginx/html/images
# -p：连同父目录一起创建，已存在不报错

# 步骤2：写根路径首页
cat > /usr/share/nginx/html/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>站点根页面 /</h1>
EOF

# 步骤3：写 images 目录页面
cat > /usr/share/nginx/html/images/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>图片目录页面 /images/</h1>
EOF

# 步骤4：修改 nginx.conf，在 server{} 内添加 location 块
vim /etc/nginx/nginx.conf
```

配置内容：

```nginx
server {
    listen 80;
    server_name _;
    root /usr/share/nginx/html;
    index index.html;

    location / {
        # 匹配所有请求，默认走 root 目录
    }

    location /images/ {
        root html;
        # 专门匹配 /images/ 开头的请求，会自动去 root/images/ 找文件
    }
}
```

```bash
# 步骤5：语法检查 + 重载
nginx -t
systemctl reload nginx
```

### 验证

`http://192.168.203.46/` → 显示"站点根页面 /"

`http://192.168.203.46/images/` → 显示"图片目录页面 /images/"

### 上传图片配置示例

`ocation` 是 Nginx 核心指令，**用来匹配客户端请求的 URI（请求路径）**，匹配成功后，就按这个 location 块里面的规则处理请求

```
[root@ssh-server ~]# cd /usr/share/nginx/
[root@ssh-server nginx]# cd html/
[root@ssh-server html]# mkdir -p images
[root@ssh-server html]# cd images/
[root@ssh-server images]# yum install lrzsz -y 
[root@ssh-server images]# rz     # 自己上传图片   
[root@ssh-server images]# ls
Default.png
[root@ssh-server images]# cd ..
[root@ssh-server html]# vim /etc/nginx/nginx.conf
server {
    listen 80;
    server_name localhost;

    location / {
        root html;
        index index.html index.htm;
    }

    #location /images/ {
    #    alias html/images/;   # 添加匹配
    #}
    location /images/ {
            root html;
        }

}

[root@ssh-server html]# systemctl restart nginx
[root@ssh-server html]# vim /etc/nginx/nginx.conf
[root@ssh-server html]# systemctl restart nginx

```

### root html

```
root html;
```

1、含义

`root` 是 Nginx 指令：**指定网站网页根目录**/usr/share/nginx

 `html` 是路径，**相对路径**，以 nginx 编译的`--prefix`为基准。 yum 安装的 nginx，prefix 是 `/usr/share/nginx` 所以：

```
root html;
等价于 root /usr/share/nginx/html;
```

👉 用户访问网站，Nginx 就去这个目录下面找网页文件。

2、请求匹配演示

配置：

```
server {
    listen 80;
    server_name localhost;
    root html;
}
```

访问 `http://192.168.203.47/index.html`

- 访问 URI：`/index.html`
- Nginx 拼接：`root路径 + URI`
- 实际去找文件：`/usr/share/nginx/html/index.html`

访问 `http://192.168.203.47/img/a.jpg`

- 去找：`/usr/share/nginx/html/img/a.jpg`

> 公式：**root + 请求的 URI**

3、对比区分（常考，和 alias 放一起对比）

- `root html;`：拼接 root + uri
- `alias /usr/share/nginx/html;`：替换 location 匹配的部分（实训拓展）

示例对比：

```
location /test {
    root html;
}
# 访问 /test/1.html → /usr/share/nginx/html/test/1.html

location /test {
    alias html;
}
# 访问 /test/1.html → /usr/share/nginx/html/1.html
```

![image-20261107160249929](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107160249929.png)

![image-20261107160340775](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107160340775.png)

![image-20261107160550091](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107160550091.png)

## 八、实训任务5：基于端口的虚拟主机

![image-20261107163718077](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107163718077.png)

| 变量                      | 含义                   | 课堂说明                                                     |
| ------------------------- | ---------------------- | ------------------------------------------------------------ |
| `$remote_addr`            | **客户端真实 IP**      | 直接发起连接的 IP；如果前面有代理，这里拿到的是代理服务器 IP，不是用户真实 IP |
| `$remote_user`            | 认证用户名             | 只有开启了 Nginx 基础账号密码认证，用户登录后才会显示用户名；没有认证就显示 `-` |
| `[$time_local]`           | 本地服务器时间         | 服务器收到请求的时间，格式 `[日/月/年:时:分:秒 时区]`        |
| `"$request"`              | 请求行                 | 包含：请求方法 + 请求 URI + 协议版本，例：`GET /index.html HTTP/1.1`，加双引号防止空格打乱日志分割 |
| `$status`                 | HTTP 响应状态码        | 200 成功、404 找不到、403 禁止访问、500 服务器错误           |
| `$body_bytes_sent`        | 发给客户端的响应字节数 | 响应体大小，**不包含响应头**；0 代表没有返回页面数据         |
| `"$http_referer"`         | 来源页面（Referer）    | 用户从哪个页面链接跳过来的；直接输入地址访问就是 `-`         |
| `"$http_user_agent"`      | UA，客户端标识         | 浏览器、curl、爬虫的标识，用来区分是 Chrome、Edge 还是 curl 命令 |
| `"$http_x_forwarded_for"` | 转发 IP（XFF）         | 代理（LVS / 反向代理）场景才会携带，记录原始客户端 IP；无代理时是 `-`，这就是 main 和 combined 最大区别 |

**操作位置**：服务端 192.168.203.46

需求：同一台服务器、同一个 IP，8081 端口对应网站 A，8082 端口对应网站 B。

### 8.1 准备站点目录

```bash
# 步骤1：创建两个网站根目录
mkdir -p /var/www/port01
mkdir -p /var/www/port02

# 步骤2：分别写入首页
cat > /var/www/port01/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>虚拟主机 port01 - 端口 8081</h1>
EOF

cat > /var/www/port02/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>虚拟主机 port02 - 端口 8082</h1>
EOF

# 步骤3：确认文件已写入
ls /var/www/port01 /var/www/port02
```

### 8.2 编写虚拟主机配置

> 规范做法：虚拟主机配置写在 `/etc/nginx/conf.d/` 目录下的独立文件里，不改动主配置。

```bash
# 新建配置文件
vim /etc/nginx/conf.d/vhost-port.conf
```

```nginx
# 自定义日志的话要在log_format main开启
server {
    listen 8081;
    root /var/www/port01;
    index index.html;
    # 新增：站点A独立日志
    access_log  /var/log/nginx/port01.access.log;
    error_log   /var/log/nginx/port01.error.log;
}

server {
    listen 8082;
    root /var/www/port02;
    index index.html;
    # 新增：站点B独立日志
    access_log  /var/log/nginx/port02.access.log;
    error_log   /var/log/nginx/port02.error.log;
}

```

### 8.3 语法检查与应用

```bash
nginx -t
systemctl reload nginx
```

### 8.4 验证

客户端浏览器访问：

- `http://192.168.203.46:8081` → 网站 A
- `http://192.168.203.46:8082` → 网站 B

命令行测试（不用打开浏览器也行）：

```bash
curl http://192.168.203.46:8081
curl http://192.168.203.46:8082
```

✅ 两个端口返回不同页面内容，基于端口的虚拟主机配置成功。

---

## 九、实训任务6：基于域名的虚拟主机（重点）

**操作位置**：服务端配置 + 客户端 hosts

需求：同一个 IP、同一个 80 端口，用 `www.ng1.test` 和 `www.ng2.test` 两个域名区分两个网站。

### 9.1 服务端：准备站点目录

```bash
mkdir -p /var/www/ng1
mkdir -p /var/www/ng2

cat > /var/www/ng1/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>域名站点 www.ng1.test</h1>
EOF

cat > /var/www/ng2/index.html <<'EOF'
<head>
<meta charset="utf-8">
</head>
<h1>域名站点 www.ng2.test</h1>
EOF
```

### 9.2 服务端：编写虚拟主机配置

```bash
vim /etc/nginx/conf.d/vhost-name.conf
```

```nginx
server {
    listen 80;
    server_name www.ng1.test;
    root /var/www/ng1;
    index index.html;
}

server {
    listen 80;
    server_name www.ng2.test;
    root /var/www/ng2;
    index index.html;
}
```

> **核心区别**：两个 server 块都监听 80 端口，靠 `server_name` 域名不同来区分站点。

```bash
nginx -t
systemctl reload nginx
```

<font color="red">这里会和前面的实训任务4页面访问配置冲突，因为走的都是80端口并且conf.d的配置文件优先加载，会导致昨晚这个虚拟主机访问后继续访问http://192.168.203.46/images/indexhtml会404，所以要注意一下，要么注释掉域名虚拟主机配置的相关内容，重新访问，或者把server_name写具体</font>

```
server {    
listen 80;    
server_name 192.168.203.46;  # 写具体就能匹配到了  
root html;    
index index.html;    
location /images/ 
{        root html;   
} 
}
```



![image-20261107171210505](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261107171210505.png)

### 9.3 客户端：配置 hosts 本地解析

**操作位置**：客户端 192.168.203.47

```bash
vim /etc/hosts
```

在文件末尾添加两行：

```
192.168.203.46   www.ng1.test
192.168.203.46   www.ng2.test
```

格式说明：`IP地址` + 空格 + `域名`，一行一条。

> **高频坑**：hosts 必须改在**客户端**上，不是服务端。改错位置的话域名访问无法成功。

### 9.4 验证

```bash
# 先验证域名能解析到正确 IP
ping -c 2 www.ng1.test

# 再用 curl 测试
curl http://www.ng1.test
curl http://www.ng2.test
```

## 添加认证信息

后面有时间再讲

## 十、实训任务7：Nginx 日志查看

**操作位置**：服务端 192.168.203.46

| 日志文件 | 记录内容 |
|---|---|
| `/var/log/nginx/access.log` | 所有正常访问记录：客户端 IP、时间、请求地址、状态码 |
| `/var/log/nginx/error.log` | 报错记录：启动失败、权限问题、404/403 等 |

```bash
# 实时跟踪访问日志（-f = follow，持续输出新增内容）
tail -f /var/log/nginx/access.log

# 实时跟踪错误日志（排错优先看这个）
tail -f /var/log/nginx/error.log

# 只看最后 20 行，不进实时模式
tail -20 /var/log/nginx/error.log
```

### 日志字段简单说明

访问日志一行大致是：

```
192.168.203.47 - - [时间] "GET / HTTP/1.1" 200 612 "-" "curl/7.29.0"
```

- 第一个是客户端 IP
- `GET /` 是请求的方法和路径
- `200` 是返回状态码
- 最后是浏览器/工具标识

### 实训操作

1. 打开一个终端执行 `tail -f /var/log/nginx/access.log`
2. 另开终端在客户端访问几个页面
3. 观察访问日志中实时新增的记录，找到自己刚才访问的条目

---

## 十一、实训任务8：故障排查实操（考试高频）

### 8.1 制造并排查 404 Not Found

**含义**：服务器找不到你要访问的文件。

```bash
# 步骤1：故意把 root 指向一个不存在的目录
vim /etc/nginx/conf.d/vhost-port.conf
# 把 root /var/www/port01; 改成 root /var/www/abc;

nginx -t
systemctl reload nginx
```

现象：访问 `http://192.168.203.46:8081` 返回 404。

排查思路（按顺序）：

```bash
# 1. 看错误日志
tail -20 /var/log/nginx/error.log

# 2. 核对配置里的 root 路径
grep root /etc/nginx/conf.d/vhost-port.conf

# 3. 确认这个目录是否真实存在
ls -ld /var/www/abc

# 4. 确认目录里的首页文件是否存在、文件名是否和 index 一致
ls /var/www/abc/
```

修复：把 root 改回正确目录，`nginx -t` 检查后 reload。

### 8.2 制造并排查 403 Forbidden

**含义**：文件存在，但服务器没有权限读取。

```bash
# 步骤1：建一个测试目录并写首页
mkdir -p /var/www/test403
cat > /var/www/test403/index.html <<'EOF'
403 测试页面
EOF

# 步骤2：故意把权限改成 000（任何用户都读不了）
chmod 000 /var/www/test403

# 步骤3：配置指向这个目录并重载
vim /etc/nginx/conf.d/vhost-port.conf
# 新增一个 server 块，listen 8083，root /var/www/test403

nginx -t
systemctl reload nginx
```

现象：访问 `http://192.168.203.46:8083` 返回 403。

排查与修复：

```bash
# 1. 看错误日志确认原因
tail -20 /var/log/nginx/error.log
# 常见：Permission denied

# 2. 查看目录权限
ls -ld /var/www/test403

# 3. 恢复正确权限（755 = 所有者可读写执行，其他人可读可执行）
chmod 755 /var/www/test403

# 4. 如果 SELinux 是开启状态，还需要修正安全上下文
chcon -R -t httpd_sys_content_t /var/www/test403
# chcon：change context，修改 SELinux 安全上下文
# -R：递归处理目录下所有文件
# -t：指定类型为 httpd_sys_content_t（Web 内容类型）
```

> 实训中已 `setenforce 0` 关闭 SELinux，所以主要排查方向是文件权限。

---

## 十二、实训任务9：Nginx 安全与优化配置（拓展）

**操作位置**：服务端 192.168.203.46

> 本节所有实训统一写在独立配置文件 `/etc/nginx/conf.d/advance.conf` 里，不改动前面已经验证过的 `vhost-port.conf`、`vhost-name.conf`，避免互相影响。
> 每改一次配置，都必须执行：

```bash
nginx -t          # 先检查语法
systemctl reload nginx
```

### 12.1 隐藏 Nginx 版本号（server_tokens）

**作用**：响应头里不再返回 Nginx 的具体版本号。攻击者常按版本号去找对应漏洞，隐藏版本号是 Web 服务安全加固的第一步。

```bash
# 步骤1：创建测试站点目录和首页
mkdir -p /var/www/adv
echo '<head><meta charset="utf-8"></head><h1>隐藏版本测试页面</h1>'
> /var/www/adv/index.html

# 步骤2：新建配置文件
vim /etc/nginx/conf.d/advance.conf
```

```nginx
server {
    listen 8084;
    root /var/www/adv;
    index index.html;

    # 关闭版本号泄露
    server_tokens off;
}
```

```bash
# 步骤3：语法检查并重载
nginx -t
systemctl reload nginx
```

**验证**：用 `curl -I` 只看响应头，不下载页面内容。

```bash
curl -I http://192.168.203.46:8084
```

![image-20261115132036503](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115132036503.png)



| 配置 | 响应头中的 Server 字段 |
|---|---|
| 未配置（默认 on） | `Server: nginx/1.20.x`（带具体版本号） |
| `server_tokens off;` | `Server: nginx`（只有名称，没有版本） |

> 参数说明：`-I` 是大写字母 i，表示只请求响应头（HEAD 请求）。
> **注意**：`server_tokens off` 只能隐藏版本号，无法彻底抹掉 `nginx` 这个词。要完全去掉 Server 字段必须重新编译 Nginx，实训不做。

### 12.2 自定义错误页面（404、500）

**作用**：默认的 Nginx 报错页很简陋，还暴露服务器品牌。企业网站会换成自己的友好提示页。

```bash
# 步骤1：创建错误页面目录和页面
mkdir -p /var/www/adv/error

cat > /var/www/adv/error/404.html <<'EOF'
<h1>页面找不到！404</h1>
<p>您访问的页面不存在，请检查地址是否正确</p>
EOF

cat > /var/www/adv/error/50x.html <<'EOF'
<h1>服务器内部错误</h1>
<p>服务暂时不可用，请稍后再试</p>
EOF
```

```bash
# 步骤2：修改 advance.conf，加上 error_page 指令
vim /etc/nginx/conf.d/advance.conf
```

```nginx
server {
    listen 8084;
    root /var/www/adv;
    index index.html;
    server_tokens off;

    # 404 走自定义页面
    error_page 404 /error/404.html;

    # 500/502/503/504 统一走 50x 页面
    error_page 500 502 503 504 /error/50x.html;
}
```

```bash
nginx -t
systemctl reload nginx
```

**验证**：访问一个不存在的地址

```
http://192.168.203.46:8084/notexist.html
```

✅ 不再显示 Nginx 默认 404 页，而是显示自己写的"页面找不到！404"。

> 参数说明：`error_page 状态码 页面路径;` —— 左边的状态码可以写多个（用空格分隔），右边的路径是相对于 `root` 的相对路径。
> `50x` 是 Nginx 的写法惯例，表示 500 系列一类错误，这里作为文件名使用没有特殊含义。

### 12.3 目录浏览 autoindex（默认必须关）

**作用**：目录里没有首页文件时，是否把目录下的文件列表展示给访问者。

```bash
# 步骤1：先把首页改名，模拟"目录里没有首页"的情况
mv /var/www/adv/index.html /var/www/adv/index.html.bak

# 步骤2：修改 advance.conf，开启目录浏览
vim /etc/nginx/conf.d/advance.conf
```

```nginx
server {
    listen 8084;
    root /var/www/adv;
    index index.html;
    server_tokens off;
    error_page 404 /error/404.html;

    # on 开启目录浏览；off 关闭（默认值就是 off）
    autoindex on;
}
```

```bash
nginx -t
systemctl reload nginx
```

**验证**：访问 `http://192.168.203.46:8084/`

✅ 看到目录里的文件清单（`index.html.bak`、`error/` 等）。

![image-20261115132252964](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115132252964.png)

```bash
# 步骤3：改成关闭，再看一次对比
vim /etc/nginx/conf.d/advance.conf
# 把 autoindex on; 改成 autoindex off;

nginx -t
systemctl reload nginx
```

❌ 关闭后再访问，不再列文件，而是返回 403 或 404。

```bash
# 步骤4：恢复首页文件
mv /var/www/adv/index.html.bak /var/www/adv/index.html
```

> **安全提醒**：目录浏览会把服务器上的文件全部暴露出去，普通业务网站**必须保持 off**（默认就是 off），只有做文件下载站时才可能临时开启。

### 12.4 禁止访问备份类文件（安全加固）

**作用**：运维改配置时常留下 `.bak`、`.old`、`.conf`、`.txt` 这类备份文件，里面可能有密码、数据库配置。用 location 正则直接拒绝外部访问。

```bash
# 步骤1：造一个"敏感"备份文件
echo "数据库密码：123456" > /var/www/adv/test.bak

# 步骤2：修改 advance.conf，加 location 正则拦截
vim /etc/nginx/conf.d/advance.conf
```

```nginx
server {
    listen 8084;
    root /var/www/adv;
    index index.html;
    server_tokens off;
    error_page 404 /error/404.html;

    # 拦截以 bak、old、conf、txt 结尾的请求
    location ~* \.(bak|old|conf|txt)$ {
        deny all;
    }
}
```

```bash
nginx -t
systemctl reload nginx
```

**验证**：

```bash
curl http://192.168.203.46:8084/test.bak
```

✅ 返回 403 Forbidden，文件内容读不到。

> 参数说明：
> - `location ~*`：`~` 表示正则匹配，`*` 表示不区分大小写，所以 `TEST.BAK` 一样会被拦。
> - `\.(bak|old|conf|txt)$`：`\.` 是转义的点（按字面匹配点），`|` 是"或"，`$` 表示结尾。
> - `deny all;`：拒绝所有来源访问，返回 403。

### 12.5 网页重定向 rewrite（302 跳转）

**作用**：访问旧地址时自动跳到新地址，比如站点改域名、老链接做跳转。

```bash
# 前提：客户端 /etc/hosts 里已经配好 www.ng1.test 解析（见实训任务6）
# 步骤1：编辑 advance.conf，把原来的 server 块整体替换成下面这一个
# （因为同一个 8084 端口不能有两个 server 块打架，直接替换最省事）
vim /etc/nginx/conf.d/advance.conf
```

```nginx
server {
    listen 8084;
    server_name _;# `_` 是一个**无效域名、占位符**，专门用来匹配**没有匹配上其他任何 server_name 的请求**，俗称**默认虚拟主机**

    # 访问本机 8084 端口时，跳转到域名 www.ng1.test
    rewrite ^/ http://www.ng1.test redirect;
}
```

```bash
nginx -t
systemctl reload nginx
```

**验证**：

```bash
curl -I http://192.168.203.46:8084
```

✅ 返回 `HTTP/1.1 302 Moved Temporarily`（或 302 Found），并带一行 `Location: http://www.ng1.test/`。

> 参数说明：
> - `rewrite ^/ 目标地址 方式;` —— 第一个参数是匹配规则，`^/` 表示"所有以 / 开头的请求"。
> - `redirect`：返回 302 临时重定向（地址以后可能还会变）。
> - 如果换成 `permanent`，则返回 301 永久重定向（地址固定不再变，浏览器会缓存跳转结果）。
> - 302 与 301 的区别是考点：**301 永久、会被浏览器缓存；302 临时、每次都会重新请求**。

![image-20261115133411417](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115133411417.png)

或者重定向到指定页面

![image-20261115133616082](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115133616082.png)

![image-20261115133906044](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115133906044.png)

![image-20261115134215332](CentOS7 Nginx服务实训操作文档（含安全优化拓展）.assets/image-20261115134215332.png)

### 12.6 本节小结与恢复

```bash
# 查看最终生效的配置
cat /etc/nginx/conf.d/advance.conf

# 实训结束删除本节配置，回到前面任务的干净状态
rm -f /etc/nginx/conf.d/advance.conf
rm -rf /var/www/adv
nginx -t
systemctl reload nginx
```

---

## 十三、完整清理与恢复（实训结束）

```bash
# 删除实训用的虚拟主机配置，恢复默认站点
rm -f /etc/nginx/conf.d/vhost-port.conf
rm -f /etc/nginx/conf.d/vhost-name.conf
rm -f /etc/nginx/conf.d/advance.conf

# 删除拓展实训造的测试目录
rm -rf /var/www/adv

# 语法检查后重载
nginx -t
systemctl reload nginx

# 客户端删除 hosts 中的测试域名（可选）
vim /etc/hosts
```

---

## 十四、实训思考题

1. `nginx -t` 的作用是什么？能不能省略直接 reload？
2. `systemctl reload nginx` 和 `systemctl restart nginx` 有什么区别？生产环境该用哪个？
3. 基于端口的虚拟主机靠哪个指令区分不同站点？基于域名的又靠哪个指令？
4. hosts 文件的作用是什么？它的优先级比 DNS 高还是低？
5. 404 和 403 分别代表什么故障？各自的排查思路是什么？
6. CentOS7 安装 Nginx 为什么需要先安装 epel-release？
7. `server_tokens off;` 的作用是什么？能不能彻底消除 Server 响应头？
8. `autoindex on` 开启之后会出现什么效果？普通业务网站是否建议开启？
9. `error_page` 指令的用途是什么？
10. location 正则中的 `~*` 符号代表什么含义？`deny all` 的作用是什么？
11. `rewrite ... redirect` 和 `rewrite ... permanent` 有什么区别？分别返回什么状态码？

---

## 十五、提交要求

1. 截图提交：
   - `nginx -v` 版本信息
   - 基于端口虚拟主机两个站点的访问截图
   - 基于域名虚拟主机两个域名的访问截图
   - 404、403 报错界面截图
   - `tail -20 /var/log/nginx/access.log` 中自己访问记录的截图
2. 拓展任务截图（选做）：
   - `curl -I` 查看关闭 `server_tokens` 前后响应头对比（`Server:` 字段差异）
   - 自定义 404 错误页面的访问截图
   - `autoindex on` 目录浏览效果截图
   - 访问 `.bak` 文件返回 403 的截图
   - `curl -I` 查看 302 跳转响应头（含 `Location`）的截图
3. 提交自己完成后的配置文件：
   - `/etc/nginx/conf.d/vhost-port.conf`
   - `/etc/nginx/conf.d/vhost-name.conf`
   - `/etc/nginx/conf.d/advance.conf`（拓展任务）

---

## 十六、实训评分参考

| 项目 | 分值 | 评分要点 |
|---|---|---|
| 环境准备 | 10 | 防火墙关闭、IP 配置正确、两台机器互通 |
| Nginx 安装与服务管理 | 10 | 安装成功、会 start/reload/status、会 nginx -t |
| 修改默认首页 | 8 | 首页替换成功、浏览器可见 |
| 修改监听端口 | 8 | 端口生效、URL 正确带端口 |
| location 路径匹配 | 8 | 两个路径返回不同内容 |
| 基于端口虚拟主机 | 15 | 两个站点独立访问、配置规范写在 conf.d |
| 基于域名虚拟主机 | 20 | 配置正确、hosts 正确、两域名分别访问成功 |
| 日志与排错 | 14 | 能看懂 access/error 日志、能定位 403/404 |
| 安全与优化配置（选做） | 5 | server_tokens、error_page、autoindex、deny、rewrite 任做 3 项 |
| 规范与习惯 | 2 | 有备份、改配置先 nginx -t |
| **合计** | **100** | |
