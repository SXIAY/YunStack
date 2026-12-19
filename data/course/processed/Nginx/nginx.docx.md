修改端口配置

[root@hnsddx ~]# vim /etc/nginx/nginx.conf

（虚拟主机所在的配置文件块）

server {

listen       8090;  #ipv4指定监听端口

listen       [::]:80; # ipv6地址监听端口

server_name  _;  # 域名，_表示当所有域名没有访问到的时候访问这个（兜底）

root         /usr/share/nginx/html; # 代表网站根目录

# Load configuration files for the default server block.

include /etc/nginx/default.d/*.conf;

error_page 404 /404.html;

location = /404.html { # location正则匹配

}

error_page 500 502 503 504 /50x.html;

location = /50x.html {

}

}

[root@hnsddx ~]# nginx -s reload

Nginx日志

http {

log_format  main  '$remote_addr - $remote_user [$time_local] "$request" '

'$status $body_bytes_sent "$http_referer" '

'"$http_user_agent" "$http_x_forwarded_for"';

access_log  /var/log/nginx/access.log  main;

sendfile            on;

tcp_nopush          on;

tcp_nodelay         on;

keepalive_timeout   65;

types_hash_max_size 4096;

...........

}

$remote_addr 客户端的真实ip地址

$remote_user  认证用户名（nginx认证服务【用户名和密码验证】）

[$time_local]  本地服务器运行时间

"$request" 请求行

''$status  状态码200/50x/40x/3xx

$body_bytes_sent 发回给客户端的响应字节数

"$http_referer" 来源页面（从哪个地址跳转过来），如果说是直接访问的话，内容为“-”

"$http_user_agent" 客户端标识（谷歌浏览器、微软浏览器等）

"$http_x_forwarded_for";  反向代理时原始客户端的ip

192.168.10.1 - - [16/Nov/2026:14:23:13 +0800] "GET / HTTP/1.1" 304 0 "-" "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36" "-"

location匹配规则 --> 用来匹配客户端的请求

root         /usr/share/nginx/html; 定义网站根目录所在的路径（本身就是在html路径）

由location定义正则匹配的路径

上传一张图片到服务器，然后通过浏览器访问这张图片

[root@hnsddx ~]# yum install lrzsz -y # 上传和下载文件的一个命令

[root@hnsddx nginx]# cd /usr/share/nginx/html

[root@hnsddx html]# mkdir -p images

[root@hnsddx html]# cd images/

[root@hnsddx images]# rz # 输入命令上传图片，自己选择图片上传

[root@hnsddx images]# ls

test.png

修改location规则

[root@hnsddx images]# vim /etc/nginx/nginx.conf

server {

listen       8090;

listen       [::]:80;

server_name  _;

root         /usr/share/nginx/html;

# Load configuration files for the default server block.

include /etc/nginx/default.d/*.conf;

error_page 404 /404.html;

location = /404.html {

}

error_page 500 502 503 504 /50x.html;

location = /50x.html {

}

# 添加新的location规则

location = /images/ {  # “=”表示精准匹配路由规则

}

}

[root@hnsddx images]# nginx -s reload  （403出现forbidden，注意user nginx改为user root权限问题）

继续location匹配

1、匹配默认的index.html

/usr/share/nginx/html ---> index.html

|

|

root

[root@hnsddx ~]# cd /usr/share/nginx/html/

[root@hnsddx html]# vim index.html

[root@hnsddx html]# cat index.html

<head>

<meta charset="utf-8">

</head>

<h1>

这是默认的网站根页面 路径是:/usr/share/nginx/html/index.html

</h1>

[root@hnsddx html]# nginx -s reload

匹配images目录下的images.html

[root@hnsddx images]# cat images.html

<head>

<meta charset="utf-8">

</head>

<h1>

这里是images路径下的首页 </br>

路径是/usr/share/nginx/html/images/images.html

<img src="test3.png" width="800" height="500">

</h1>

root@hnsddx images]# vim /etc/nginx/nginx.conf

# 添加新的location规则 专门匹配/images/开头的请求，会自动拼接root+/images

# /usr/share/nginx/html/images

location = /images/ {

root html;

}

[root@hnsddx images]# nginx -s reload

虚拟主机：

虚拟主机就是把一台真实服务器分成多个“虚拟”空间，每个空间能独立放网站，共享硬件资源。

基于端口的主机和基于域名的虚拟主机

端口

创建两个不同端口存放首页的文件夹

[root@hnsddx html]# mkdir -p /var/www/port01

[root@hnsddx html]# mkdir -p /var/www/port02

为每个不同的端口虚拟主机写入首页

[root@hnsddx html]# cd /var/www/port01

[root@hnsddx port01]# vim index.html

<head>

<meta charset="utf-8">

</head>

<h1>

虚拟主机port01，端口8081

</h1>

[root@hnsddx port01]# cd /var/www/port02

[root@hnsddx port02]# vim index.html

<head>

<meta charset="utf-8">

</head>

<h1>

虚拟主机port02，端口8082

</h1>

编写虚拟主机配置文件

[root@hnsddx port02]# cd /etc/nginx/conf.d/

[root@hnsddx conf.d]# vim vhost-port.conf

server {

listen 8081;

root /var/www/port01;

index index.html;

}

server {

listen 8082;

root /var/www/port02;

index index.html;

}

查看主配置文件是否include子配置目录

vim /etc/nginx/nginx.cong

查看是否有这一行，没有就添加include /etc/nginx/conf.d/*.conf;(http块里)

基于域名的虚拟主机配置

[root@hnsddx conf.d]# cd /var/www/

[root@hnsddx www]# mkdir -p yuming{1..2}

[root@hnsddx www]# ls

port01  port02  yuming1  yuming2

[root@hnsddx www]# cd yuming1/

[root@hnsddx yuming1]# vim index.html

[root@hnsddx yuming1]# cd ..

[root@hnsddx www]# cd yuming2/

[root@hnsddx yuming2]# vim index.html

[root@hnsddx yuming2]# cd /etc/nginx/conf.d/

[root@hnsddx conf.d]# vim vhost-name.conf

[root@hnsddx conf.d]# cat vhost-name.conf

server {

listen 80;

server_name www.zs.com;

root /var/www/yuming1;

index index.html;

}

server {

listen 80;

server_name www.sz.com;

root /var/www/yuming2;

index index.html;

}

[root@hnsddx conf.d]# nginx -t

nginx: the configuration file /etc/nginx/nginx.conf syntax is ok

nginx: configuration file /etc/nginx/nginx.conf test is successful

[root@hnsddx conf.d]# nginx -s reload

[root@hnsddx conf.d]# vim /etc/hosts

[root@hnsddx conf.d]# cat /etc/hosts

127.0.0.1   localhost localhost.localdomain localhost4 localhost4.localdomain4

::1         localhost localhost.localdomain localhost6 localhost6.localdomain6

192.168.128.130 www.zs.com

192.168.128.130 www.sz.com

日志+自定义错误状态码+排查

### 404错误 –> 路径错误

[root@test1 ~]# vim /etc/nginx/conf.d/vhost-port.conf

You have new mail in /var/spool/mail/root

[root@test1 ~]# nginx -s reload

[root@test1 ~]# cat /etc/nginx/conf.d/vhost-port.conf

server {

listen 8081;

root /var/www/abc;

index index.html;

}

[root@test1 ~]# ls /var/www | grep abc

You have new mail in /var/spool/mail/root

[root@test1 ~]# mkdir -p /var/www/abc

[root@test1 ~]# vim /var/www/abc/index.html

You have new mail in /var/spool/mail/root

[root@test1 ~]# cat /var/www/abc/index.html

<head>

This is a abc page

</head>

### 403 forbidden（权限错误/没有首页网页文件）

[root@test1 www]# mkdir -p test403

[root@test1 www]# vim test403/index.html

[root@test1 www]# cat test403/index.html

<h1>

This is a Test403 Page!!!

</h1>

（change mod）

chmod 用来改变文件/目录的权限

r ->读权限 read

w -> 写权限 write

x -> 执行权限 execute(二进制文件-->执行命令)

0（6）						0				0

(文件所有者（owner）   用户组(Group)   其他用户（other）)

4 2 1 –>数字模式来指定权限

r w x

没有任何权限  6  可以读写，但是不能执行  3  可以写执行，但是不能读

为什么没有出现403

因为/etc/nginx/nginx.conf

写的是user root; nginx 以root用户去开启一个进程，普通的权限控制对于以root用户开启的进程没有任何影响

解决：

把user root 换回 user nginx; 以nginx用户去开启一个进程，普通的权限控制对于非root用户开启的进程就会产生影响

2、

server {

listen 8083;

root /var/www/test403;

index index.html;

deny all; # 拒绝访问

}

上面两种方式都会出现403现象

自定义404错误页面

[root@002lisi ~]# mkdir -p /var/www/yun2/error

[root@002lisi ~]# vim /var/www/yun2/error/404.html

<head>
<meta charset="utf-8">
</head>
<h1 style="color: #d93025; font-size: 42px; text-align: center;">
页面找不到！404 error！请检查页面是否存在
</h1>
<p style="color: #555; font-size: 17px; text-align: center;">
您访问的页面不存在，请检查地址是否准确
</p>

[root@002lisi ~]# vim /etc/nginx/conf.d/yun2.conf

[root@002lisi ~]# nginx -s reload

[root@002lisi ~]# cat /etc/nginx/conf.d/yun2.conf

server {

listen 8084;

root /var/www/yun2;

index index.html;

error_page 404 /error/404.html;

}

关闭具体版本号

[root@002lisi ~]# cat /etc/nginx/conf.d/yun2.conf

server {

listen 8084;

root /var/www/yun2;

index index.html;

error_page 404 /error/404.html;

server_tokens off;  # 关闭版本号

}

开启目录浏览

[root@002lisi yun2]# ls

error

[root@002lisi yun2]# touch study.txt car.model 1.png

[root@002lisi yun2]# ls

1.png  car.model  error  study.txt

[root@002lisi yun2]# echo 2 >> study.txt

您在 /var/spool/mail/root 中有新邮件

[root@002lisi yun2]# vim /etc/nginx/conf.d/yun2.conf

您在 /var/spool/mail/root 中有新邮件

[root@002lisi yun2]# cat /etc/nginx/conf.d/yun2.conf

server {

listen 8084;

root /var/www/yun2;

index index.html;

error_page 404 /error/404.html;

error_page 403 /error/403.html;

server_tokens off;

autoindex on; # 展示列表

}

[root@002lisi yun2]# nginx -s reload

继续Location匹配（不允许访问敏感文件、重要文件--->文件加固） test.bak

server {

listen 8085;

root /var/www/yun1;

index index.html;

error_page 404 /error/404.html;

server_tokens off;

#autoindex on;

location ~*\.(bak|conf|txt)$ {

deny all;

}

}

~ 表示正则匹配

* 表示忽略大小写

\. 转义符号

(bak|conf|txt) 表示以xx结尾的文件

$ 结束符号

deny all; 表示拒绝所有的来源访问

任务1：

创建两个基于域名虚拟主机

第一个虚拟主机 root /var/www/zs

第二个虚拟主机 root /var/www/sz

端口 默认80

虚拟主机的首页内容（学号+姓名）

自定义一个404页面，展示效果

任务2：

A、用“=”精准匹配图像

自己上传一张图片，然后浏览器回显成功就可以

将所有后缀.md、.pdf、.txt、.xlsx、.doc结尾的文件全部deny（自定义location）

自定义403页面

第一个效果：

访问以这些.md、.pdf、.txt、.xlsx、.doc结尾的文件会出现自定义的403页面

第二个效果：

取消注释location规则之后，文件可以下载

LVS （负载均衡）