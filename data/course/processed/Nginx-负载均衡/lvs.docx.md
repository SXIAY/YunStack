# 前置准备

1、关闭防火墙和selinux

[root@lvs-dir ~]# systemctl stop firewalld

[root@lvs-dir ~]# systemctl disable firewalld

[root@lvs-dir ~]# setenforce 0

2、修改主机名

[root@lvs-dir ~]# hostnamectl set-hostname lvs-dir

[root@lvs-dir ~]# su

[root@rs1-nginx ~]# hostnamectl set-hostname rs1-nginx

[root@rs1-nginx ~]# su

[root@rs1-nginx ~]# hostnamectl set-hostname rs2-nginx

[root@rs1-nginx ~]# su

3、安装Nginx服务（一定要联网访问，使用仅主机模式是不行的）

最好的方法就是克隆已经安装nginx服务的虚拟机

yum install epel-release -y

yum install nginx -y

systemctl start nginx

systemctl enable nginx

修改首页轮询效果

rs1

[root@rs1-nginx ~]# cat /usr/share/nginx/html/index.html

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

rs2

[root@rs2-nginx ~]# cat /usr/share/nginx/html/index.html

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

关闭长连接（两台后端的服务器上关闭）

[root@rs1-nginx ~]# vim /etc/nginx/nginx.conf

[root@rs2-nginx ~]# vim /etc/nginx/nginx.conf

# 关闭nginx的长连接，响应完成就断开TCP

keepalive_timeout  0;

重新加载nginx

[root@rs1-nginx ~]# nginx -s reload

[root@rs2-nginx ~]# nginx -s reload

# 二、两台后端server配置

1、lo回环网卡绑定虚拟IP（192.168.120.100【自己定义虚拟IP】），两台后端server都要做，这里只展示一台步骤流程

[root@rs1-nginx ~]# ip addr add 192.168.120.100/32 dev lo

原因：LVS-DR模式下，每一个真实的后端server都要认识VIP，才能接受目的地址是VIP的包

2、抑制ARP响应

ARP是一个地址解析协议，将IP解析成对应的MAC地址

为什么要做ARP抑制响应？

我们VIP的ARP只有调度器能够响应，后端的真实server全部不响应VIP的ARP请求。

# 1 表示只回答目标为网卡真实IP的ARP请求，对于VIP请求不管

# 2 对外发送ARP时使用真实IP

# 抑制ARP响应（all表示作用于所有网卡）

echo "1" > /proc/sys/net/ipv4/conf/all/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/all/arp_announce

# 同时对lo、物理网卡进行设置

echo "1" > /proc/sys/net/ipv4/conf/lo/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/lo/arp_announce

echo "1" > /proc/sys/net/ipv4/conf/ens33/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/ens33/arp_announce

设置开机自启动

vim /etc/rc.d/rc.local

#!/bin/bash

# 网段一定要换成自己的

ip addr add 192.168.120.100/32 dev lo

echo "1" > /proc/sys/net/ipv4/conf/all/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/all/arp_announce

echo "1" > /proc/sys/net/ipv4/conf/lo/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/lo/arp_announce

echo "1" > /proc/sys/net/ipv4/conf/ens33/arp_ignore

echo "2" > /proc/sys/net/ipv4/conf/ens33/arp_announce

[root@rs1-nginx ~]# chmod +x /etc/rc.d/rc.local

[root@rs1-nginx ~]# systemctl start rc-local

[root@rs1-nginx ~]# systemctl enable rc-local

# 三、调度器进行配置

1、安装ipvsadm（由于是仅主机模式，不能安装这个服务，所以需要切换回nat模式，安装好之后呢在切回仅主机模式）

yum install -y ipvsadm

[root@lvs-dir ~]# ipvsadm -L -n # 查看安装的版本以及对应的规则

IP Virtual Server version 1.2.1 (size=4096)

Prot LocalAddress:Port Scheduler Flags

-> RemoteAddress:Port           Forward Weight ActiveConn InActConn

2、需要在调度器上配置VIP

[root@lvs-dir ~]# ip addr add 192.168.120.100/32 dev ens33

3、添加LVS的集群规则

## A、

[root@lvs-dir ~]# ipvsadm -A -t 192.168.120.100:80  -s rr

-A add添加一个集群（web集群/nginx集群）

-t TCP连接（指定虚拟IP+端口）注意端口的变化

-s 表示调度算法 （rr表示轮询）

192.168.100.120:80 虚拟IP地址+端口

## B、

往集群添加后端的真实server

[root@lvs-dir ~]# ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.46 -g

[root@lvs-dir ~]# ipvsadm -a -t 192.168.120.100:80 -r 192.168.120.47 -g

-a 表示添加真实的后端server

-r 真实real server

-g 网关，为DR模式

查看是否配置成功

[root@lvs-dir ~]# ipvsadm -L -n

-L 表示 列出当前集群的所有规则

-n 显示IP+端口

最终效果，访问同一个虚拟IP得到不同的页面

# 故障模拟

如果我的rs1这台机器出现问题了，看能看到几个页面

[root@rs1-nginx ~]# nginx -s stop

在恢复rs1，就可以看到两个页面

[root@rs1-nginx ~]# nginx