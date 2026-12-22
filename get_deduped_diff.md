# get\_deduped\_diff：两段序列的结构性差异

`get_deduped_diff(a, b)` 接收两段 `list[int]` 形式的 PrimitiveId 序列，内部联合调用 `RpExprParser` 和 `get_unique_symbols_in_lets`，把两段序列各自折叠成有序 motif token 集合，再返回：

$ 
\text{get\_deduped\_diff}(a, b) = \frac{|A \triangle B|}{|A \cup B|}
 $

其中 $A$、$B$ 是两段序列各自的可达 TokenId 集合（有折叠 root 时去掉 root 自身）。结果位于 `[0, 1]`；两段输入序列都为空时返回 `None`。

## 为什么它贴近人的直觉

fold 产生的新 `token_id` 绑定一个有序子表达式，因此同一有序 motif 在两段序列里共享 id，顺序不同的 motif 得到不同 id。对称差只关心 “哪些 motif 只在一边出现”，不逐事件对齐，也不把重复次数当成一一对应的位置。重复次数差异被折叠成层级分桶：相近的重复次数通常共享绝大部分桶符号，分数接近 0；差异跨出分桶或结构发生变化时，分数才会升高。

## 示例



```
from rp_expr import get_deduped_diff

get_deduped_diff([0, 1] * 5, [0, 1] * 4)
# Out: 0.0

get_deduped_diff([0, 1] * 300, [0, 1] * 250)
# Out: 0.1111111111111111

get_deduped_diff([0, 1] * 1, [0, 1] * 300)
# Out: 0.6

get_deduped_diff([0, 1] * 300, [0, 1] * 200)
# Out: 0.0

get_deduped_diff([0, 1] * 5, [0, 2] * 5)
# Out: 0.8571428571428571

get_deduped_diff([0, 1, 2] * 5, [0, 2, 1] * 5)
# Out: 0.5714285714285714

get_deduped_diff([0, 1] * 5, [0, 1] * 4 + [2])
# Out: 0.3333333333333333

get_deduped_diff([0], [0])
# Out: 0.0

get_deduped_diff([], [])
# Out: None
```



| 对比场景                       | 分数    | 含义                                             |
| -------------------------- | ----- | ---------------------------------------------- |
| `[0,1]*5` vs `[0,1]*5`     | 0.0   | 完全相同                                           |
| `[0,1]*5` vs `[0,1]*4`     | 0.0   | 仅重复次数不同，共享同一批 motif 桶                          |
| `[0,1]*300` vs `[0,1]*250` | 0.111 | 重复次数接近，只差少量高层桶符号                               |
| `[0,1]*1` vs `[0,1]*300`   | 0.6   | 重复规模差异大，桶结构差异明显                                |
| `[0,1]*5` vs `[0,2]*5`     | 0.857 | 子表达式内容变化，结构性差异大                                |
| `[0,1,2]*5` vs `[0,2,1]*5` | 0.571 | 顺序改变，ordered motif 变成不同 token                  |
| `[0,1]*5` vs `[0,1]*4+[2]` | 0.333 | 多出不同尾部 motif                                   |
| `[0]` vs `[0]`             | 0.0   | 相同单 token 序列，非空集合差集为空 |
| `[]` vs `[]`               | None  | 两段序列均为空 |

## 关联测试

测试文件：[tests/test\_get\_deduped\_diff.py](tests/test_get_deduped_diff.py)



| 测试方法                                                          | 验证内容                      |
| ------------------------------------------------------------- | ------------------------- |
| `test_identical_repeated_sequences`                           | 相同序列分数为 0                 |
| `test_repeat_count_diff_5_vs_4_is_bucketed_away`              | 少量重复次数差异被折叠抵消             |
| `test_large_repeat_count_difference_is_smaller_than_1_vs_300` | 300 vs 250 比 1 vs 300 更接近 |
| `test_repeat_count_within_same_bucket_can_cancel`             | 同一折叠桶内的重复次数差异可抵消          |
| `test_different_operator_motif_has_high_score`                | 子表达式内容不同得到高分              |
| `test_reordered_motif_is_detected`                            | 顺序变化被 ordered token 识别    |
| `test_extra_tail_is_detected`                                 | 额外尾部结构被识别                 |
| `test_single_token_sequences`                                  | 单 token 序列 `[0]` vs `[0]` 为 0，`[0]` vs `[1]` 为 1 |
| `test_returns_none_when_both_sequences_are_empty`              | 两段序列均为空时返回 `None`，单侧为空为 1 |
| `test_score_is_in_unit_interval`                              | 返回值位于 `[0, 1]`            |

运行：



```
python -m unittest discover -s tests -v
```