关闭防火墙

[root@ssh-server ~]# systemctl stop firewalld

[root@ssh-server ~]# systemctl disable firewalld

客户端操作（ssh-client）

[root@ssh-client ~]# ssh root@192.168.203.46

Are you sure you want to continue connecting(这样的提示) yes

输入密码

远程执行命令

# 查看服务端的网卡IP

[root@ssh-client ~]# ssh root@192.168.203.46 ip a

查看服务端的磁盘信息

[root@ssh-client ~]# ssh root@192.168.203.46 df -h

服务器端配置

[root@ssh-server ~]# vim /etc/ssh/sshd_config

[root@ssh-server ~]# systemctl restart sshd

客户端测试

[root@ssh-client ~]# ssh root@192.168.203.46

root@192.168.203.46's password:

Permission denied, please try again.

修改端口配置

[root@ssh-server ~]# vim /etc/ssh/sshd_config

Port 2222

[root@ssh-server ~]# setenforce 0

[root@ssh-server ~]# systemctl restart sshd

scp远程传输服务(两台服务器之间传输文件的)

[root@ssh-client ~]# mkdir -p scp_test

[root@ssh-client ~]# touch scp_test/test{1..5}.txt

[root@ssh-client ~]# ls scp_test/

test1.txt  test2.txt  test3.txt  test4.txt  test5.txt

[root@ssh-client ~]# scp -P 2222 scp_test/test1.txt root@192.168.203.46:/tmp/

[root@ssh-client ~]# scp -P 2222 -r scp_test/ root@192.168.203.46:/tmp/

-P 指定端口，-r表示递归（文件夹）

ssh免密登录

一、客户端生成RSA密钥对

[root@ssh-client ~]# ssh-keygen -t rsa  #直接一路回车

[root@ssh-client ~]# ls /root/.ssh/ # 查看生成好的私钥和公钥

id_rsa  id_rsa.pub

二、推送客户端生成的公钥到服务器端

[root@ssh-client ~]# ssh-copy-id root@192.168.203.47

如果说是第一个连接/推送的话，会出现提示

Are you sure you want to continue connecting (yes/no)?yes

将服务器端的指纹信息录入到客户端

再输入一次密码，后面直接连接的时候就不需要再输入密码了

可以看到客户端推送过来的公钥