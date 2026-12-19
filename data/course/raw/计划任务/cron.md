## 前置环境准备

虚拟机要求：CentOS7 / CentOS8 系统，root 用户操作； 检查 crond 服务状态：

```
systemctl status crond
# 如果未启动执行
systemctl start crond
systemctl enable crond
```

> 知识点：crond 是守护进程，每分钟扫描定时任务，最小精度 1 分钟，不启动所有 cron 任务失效。

------

# 第一部分：课堂上机实操练习步骤（分模块，对应课件章节）

## 练习模块 1：at 一次性计划任务（对应第一章 at 命令）

### 练习目标

掌握 at 一次性定时任务创建、查看、删除；区分 at（一次性）和 cron（周期性）。

#### 操作步骤

1. 安装 at 工具（最小化系统默认没有）

```
yum install at -y
systemctl start atd
systemctl enable atd
```

1. 任务需求：**5 分钟后，在 /root/at_test.txt 写入 "at 一次性任务执行成功"** 执行命令：

```
at now + 5 minutes
```

输入任务命令：

```
echo "at一次性任务执行成功" > /root/at_test.txt
```

按`Ctrl+D`提交任务。

1. 查看待执行 at 任务

```
atq
# 输出会显示任务编号、执行时间
```

1. 测试删除任务（把刚才的任务删掉，不等待执行）

> 将下面数字替换为 atq 查到的任务编号

```
atrm 任务编号
```

1. 验证：`cat /root/at_test.txt`，文件无内容，证明任务被删除。

------

## 练习模块 2：crontab 基础操作

### 练习目标

掌握`crontab -e、-l、-r`；创建、查看、备份、删除用户级定时任务；验证任务执行。

> 危险提醒：`crontab -r`直接清空全部任务，无确认！操作前必须备份！

#### 实操 1：创建测试定时任务

需求：**每 5 分钟，向 /root/cron_test.log 追加输出当前系统时间**

1. 编辑 crontab 任务

```
crontab -e
```

写入一行任务：

```
*/1 * * * * /bin/date >> /root/cron_test.log
```

保存退出（vim 编辑器：`ESC`，输入`:wq`回车）

1. 查看已经配置的定时任务

```
crontab -l
```

> 确认刚才的任务行出现在输出中。

1. 等待 5 分钟，验证执行结果

```
cat /root/cron_test.log
```

> 如果看到多条时间输出，代表任务执行成功。

#### 实操 2：定时任务备份（生产习惯）

```
crontab -l > /root/mycron_backup.txt
# 查看备份文件
cat /root/mycron_backup.txt
```

#### 实操 3：删除单条任务（推荐方式）

```
crontab -e
# 删除刚才 */5 的那一行，保存退出
crontab -l #确认任务消失
```

> ⚠️不要直接执行 crontab -r，若要体验删除全部任务，先确认已经备份。

#### 实操 4：模拟普通用户 crontab

```
# 创建普通用户testuser
useradd testuser
# 给testuser设置定时任务，root使用-u参数
crontab -u testuser -e
# 写入：* * * * * echo "testuser任务" >> /home/testuser/test.log
crontab -u testuser -l
```

> 知识点：每个用户拥有自己独立 crontab 任务，以该用户权限运行。

## 练习模块 3：系统级 crontab 任务实操

> 用户级：`crontab -e`；系统级：`/etc/crontab`、`/etc/cron.d/`，**多一个执行用户字段**

### 操作步骤

1. 编辑系统全局 crontab 文件

```
vim /etc/crontab
```

在文件末尾增加任务：**每一分钟，root 用户向 /var/log/sys_cron.log 写入字符串**

```
*/1 * * * * root /bin/echo "系统级定时任务运行" >> /var/log/sys_cron.log
```

保存退出，**不需要重启 crond，配置立即生效**。

1. 使用`/etc/cron.d/`目录放置独立任务文件

```
vim /etc/cron.d/mytask
```

写入内容（格式同样需要指定用户名 root）

```
*/1 * * * * root /bin/echo "cron.d目录任务" >> /var/log/cron_d.log
```

> 知识点：软件安装经常把定时任务放到 /etc/cron.d，便于管理，不和 /etc/crontab 混杂。

## 练习模块 4：crontab 排错实操

> 常见故障现象：crontab -l 看到任务，但是任务没有输出，不执行。

### 操作步骤

1. 查看 crond 服务状态

```
systemctl status crond
```

1. 查看 crontab 系统日志，定位任务执行记录

```
tail -f /var/log/cron
```

> 日志中可以看到任务启动、报错记录。

1. 复现经典故障 1：命令写相对路径，模拟任务失败

```
crontab -e
# 错误写法，只写date不写绝对路径
* * * * * date >> /root/bad.log
```

> 手动敲 date 可以执行，crontab 环境 PATH 很短，可能识别不到；解决：写`/bin/date`绝对路径。

1. 复现经典故障 2：脚本没有执行权限

```
echo 'echo "脚本运行"' > /root/test.sh
chmod -x /root/test.sh #去掉执行权限
crontab -e
#加入任务
* * * * * /root/test.sh >> /root/sh_fail.log
```

> 观察日志 /var/log/cron，任务会执行失败；修复命令：`chmod +x /root/test.sh`

1. 排错标准流程笔记 ①确认 crond 服务启动；②看`/var/log/cron`日志；③复制 crontab 里面完整命令行手动在 shell 执行，复现报错。

## 练习模块 5：实战案例上机练习

> 全部使用绝对路径，输出重定向日志，复杂逻辑写脚本，crontab 只调用脚本。

### 案例 1：数据库备份模拟（没有 mysql 就模拟备份文件）

需求：每天凌晨 2 点，备份 /etc 目录，备份文件带日期，保存到 /backup 目录

1. 创建备份目录

```
mkdir -p /backup
```

1. crontab -e 写入定时任务

```
*/1 * * * * /bin/tar -zcf /backup/etc_$(date +\%Y\%m\%d).tar.gz /etc >> /backup/backup.log 2>&1
```

> ⚠️注意 crontab 里面百分号`%`必须转义写成`\%`，否则任务出错，这是高频坑！

CentOS7 安装 MariaDB 完整实训步骤（root 用户执行，对接前面 mysqldump 定时备份任务）

# 课堂任务

任务 1：每 1 分钟往 /root/hello.txt 追加写入一行 “内容”

> 三种级别：**用户 crontab、crontab 系统级别、cron.d 目录文件**

① 用户级别 crontab（root 用户）

```
crontab -e
```

写入这一行：

```
* * * * * echo "内容" >> /root/hello.txt
```

保存退出。

查看任务：

```
crontab -l
```

② crontab 系统级别（/etc/crontab）

```
vi /etc/crontab
```

在文件末尾添加：

```
* * * * * root echo "内容" >> /root/hello.txt
```

> /etc/crontab 必须指定执行用户（root）

③ cron.d 级别（/etc/cron.d/ 下新建任务文件）

```
vi /etc/cron.d/hellotask
```

文件内写入：

```
* * * * * root echo "内容" >> /root/hello.txt
```

任务 2：三个不同级别任务，**全部输出追加到同一个文件 /root/hello.txt**

- 用户级别：`echo "用户级别hello" >> /root/hello.txt`
- crontab 系统级别：`echo "Crontab级别hello" >> /root/hello.txt`
- cron.d 级别：`echo "Cron.d级别hello" >> /root/hello.txt`

① 用户 crontab

```
crontab -e
```

添加：

```
* * * * * echo "用户级别hello" >> /root/hello.txt
```

② /etc/crontab

```
vi /etc/crontab
```

添加：

```
* * * * * root echo "Crontab级别hello" >> /root/hello.txt
```

③ /etc/cron.d/hellotask2

```
vi /etc/cron.d/hellotask2
```

写入：

```
* * * * * root echo "Cron.d级别hello" >> /root/hello.txt
```

常用验证命令

```
# 查看文件内容
tail -f /root/hello.txt

# 重启crond服务（CentOS）
systemctl restart crond
systemctl enable crond
```

> 说明：`>>` 就是**追加模式**，不会覆盖原有内容。`* * * * *` 代表**每分钟执行一次**。

需要我把**清空任务、删除这 3 种定时任务**的命令也一并给你吗？

任务 2 的三个内容我想按顺序输出

# 原理说明

crontab**同一分钟触发**时，3 条任务的执行顺序默认是不确定的（系统调度随机）。 想要**固定顺序输出：用户级别 hello → Crontab 级别 hello → Cron.d 级别 hello**，有两种方案：

方案一（推荐，最简单：写在**同一条定时任务**里面，用`;`顺序执行）

只需要**1 个定时任务**，一次性顺序执行三条 echo，保证输出顺序固定。

### 用户级 crontab 方式（crontab -e）

```
crontab -e
```

填入：

```
* * * * * echo "用户级别hello" >> /root/hello.txt ; echo "Crontab级别hello" >> /root/hello.txt ; echo "Cron.d级别hello" >> /root/hello.txt
```

> 分号`;`：前一条命令执行完，才跑下一条，顺序严格固定。

方案二（保留 3 个独立定时任务，错开秒级执行，适合题目要求「三个不同级别」分别写任务）

> cron 只能**按分钟**调度，不能直接定义秒。所以用`sleep`延时，在同一分钟内错开执行。

- 0 秒：执行【用户级别 hello】
- 20 秒：sleep 20 再执行【Crontab 级别 hello】
- 40 秒：sleep 40 再执行【Cron.d 级别 hello】

1. 用户级别 crontab：`crontab -e`

```
* * * * * echo "用户级别hello" >> /root/hello.txt
```

1. /etc/crontab 系统级

```
vi /etc/crontab
```

添加

```
* * * * * root sleep 20; echo "Crontab级别hello" >> /root/hello.txt
```

1. /etc/cron.d/hellotask2

```
vi /etc/cron.d/hellotask2
* * * * * root sleep 40; echo "Cron.d级别hello" >> /root/hello.txt
```

> 效果：每分钟 第 0 秒：写入 用户级别 hello 等待 20s → 写入 Crontab 级别 hello 等待 40s → 写入 Cron.d 级别 hello 打开 `tail -f /root/hello.txt` 查看，顺序固定。







# 步骤 1：安装软件包

```
yum install mariadb-server mariadb -y
```

> `mariadb-server`：数据库服务端；`mariadb`：客户端，自带`mysqldump`备份工具

步骤 2：启动服务 + 设置开机自启

```
systemctl start mariadb
systemctl enable mariadb
```

步骤 3：查看服务状态，确认正常运行

```
systemctl status mariadb
```

✅ 看到 `active (running)` 代表启动成功

步骤 4：数据库安全初始化（非常关键，设置 root 密码，对应课件里的 `-p123456`）

```
mysql_secure_installation
```

交互问答，**直接按下面顺序输入**：

1. `Enter current password for root (enter for none):` → **直接回车**（新装数据库 root 无密码）
2. `Set root password? [Y/n]` → `Y`
3. `New password:` → `123456`
4. `Re-enter new password:` → `123456`
5. `Remove anonymous users? [Y/n]` → 回车（Y，删除匿名用户）
6. `Disallow root login remotely? [Y/n]` → 回车（Y，禁止 root 远程登录）
7. `Remove test database and access to it? [Y/n]` → 回车（Y，删除 test 库）
8. `Reload privilege tables now? [Y/n]` → 回车（Y，刷新权限）

> 这样数据库 root 账号密码就是 `root / 123456`，和课件命令匹配

步骤 5：登录数据库，创建测试库 dbname（备份需要这个库）

```
mysql -uroot -p123456
```

进入 MariaDB 命令行，执行：

```
CREATE DATABASE dbname;
exit;
```

> 退出数据库，回到 Linux shell

步骤 6：验证 mysqldump 备份命令（测试课件里的备份命令）

```
mkdir -p /backup
/usr/bin/mysqldump -uroot -p123456 dbname > /backup/db_$(date +%Y%m%d).sql
```

执行完查看备份文件：

```
ls /backup
```

看到 `db_20261012.sql`，代表备份命令可用！

步骤 7：配置 crontab 定时任务（就是你课件需求：每天凌晨 2 点备份，保留 30 天）

```
crontab -e
```

写入这一行（⚠️ crontab 里面`%`必须转义`\%`）

```
0 2 * * * /usr/bin/mysqldump -uroot -p123456 dbname > /backup/db_$(date +\%Y\%m\%d).sql && find /backup -name "db_*.sql" -type f -mtime +30 -delete
```

保存退出：`Esc` → `:wq`

查看任务确认：

```
crontab -l
```

快速测试（不用等到凌晨 2 点）

临时修改任务为每分钟执行，测试功能：

```
* * * * * /usr/bin/mysqldump -uroot -p123456 dbname > /backup/db_$(date +\%Y\%m\%d).sql && find /backup -name "db_*.sql" -type f -mtime +30 -delete
```

> 测试成功后，务必改回 `0 2 * * *`

实训收尾清理（做完实验清理环境）

```
# 删除定时任务
crontab -r
# 删除备份目录
rm -rf /backup
# 可选：停止卸载mariadb（不需要数据库时）
# systemctl stop mariadb
# yum remove mariadb-server mariadb -y
```

### 案例 2：清理过期文件模拟

需求：每周日凌晨 3 点，删除 /root/testlog 目录 7 天以上的 log 文件

```
mkdir -p /root/testlog
crontab -e
0 3 * * 0 /usr/bin/find /root/testlog -name "*.log" -mtime +7 -delete
```

查找最近 1 分钟创建 / 修改的 log 文件

> > `-mmin -1`：修改时间在**1 分钟以内**
>
> ```
> /usr/bin/find /root/testlog -name "*.log" -mmin -1 -print
> ```
>
> 最佳实践：上线前把 `-delete`改为`-print`，先打印确认文件，再执行删除。

### 案例 3：磁盘监控模拟

每 10 分钟采集磁盘信息写入日志

```
*/10 * * * * /bin/df -h >> /root/disk_monitor.log
```

### 案例 4：工作日巡检脚本

1. 写脚本`/scripts/check.sh`

```
mkdir /scripts
vim /scripts/check.sh
```

脚本内容：

```
#!/bin/bash
uptime
free -h
```

uptime

字段拆解：

1. `14:35:22`：当前系统时间
2. `up 12 days, 4:18`：系统已经连续运行 **12 天 4 小时 18 分钟**（开机多久，判断是否重启）
3. `2 users`：当前登录的用户数量
4. `load average: 0.35, 0.42, 0.38`：**1 分钟、5 分钟、15 分钟系统平均负载**

> 负载含义：等待 CPU 的进程数量。 单核 CPU：负载接近 1 为满负载；4 核 CPU，负载接近 4 才算跑满。

free -h

字段解释：

- `total`：总内存大小
- `used`：已经被程序占用的内存
- `free`：完全空闲、没被使用的内存
- `shared`：共享内存
- `buff/cache`：缓冲区 + 页缓存（Linux 会尽量利用空闲内存做缓存，提升 IO 速度，这部分内存可回收）
- `available`：**重点！** 系统还可以分配给新程序使用的内存（最有参考价值）

Swap：交换分区（磁盘充当虚拟内存）

- Swap used 如果数值持续变大，说明物理内存不足，系统在用磁盘交换，性能会暴跌。

赋予执行权限：

```
chmod +x /scripts/check.sh
```

crontab 任务：周一至周五早上 8 点执行脚本，输出写入日志

```
0 8 * * 1-5 /bin/bash /scripts/check.sh >> /var/log/check_sys.log 2>&1
```

linux 里默认 3 个文件描述符：

- `0`：**标准输入 stdin**
- `1`：**标准输出 stdout**（正常打印的信息）
- `2`：**标准错误 stderr**（报错信息）

> 重定向符号 `>`：把输出写到文件，而不是屏幕。

`2>&1` 的含义：

> **把 标准错误 (2) 重定向到 标准输出 (1) 指向的同一个位置**

`2>&1`：**让错误信息和正常信息走同一个输出通道**。

## 练习模块 6：crontab 三大坑复现（第五章最佳实践）

1. **坑 1：环境变量 PATH 问题**

> 手动执行命令成功，crontab 执行失败。 解决：全部使用命令绝对路径，脚本开头`source /etc/profile`加载环境。

1. **坑 2：相对路径问题**

> 脚本内部使用`./xxx`，cron 执行工作目录是用户家目录，不是脚本存放目录。 解决：脚本开头先 cd 切换目录；所有文件使用绝对路径。

1. **坑 3：用户权限问题** 普通用户 crontab 不能操作只有 root 可读的文件；需要 root 权限的任务放到 root 的 crontab。

------

# 第二部分：课后习题

## 二、读时间写 crontab 完整行（写出【时间表达式 + 命令】，命令统一输出内容到 /root/out.log）

示例：每分钟输出时间 `* * * * * /bin/date >> /root/out.log`

1. 每天凌晨 3 点整执行命令输出字符串
2. 周一到周五，9 点‑18 点，每 30 分钟执行
3. 每周五晚上 22 点清理临时日志文件
4. 每 2 小时整点执行一次
5. 每月 1 号凌晨 1 点执行脚本`/root/month_task.sh`
6. 工作日早上 8:30 执行脚本
7. 每天 9 点和 18 点两个时间点执行任务

## 写 crontab 表达式参考答案

1. `0 3 * * * /bin/echo "task run" >> /root/out.log`
2. `*/30 9‑18 * * 1‑5 /bin/echo "task run" >> /root/out.log`
3. `0 22 * * 5 /bin/echo "task run" >> /root/out.log`
4. `0 */2 * * * /bin/echo "task run" >> /root/out.log`
5. `0 1 1 * * /bin/bash /root/month_task.sh >> /root/out.log`
6. `30 8 * * 1‑5 /bin/bash /root/daily.sh >> /root/out.log`
7. `0 9,18 * * * /bin/echo "task run" >> /root/out.log`

## 五、课后实操大题（需要虚拟机完成，提交操作结果截图）

### 实操题 1（基础必做）

需求：

1. 创建目录`/data/backup`；
2. 编写 crontab 任务：**每天凌晨 2 点，打包备份`/etc`目录到 /data/backup，文件名携带当天日期；**
3. 将脚本输出和错误全部重定向写入`/data/backup/run.log`；
4. 要求写出完整 crontab 行；并验证配置，提供 crontab -l 截图。

1. 创建备份目录

```
mkdir -p /data/backup
```

2. 编写 crontab 定时任务（**完整一行**）

> 每天凌晨 02:00，打包 /etc，文件名带日期，所有输出写入 `/data/backup/run.log`

```
0 2 * * * /bin/tar -zcf /data/backup/etc_$(date +\%Y\%m\%d).tar.gz /etc > /data/backup/run.log 2>&1
```

⚠️ **crontab 里面百分号`%`必须转义成`\%`**，否则 crontab 会把 % 当成换行符，这是坑点！

解释这一行

- `0 2 * * *`：分 时 日 月 周 → 每天凌晨 2 点 0 分
- `/bin/tar -zcf`：gzip 压缩打包，-c 创建 -f 指定文件
- `/data/backup/etc_$(date +\%Y\%m\%d).tar.gz` → etc_20261018.tar.gz 这种格式
- `/etc` 要备份的源目录
- `> /data/backup/run.log 2>&1`：stdout+stderr 全部写入日志文件

3. 编辑 crontab

```
crontab -e
```

把上面那一行粘贴进去，保存退出（vim 按 ESC，`:wq`）

4. 验证任务

```
crontab -l
```

执行后输出内容示例：

```
0 2 * * * /bin/tar -zcf /data/backup/etc_$(date +\%Y\%m\%d).tar.gz /etc > /data/backup/run.log 2>&1
```

> 



