好的，这是您要的关于RPM命令的详细Markdown文档，内容涵盖了完整的参数列表和在CentOS 7上的可操作实战案例。

# CentOS 7系统RPM命令详解

## 前言

RPM（Red Hat Package Manager）是Red Hat系列Linux发行版（包括CentOS）中最底层的软件包管理工具。它直接操作`.rpm`格式的二进制包文件和已安装的包数据库，提供安装、升级、卸载、查询、验证五大核心功能。本教程将详细介绍CentOS 7系统中RPM命令的使用方法。

---

## 第一部分：RPM命令参数大全

### 1. 安装/升级选项

| 选项             | 说明                                               |
| ---------------- | -------------------------------------------------- |
| `-i, --install`  | 安装新的软件包                                     |
| `-U, --upgrade`  | 升级或安装软件包（如果未安装则安装，已安装则升级） |
| `-F, --freshen`  | 仅升级已安装的软件包（未安装则跳过）               |
| `-v, --verbose`  | 显示详细的安装过程信息                             |
| `-h, --hash`     | 显示安装进度条（#号）                              |
| `--force`        | 强制操作，覆盖已有文件或软件包                     |
| `--nodeps`       | 忽略依赖关系检查（慎用，可能导致系统不稳定）       |
| `--test`         | 模拟安装过程，不实际安装软件包                     |
| `--replacepkgs`  | 重新安装已安装的软件包                             |
| `--replacefiles` | 覆盖属于其他软件包的文件                           |
| `--oldpackage`   | 允许降级安装（安装比当前版本更旧的软件包）         |
| `--prefix <dir>` | 将软件包安装到指定目录（仅适用于可重定位的软件包） |

### 2. 卸载选项

| 选项           | 说明                             |
| -------------- | -------------------------------- |
| `-e, --erase`  | 卸载已安装的软件包               |
| `--nodeps`     | 忽略依赖关系强制卸载（慎用）     |
| `--test`       | 模拟卸载过程，不实际删除软件包   |
| `--allmatches` | 删除所有匹配指定名称的软件包版本 |

### 3. 查询选项

| 选项                          | 说明                                 |
| ----------------------------- | ------------------------------------ |
| `-q, --query`                 | 查询模式，必须与其他查询选项结合使用 |
| `-qa, --all`                  | 列出所有已安装的软件包               |
| `-qi`                         | 显示软件包的详细信息                 |
| `-ql`                         | 列出软件包安装的所有文件             |
| `-qc`                         | 列出软件包的配置文件                 |
| `-qd`                         | 列出软件包的文档文件                 |
| `-qf <file>`                  | 查询指定文件属于哪个软件包           |
| `-qR`                         | 查询软件包的依赖关系                 |
| `-q --provides`               | 查询软件包提供的功能                 |
| `--whatrequires <capability>` | 查询哪些软件包依赖指定的功能         |
| `-qp <package_file>`          | 查询未安装的.rpm软件包文件信息       |

### 4. 验证选项

| 选项                  | 说明                         |
| --------------------- | ---------------------------- |
| `-V, --verify`        | 验证已安装软件包的文件完整性 |
| `-Va`                 | 验证所有已安装的软件包       |
| `-K, --checksig`      | 验证RPM软件包的GPG签名       |
| `--import <key_file>` | 导入GPG公钥                  |

### 5. 其他常用选项

| 选项        | 说明            |
| ----------- | --------------- |
| `--quiet`   | 简洁输出模式    |
| `--version` | 显示RPM版本信息 |
| `--help`    | 显示帮助信息    |

---

## 第二部分：常用参数实战案例

### 1. 查询操作

#### 1.1 查询软件包是否安装

```bash
# 查询nginx是否安装
rpm -q nginx

# 预期输出：
# 如果已安装：nginx-1.20.1-10.el7.x86_64
# 如果未安装：package nginx is not installed
```

#### 1.2 查询所有已安装软件包

```
# 列出所有已安装软件包
rpm -qa

# 统计已安装软件包数量
rpm -qa | wc -l

# 查找特定软件包（例如查找所有包含"python"的软件包）
rpm -qa | grep python
```

#### 1.3 查询软件包详细信息

```
# 查询bash软件包的详细信息
rpm -qi bash

# 预期输出包含：
# Name        : bash
# Version     : 4.2.46
# Release     : 35.el7_9
# Architecture: x86_64
# Install Date: Mon 14 Jun 2026 10:22:33 AM CST
# Group       : System Environment/Shells
# Size        : 3656833
# License     : GPLv3+
# Signature   : RSA/SHA256, Wed 15 Apr 2026 08:00:00 AM CST
# Source RPM  : bash-4.2.46-35.el7_9.src.rpm
# Build Date  : Tue 14 Apr 2026 06:30:00 PM CST
# Build Host  : x86-01.bsys.centos.org
# Relocations : (not relocatable)
# Packager    : CentOS BuildSystem <http://bugs.centos.org>
# Vendor      : CentOS
# URL         : http://www.gnu.org/software/bash
# Summary     : The GNU Bourne Again shell
# Description :
# The GNU Bourne Again shell (Bash) is a shell or command language
# interpreter that is compatible with the Bourne shell (sh).
```

#### 1.4 查询软件包安装的文件

```
# 列出bash软件包安装的所有文件
rpm -ql bash

# 只查看配置文件
rpm -qc bash

# 只查看文档文件
rpm -qd bash
```

#### 1.5 查询文件所属软件包

```
# 查询/bin/ls命令属于哪个软件包
rpm -qf /bin/ls

# 预期输出：coreutils-8.22-24.el7.x86_64

# 查询/etc/ssh/sshd_config配置文件属于哪个软件包
rpm -qf /etc/ssh/sshd_config

# 预期输出：openssh-server-7.4p1-22.el7_9.x86_64
```

#### 1.6 查询软件包依赖关系

```
# 查询bash软件包的依赖关系
rpm -qR bash

# 预期输出包含：
# /bin/sh
# config(bash) = 4.2.46-35.el7_9
# libc.so.6()(64bit)
# libc.so.6(GLIBC_2.11)(64bit)
# libdl.so.2()(64bit)
# libtinfo.so.5()(64bit)
# rpmlib(FileDigests) <= 4.6.0-1
# rpmlib(PayloadIsXz) <= 5.2-1
```

### 2. 安装操作

#### 2.1 标准安装

```
# 安装本地RPM软件包
wget https://nginx.org/packages/centos/7/x86_64/RPMS/nginx-1.20.1-1.el7.ngx.x86_64.rpm


rpm -ivh nginx-1.20.1-1.el7.ngx.x86_64.rpm

[root@controller ~]# rpm -ivh nginx-1.20.1-1.el7.ngx.x86_64.rpm
警告：nginx-1.20.1-1.el7.ngx.x86_64.rpm: 头V4 RSA/SHA1 Signature, 密钥 ID 7bd9bf62: NOKEY
准备中...                          ################################# [100%]
正在升级/安装...
   1:nginx-1:1.20.1-1.el7.ngx         ################################# [100%]
----------------------------------------------------------------------

Thanks for using nginx!

Please find the official documentation for nginx here:
* https://nginx.org/en/docs/

Please subscribe to nginx-announce mailing list to get
the most important news about nginx:
* https://nginx.org/en/support.html

Commercial subscriptions for nginx are available on:
* https://nginx.com/products/

----------------------------------------------------------------------

```

#### 2.2 模拟安装（测试依赖）

```
# 测试安装过程，不实际安装
 rpm -ivh --test nginx-1.20.1-1.el7.ngx.x86_64.rpm

# 如果依赖不满足会报错，例如：
# error: Failed dependencies:
#    libpcre.so.1()(64bit) is needed by nginx-1.20.1-1.el7.ngx.x86_64.rpm
```

#### 2.3 强制安装

```
# 强制安装，覆盖已安装的冲突版本
rpm -ivh --force nginx-1.20.1-1.el7.ngx.x86_64.rpm
```

#### 2.4 忽略依赖安装

```
# 忽略依赖关系安装（慎用）
rpm -ivh --nodeps nginx-1.20.1-1.el7.ngx.x86_64.rpm
```

### 3. 升级操作

#### 3.1 升级软件包

```
# 升级或安装软件包（推荐使用）
rpm -Uvh nginx-1.20.1-1.el7.ngx.x86_64.rpm

# 如果之前未安装nginx，则执行安装
# 如果之前已安装旧版本nginx，则升级到新版本
# 如果之前已安装相同版本nginx，则重新安装
```

#### 3.2 仅升级已安装软件包

```
yum install -y yum-utils
yumdownloader httpd --destdir=.


[root@controller ~]# yumdownloader httpd --destdir=.
已加载插件：fastestmirror
Loading mirror speeds from cached hostfile
 * base: mirrors.aliyun.com
 * extras: mirrors.aliyun.com
 * updates: mirrors.aliyun.com
httpd-2.4.6-99.el7.centos.1.x86_64.rpm                                                                   | 2.7 MB  00:00:15  


# 仅升级已安装的软件包（未安装则跳过）
rpm -Fvh httpd-2.4.6-99.el7.centos.1.x86_64.rpm   

# 如果httpd未安装，则无输出
# 如果已安装旧版本，则升级
```

#### 3.3 降级安装

```
# 降级安装（安装比当前版本更旧的软件包）
wget https://nginx.org/packages/centos/7/x86_64/RPMS/nginx-1.18.0-1.el7.ngx.x86_64.rpm
rpm -Uvh --oldpackage nginx-1.18.0-1.el7.ngx.x86_64.rpm
```

### 4. 卸载操作

#### 4.1 标准卸载

```
# 卸载nginx软件包
rpm -e nginx

# 注意：这里使用软件包名称"nginx"，而不是完整的软件包文件名
```

#### 4.2 强制卸载

```
# 强制卸载（忽略依赖关系）
rpm -e --nodeps nginx
```

#### 4.3 删除所有匹配版本

```
# 删除所有匹配nginx的软件包版本
rpm -e --allmatches nginx
```

### 5. 验证操作

#### 5.1 验证软件包完整性

```
# 验证已安装的nginx软件包
rpm -V nginx

# 如果文件未被修改，则无输出
# 如果文件被修改，会显示类似信息：
# S.5....T.  c /etc/nginx/nginx.conf
# 其中：
# S = 文件大小不一致
# 5 = MD5校验和不一致
# T = 修改时间不一致
# c = 配置文件
```

#### 5.2 验证所有软件包

```
# 验证系统中所有已安装的软件包
rpm -Va
```

------

## 总结

RPM命令是CentOS系统中强大的软件包管理工具，掌握其基本用法对于系统管理至关重要。本教程详细介绍了RPM命令的参数和常用操作，包括查询、安装、升级、卸载和验证等功能。在实际使用中，建议优先使用`yum`或`dnf`等高级包管理工具，它们能够自动处理依赖关系，更加便捷安全。

## 参考资料与信息来源

1. [【Linux日新月异(三)】CentOS 7软件管理深度指南：从YUM到源码编译](https://blog.csdn.net/m0_74197761/article/details/154878577) - CSDN博客
2. [Linux命令-rpm（RedHat 包管理器 —— RPM 体系的基石命令）](https://blog.csdn.net/qq_32808455/article/details/162838437) - CSDN博客
3. [Linux(Centos 7.6)命令详解：rpm](https://jishuzhan.net/article/1981347245216825346) - 技术栈
4. [Centos7-RPM命令使用.md](https://github.com/ZhangTao880414/mkdocs/blob/master/book/docs/centos_service_install/Centos7-RPM命令使用.md) - GitHub

Nginx官网

[Index of /packages/centos/7/x86_64/RPMS/](https://nginx.org/packages/centos/7/x86_64/RPMS/)

# CentOS 7 YUM命令详细参考手册

## 引言

YUM (Yellowdog Updater Modified) 是基于RPM包管理的软件包管理器，在CentOS 7、RHEL 7等系统中广泛使用。它能够自动解决软件包的依赖关系，简化软件的安装、更新、查询和卸载过程，是系统管理员日常运维不可或缺的工具。本手册旨在提供一份全面、详实的YUM命令参考，帮助用户高效、准确地使用YUM。

---

## 第一部分：YUM命令参数大全

本部分按照功能分类，详细列出了YUM的常用命令和参数。

### 1. 全局选项 (Global Options)

这些选项可以与任何YUM子命令一起使用，用于控制命令的整体行为。

| 选项                   | 详细说明                                                     |
| :--------------------- | :----------------------------------------------------------- |
| `-y`, `--assumeyes`    | 对所有确认提示自动回答 "yes"，以非交互模式执行命令，适合在脚本中使用。 |
| `-q`, `--quiet`        | 安静模式，减少输出信息，只显示关键信息和错误。               |
| `-v`, `--verbose`      | 详细模式，显示更详细的调试信息。                             |
| `--nogpgcheck`         | 跳过GPG签名验证。在安装非官方或内部软件包时可能需要使用，但存在安全风险。 |
| `--enablerepo=REPOID`  | 临时启用指定ID的仓库。可以多次使用以启用多个仓库。           |
| `--disablerepo=REPOID` | 临时禁用指定ID的仓库。可以多次使用以禁用多个仓库。           |
| `--downloadonly`       | 仅下载软件包而不进行安装。                                   |
| `--downloaddir=DIR`    | 指定下载软件包的目录，需与`--downloadonly`一起使用。         |
| `--skip-broken`        | 跳过存在依赖问题的软件包，继续处理其他包。                   |
| `--exclude=PKG`        | 排除指定的软件包，使其不被更新或安装。可以多次使用。         |

### 2. 安装与升级命令 (Installation & Upgrade Commands)

用于安装新软件包或更新现有软件包。

| 命令                             | 详细说明                                                     |
| :------------------------------- | :----------------------------------------------------------- |
| `yum install [package...]`       | 安装指定的一个或多个软件包，并自动解决所有依赖关系。如果包已安装，则会尝试更新它。 |
| `yum localinstall [rpm-file...]` | 从本地RPM文件安装软件包，并自动从YUM仓库解决依赖关系。在新版本中，`yum install`已支持直接安装本地RPM文件。 |
| `yum update [package...]`        | 更新指定的软件包。如果未指定包名，则更新系统中所有可更新的软件包。 |
| `yum upgrade [package...]`       | 与`yum update`类似，但会考虑包的废弃（obsoletes）关系，更适合在大版本升级时使用。在默认配置下，`update`和`upgrade`行为基本一致。 |
| `yum reinstall [package...]`     | 重新安装指定的软件包。适用于修复损坏的安装或恢复默认配置文件。 |
| `yum downgrade [package...]`     | 将指定的软件包降级到较早的版本。需要仓库中存在旧版本的包。   |
| `yum groupinstall "Group Name"`  | 安装指定软件包组中的所有默认包。例如：`yum groupinstall "Development Tools"`。 |

### 3. 查询命令 (Query Commands)

用于获取软件包和仓库的相关信息。

| 命令                             | 详细说明                                                     |
| :------------------------------- | :----------------------------------------------------------- |
| `yum search [keyword...]`        | 在软件包名称和摘要中搜索包含指定关键词的包。使用`yum search all [keyword]`进行更全面的搜索（包括描述等）。 |
| `yum info [package...]`          | 显示指定软件包的详细信息，包括版本、发布日期、大小、描述等。 |
| `yum list [package...]`          | 列出软件包的信息。可与以下参数结合使用：<br>- `yum list installed`: 列出所有已安装的包。<br>- `yum list available`: 列出仓库中所有可用但未安装的包。<br>- `yum list all`: 列出所有已安装和可用的包。<br>- `yum list updates`: 列出所有可更新的包。 |
| `yum provides <file-or-feature>` | 查找哪个软件包提供了指定的文件或功能。例如：`yum provides /usr/bin/ls`。 |
| `yum deplist [package...]`       | 显示指定软件包的依赖关系和被依赖关系。                       |
| `yum check-update`               | 检查系统中是否有可用的更新。如果有，会列出这些包，但不执行更新。 |

### 4. 卸载命令 (Removal Commands)

用于从系统中移除软件包。

| 命令                           | 详细说明                                                     |
| :----------------------------- | :----------------------------------------------------------- |
| `yum remove [package...]`      | 卸载指定的软件包，并移除所有依赖于它的包。                   |
| `yum erase [package...]`       | `remove`的别名，功能完全相同。                               |
| `yum autoremove [package...]`  | 卸载指定的软件包，并自动移除不再被任何其他包依赖的孤立依赖包。如果不带参数，会尝试移除所有未被明确安装且无依赖的包。 |
| `yum groupremove "Group Name"` | 卸载指定软件包组中的所有包。                                 |

### 5. 仓库管理命令 (Repository Management Commands)

用于管理YUM仓库的配置和状态。

| 命令                                    | 详细说明                                                     |
| :-------------------------------------- | :----------------------------------------------------------- |
| `yum repolist [all\|enabled\|disabled]` | 列出已配置的仓库。默认显示已启用的仓库。<br>- `yum repolist all`: 列出所有仓库（包括禁用的）。<br>- `yum repolist enabled`: 仅列出已启用的仓库。<br>- `yum repolist disabled`: 仅列出已禁用的仓库。 |
| `yum repoinfo [REPOID...]`              | 显示指定仓库的详细信息，包括名称、状态、URL等。              |
| `yum makecache [fast]`                  | 下载并缓存所有已启用仓库的元数据，以加速后续的YUM操作。`fast`参数表示快速更新，只检查元数据是否过期。 |

### 6. 缓存管理命令 (Cache Management Commands)

用于清理YUM的本地缓存。

| 命令                                                         | 详细说明                                                     |
| :----------------------------------------------------------- | :----------------------------------------------------------- |
| `yum clean [packages\|metadata\|expire-cache\|rpmdb\|plugins\|all]` | 清理YUM缓存。<br>- `yum clean packages`: 清理已下载的RPM包文件。<br>- `yum clean metadata`: 清理仓库元数据。<br>- `yum clean expire-cache`: 仅将缓存标记为过期。<br>- `yum clean all`: 清理所有缓存文件（最常用）。 |

### 7. 历史管理命令 (History Commands)

用于查看和管理YUM的操作历史。

| 命令                        | 详细说明                                                     |
| :-------------------------- | :----------------------------------------------------------- |
| `yum history`               | 列出所有YUM操作的历史记录，包括事务ID、操作时间、命令和影响的包数量。 |
| `yum history info [ID]`     | 显示指定事务ID的详细信息。                                   |
| `yum history undo [ID]`     | 撤销指定事务ID的操作。例如，如果该事务是安装了一个包，`undo`会卸载它。 |
| `yum history redo [ID]`     | 重做指定事务ID的操作。                                       |
| `yum history rollback [ID]` | 将系统回滚到指定事务ID之前的状态。                           |

---

## 第二部分：常用参数实战案例

本部分提供针对常见运维场景的具体YUM命令及其详细解释。

### 场景一：查询软件包信息

![image-20260914185840463](RPM-YUM.assets/image-20260914185840463.png)

#### 1. 搜索软件包
```bash
yum search nginx
```

- **功能说明**：在所有可用仓库中搜索名称或摘要包含 "nginx" 的软件包。
- **使用场景**：当你知道软件的大致名称，但不确定确切的包名时使用。

#### 2. 查看软件包详细信息

```
yum info nginx
```

- **功能说明**：显示`nginx`包的详细信息，包括版本、发布日期、大小、依赖关系和描述。
- **使用场景**：在安装前了解软件包的详细信息。

#### 3. 列出所有已安装的软件包

```
yum list installed
```

- **功能说明**：列出系统上所有已安装的 RPM 软件包。
- **使用场景**：系统审计、检查特定软件是否已安装。

#### 4. 查找哪个包提供了特定文件

1. 先安装epel扩展软件源（必须先做） 

yum install epel-release -y 

2. 再安装

htop yum install htop -y

htop 是交互式进程监控工具，是 top 命令的增强版本，可直观查看 CPU、内存占用与进程状态

```
yum provides /usr/bin/htop
```

- **功能说明**：查找并显示哪个软件包包含`/usr/bin/htop`这个可执行文件。
- **使用场景**：当你需要某个命令或文件，但系统提示 "command not found" 时，用来查找需要安装的包。

### 场景二：安装与升级软件

#### 1. 安装单个软件包

```
yum install -y nginx
```

- **功能说明**：安装`nginx`软件包，`-y`参数表示自动确认所有提示。
- **使用场景**：快速安装所需软件，无需手动交互。

#### 2. 安装多个软件包

```
yum install -y vim wget curl
```

- **功能说明**：同时安装`vim`, `wget`, `curl`三个软件包。
- **使用场景**：一次性安装多个常用工具。

#### 3. 更新系统中所有软件包

```
yum update -y
```

- **功能说明**：更新系统中所有已安装的软件包到最新版本。
- **使用场景**：定期系统维护，确保系统安全和软件最新。**注意**：生产环境中应谨慎使用，建议先测试。

#### 4. 仅更新指定软件包

```
yum update -y nginx
```

- **功能说明**：仅将`nginx`软件包更新到最新版本。
- **使用场景**：只更新特定服务，避免影响其他组件。

#### 5. 仅下载软件包不安装

```
yum install --downloadonly --downloaddir=/tmp/rpms nginx
```

- **功能说明**：将`nginx`及其依赖包下载到`/tmp/rpms`目录，但不进行安装。
- **使用场景**：为离线环境准备安装包。

### 场景三：卸载软件

#### 1. 卸载软件包

```
yum remove -y nginx
```

- **功能说明**：卸载`nginx`软件包。
- **使用场景**：不再需要某个软件时进行清理。

#### 2. 卸载软件并清理孤立依赖

```
yum autoremove -y nginx
```

- **功能说明**：卸载`nginx`，并自动移除因`nginx`安装而产生且不再被其他包依赖的包。
- **使用场景**：彻底清理软件及其残留依赖。

### 场景四：管理 YUM 仓库

#### 1. 查看当前启用的仓库

```
yum repolist
```

- **功能说明**：列出所有已启用的 YUM 仓库。
- **使用场景**：检查仓库配置是否正确，确认软件来源。

#### 2. 清理并重建缓存

```
yum clean all && yum makecache
```

- **功能说明**：首先清理所有 YUM 缓存，然后重新下载并生成仓库元数据缓存。
- **使用场景**：当 YUM 出现 "找不到包" 或元数据错误时，通常可以通过此命令解决。

### 场景五：高级操作

#### 1. 查看 YUM 操作历史

```
yum history
```

- **功能说明**：显示所有 YUM 操作的历史记录。
- **使用场景**：审计系统变更，查找问题根源。

#### 2. 撤销上一次 YUM 操作

```
yum history undo last
```

- **功能说明**：撤销最近一次的 YUM 操作（如安装、更新、删除）。
- **使用场景**：当错误执行了某个 YUM 命令后，快速恢复系统状态。

#### 3. 从特定仓库安装软件

```
yum --disablerepo='*' --enablerepo=epel install -y htop
```

- **功能说明**：临时禁用所有仓库，仅启用`epel`仓库，然后安装`htop`。
- **使用场景**：当多个仓库提供同一个包，需要从特定仓库安装时。

------

## 参考资料与信息来源

1. [Chapter 9. Yum - Red Hat Customer Portal](https://docs.redhat.com/de/documentation/red_hat_enterprise_linux/7/html/system_administrators_guide/ch-yum) - Red Hat
2. [Linux 命令 - yum（RPM 包管理工具） - CSDN 博客](https://blog.csdn.net/qq_32808455/article/details/164012573) - CSDN
3. [50 YUM Command Examples for RHEL or CentOS Users - UbuntuPIT](https://www.ubuntupit.com/yum-command-examples-for-rhel-or-centos-users/) - UbuntuPIT
4. [yum(8) — Linux manual page - man7.org](https://man7.org/linux/man-pages/man8/yum.8@@yum.html?utm_source=openai) - [man7.org](https://man7.org)





## 案例 1：单文件 C 程序（最简 HelloWorld）

hello.c

```
#include <stdio.h>
int main(){    
    printf("Hello GCC\n");    
    return 0;
} 
```

编译命令：

```
gcc hello.c -o hello 
```

运行：

```
./hello 
```

### 参数逐行解释

- `gcc`：调用 GCC C 语言编译器程序
- `hello.c`：输入源文件，C 语言源代码文件
- `-o`：output 缩写，**指定输出文件**，后面紧跟输出文件名
- `hello`：生成的可执行程序名字

> 补充：如果省略 `-o hello`，默认输出可执行文件名为 `a.out`

------

## 案例 2：分步编译（4 步：预处理→编译→汇编→链接，考试高频）

源码还是 hello.c

### ① 预处理（生成 .i，展开头文件、宏）

```
gcc -E hello.c -o hello.i 
```

参数解释：

- `-E`：只执行**预处理**阶段，做完就停止，不继续后面编译
- `hello.c`：原始 C 源码
- `-o hello.i`：将预处理后的代码输出到 `hello.i`（预处理文件，纯 C 文本）

### ② 编译（转汇编代码 .s）

```
gcc -S hello.i -o hello.s 
```

参数解释：

- `-S`：执行预处理 + 编译，**生成汇编代码**后停止，不做汇编成机器码
- `hello.i`：上一步得到的预处理文件
- `-o hello.s`：输出汇编文件 `hello.s`（汇编语言文本）

### ③ 汇编（转目标文件 .o 机器码，未链接）

```
gcc -c hello.s -o hello.o 
```

参数解释：

- `-c`：执行预处理、编译、汇编；生成**目标文件 (.o)**，**不执行链接**
- `hello.s`：汇编源码文件
- `-o hello.o`：输出目标文件 `hello.o`，二进制机器码，但还不能直接运行

### ④ 链接（目标文件 → 可执行程序）

```
gcc hello.o -o hello 
```

参数解释：

- `hello.o`：目标文件
- `-o hello`：把目标文件 + 系统库进行链接，生成最终可执行文件 `hello`

### 考点汇总

- `-E`：只做预处理，输出`.i`
- `-S`：生成汇编代码`.s`
- `-c`：生成目标文件`.o`，**不链接**
- `-o`：指定输出文件名称



## 最简 Makefile（自我介绍 intro.c）

源码 `intro.c`

```
#include <stdio.h>
int main()
{
    printf("=====自我介绍=====\n");
    printf("姓名：张三\n");
    printf("年龄：20\n");
    printf("爱好：Linux编译学习\n");
    return 0;
}
```

新建 `Makefile`（文件名固定，M 大写）

```
# 目标：intro  依赖：intro.c
intro: intro.c
	gcc intro.c -o intro

# 清理：删除编译产物
clean:
	rm -f intro *.o *.i *.s
```

> ⚠️ 注意：`gcc` 和 `rm` 前面**必须是 Tab，不能空格**，否则报错！

### 执行命令

```
# 执行编译，自动找Makefile
make
# 运行程序
./intro
# 清理编译生成文件
make clean
```

### 执行流程解释

1. `make` 读取 Makefile，看目标`intro`，检查依赖`intro.c`
2. 如果 intro.c 修改过，自动执行后面 gcc 命令；源码没改动，**不会重复编译**（make 核心优势）
3. `make clean`：执行清理规则，删除可执行文件、目标文件

## 1. `intro: intro.c`

- `intro`：**目标 (target)**，就是最终要生成的文件（可执行程序 intro）
- `intro.c`：**依赖文件 (prerequisite)**，生成 intro 需要的源码 含义：**如果 intro.c 的修改时间比 intro 新（源码改动了），就执行下面的命令**；如果源码没改，make 不会重复编译。

## 2. `gcc intro.c -o intro`

属于**规则命令**，上面的条件满足就执行 调用 gcc 编译器，把`intro.c`源码编译，输出可执行文件`intro`。

## 3. `clean:`

`clean` 是**伪目标**，不是文件，不会自动执行。 只有你手动敲 `make clean` 的时候，才会执行它下面的命令。

## 4. `rm -f intro *.o *.i *.s`

- `rm`：删除文件
- `-f`：强制删除，**不弹出确认提示，文件不存在也不报错**
- `intro`：删掉编译出来的可执行程序
- `*.o`：所有目标文件（汇编后生成的.o）
- `*.i`：预处理后的文件
- `*.s`：汇编代码文件

> 作用：一键清理本次编译产生的所有产物，恢复干净源码环境。



# CentOS7 Nginx 源码编译安装完整实操文档（Markdown）

> 环境：CentOS 7 x86_64，源码编译三步曲：`./configure` → `make` → `make install`

## 1. 关闭防火墙与 selinux（实验环境可选）

```
# 关闭防火墙
systemctl stop firewalld
systemctl disable firewalld

# 关闭selinux
setenforce 0
```

## 2. 安装编译依赖环境

源码编译需要 gcc 编译器、pcre（正则）、zlib（压缩）库

```
yum install -y gcc gcc-c++ make pcre-devel zlib-devel openssl-devel
```

- `gcc gcc-c++`：C/C++ 编译器
- `make`：编译工具
- `pcre‑devel`：支持 nginx rewrite 重写功能
- `zlib‑devel`：gzip 压缩模块依赖
- `openssl‑devel`：HTTPS ssl 加密模块依赖

## 3. 下载 Nginx 源码包

| 参数 | 全称        | 含义                                                         |
| ---- | ----------- | ------------------------------------------------------------ |
| `-z` | `--gzip`    | 使用 **gzip** 压缩 / 解压。后缀 `.tar.gz` / `.tgz` 就要加这个；如果只是 `.tar` 包不加。 |
| `-x` | `--extract` | **提取、解压**（extract）；打包时用 `-c`（create 创建包），解压用 `-x`。 |
| `-v` | `--verbose` | 显示详细过程（verbose），解压时打印每一个被解压出来的文件    |
| `-f` | `--file`    | 指定**文件名**，**必须放在参数最后！** 后面紧跟压缩包名称。  |

```
# 切换到存放源码目录
cd /usr/local/src

# 下载nginx源码（1.24.0稳定版）
wget https://nginx.org/download/nginx-1.24.0.tar.gz

# 解压源码包
tar -zxvf nginx-1.24.0.tar.gz

# 进入源码目录
cd nginx-1.24.0
```

## 4. ./configure 预编译配置（重点）

> 作用：检测系统环境、检查依赖、设置编译参数、生成 Makefile 编译脚本

```
./configure \
--prefix=/usr/local/nginx \
--with-http_ssl_module 
```

参数解释：

- `--prefix=/usr/local/nginx` **指定安装路径（非常重要）**，后续所有程序、配置文件全部放到这个目录
- `--with-http_ssl_module` 开启 HTTPS ssl 模块

> ✅执行成功：末尾输出 `Configuration summary`，没有 error 报错。 ❌如果报错：缺少依赖库，回到第 2 步安装对应的 devel 开发包。

## 5. make 编译

> 作用：读取 Makefile，把源代码翻译成二进制可执行程序，消耗 CPU 时间

```
make -j2 
```

> 不需要加 `-j` 教学实验直接`make`即可；服务器多核可以`make -j2`加速。 出现 error 代表编译失败，需要排查错误日志。

## 6. make install 安装

> 作用：复制编译好的二进制程序、配置文件、html 页面到`--prefix`指定目录

```
make install
```

> ⚠️注意：**不是 make install 到 rpm 数据库，rpm -qa 查不到源码安装的 nginx**

## 7. 源码安装目录结构说明 `/usr/local/nginx`

```
/usr/local/nginx
├── sbin/nginx        # nginx主程序二进制
├── conf/nginx.conf   # 主配置文件
├── html/             # 默认网页根目录
├── logs/             # 访问日志、错误日志
```

## 8. Nginx 启停命令（源码安装没有 systemd 服务，需要执行二进制程序）

```
# 启动nginx
/usr/local/nginx/sbin/nginx

# 停止nginx（优雅停止，处理完现有连接再退出）
/usr/local/nginx/sbin/nginx -s stop

# 重载配置（修改conf后重载，不中断业务）
/usr/local/nginx/sbin/nginx -s reload

# 查看版本
/usr/local/nginx/sbin/nginx -v
```

把命令加入环境变量，方便直接敲 nginx：

```
echo 'export PATH=$PATH:/usr/local/nginx/sbin' >> /etc/profile
source /etc/profile

# 之后直接使用
nginx
nginx -s reload
nginx -s stop
```

## 9. 验证访问

浏览器访问服务器 IP，出现 nginx 欢迎页面代表安装成功。

## 10. 源码包卸载方式（重点考点）

> 源码编译**没有 rpm/yum 卸载命令**，直接删除安装目录！

```
# 先停止nginx
nginx -s stop

# 删除整个安装目录
rm -rf /usr/local/nginx

# 删除环境变量（可选）
vim /etc/profile
# 删除 export PATH那一行
source /etc/profile
```

## 11. 常见故障

1. `./configure`报错缺少 xxx-devel：yum 安装对应 devel 开发库
2. 80 端口被占用：关闭占用 80 的 httpd 服务 `systemctl stop httpd`
3. 浏览器访问不了：防火墙、selinux 没有关闭

## 12. 课堂简答题总结

1. 源码三步曲分别干什么？

- `./configure`：环境检测、指定编译参数，生成 Makefile
- `make`：编译源码为二进制程序
- `make install`：复制文件到安装目录完成部署

1. 源码安装软件 rpm -qa 为什么查不到？

> 源码不会写入 rpm 数据库，rpm 数据库只记录 rpm/yum 安装的软件。

1. 源码卸载怎么做？

> 停止服务，直接 rm -rf 删除安装目录。



# CentOS7 httpd (Apache) 源码编译安装完整实操文档

环境：CentOS 7 x86_64，源码编译三步曲：`./configure → make → make install`

> 说明：httpd 源码编译依赖 apr、apr-util，这两个是 Apache 底层依赖库，CentOS7 自带的版本过低，推荐一起源码编译安装。

## 1. 关闭防火墙与 selinux（实验环境可选）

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

![image-20260917181154798](RPM-YUM.assets/image-20260917181154798.png)



> 检查端口：`netstat -tulpn | grep 80`

## 10. 源码包卸载方式（重点考点）

源码编译没有 rpm/yum 卸载命令，**直接删除安装目录**！

```
# 先停止httpd服务
httpd -k stop

# 删除httpd主目录
rm -rf /usr/local/httpd
# 删除apr、apr-util依赖目录
rm -rf /usr/local/apr
rm -rf /usr/local/apr-util

# 删除环境变量（可选）
vim /etc/profile
# 删除 export PATH那一行，保存退出
source /etc/profile
```

------

## 拓展：可选，手动创建 systemd 服务文件（方便 systemctl 管理 httpd）

新建 `/usr/lib/systemd/system/httpd.service`

```
[Unit]
Description=Apache HTTP Server
After=network.target

[Service]
Type=forking
ExecStart=/usr/local/httpd/bin/httpd
ExecReload=/usr/local/httpd/bin/httpd -k graceful
ExecStop=/usr/local/httpd/bin/httpd -k stop
PrivateTmp=true

[Install]
WantedBy=multi-user.target
# 重载systemd
systemctl daemon-reload
# 之后可以使用
systemctl start httpd
systemctl stop httpd
systemctl reload httpd
systemctl enable httpd
```

# 问题

**1、CentOS7 yum 报错：Could not resolve host: [mirrorlist.centos.org](https://mirrorlist.centos.org)**

 备份旧源

```shell
mv /etc/yum.repos.d/CentOS-Base.repo /etc/yum.repos.d/CentOS-Base.repo.bak
```

下载阿里云 CentOS7 归档源

下载阿里云 CentOS7 的 yum 源配置文件，直接覆盖保存到系统 yum 仓库配置目录下，替换系统原来的官方源。

```shell
curl -o /etc/yum.repos.d/CentOS-Base.repo https://mirrors.aliyun.com/repo/Centos-7.repo
```

清理并重建 yum 缓存

```shell
yum clean all
yum makecache
```

测试安装 vim

```shell
yum install vim -y
```

