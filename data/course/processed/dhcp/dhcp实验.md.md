# 完整实训文档

环境说明

![image-20261030105044399](dhcp实验.assets/image-20261030105044399.png)

- 网络模式：NAT，**虚拟网络编辑器关闭 VMware 自带 DHCP**

![image-20261025091643496](dhcp实验.assets/image-20261025091643496.png)

![image-20261025091738731](dhcp实验.assets/image-20261025091738731.png)

- 网段：192.168.203.0/24
- 网关：192.168.203.2（不确定就服务器上 ip route 查看）
- 两台机器都关闭 firewalld、SELinux

## 🟢 操作 A：DHCP 服务器（主机名：dhcp-server，静态 IP：192.168.203.46）

> 本机网卡 ens33，**全程静态 IP 不动**

### 步骤 1：修改主机名

```
hostnamectl set-hostname dhcp-server
# 重新登录或者执行下面生效
bash
# 查看主机名
hostname
```

### 步骤 2：关闭防火墙、SELinux

```
systemctl stop firewalld
systemctl disable firewalld
setenforce 0
```

### 步骤 3：确认网卡是静态 IP（检查，不用改！）

```
ip a
```

确保 ens33：`192.168.203.46/24`

```
cat /etc/sysconfig/network-scripts/ifcfg-ens33
```

里面应该类似：

```
BOOTPROTO=static
ONBOOT=yes
IPADDR=192.168.203.46
NETMASK=255.255.255.0
GATEWAY=192.168.203.2
DNS1=223.5.5.5
```

### 步骤 4：安装 dhcp 服务

```
yum install dhcp -y
```

### 步骤 5：复制配置模板（CentOS7 默认配置是空）

```
cp /usr/share/doc/dhcp-4.2.5/dhcpd.conf.example /etc/dhcp/dhcpd.conf
```

### 步骤 6：编写 dhcp 主配置文件

```
vim /etc/dhcp/dhcpd.conf
```

配置文件删除注释和空白行

```
sed -i '/^\s*#/d;/^\s*$/d' /etc/dhcp/dhcpd.conf
```

![image-20261025092914857](dhcp实验.assets/image-20261025092914857.png)

![image-20261025092938499](dhcp实验.assets/image-20261025092938499.png)

清空原有内容，粘贴：

```
option domain-name "dhcp-test.local";
option domain-name-servers 223.5.5.5,114.114.114.114;
default-lease-time 600;
max-lease-time 7200;
log-facility local7;

subnet 192.168.203.0 netmask 255.255.255.0 {
    range 192.168.203.100 192.168.203.200;
    option routers 192.168.203.2;
}

# ========= 选做：MAC地址绑定固定IP实验 =========
# host dhcp-client {
#   hardware ethernet 00:0c:29:xx:xx:xx;
#   fixed-address 192.168.203.80;
# }
```

### 步骤 7：指定监听网卡

```
vim /etc/sysconfig/dhcpd
```

写入：

```
DHCPDARGS=ens33
```

### 步骤 8：启动服务、自启、排错

```
systemctl start dhcpd
systemctl enable dhcpd
systemctl status dhcpd
# 启动失败就看日志
journalctl -u dhcpd
```

### 步骤 9：等待客户端测试后，查看租约

```
cat /var/lib/dhcpd/dhcpd.leases
```

------

## 🔵 操作 B：DHCP 客户端（主机名：dhcp-client，原来静态 192.168.203.47）

> ⚠️ 重点：这台**必须删掉静态 IP 配置，改成 dhcp**，保留静态 IP 实验无效！

### 步骤 1：修改主机名

```
hostnamectl set-hostname dhcp-client
bash
hostname
```

### 步骤 2：关闭防火墙、SELinux

```
systemctl stop firewalld
systemctl disable firewalld
setenforce 0
```

### 步骤 3：修改网卡配置，取消静态、改成 DHCP（最关键一步！）

```
vim /etc/sysconfig/network-scripts/ifcfg-ens33
```

修改 + 清理：

```
BOOTPROTO=dhcp
ONBOOT=yes
# 【删掉下面这几行！！】
# IPADDR=192.168.203.47
# NETMASK=255.255.255.0
# GATEWAY=xxx
# DNS1=xxx
```

### 步骤 4：重启网卡，释放旧静态缓存，重新获取 IP

```
systemctl restart network
# 释放原来的地址
dhclient -r
# 向dhcp-server申请IP
dhclient ens33
```

### 步骤 5：验证实验结果

```
ip a
route -n
cat /etc/resolv.conf
```

预期结果：拿到 `192.168.203.100~203.200` 的 IP，不再是 192.168.203.47

![image-20261025093754131](dhcp实验.assets/image-20261025093754131.png)

------

## 🟡 拓展选做实验（MAC 绑定）

1. 在 dhcp-client 上查看 MAC 地址

```
ip a
# link/ether 后面一串就是MAC
```

1. 在 dhcp-server 打开 dhcpd.conf 里 host 注释，替换 MAC
2. ![image-20261025094111231](dhcp实验.assets/image-20261025094111231.png)
3. server 重启 dhcpd：`systemctl restart dhcpd`
4. client 重新申请：`dhclient -r && dhclient ens33` ✅ 预期：客户端拿到 192.168.203.80

![image-20261025094258732](dhcp实验.assets/image-20261025094258732.png)