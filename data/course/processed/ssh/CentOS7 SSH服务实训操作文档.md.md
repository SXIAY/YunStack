# CentOS7 SSH服务配置 实训操作文档

---

## 一、实训环境
| 角色 | 主机名 | IP地址 | 说明 |
|---|---|---|---|
| SSH服务端 | ssh-server | 192.168.203.46 | 被远程连接，运行sshd服务 |
| SSH客户端 | ssh-client | 192.168.203.47 | 发起SSH连接，生成密钥 |

### 前置准备（两台机器都要做）
```bash
# 关闭防火墙
systemctl stop firewalld
systemctl disable firewalld
# 关闭SELinux
setenforce 0
```

> 重要提醒：做禁止root登录、改端口、关密码认证这类实验时，**一定要保留一个本地终端窗口不要关闭**，防止远程锁死连不回去。

---

## 任务1：基础SSH密码登录
### 操作步骤（在客户端192.168.203.47执行）
1. 确认能ping通服务端
```bash
ping 192.168.203.46
```
2. 用root账号远程登录服务端
```bash
ssh root@192.168.203.46
```
### 操作过程会看到的提示
- 第一次连接会提示：`Are you sure you want to continue connecting (yes/no)?`，输入`yes`回车
- 然后提示输入服务端root密码，输入后回车就登录成功
### 预期结果
命令行提示符从客户端变成服务端，代表已经远程进入服务器。

---

## 任务2：远程执行单条命令（不进入交互终端）
### 操作
在客户端直接把要在服务端执行的命令写在ssh后面：
```bash
# 查看服务端网卡IP
ssh root@192.168.203.46 ip a
# 查看服务端磁盘使用情况（-h=以G/M人类可读格式显示）
ssh root@192.168.203.46 df -h
```
### 预期结果
命令直接返回服务端的执行结果，不会进入远程交互终端。

---

## 任务3：sshd安全配置案例（在服务端192.168.203.46操作）
> 所有配置文件路径：`/etc/ssh/sshd_config`
> 改完任何配置，必须重启sshd生效：`systemctl restart sshd`

### 案例3.1：禁止root用户远程登录
1. 打开配置文件
```bash
vim /etc/ssh/sshd_config
```
2. 找到配置项修改为：
```ini
PermitRootLogin no
```
3. 重启服务
```bash
systemctl restart sshd
```
4. 测试：客户端执行`ssh root@192.168.203.46`，会被拒绝登录。
> 注意：只是禁止远程SSH登录root，本地控制台登录不受影响。
> 实验完成后改回`PermitRootLogin yes`恢复。

![image-20261103105736820](CentOS7 SSH服务实训操作文档.assets/image-20261103105736820.png)

### 案例3.2：修改SSH监听端口为2222

1. 修改配置
```ini
Port 2222
```
2. 重启sshd服务
3. 客户端连接必须加`-p`参数（-p=port指定端口）
```bash
ssh -p 2222 root@192.168.203.46
```
> 高频坑：不加-p参数默认连22端口，会报连接超时。

### 案例3.3：过滤查看生效配置
用之前学过的sed命令，过滤配置文件里的注释和空行：
```bash
sed '/^\s*#/d;/^\s*$/d' /etc/ssh/sshd_config
```
> 解释：`/d`=删除匹配行；`^\s*#`=删掉#开头的注释行；`^\s*$`=删掉空行。

---

## 任务4：重点实训——SSH密钥免密登录
> 目标：客户端47免密登录服务端46，不需要输密码
> 全程在客户端47执行

### 步骤1：客户端生成RSA密钥对

```
ssh-keygen -t rsa
```

> 解释：`-t`=type 指定加密算法，rsa 是常用的非对称加密算法。 执行后三次提示全部直接回车，不设置密钥密码：

```
Enter file in which to save the key (/root/.ssh/id_rsa):  【回车】
Enter passphrase (empty for no passphrase):               【回车】
Enter same passphrase again:                               【回车】
```

生成完成后，在客户端`/root/.ssh/`目录下会出现两个文件：

- `id_rsa`：私钥，留在客户端，绝对不能泄露
- `id_rsa.pub`：公钥，要推送到服务端

### 步骤 2：把公钥推送到服务端

```
ssh-copy-id root@192.168.203.46
```

第一次执行需要输入一次服务端 root 密码，命令自动完成：

1. 在服务端创建`.ssh`目录
2. 把客户端公钥写入服务端`/root/.ssh/authorized_keys`
3. 自动修正目录和文件权限

### 步骤 3：测试免密登录

```
ssh root@192.168.203.46
```

✅ 预期结果：不再提示输入密码，直接登录进入服务端。

### 步骤 4：验证服务端公钥文件

在服务端 46 执行，能看到客户端 47 的公钥内容：

```
cat /root/.ssh/authorized_keys
```

------

## 拓展知识点：SSH 四个核心文件说明

表格

| 文件            | 存放位置 | 核心作用                       | 是否保密           |
| --------------- | -------- | ------------------------------ | ------------------ |
| id_rsa          | 客户端   | 私钥，客户端签名凭证           | ✅ 绝密             |
| id_rsa.pub      | 客户端   | 公钥，要发给服务器             | ❌ 可公开           |
| authorized_keys | 服务端   | 信任的客户端公钥名单           | ❌ 仅服务器自己访问 |
| known_hosts     | 客户端   | 记录服务器的主机公钥，防中间人 | ❌ 可公开           |

### 1. id_rsa（客户端）

- 位置：客户端 `~/.ssh/id_rsa`
- 类型：**私钥（保密！）**
- 作用：客户端用来签名，证明 “我是这个密钥的持有者”，相当于你的身份证原件
- 权限：必须 `600`，只能自己读，其他用户一律不能看
- 内容示例：

```
-----BEGIN RSA PRIVATE KEY-----
一串很长的加密字符
-----END RSA PRIVATE KEY-----
```

> ⚠️ 严禁发给别人、上传到服务器，泄露之后任何人都能用这个私钥免密登录你的目标机器

### 2. id_rsa.pub（客户端）

- 位置：客户端 `~/.ssh/id_rsa.pub`
- 类型：**公钥（可以公开）**
- 作用：私钥配对的公钥，用来验证私钥签名是否合法；**这个就是我们推送到服务器的东西**
- 权限：一般 `644`，公开没关系
- 内容示例：

```
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQDxxxxxxx root@dhcp-client
```

结构拆分： `ssh-rsa` + 公钥字符串 + 注释（默认是 用户名 @主机名，仅标识，不参与校验）

### 3. authorized_keys（服务端）

- 位置：服务端 `~/.ssh/authorized_keys`
- 类型：**公钥清单**
- 作用：服务器的「信任名单」。只要客户端私钥对应的公钥写在这个文件里，就允许免密登录
- 权限要求：文件 `600`，上层 `.ssh` 目录 `700`，权限太松 SSH 会直接拒绝免密（安全机制）
- 内容：**一行一条公钥**，内容就是客户端的 `id_rsa.pub` 完整内容

```
ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABAQDxxxxxxx root@dhcp-client
```

> 可以放多个不同客户端的公钥，一行一个，多个机器都能免密登录这台服务器

### 4. known_hosts（客户端）

- 位置：客户端 `~/.ssh/known_hosts`
- 类型：**服务器主机公钥清单**
- 作用：客户端用来校验「服务器是不是真的那台机器，防止中间人劫持」
- 什么时候生成：你第一次 ssh 连接一台新服务器的时候，会提示 `Are you sure you want to continue connecting (yes/no)?`，输入 yes，就自动把这台服务器的主机公钥写入这个文件
- 内容格式：

```
192.168.203.46,xxx ssh-rsa AAAAyyyyyyyyyyyy 服务器主机公钥
```

结构：`服务器IP/域名` + 算法 + 服务器自身公钥

> 常见场景：服务器重装系统、换系统，主机公钥变了，再次 ssh 会报错 `Host key verification failed`，删掉这一行即可解决

### 免密登录完整流程串讲

1. 客户端生成一对：`id_rsa`（自留）、`id_rsa.pub`（公钥）
2. 把 `id_rsa.pub` 的内容追加到 **服务端 authorized_keys**
3. 客户端发起 ssh 连接：客户端拿 id_rsa 签名
4. 服务器拿 authorized_keys 里对应的公钥校验签名，校验通过 → 免密登录
5. 同时客户端对照 known_hosts，确认服务器主机公钥没变，防止中间人攻击

```bash
cat /root/.ssh/authorized_keys
```

---

## 任务5：scp安全文件传输
> 基于SSH的加密文件传输，格式和本地cp类似，远程地址加`用户@IP:路径`

### 客户端上传文件到服务端
```bash
# 在客户端47执行，把本地test.txt传到服务端/root目录
scp test.txt root@192.168.203.46:/root/
```

### 从服务端下载文件到客户端
```bash
# 在客户端47执行，把服务端/root/test.txt下载到本地当前目录
scp root@192.168.203.46:/root/test.txt ./
```
> 如果服务端改了端口，scp也要加`-P`参数（注意大写P）。

---

## 常见故障排查表
| 故障现象 | 原因 | 解决方法 |
|---|---|---|
| 连接超时 | 防火墙没关、sshd没启动、IP不通 | `systemctl start sshd`，用`journalctl -u sshd`看日志 |
| 密码登录失败 | 账号密码错、PermitRootLogin设为no | 检查配置，用普通用户测试登录 |
| 免密登录失败 | 权限不对（sshd校验严格） | 服务端执行：<br>`chmod 700 /root/.ssh`<br>`chmod 600 /root/.ssh/authorized_keys` |
| 改端口后连不上 | 客户端没加-p参数 | 连接时加`ssh -p 2222 root@IP` |
| 报错Host key verification failed | 服务器重装过，指纹变化 | 客户端执行`rm -rf ~/.ssh/known_hosts`删除旧指纹 |

---

## 课堂作业
（一）结合scp实现目录的递归上传下载。 

1. 在客户端47新建目录`ssh_dir_test`，目录内新建2个测试文本文件； 
2. 使用scp递归把整个目录上传到服务端`/tmp`； 
3. 使用scp把服务端`/var/log/messages`文件下载到客户端当前目录； 
4. 查看验证

（二）修改SSH服务监听端口为 22022： 

1. 修改服务端`sshd_config`配置文件，修改监听端口为22022； 
2. 重启sshd服务； 
3. 在客户端使用正确参数连接新端口； 
4. 实验完成改回默认22端口，重启服务恢复环境。

（三）删除免密登录 + 主机指纹清理

1. 登录服务端 46，删除`authorized_keys`中客户端 47 对应的公钥条目；
2. 返回客户端 47，测试连接 46，观察是否需要输入密码；
3. 在客户端执行删除 known_hosts 文件，再次 ssh 连接服务端，观察第一次连接出现什么提示。

# 删除之前配置的免密登录

分两种场景：

1. **取消【别的机器免密登录到当前这台 dhcp-client】**（当前机器 `/root/.ssh/authorized_keys` 里面存的是别人公钥）
2. **取消【dhcp-client 免密登录到 192.168.203.46】**（要去 192.168.203.46 上删）

场景 1：别的机器免密连本机（dhcp-client）

本机文件：`/root/.ssh/authorized_keys` 这个文件**一行一条公钥**，每一行代表一台允许免密登录的设备。

操作

```
# 先看里面所有公钥
cat ~/.ssh/authorized_keys
```

- 想删掉某一台：打开文件，删掉对应那一行

```
vi ~/.ssh/authorized_keys
```

- 想**全部清空，禁止所有公钥免密登录本机**：

```
> ~/.ssh/authorized_keys
```

> ⚠️ 清空后，所有依赖里面公钥的机器都不能免密登这台了，只能密码登录。

场景 2：取消 dhcp-client 免密登录到 192.168.203.46（你现在这个需求）

✅ 关键点：**允许 dhcp-client 免密登录的公钥，存在 192.168.203.46 的 `/root/.ssh/authorized_keys`，不在本机！**

1. 先登录 46 这台机器

```
ssh root@192.168.203.46
```

1. 查看里面公钥

```
cat ~/.ssh/authorized_keys
```

找到你 dhcp-client 的 `id_rsa.pub` 那一行，删除：

```
vi ~/.ssh/authorized_keys
```

保存退出。 删除之后：dhcp-client 再 ssh 连 46，就必须输密码。

> 补充：dhcp-client 本地的 `known_hosts` 只是记录主机指纹，**和免密认证无关**，删不删不影响免密； known_hosts 作用只是防止主机密钥变更告警。

额外：如果你想同时删掉本机的密钥对（dhcp-client 自己的私钥公钥）

如果你生成了 `id_rsa id_rsa.pub`，不想再用这套密钥：

```
rm -f ~/.ssh/id_rsa ~/.ssh/id_rsa.pub
```
