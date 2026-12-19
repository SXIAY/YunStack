dhcp-server 配置 （静态IP）

关闭防火墙

[root@dhcp-server network-scripts]# systemctl stop firewalld

安装dhcp服务

[root@dhcp-server network-scripts]# yum install dhcp -y

[root@dhcp-server doc]# cd /usr/share/doc/dhcp-4.2.5/

[root@dhcp-server dhcp-4.2.5]# ls

dhcpd6.conf.example  dhcpd.conf.example  ldap

# 复制模板配置文件

[root@dhcp-server dhcp-4.2.5]# cp dhcpd.conf.example dhcpd.conf

#删除空白行和注释

[root@dhcp-server dhcp-4.2.5]# sed -i '/^\s*#/d;/^\s*$/d' dhcpd.conf

[root@dhcp-server dhcp-4.2.5]# cat dhcpd.conf

option domain-name "dhcp-test.local";

option domain-name-servers 223.5.5.5, 114.114.114.114;

default-lease-time 600;

max-lease-time 7200;

log-facility local7;

subnet 192.168.203.0 netmask 255.255.255.0 {

range 192.168.203.100 192.168.203.200;

option routers 192.168.203.2;

}

[root@dhcp-server dhcp-4.2.5]# cp dhcpd.conf /etc/dhcp/dhcpd.conf

cp：是否覆盖"/etc/dhcp/dhcpd.conf"？ y

重启

[root@dhcp-server dhcp-4.2.5]# systemctl start dhcpd

dhcp  client配置（动态IP）

[root@dhcp-client ~]# hostnamectl set-hostname dhcp-client

[root@dhcp-client ~]# su

[root@dhcp-client ~]# systemctl stop firewalld

[root@dhcp-client ~]# systemctl disable firewalld

取消动态IP分配

指定固定的IP分配

修改配置文件

#服务端

[root@dhcp-server ~]# vim /etc/dhcp/dhcpd.conf

[root@dhcp-server ~]# cat /etc/dhcp/dhcpd.conf

option domain-name "dhcp-test.local";

option domain-name-servers 223.5.5.5, 114.114.114.114;

default-lease-time 600;

max-lease-time 7200;

log-facility local7;

subnet 192.168.203.0 netmask 255.255.255.0 {

range 192.168.203.100 192.168.203.200;

option routers 192.168.203.2;

}

host dhcp-client {

hardware ethernet 00:0c:29:31:23:2a; # MAC 唯一确定的物理地址

fixed-address 192.168.203.80; # 为指定设备分配固定IP

}

[root@dhcp-server ~]# systemctl restart dhcpd

# 客户端

重启网络

service network restart

释放IP && 申请

dhclient -r && dhclient ens33