# CentOS7 LVS 负载均衡集群（DR 模式）实训操作文档【仅主机模式】

![image-20261130190231657](CentOS7 LVS负载均衡集群实训操作文档（修订版）.assets/image-20261130190231657.png)

>
> 建议课时：2 课时（实操为主）
> 系统环境：CentOS 7
> 工作模式：LVS-DR（直接路由）
> 调度算法：rr 轮询（拓展 wrr 加权）

---

![image-20261126211947424](CentOS7 LVS负载均衡集群实训操作文档.assets/image-20261126211947424.png)

![image-20261127144518071](CentOS7 LVS负载均衡集群实训操作文档（修订版）.assets/image-20261127144518071.png)

## 一、实训环境与 IP 规划

| 角色 | 主机名 | IP 地址 | 说明 |
|---|---|---|---|
| 调度器 Director | lvs-dir | 192.168.120.45 | 安装 ipvsadm，承载 VIP，负责分发请求 |
| 后端节点 RS1 | rs1-nginx | 192.168.120.46 | 运行 Nginx，`lo` 上绑定 VIP |
| 后端节点 RS2 | rs2-nginx | 192.168.120.47 | 运行 Nginx，`lo` 上绑定 VIP |
| 对外虚拟 IP | —— | 192.168.120.100 | 客户端唯一访问入口（VIP） |

**名词对照**

- **VIP**（Virtual IP）：虚拟 IP，对外公布的入口地址，本实验为 192.168.120.100
- **DIP**（Director IP）：调度器自身网卡的真实 IP，本实验为 192.168.120.45
- **RIP**（Real Server IP）：每台后端节点的真实 IP，本实验为 46、47

> 网络要求：三台机器在**同一网段**（DR 模式强制要求）。
> 虚拟机**强烈建议使用桥接模式**，关闭 VMware 虚拟网络编辑器自带的 DHCP，三台全部使用静态 IP。
> ⚠️ 不建议用 NAT 模式做 DR 实验：VMware 的 NAT 虚拟网卡对非本机 MAC 的应答包有额外处理，容易出现"ARP 正常但访问 VIP 超时"的诡异现象，排查成本很高。

---

## 二、实训目标

1. 理解为什么需要负载均衡集群，区分四层负载与七层负载
2. 掌握 LVS-DR 模式的工作原理
3. 会安装 ipvsadm，配置 VIP 与轮询规则
4. 独立完成双节点 Nginx 集群搭建并验证轮询
5. 理解原生 LVS **没有健康检查**，观察后端故障时的真实表现
6. 会用 `ipvsadm -Ln` 查看调度状态，能按固定顺序定位常见故障

---

## 三、前置准备（三台机器都要做）

```bash
# 1. 关闭防火墙
systemctl stop firewalld
systemctl disable firewalld

# 2. 临时关闭 SELinux
setenforce 0
getenforce          # 返回 Permissive 表示已关闭

# 3. 修改主机名（各自按角色改）
# 调度器 45：
hostnamectl set-hostname lvs-dir
# 后端 46：
hostnamectl set-hostname rs1-nginx
# 后端 47：
hostnamectl set-hostname rs2-nginx
# 改完建议重新登录或用 bash 刷新提示符
```

> 主机名在三台机器上分别执行对应的一条，不要三台都改成同一个。

### 网络连通性检查

```bash
# 在调度器 45 上分别 ping 两台后端
ping -c 3 192.168.120.46
ping -c 3 192.168.120.47

# 在两台后端上分别 ping 调度器
ping -c 3 192.168.120.45
```

参数说明：`-c 3` 表示只发 3 个包就停，不会一直 ping 下去，需要按 Ctrl+C 退出。

✅ **必须三台互相能 ping 通**，否则后面所有测试都会失败。

---

## 四、实训任务1：部署后端 Nginx 节点（RS1 / RS2）

**操作位置**：192.168.120.46 与 192.168.120.47（两台都做）

```bash
# 步骤1：安装 epel 扩展源（CentOS7 官方源不含 Nginx）
yum install -y epel-release
# -y：自动确认，不再手动输入 y

# 步骤2：安装 Nginx
yum install -y nginx

# 步骤3：启动并设置开机自启
systemctl start nginx
systemctl enable nginx

# 步骤4：确认运行状态
systemctl status nginx
# 看到 active (running) 绿色字样表示正常
```

### 4.1 关闭 Nginx 长连接（keepalive_timeout = 0，实训必做）

> **为什么必须改**：Nginx 默认 `keepalive_timeout 65`，服务端会把 TCP 连接保持 65 秒。
> 只要这条 TCP 连接不断，LVS 就不会重新调度，客户端会一直访问同一台 RS——现象和"ARP 抢答""权重大小"完全无关，是应用层长连接造成的。
> ⚠️ **仅实训环境设置为 0；生产环境禁止设为 0**，否则每次请求都要重新三次握手，开销和延迟都会明显上升。

两台 RS 都执行：

```bash
# 备份原配置，便于以后恢复
cp /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak

# 编辑主配置文件
vim /etc/nginx/nginx.conf
```

找到 `http { }` 块，把长连接时间改成 0（有就改成 0，没有就新增一行）：

```nginx
http {
    include       /etc/nginx/mime.types;
    default_type  application/octet-stream;

    # 关闭长连接：响应发送完毕立即断开 TCP
    keepalive_timeout  0;

    # 其余配置保持不变
    sendfile        on;
    server {
        listen       80;
        server_name  localhost;
        location / {
            root   /usr/share/nginx/html;
            index  index.html index.htm;
        }
    }
}
```

保存退出后重载配置：

```bash
# 先检查语法，语法错误时 reload 会失败
nginx -t

# 语法 OK 才重载（不中断服务）
nginx -s reload
```

验证是否生效（响应头里应出现 `Connection: close`）：

```bash
curl -I http://192.168.120.46
curl -I http://192.168.120.47
```

✅ 看到 `Connection: close` 说明长连接已关闭，后面每次 curl 都会是新建 TCP 连接，LVS 才能真正做 rr 轮询。

> 恢复原配置：`cp /etc/nginx/nginx.conf.bak /etc/nginx/nginx.conf && nginx -t && nginx -s reload`

### 4.2 写不同首页（关键，用于观察轮询）

```bash
# 在 RS1（192.168.120.46）上执行
cat > /usr/share/nginx/html/index.html <<'EOF'
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RS1 节点</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            font-family: "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: #333;
        }
        .card {
            background: #fff;
            border-radius: 16px;
            padding: 48px 64px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.25);
            animation: fadeIn 0.6s ease;
        }
        .badge {
            display: inline-block;
            background: #667eea;
            color: #fff;
            font-size: 14px;
            padding: 6px 16px;
            border-radius: 999px;
            letter-spacing: 1px;
            margin-bottom: 20px;
        }
        h1 { font-size: 28px; margin-bottom: 12px; color: #2d3748; }
        .ip {
            font-family: Consolas, Monaco, monospace;
            font-size: 18px;
            color: #764ba2;
            background: #f3f0ff;
            padding: 8px 18px;
            border-radius: 8px;
            display: inline-block;
        }
        .tip { margin-top: 24px; font-size: 13px; color: #a0aec0; }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(16px); }
            to   { opacity: 1; transform: translateY(0); }
        }
    </style>
</head>
<body>
    <div class="card">
        <span class="badge">NODE · RS1</span>
        <h1>这是 RS1 节点</h1>
        <div class="ip">192.168.120.46</div>
        <p class="tip">刷新页面可观察负载均衡轮询效果</p>
    </div>
</body>
</html>
EOF

# 在 RS2（192.168.120.47）上执行
cat > /usr/share/nginx/html/index.html <<'EOF'
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>RS2 节点</title>
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            font-family: "PingFang SC", "Microsoft YaHei", "Helvetica Neue", Arial, sans-serif;
            background: linear-gradient(135deg, #f6d365 0%, #fda085 100%);
            color: #333;
        }
        .card {
            background: #fff;
            border-radius: 16px;
            padding: 48px 64px;
            text-align: center;
            box-shadow: 0 20px 60px rgba(0, 0, 0, 0.25);
            animation: fadeIn 0.6s ease;
        }
        .badge {
            display: inline-block;
            background: #fda085;
            color: #fff;
            font-size: 14px;
            padding: 6px 16px;
            border-radius: 999px;
            letter-spacing: 1px;
            margin-bottom: 20px;
        }
        h1 { font-size: 28px; margin-bottom: 12px; color: #2d3748; }
        .ip {
            font-family: Consolas, Monaco, monospace;
            font-size: 18px;
            color: #e07b39;
            background: #fff5ec;
            padding: 8px 18px;
            border-radius: 8px;
            display: inline-block;
        }
        .tip { margin-top: 24px; font-size: 13px; color: #a0aec0; }
        @keyframes fadeIn {
            from { opacity: 0; transform: translateY(16px); }
            to   { opacity: 1; transform: translateY(0); }
        }
    </style>
</head>
<body>
    <div class="card">
        <span class="badge">NODE · RS2</span>
        <h1>这是 RS2 节点</h1>
        <div class="ip">192.168.120.47</div>
        <p class="tip">刷新页面可观察负载均衡轮询效果</p>
    </div>
</body>
</html>
EOF
```

> 两台首页内容**必须不同**，否则后面轮询测试看不出效果。
> `>` 是覆盖写入，会把原来 Nginx 默认欢迎页替换掉。

### 4.3 单机验证

在调度器 45 上直接访问两台后端的**真实 IP**（注意不是 VIP）：

```bash
curl http://192.168.120.46
curl http://192.168.120.47
```

✅ 分别返回"这是 RS1 节点…"和"这是 RS2 节点…"，说明两台 Nginx 都正常，可以进入下一任务。

---

## 五、实训任务2：RS 节点配置 lo 网卡 VIP + ARP 抑制 + 关闭 rp_filter（DR 模式核心）

![image-20261126180102665](CentOS7 LVS负载均衡集群实训操作文档.assets/image-20261126180102665.png)

![image-20261126181228787](CentOS7 LVS负载均衡集群实训操作文档.assets/image-20261126181228787.png)

![image-20261126181648640](CentOS7 LVS负载均衡集群实训操作文档.assets/image-20261126181648640.png)



**操作位置**：192.168.120.46 与 192.168.120.47（两台都必须做）

> 这一章是 DR 模式最关键、也最容易做错的地方。三个小节**全部做完**，少做一个轮询或访问就会出问题。

### 5.1 在 lo 回环网卡绑定 VIP

```bash
ip addr add 192.168.120.100/32 dev lo
```

参数说明：

| 部分 | 含义 |
|---|---|
| `ip addr add` | 给网卡添加一个 IP 地址 |
| `192.168.120.100` | VIP 地址 |
| `/32` | 掩码 32 位，表示"只有这一个地址"，不参与网段广播 |
| `dev lo` | 指定绑到 lo 回环网卡，不绑业务网卡 |

> **为什么绑在 lo 上**：DR 模式下每个 RS 本地都要"认得"VIP，才能接收目的地址是 VIP 的包；但 VIP 只能对外表现为调度器持有，所以后端把它绑在回环网卡上，不对外宣告。
> **掩码必须是 `/32`**：写成 `/24` 会让内核认为 VIP 属于 192.168.120.0/24 网段，参与网段广播和路由计算，极易诱发 ARP 抢答。

### 5.2 抑制 ARP 响应（核心）

```bash
# 抑制 ARP 应答（all 是全局开关，作用于所有网卡，最重要）
echo "1" > /proc/sys/net/ipv4/conf/all/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/all/arp_announce

# 同时对 lo、业务网卡单独设置（更保险）
echo "1" > /proc/sys/net/ipv4/conf/lo/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/lo/arp_announce
echo "1" > /proc/sys/net/ipv4/conf/ens33/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/ens33/arp_announce
```

参数说明：

| 参数 | 取值 | 作用 |
|---|---|---|
| `arp_ignore` | `1` | 只回答"目标 IP 就是自己网卡 IP"的 ARP 请求，不去回答 VIP 的询问 |
| `arp_announce` | `2` | 对外发送 ARP 时使用最严格的源地址选择，不主动宣告 VIP |

> ⚠️ **注意取值生效规则**：同一张网卡，内核取 `all` 与该网卡自身参数中**更严格（更大）的那个值**生效。
> 所以只设 `all` 也能管住 ens33，但如果 `cat .../conf/ens33/arp_ignore` 还显示 0 也不要慌，实际生效值已经是 1。为了让检查结果一目了然、避免误导，本实验直接把 lo 和 ens33 也一起写上。

> **不做会怎样**：局域网里有人问"VIP 192.168.120.100 的 MAC 是谁"，调度器和两台 RS 会抢着回答，交换机 ARP 表被反复改写，流量直接乱套、轮询失效，严重时整个 VIP 访问不通。这也是学生踩坑率最高的一步。

### 5.3 关闭反向路由过滤 rp_filter（DR 模式必须配置，漏做必然访问超时）

```bash
# 两台 RS 都执行：关闭严格反向路由校验
echo "0" > /proc/sys/net/ipv4/conf/all/rp_filter
echo "0" > /proc/sys/net/ipv4/conf/ens33/rp_filter
echo "0" > /proc/sys/net/ipv4/conf/lo/rp_filter
```

参数说明：

| 参数 | 取值 | 说明 |
|---|---|---|
| `rp_filter` | `1`（CentOS7 部分系统默认） | 严格模式，校验入包的源地址是否"原路可回"，路由不对称就丢包 |
| `rp_filter` | `0` | 关闭校验，DR 的应答包才能正常发出 |

> **为什么 DR 必须关掉**：DR 模式里客户端 → 调度器 → RS，而 RS 的应答**直接回给客户端，不经过调度器**，进出路径天然不对称。
> `rp_filter=1` 时内核判定"这个包从 ens33 进、却要从别的方向回"，直接把 RS 的 SYN+ACK 应答包丢弃。
> **典型现象**：ARP 完全正常（VIP 的 MAC 已经是调度器的）、ipvs 规则正确、nginx 也正常，但客户端访问 VIP 一直连接超时 —— 十有八九就是这里没做。

### 5.4 验证配置

```bash
# 确认 VIP 已绑在 lo 上
ip addr show lo
# 输出中应该能看到 inet 192.168.120.100/32

# 确认 ARP 抑制参数已生效（两台 RS 都要看）
cat /proc/sys/net/ipv4/conf/all/arp_ignore
cat /proc/sys/net/ipv4/conf/all/arp_announce
cat /proc/sys/net/ipv4/conf/ens33/arp_ignore
cat /proc/sys/net/ipv4/conf/ens33/arp_announce
# 应分别输出 1 和 2

# 确认 rp_filter 已关闭
cat /proc/sys/net/ipv4/conf/all/rp_filter
cat /proc/sys/net/ipv4/conf/ens33/rp_filter
# 应输出 0
```

### 5.5 让配置重启后仍然有效（推荐做）

上面的做法重启机器就丢失，可以写进启动脚本：

```bash
# 编辑开机自启脚本（注意要先给执行权限）
vim /etc/rc.d/rc.local
```

写入以下内容：

```bash
#!/bin/bash
# DR 模式 RS 开机自动配置
ip addr add 192.168.120.100/32 dev lo

# ARP 抑制
echo "1" > /proc/sys/net/ipv4/conf/all/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/all/arp_announce
echo "1" > /proc/sys/net/ipv4/conf/lo/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/lo/arp_announce
echo "1" > /proc/sys/net/ipv4/conf/ens33/arp_ignore
echo "2" > /proc/sys/net/ipv4/conf/ens33/arp_announce

# 关闭反向路由校验
echo "0" > /proc/sys/net/ipv4/conf/all/rp_filter
echo "0" > /proc/sys/net/ipv4/conf/ens33/rp_filter
echo "0" > /proc/sys/net/ipv4/conf/lo/rp_filter
```

```bash
# 1) 给执行权限，否则开机不执行
chmod +x /etc/rc.d/rc.local

# 2) 开启 rc-local 服务（CentOS7 默认是关闭状态！只加权限也不生效）
systemctl enable rc-local
systemctl start rc-local
systemctl status rc-local
```

参数说明：`chmod +x` 是给文件加可执行权限。但 **CentOS7 里 `rc-local.service` 默认是 disabled**，只加权限而服务没开，重启后脚本照样不跑，这是常见的第二个坑。

> 可以用 `reboot` 重启验证一次：`ip addr show lo`、`cat /proc/sys/net/ipv4/conf/all/rp_filter` 能自动恢复即配置成功。

---

## 六、实训任务3：调度器安装 ipvsadm 并配置规则

**操作位置**：调度器 192.168.120.45

### 6.1 安装 ipvsadm

```bash
yum install -y ipvsadm

# 确认安装成功（能输出版本和规则数即为成功）
ipvsadm -L -n
```

### 6.2 在调度器网卡上配置 VIP

```bash
# 先查看本机网卡名称（通常是 ens33 或 eth0）
ip addr

# 绑定 VIP 到业务网卡（注意这里不是 lo）
ip addr add 192.168.120.100/32 dev ens33
```

参数说明：

- `/32`：VIP 是**虚拟单点地址**，掩码用 32 位，表示"只有这一个地址"，不参与网段广播。
  调度器与本网段的正常通信由它自己的真实 IP（192.168.120.45/24）负责，VIP 不需要再带网段信息。
  > ❌ 这里**不要**写 `/24`：写 `/24` 内核会额外生成一条 192.168.120.0/24 的本地路由并参与广播，明显增大与 RS 抢 ARP 的概率，是实验中最容易引发怪异故障的写法。
  > ✅ 调度器 VIP 与 RS 的 lo VIP 统一都用 `/32`。
- `dev ens33`：实际网卡名，以 `ip addr` 输出为准，网卡名写错会报 `Cannot find device`

### 6.3 添加 LVS 集群规则

```bash
# 第一步：新建一个集群（虚拟服务）
ipvsadm -A -t 192.168.120.100:80 -s rr

# 第二步：往集群里添加两台后端 RS，DR 模式
ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.46 -g 
ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.47 -g 
```

| 参数 | 全称 / 含义 | 说明 |
|---|---|---|
| `-A` | Add virtual service | **新建**一个集群入口（大写 A） |
| `-a` | add real server | 往已有集群里**添加**后端节点（小写 a） |
| `-t` | TCP | 指定后面是 IP:端口 的 TCP 服务 |
| `192.168.120.100:80` | 虚拟服务地址 | VIP + 对外端口 |
| `-s rr` | scheduler | 指定调度算法，rr = 轮询 |
| `-r` | real server | 指定后端真实服务器地址 |
| `-g` | gateway | DR 模式（直接路由），NAT 模式用 `-m`，TUN 用 `-i` |

> **高频错误**：`-A` 和 `-a` 大小写写反。写错会报 "Virtual service already exists" 或加节点失败，注意区分。

### 6.4 查看规则是否配置成功

```bash
ipvsadm -Ln
```

参数说明：

- `-L`：list，列出当前所有规则
- `-n`：numeric，直接显示数字 IP 和端口，不做域名反解（不加会卡几秒等 DNS）

预期输出大致为：

```
IP Virtual Server version 1.2.1 (size=4096)
Prot LocalAddress:Port Scheduler Flags
  -> RemoteAddress:Port           Forward Weight ActiveConn InActConn
TCP  192.168.120.100:80 rr
  -> 192.168.120.46:80            Route   1      0          0
  -> 192.168.120.47:80            Route   1      0          0
```

✅ 看到两条 `->` 记录、Scheduler 为 rr、Forward 为 Route，说明规则配置成功。

> 如果看不到规则，用 `ipvsadm -C` 清空后重新执行 6.3 的三条命令。

### 6.5 检查调度器自身的 ARP 参数（调度器与 RS 配置相反）

```bash
# 调度器必须正常响应 VIP 的 ARP，这两项应为 0
cat /proc/sys/net/ipv4/conf/ens33/arp_ignore
cat /proc/sys/net/ipv4/conf/ens33/arp_announce
```

预期都是 `0`。

> ⚠️ **千万不要把后端 RS 的 ARP 抑制参数套到调度器上**：调度器如果 `arp_ignore=1`，它就不再回答 VIP 的 ARP 请求，全网没人应答 VIP，客户端直接"无法访问目标主机"。

---

## 七、实训任务4：客户端访问 VIP 验证轮询

**操作位置**：**一台独立客户端**（Windows 物理机、另一台 Linux 虚拟机均可）

> ⚠️ **不要直接在调度器 45 本机上 curl VIP 做验证**。
> DR 模式下 RS 的应答包绕过调度器直接回客户端，而调度器自己发起请求时，这个应答包会被送回到调度器本机内核，内核无法匹配本地连接，直接丢弃 —— 表现为"调度器本机 curl VIP 一直超时"，但用别的机器访问却完全正常。这是 DR 的经典误导现象，不代表集群故障。

### 7.1 命令行验证（推荐，结果最直观）

Linux 客户端：

```bash
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
```

Windows 客户端（PowerShell）：

```powershell
curl 192.168.120.100
curl 192.168.120.100
curl 192.168.120.100
```

> 若客户端有连接复用，可加 `-H "Connection: close"` 强制每次新建连接：
> `curl -H "Connection: close" http://192.168.120.100`

✅ **预期结果**：返回内容在"这是 RS1 节点…"和"这是 RS2 节点…"之间交替出现，例如：

```
这是 RS1 节点 192.168.120.46
这是 RS2 节点 192.168.120.47
这是 RS1 节点 192.168.120.46
这是 RS2 节点 192.168.120.47
```

❌ **如果 4 次都返回同一台**，按下面顺序排查（**不要只看 ARP**）：

1. Nginx 的 `keepalive_timeout` 是否为 0（`curl -I` 看响应头有没有 `Connection: close`）
2. 客户端是否在复用长连接（换成多开窗口的 curl 再测）
3. 两台 RS 的 `arp_ignore/arp_announce` 是否 1/2，VIP 的 MAC 是否等于调度器 MAC（客户端执行 `arp -a`）

### 7.2 浏览器验证

浏览器访问 `http://192.168.120.100`，反复刷新。

✅ 页面内容在 RS1、RS2 之间交替。

> ⚠️ 浏览器有自己的 HTTP 长连接池，即使按 Ctrl+F5 也**可能复用已有 TCP 连接**，只要连接不断就会一直命中同一台节点。
> 因此"浏览器刷新一直显示 RS1"不等于轮询失效，正式验证以 7.1 的 curl 结果为准。

### 7.3 查看调度统计

```bash
# 在调度器 45 上执行，观察连接数分配
ipvsadm -Ln --stats
# --stats：显示每台 RS 累计收到的连接数和字节数
```

✅ 两台 RS 的 Conns 数值应该接近，说明分配均匀。

---

## 八、实训任务5：后端故障时的真实表现（理解原生 LVS 无健康检查）

> **重要概念**：原生 `ipvsadm` 的 LVS **没有健康检查机制**。
> 它不会主动探测后端存活，也不会把故障 RS 从规则列表里删除。规则里的两条记录会一直在。
> 它只是把请求照样轮询发给 RS1，RS1 握手失败，内核再快速重试分配到下一台可用节点，客户端因此仍然能拿到页面。
> 想要"自动探测 + 剔除故障节点"，需要额外的健康检查组件（如 `keepalived`），这是后续课程内容。

### 8.1 模拟 RS1 故障

```bash
# 在 RS1（192.168.120.46）上执行
systemctl stop nginx
```

### 8.2 客户端连续访问

```bash
# 在独立客户端执行
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
```

✅ **预期结果**：客户端最终拿到的都是"这是 RS2 节点 192.168.120.47"，不会出现报错页面。

> 注意现象本质：**不是 RS1 被"剔除"了，而是分给 RS1 的连接握手失败后被重试到 RS2**，所以可能偶尔感觉"慢一下"。

### 8.3 观察规则列表，验证"没有剔除"

```bash
# 在调度器 45 上执行
ipvsadm -Ln
```

✅ **预期结果**：**192.168.120.46 这条记录依然在列表里**，Weight 还是 1，只是 ActiveConn/InActConn 不再增长。

> 这一步就是本任务的核心结论：原生 LVS 规则不会自动删除故障节点，它靠的是失败重试，不是健康检查。

### 8.4 恢复 RS1

```bash
# 在 RS1（192.168.120.46）上执行
systemctl start nginx

# 回到客户端，稍等几秒再测试
curl http://192.168.120.100
curl http://192.168.120.100
```

✅ **预期结果**：两台节点重新开始轮流返回，因为规则一直在，服务一恢复就自动参与轮询。

---

## 九、实训任务6（拓展）：改为 wrr 加权轮询

需求：RS1 性能更好，给它 2 倍权重。

```bash
# 方法一：新增集群时直接指定算法
ipvsadm -C                                    # 先清空原有规则
ipvsadm -A -t 192.168.120.100:80 -s wrr
ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.46 -g -w 2
ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.47 -g -w 1
```

参数说明：

- `-C`：clear，清空所有已有规则（相当于重置）
- `-s wrr`：weighted round robin，加权轮询
- `-w 2`：weight 权重为 2，表示这台机器承担 2 份流量
- `-w 1`：权重为 1，承担 1 份流量

```bash
# 方法二：在已有规则上直接改权重
ipvsadm -e -t 192.168.120.100:80 -r 192.168.120.46 -g -w 2
# -e：edit 修改已有节点配置
```

### 验证

```bash
ipvsadm -Ln
# Weight 列应显示 2 和 1

# 连续访问 6 次
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
curl http://192.168.120.100
```

✅ **预期结果**：6 次里 RS1 大约出现 4 次、RS2 出现 2 次，比例接近 2:1。

> 说明：加权轮询按比例分配，不保证每次严格顺序，观察多次后的比例即可。

---

## 十、常用管理与排错命令

| 命令 | 作用 |
|---|---|
| `ipvsadm -Ln` | 列出所有 LVS 规则（数字形式） |
| `ipvsadm -Ln --stats` | 显示每台 RS 的连接数、流量统计 |
| `ipvsadm -L --timeout` | 查看 LVS 连接空闲超时（默认 900/120/300 秒） |
| `ipvsadm --set 1 1 1` | 调小连接空闲超时，加速回收旧连接（**不能填 0，0 表示不修改**） |
| `ipvsadm -C` | 清空所有规则（重置） |
| `ipvsadm -d -t 192.168.120.100:80 -r 192.168.120.46` | 删除指定后端节点 |
| `ipvsadm -e -t ... -r ... -w N` | 修改指定节点权重 |
| `ip addr show lo` | 检查 RS 上 VIP 是否绑在回环网卡 |
| `ip addr` | 检查调度器 VIP 是否绑在业务网卡 |
| `cat /proc/sys/net/ipv4/conf/all/arp_ignore` | 检查 ARP 抑制是否生效（应为 1） |
| `cat /proc/sys/net/ipv4/conf/all/rp_filter` | 检查反向路由校验是否关闭（应为 0） |
| `curl -I http://192.168.120.46` | 看响应头是否 `Connection: close`（验证 Nginx 长连接已关闭） |
| `tcpdump -i ens33 tcp port 80` | 在 RS 上抓包，看请求进来后有没有发出 SYN+ACK |

---

## 十一、故障排查对照表

| 现象 | 可能原因 | 排查与修复 |
|---|---|---|
| **刷新一直只访问同一台** | ① Nginx `keepalive_timeout` 未关 ② 客户端复用长连接 ③ RS 的 ARP 抑制没生效 | ① 改成 0 并 reload ② 用 curl 多开或加 `Connection: close` ③ 两台 RS 上 `cat` 确认 1/2 |
| **ARP 正常、规则正常、nginx 正常，但访问 VIP 连接超时** | **RS 未关闭 `rp_filter`**，应答包被内核丢弃 | 两台 RS 执行 `echo 0 > /proc/sys/net/ipv4/conf/all/rp_filter` 和 `ens33` 的 rp_filter，再用 `tcpdump` 确认有 SYN+ACK |
| **访问 VIP 超时、完全不通** | 调度器没配 VIP，或 VIP 配错网卡，或调度器误设了 arp_ignore=1 | `ip addr` 看 ens33 上有没有 192.168.120.100；`cat /proc/sys/net/ipv4/conf/ens33/arp_ignore` 应为 0 |
| **ping VIP 提示"来自 xxx 的回复：无法访问目标主机"** | 客户端本机回显，说明全网无人应答 VIP 的 ARP | 按上一条排查调度器 VIP 与 ARP 参数 |
| **在调度器本机 curl VIP 超时，别的机器正常** | DR 固有现象，应答包绕过调度器 | 属正常，换独立客户端验证 |
| **访问 VIP 返回 404 / 502** | 后端 Nginx 没启动，或首页文件不对 | 在两台 RS 上 `systemctl status nginx`，`curl` 真实 IP |
| **规则加了，`ipvsadm -Ln` 看不到** | 命令参数写错、IP 或端口打错 | `ipvsadm -C` 清空后按标准命令重新加一遍 |
| **`ip addr add` 报 Cannot find device** | 网卡名写错（实际不是 ens33） | 用 `ip addr` 查出真实网卡名再执行 |
| **`-A` 报 Virtual service already exists** | 集群已存在 | 先 `ipvsadm -C` 清空，或 `ipvsadm -e` 修改而不是 `-A` |
| **只有 IP 能访问，curl 卡住很久** | DNS 反解超时 | 用 `ipvsadm -Ln` 而不是 `-L`，或 curl 加 `--connect-timeout 3` |
| **重启以后集群/ARP/VIP 全没了** | 配置是临时的，重启不保留 | 重做任务2、任务3；rc.local 要加执行权限**并且 `systemctl enable rc-local`** |
| **`ip addr del 192.168.120.100/24` 报错找不到地址** | 添加时用的是 `/32`，删除时掩码不一致 | 删除命令的掩码要与添加时一致：`ip addr del 192.168.120.100/32 dev ens33` |

### 排错固定顺序（记住这个流程）

```text
1. 三台机器互相能 ping 通吗？                    → 不通查网络、防火墙
2. 调度器 ens33 上有 VIP 吗？                    → ip addr
3. 两台 RS 的 lo 上有 VIP 吗？                   → ip addr show lo
4. 两台 RS 的 arp_ignore/announce 值是 1/2 吗？   → cat /proc/sys/net/ipv4/conf/all/...
5. 两台 RS 的 rp_filter 是 0 吗？                 → cat /proc/sys/net/ipv4/conf/all/rp_filter
6. 两台 RS 的 Nginx 服务在跑吗？                  → systemctl status nginx
7. 两台 RS 的 Nginx 长连接关了吗？                → curl -I，看 Connection: close
8. 调度器上的规则加对了吗？                       → ipvsadm -Ln
9. 用独立客户端（不是调度器本机）访问 VIP 测试
```

---

## 十二、完整清理与恢复（实训结束）

```bash
# 调度器 45：清空所有 LVS 规则
ipvsadm -C

# 调度器 45：移除 VIP（网卡名按实际情况改，掩码必须与添加时一致：/32）
ip addr del 192.168.120.100/32 dev ens33

# 两台 RS（46、47）：移除 lo 上的 VIP
ip addr del 192.168.120.100/32 dev lo

# 两台 RS：恢复 ARP 参数为系统默认 0
echo "0" > /proc/sys/net/ipv4/conf/all/arp_ignore
echo "0" > /proc/sys/net/ipv4/conf/all/arp_announce
echo "0" > /proc/sys/net/ipv4/conf/lo/arp_ignore
echo "0" > /proc/sys/net/ipv4/conf/lo/arp_announce
echo "0" > /proc/sys/net/ipv4/conf/ens33/arp_ignore
echo "0" > /proc/sys/net/ipv4/conf/ens33/arp_announce

# 两台 RS：恢复 rp_filter 默认值 1
echo "1" > /proc/sys/net/ipv4/conf/all/rp_filter
echo "1" > /proc/sys/net/ipv4/conf/ens33/rp_filter

# 两台 RS：恢复 Nginx 原配置（长连接 65）
cp /etc/nginx/nginx.conf.bak /etc/nginx/nginx.conf
nginx -t && nginx -s reload

# 如果之前写了 rc.local，恢复内容或注释掉，并关闭 rc-local 服务
vim /etc/rc.d/rc.local
systemctl disable rc-local
```

参数说明：`ip addr del` 是删除指定网卡上的指定 IP，与 `add` 对应；**删除时的掩码要与添加时一致**，用 `/24` 删 `/32` 添加的地址会报 `RTNETLINK answers: Cannot assign requested address`。

---

## 十三、实训思考题

1. 客户端应该访问哪个 IP：调度器的真实 IP 还是 VIP？为什么？
2. LVS 四层负载和 Nginx 七层负载有什么区别？各自适合什么场景？
3. DR 模式下，为什么后端 RS 也要配置 VIP？为什么必须绑在 `lo` 上而不是业务网卡？
4. `arp_ignore` 和 `arp_announce` 两个参数分别解决什么问题？不配置会有什么现象？
5. DR 模式为什么必须把 `rp_filter` 设为 0？如果保持默认 1，现象是什么？
6. `-A` 和 `-a`、`-g` 和 `-m` 分别代表什么？
7. `ipvsadm --set` 的超时参数能不能填 0？填 0 和填 1 有什么区别？
8. Nginx 的 `keepalive_timeout` 会怎样影响 LVS 的轮询结果？生产环境能设成 0 吗？
9. 停掉 RS1 的 Nginx 后，`ipvsadm -Ln` 里 RS1 的记录还在不在？这说明了原生 LVS 的什么特性？
10. 如果 RS1 宕机，客户端访问会受影响吗？为什么？
11. 目前只有一台调度器，如果这台调度器也挂了会怎样？该如何解决？（下节课内容）

---

## 十四、提交要求

1. 截图提交：
   - 两台 RS 上 `ip addr show lo` 显示 VIP 的截图
   - 两台 RS 上 `cat /proc/sys/net/ipv4/conf/all/arp_ignore` 返回 1 的截图
   - 两台 RS 上 `cat /proc/sys/net/ipv4/conf/all/rp_filter` 返回 0 的截图
   - 两台 RS 上 `curl -I` 本机显示 `Connection: close` 的截图
   - 调度器上 `ipvsadm -Ln` 显示两条 RS 规则的截图
   - 客户端连续 4 次 curl 返回不同节点内容的截图（轮询验证）
   - 停掉 RS1 后 curl 全部返回 RS2、且 `ipvsadm -Ln` 中 RS1 仍在列表的截图（理解无健康检查）
   - 拓展任务：`ipvsadm -Ln --stats` 显示两台 RS 连接数分布的截图
2. 提交自己整理的操作记录（每条命令 + 执行结果）。

---

## 十五、实训评分参考

| 项目 | 分值 | 评分要点 |
|---|---|---|
| 环境准备 | 10 | 三台互通、防火墙与 SELinux 已关闭、主机名正确 |
| 后端 Nginx 部署 | 10 | 两台都装好并运行，首页内容不同，`keepalive_timeout` 已设为 0 并验证 `Connection: close` |
| RS 配置 lo VIP + ARP 抑制 + rp_filter | 25 | VIP 正确绑在 lo 且为 `/32`，6 个 ARP 参数为 1/2，rp_filter 为 0，两台都做 |
| 调度器 ipvsadm 配置 | 20 | 装好 ipvsadm、VIP 用 `/32` 绑对网卡、调度器 arp 参数为 0、规则正确、`-Ln` 能看到两条节点 |
| 轮询验证 | 15 | 用独立客户端 curl 连续访问能交替返回两台节点内容 |
| 故障表现分析 | 10 | 停 RS1 后客户端仍拿到 RS2 页面，并能说明原生 LVS 无健康检查、规则未删除 |
| 拓展 wrr 加权 | 5 | 权重配置正确、比例接近 2:1 |
| 规范与习惯 | 5 | 命令参数正确、排错思路清晰、实训后清理干净 |
| **合计** | **100** | |
