"""独立验证 OpenRouter Embeddings；不读取或修改应用的模型配置。"""

from __future__ import annotations

import sys
from math import sqrt

from openai import OpenAI

API_BASE_URL = "https://openrouter.ai/api/v1"
MODEL = "nvidia/nemotron-3.5-embed-1b:free"

# 仅使用合成文本和此前失败的课件片段进行诊断。
QUERY = "如何列出系统里已经安装的 RPM 软件包？"
PROBLEM_CHUNK = """12.3 若想显示真实图片
把图片放进网站目录，`image` 字段写相对路径即可：

`bash
mkdir -p /usr/share/nginx/html/hometown-img
# 上传图片到该目录后
chown -R nginx:nginx /usr/share/nginx/html/hometown-img
`

页面中把卡片改成带 `<img>`：

`php
<img src="hometown-img/<?php echo $row['image']; ?>" alt="<?php echo $row['title']; ?>"
     style="width:240px;height:100%;object-fit:cover;">
`

| 参数 | 含义 |
|---|---|
| `src` | 图片相对路径，相对于网站根目录 |
| `object-fit: cover` | 图片铺满容器并裁掉多余部分，不变形 |
| `alt` | 图片无法显示时的替代文字，也用于无障碍 |

> 图片不显示时检查：文件是否真的在目录里（`ls`）、属主是否 nginx、浏览器是否 404（看 access.log 的状态码）。

---"""

TEST_CASES = [
    ("普通文本对照", "这是普通说明文字，用于作为内容筛查对照。"),
    ("PHP 表达式对照", "<?php echo $row['image']; ?>"),
    ("只有 img 标签名", "<img>"),
    ("img 加 src 属性", '<img src="example.jpg">'),
    ("img 加 alt 属性", '<img alt="example">'),
    ("img 同时带 src 和 alt", '<img src="example.jpg" alt="example">'),
    ("普通 div 标签对照", "<div>example</div>"),
    ("纯文本描述 img 属性（无尖括号）", "img src example.jpg alt example"),
    ("HTML 转义后的 img 标签", "&lt;img src=\"example.jpg\" alt=\"example\"&gt;"),
    ("原始完整 PHP/HTML 图片代码", PROBLEM_CHUNK),
]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    left_norm = sqrt(sum(value * value for value in left))
    right_norm = sqrt(sum(value * value for value in right))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


def main() -> int:
    # 仅供本机临时测试：粘贴已轮换的新 Key；提交到 GitHub 前务必清空。
    # 在引号内填写新 Key；不要使用已公开过的 Key
    api_key = ""  # 在引号内填写已轮换的新 Key；不要使用已公开过的 Key
    if not api_key.strip():
        print(
            "请先在脚本的 api_key 变量中填写新创建的 OpenRouter API Key。",
            file=sys.stderr,
        )
        return 2

    client = OpenAI(api_key=api_key, base_url=API_BASE_URL)
    print(f"模型：{MODEL}")
    print("采用逐条请求，便于确认历史失败片段是否单独触发 422。")

    try:
        query_vector = client.embeddings.create(
            model=MODEL,
            input=QUERY,
        ).data[0].embedding
    except Exception as exc:
        status_code = getattr(exc, "status_code", None)
        print(
            f"问题文本向量化失败（HTTP {status_code or '未知'}）：{exc}",
            file=sys.stderr,
        )
        return 1

    successful = []
    failed = False
    for label, text in TEST_CASES:
        print(f"\n测试：{label}")
        try:
            vector = client.embeddings.create(
                model=MODEL,
                input=text,
            ).data[0].embedding
        except Exception as exc:
            failed = True
            status_code = getattr(exc, "status_code", None)
            print(f"  失败（HTTP {status_code or '未知'}）：{exc}")
            continue

        print(f"  成功，向量维度：{len(vector)}")
        successful.append((cosine_similarity(query_vector, vector), label))

    if successful:
        print("\n成功向量化的文本与查询的余弦相似度：")
        for score, label in sorted(successful, reverse=True):
            print(f"  {score:.4f}  {label}")

    if failed:
        print("\n至少一段文本失败；请查看上方对应文本和 HTTP 状态。")
        return 1

    print("\n所有文本均已成功向量化。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
