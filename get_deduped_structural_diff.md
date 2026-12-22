# get\_deduped\_structural\_diff：两段序列的结构性差异

`get_deduped_structural_diff(a, b)` 接收两段 PrimitiveId 序列，内部联合调用 `RpExprParser` 和 `get_unique_symbols_in_lets`，把两段序列各自折叠成有序 motif token 集合，再返回：

$ 
\text{get\_deduped\_diff}(a, b) = \frac{|A \triangle B|}{|A \cup B|}
 $

其中 $A$、$B$ 是两段序列各自的可达 TokenId 集合（有折叠 root 时去掉 root 自身）。结果位于 `[0, 1]`；两段输入序列都为空时返回 `None`。

## 从字符串到 PrimitiveId

实际使用时，序列通常是对外可见的字符串或事件名。先用同一张字符表把两段字符串编码成 PrimitiveId 序列，保证相同字符在两段序列中对应同一个 PrimitiveId，再交给 `get_deduped_structural_diff`：



```
from rp_expr import get_deduped_structural_diff

def tokenize_pair(a: str, b: str) -> tuple[list[int], list[int]]:
    vocab: dict[str, int] = {}

    def encode(s: str) -> list[int]:
        return [vocab.setdefault(ch, len(vocab)) for ch in s]

    return encode(a), encode(b)

a_ids, b_ids = tokenize_pair("AAABBBCCCD", "AAABBBCCC")
a_ids
# Out: [0, 0, 0, 1, 1, 1, 2, 2, 2, 3]
b_ids
# Out: [0, 0, 0, 1, 1, 1, 2, 2, 2]
get_deduped_structural_diff(a_ids, b_ids)
# Out: 0.5
```

## 示例



```
def diff(a: str, b: str):
    a_ids, b_ids = tokenize_pair(a, b)
    return get_deduped_structural_diff(a_ids, b_ids)

diff("AAABBBCCCD", "AAABBBCCCD")
# Out: 0.0

diff("AAABBBCCCD", "AAABBBCCCE")
# Out: 0.6

diff("AAABBBCCCD", "AAABBBCCCDD")
# Out: 0.125

diff("ABABABABAB", "ABABABAB")
# Out: 0.0

diff("AB" * 300, "AB" * 250)
# Out: 0.1111111111111111

diff("AB", "AB" * 300)
# Out: 0.6

diff("ABABAB", "ACACAC")
# Out: 0.8333333333333334

diff("ABC" * 5, "ACB" * 5)
# Out: 0.5714285714285714

diff("AB" * 5, "AB" * 4 + "C")
# Out: 0.3333333333333333

diff("", "")
# Out: None

diff("", "AB" * 5)
# Out: 1.0
```



| 对比场景                          | 分数    | 含义                            |
| ----------------------------- | ----- | ----------------------------- |
| `AAABBBCCCD` vs `AAABBBCCCD`  | 0.0   | 完全相同                          |
| `AAABBBCCCD` vs `AAABBBCCC`   | 0.5   | 少了一个尾部 motif                  |
| `AAABBBCCCD` vs `AAABBBCCCE`  | 0.6   | 大部分结构共享，尾部符号变化                |
| `AAABBBCCCD` vs `AAABBBCCCDD` | 0.125 | 只多出一段重复 D                     |
| `ABABABABAB` vs `ABABABAB`    | 0.0   | 仅重复次数不同，共享同一批 motif 桶         |
| `AB*300` vs `AB*250`          | 0.111 | 重复次数接近，只差少量高层桶符号              |
| `AB` vs `AB*300`              | 0.6   | 重复规模差异大，桶结构差异明显               |
| `ABABAB` vs `ACACAC`          | 0.833 | 子表达式内容变化，结构性差异大               |
| `ABC*5` vs `ACB*5`            | 0.571 | 顺序改变，ordered motif 变成不同 token |
| `AB*5` vs `AB*4+C`            | 0.333 | 多出不同尾部 motif                  |
| `""` vs `""`                  | None  | 两段空序列返回 `None`                |
| `""` vs `AB*5`                | 1.0   | 单侧为空，结构差异拉满                   |

## 与编辑距离、LCS 等逐位置算法的对比

编辑距离把序列当作逐位置字符串，对每个插入、删除、替换计分；LCS 只保留公共子序列，也依赖位置顺序。下表同时列出 `get_deduped_structural_diff`、归一化 Levenshtein 距离（编辑距离除以两段序列长度的最大值）和归一化 LCS 距离（`1 - LCS(a, b) / max(len(a), len(b))`）：



```
def edit_distance(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1]

# 归一化编辑距离：edit_distance(a, b) / max(len(a), len(b))
# 归一化 LCS 距离：1 - LCS(a, b) / max(len(a), len(b))
```



| 对比场景                          | `get_deduped_structural_diff` | 归一化编辑距离 | 归一化 LCS 距离 | 观察                                        |
| ----------------------------- | ----------------------------- | ------- | ---------- | ----------------------------------------- |
| `AAABBBCCCD` vs `AAABBBCCCD`  | 0.0                           | 0.0     | 0.0        | 三者都判断为相同                                  |
| `AAABBBCCCD` vs `AAABBBCCC`   | 0.5                           | 0.1     | 0.1        | 编辑距离 / LCS 只看少了 1 个字符；结构分看到尾部 motif 缺失    |
| `AAABBBCCCD` vs `AAABBBCCCE`  | 0.6                           | 0.1     | 0.1        | 逐位置算法对单字符替换敏感；结构分对 motif 词汇变化更敏感          |
| `AAABBBCCCD` vs `AAABBBCCCDD` | 0.125                         | 0.091   | 0.091      | 多出的重复 D 被折叠成少量高层差异                        |
| `ABABABABAB` vs `ABABABAB`    | 0.0                           | 0.2     | 0.2        | 仅重复次数不同，结构分完全抵消，逐位置算法仍按长度差计分              |
| `AB*300` vs `AB*250`          | 0.111                         | 0.167   | 0.167      | 重复次数接近时结构分更小，逐位置算法随长度差线性增长                |
| `AB` vs `AB*300`              | 0.6                           | 0.997   | 0.997      | 逐位置算法接近最大值；结构分仍识别出共同 motif                |
| `ABABAB` vs `ACACAC`          | 0.833                         | 0.5     | 0.5        | 子表达式整体变化，结构分放大这种 motif 词汇差异               |
| `ABC*5` vs `ACB*5`            | 0.571                         | 0.667   | 0.333      | ordered motif 顺序变化被结构分识别，LCS 却因保留子序列而低估差异 |
| `AB*5` vs `AB*4+C`            | 0.333                         | 0.2     | 0.2        | 结构分识别出额外尾部 motif                          |
| `""` vs `""`                  | None                          | —       | —          | 两段空序列返回 `None`，归一化分母为 0                   |
| `""` vs `AB*5`                | 1.0                           | 1.0     | 1.0        | 单侧为空，三种指标都给出最大差异                          |

优势主要体现在：



* **不在意重复次数细节**：`ABABABABAB` 与 `ABABABAB` 的重复模式相同，`get_deduped_structural_diff` 返回 0，而编辑距离仍按缺失字符数计分。

* **不被长序列长度差淹没**：`AB` 与 `AB*300` 的编辑距离接近 1，结构分仍保留共同 motif 的贡献。

* **直接比较有序 motif 词汇**：顺序改变、motif 替换会变成不同 `token_id`，对称差直接反映结构变化，而不依赖逐位置对齐。

* **不要求两段序列一一对齐**：编辑距离需要 O (len (a) \* len (b)) 的对齐计算，且错位会连锁放大；`get_deduped_structural_diff` 在联合折叠后的 token 集合上计算，天然没有位置对齐假设。

两者不是互相替代关系：编辑距离适合衡量局部逐字符改动，`get_deduped_structural_diff` 适合衡量两段序列在重复模式层面的结构性差异。

## 为什么它贴近人的直觉

人类的感官对数量、时长和响度的分辨更接近比例尺度或对数尺度：相邻倍数之间的差异显著，而同一量级内的变化相对不明显。比如面对 300 次和 250 次重复，人会觉得两者 “差不多”；面对 1 次和 300 次，则会觉得是完全不同的规模。

rp\_expr 的递归 fold 在效果上类似这种分层分桶。每次 fold 把窗口内固定长度的重复片段折叠成一个新的 `token_id`，这个 `token_id` 绑定的是一个有序子表达式；已折叠的符号还能继续参与更高层的折叠。于是重复次数不是以原始事件数直接进入比较，而是被编码成多层桶符号：相近的重复次数共享绝大部分低层和中层桶符号，只在最高层留下较少差异；重复规模跨出多个层级时，才会出现大量不同的 token。`AB*300` 与 `AB*250` 只得到 0.111，而 `AB` 与 `AB*300` 得到 0.6，正是这种对数式压缩的体现。

同时，因为每个 fold token 编码了有序的子表达式，同一 motif 在两段序列里共享 id，顺序不同的 motif 得到不同 id。对称差只回答 “哪些结构化的 motif 只在一边出现”，不要求逐事件一一对齐，也不把重复次数当成需要逐个抵消的位置。这种 “先按层级压缩重复，再比较有序 motif 词汇” 的方式，更接近人看两段重复结构时先抓整体模式、忽略中等程度重复次数波动的直觉。

## 关联测试

测试文件：[tests/test\_get\_deduped\_structural\_diff.py](tests/test_get_deduped_structural_diff.py)



| 测试方法                                                          | 验证内容                                             |
| ------------------------------------------------------------- | ------------------------------------------------ |
| `test_identical_repeated_sequences`                           | 相同序列分数为 0                                        |
| `test_repeat_count_diff_5_vs_4_is_bucketed_away`              | 少量重复次数差异被折叠抵消                                    |
| `test_large_repeat_count_difference_is_smaller_than_1_vs_300` | 300 vs 250 比 1 vs 300 更接近                        |
| `test_repeat_count_within_same_bucket_can_cancel`             | 同一折叠桶内的重复次数差异可抵消                                 |
| `test_different_operator_motif_has_high_score`                | 子表达式内容不同得到高分                                     |
| `test_reordered_motif_is_detected`                            | 顺序变化被 ordered token 识别                           |
| `test_extra_tail_is_detected`                                 | 额外尾部结构被识别                                        |
| `test_single_token_sequences`                                 | 单 token 序列 `[0]` vs `[0]` 为 0，`[0]` vs `[1]` 为 1 |
| `test_returns_none_when_both_sequences_are_empty`             | 两段序列均为空时返回 `None`，单侧为空为 1                        |
| `test_score_is_in_unit_interval`                              | 返回值位于 `[0, 1]`                                   |

运行：



```
python -m unittest discover -s tests -v
```