# CentOS7 httpd (Apache) 源码编译安装完整实操文档

环境：CentOS 7 x86_64，源码编译三步曲：`./configure → make → make install`

> 说明：httpd 源码编译依赖 apr、apr-util，这两个是 Apache 底层依赖库，CentOS7 自带的版本过低，推荐一起源码编译安装。

## 1. 关闭防火墙与 selinux

```
# 关闭防火墙
systemctl stop firewalld
systemctl disable firewalld

# 临时关闭selinux
setenforce 0
```

> 永久关闭 SELinux：修改 `/etc/selinux/config`，`SELINUX=disabled`，重启生效

## 2. 安装编译依赖环境

```
yum install -y gcc gcc-c++ make pcre-devel expat-devel libtool autoconf automake 
```

依赖说明：

- `gcc gcc-c++`：C/C++ 编译器
- `make`：编译工具
- `pcre-devel`：支持 rewrite 地址重写模块
- `expat-devel`：xml 解析库，httpd 配置解析依赖
- `libtool`：编译辅助工具

## 3. 下载 apr、apr-util、httpd 源码包

> httpd 2.4+ 必须 apr 和 apr-util，需要先编译安装 apr、apr-util，再编译 httpd
>
> **是 Apache httpd 的底层基础库，相当于 httpd 的底层操作系统适配层**。httpd 2.4 及以上版本**强制依赖 APR+APR-Util**，没有它 httpd 无法编译运行。

```
# 切换到存放源码目录
cd /usr/local/src

# 下载源码包
wget https://archive.apache.org/dist/apr/apr-1.7.4.tar.gz
wget https://archive.apache.org/dist/apr/apr-util-1.6.3.tar.gz

# 解压全部源码
tar -zxvf apr-1.7.4.tar.gz
tar -zxvf apr-util-1.6.3.tar.gz
```

### 3.1 编译安装 apr

```
cd apr-1.7.4
./configure --prefix=/usr/local/apr
make
make install
```

✅执行成功：无 error 报错，生成安装目录`/usr/local/apr`

### 3.2 编译安装 apr-util（依赖上面的 apr）

```
cd ../apr-util-1.6.3
./configure --prefix=/usr/local/apr-util --with-apr=/usr/local/apr
make
make install
```

参数解释： `--with-apr=/usr/local/apr` 指定刚才编译好的 apr 路径

## 4. httpd ./configure 预编译配置（重点）

> 

```
cd /usr/local/src
rm -rf httpd-2.4.57 httpd-2.4.57.tar.gz
wget https://archive.apache.org/dist/httpd/httpd-2.4.57.tar.gz
tar -zxvf httpd-2.4.57.tar.gz
cd httpd-2.4.57

# 直接执行configure，不再跑buildconf！
./configure \
--prefix=/usr/local/httpd \
--with-apr=/usr/local/apr \
--with-apr-util=/usr/local/apr-util \
--enable-so \
--enable-rewrite \
--enable-ssl
```

参数解释：

- `--prefix=/usr/local/httpd` 指定 httpd 安装路径，所有程序、配置文件都放在此目录
- `--with-apr` 指定 apr 库路径
- `--with-apr-util` 指定 apr-util 库路径
- `--enable-so` 开启动态模块加载（核心，可动态加载模块）
- `--enable-rewrite` 开启地址重写 rewrite 模块
- `--enable-ssl` 开启 HTTPS SSL 模块（需要前面 expat 依赖）

✅执行成功：末尾无 error 报错，生成 Makefile ❌报错：缺少依赖库，回到第 2 步安装对应的 devel 开发包

## 5. make 编译

```
make -j2
```

> 教学实验直接`make`；多核服务器可用`make -j2`加速 出现 error 代表编译失败，排查错误日志

## 6. make install 安装

```
make install
```

> 作用：复制编译好的二进制程序、配置文件、网页文件到`--prefix`指定目录 ⚠️源码安装不会写入 rpm 数据库，`rpm -qa | grep httpd`查询不到

## 7. httpd 源码安装目录结构说明 /usr/local/httpd

```
/usr/local/httpd
├── bin/httpd          # httpd主程序二进制
├── conf/httpd.conf   # 主配置文件
├── htdocs/           # 默认网页根目录（默认首页index.html）
├── logs/             # 访问日志access_log、错误日志error_log
├── modules/          # 动态模块目录
```

## 8. httpd 启停命令（源码安装无 systemd 服务，直接执行二进制）

```
# 启动httpd
/usr/local/httpd/bin/httpd

# 停止httpd（优雅停止，处理完现有连接再退出）
/usr/local/httpd/bin/httpd -k stop

# 重载配置（修改conf后重载，不中断业务）
/usr/local/httpd/bin/httpd -k graceful

# 查看版本
/usr/local/httpd/bin/httpd -v
```

把命令加入环境变量，方便直接敲 `httpd`：

```
echo 'export PATH=$PATH:/usr/local/httpd/bin' >> /etc/profile
source /etc/profile

# 之后可以直接使用
httpd
httpd -k stop
httpd -k graceful
```

## 9. 验证访问

浏览器访问服务器 IP，出现 Apache 默认欢迎页面代表安装成功。

![image-20260917181154798](apache.assets/image-20260917181154798.png)



> 检查端口：`netstat -tulpn | grep 80`