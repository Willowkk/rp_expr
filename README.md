# rp_expr

Repeat-pattern expression（重复模式表达式）解析与联合去重库，提供序列 token 化、重复 pattern 折叠与 symbol DAG 构建。遵循 MIT License，见 `LICENSE`。

## 功能

输入是多段 `PrimitiveId` 序列 `list[list[TokenId]]`。模块先对所有序列共享同一套词表，再用分隔符拼接成一条序列并递归折叠重复 pattern：

- `Tokenize`：为所有序列统一分配 primitive token id，相同 primitive 在不同序列中复用同一个 id。
- `FlattenTokenListPass`：为每段序列插入只出现一次的 separators，并把内容 token 整体偏移，使重复 pattern 不会跨越序列边界。
- `FoldTokensPass`：在 `window_size` 范围内找出出现次数最多的重复连续 pattern，按长度和频次评分，自适应缩短到至少存在两个不相交匹配后，为新 pattern 分配一个 symbol token id 并替换所有匹配位置。symbol 绑定的是一个**有序**的 child token tuple。
- `RecursiveFoldTokensPass`：重复执行折叠，直到没有可折叠的重复 pattern，或在 `fold_times` 次后停止。
- `UnflattenAndSubThresholdPass`：按 separator 把序列拆回多段，并把每段剩余的连续内容折成一个 root token。最终 `LetsListTokenRpExpr.body_rp_expr` 中每段序列对应一个 root，所有 symbol 通过 `symbol_token_ids` 与 `symbol_token_tensors` 构成有序 DAG。
- `LongestRpExprParser`：在外层按递减窗口多次调用 `RpExprParser`，支持比默认窗口更长的 pattern。

同一有序 pattern 在两段序列里会得到同一个 symbol token id；不同顺序的 pattern 得到不同 id。联合输入两段序列后，可以从各自的 root 沿 `symbol_token_tensors` 取出可达 token 集合，再把两个集合的对称差作为序列之间的粗粒度差异指标。

## 结构性差异分

`get_deduped_structural_diff(a, b)` 对两段 PrimitiveId 序列做联合去重，把两段序列各自折叠成有序 motif token 集合，返回两个集合的对称差占并集的比例 `|A Δ B| / |A ∪ B|`。相同有序 motif 共享 token，重复次数差异被折叠分桶吸收，结果位于 `[0, 1]`；两段序列均为空时返回 `None`。

完整说明、示例分数和关联测试见 [`get_deduped_structural_diff.md`](get_deduped_structural_diff.md)。

## 依赖

- Python >= 3.9
- `numpy`
- `torch`

## 用法：计算两段序列的对称差

下面的例子演示如何联合解析两段序列并计算它们的 token 集合对称差。`parser` 同时接收两段序列，共享的有序 pattern 会折叠成同一个 symbol token id；`get_unique_symbols_in_lets` 返回每段序列 root 可达、去掉 root 自身的 token 集合；两个集合的对称差 `sets[0] ^ sets[1]` 就是只在其中一段序列中出现过的 TokenId 集合，可作为两段序列的粗粒度结构差异指标。

```python
from rp_expr import RpExprParser, get_unique_symbols_in_lets

parser = RpExprParser(window_size=8, fold_policy="default")
expr, token_id2primitive_id = parser([
    [0, 1] * 5,  # 第一段序列
    [0, 1] * 4,  # 第二段序列
])
```

```python
# expr: LetsListTokenRpExpr
# token_id2primitive_id: list[int]，下标是 TokenId，值是对应的 PrimitiveId
token_id2primitive_id
# Out: [0, 1]

# list[int]，每个元素是一个 symbol token id
expr.symbol_token_ids
# Out: [2, 3, 4, 5]

# list[numpy.ndarray]，每个数组是一维 int64 的有序 child TokenId 序列
[t.tolist() for t in expr.symbol_token_tensors]
# Out: [[0, 1, 0, 1, 0, 1], [0, 1], [2, 3, 3], [2, 3]]

# list[numpy.ndarray]，每段输入序列对应一个 shape 为 (1,) 的 root TokenId 数组
[t.tolist() for t in expr.body_rp_expr]
# Out: [[4], [5]]
```

```python
# sets: list[set[int]]，每段序列对应一个集合，
# 包含该序列 root 可达的 TokenId 并去掉 root 自身
sets = get_unique_symbols_in_lets(expr)
sets
# Out: [{0, 1, 2, 3}, {0, 1, 2, 3}]

# diff: set[int]，两段序列的对称差，即只在一侧出现过的 TokenId
# 两段序列只是重复次数不同，共享同一组 motif token，因此对称差为空
diff = sets[0] ^ sets[1]
diff
# Out: set()
```

## Nsight Systems

Run `python -m examples.nsys.compare left.nsys-rep right.sqlite` from the repository root.
The [extractor](examples/nsys/timeline.py) reads Linux Python main-thread NVTX names, including repeats.
Raw reports require the `nsys` CLI. SQLite exports need only the Python standard library for extraction.
The [example](examples/nsys/compare.py) shares a vocabulary across both traces before scoring.
Work on separate worker threads is outside this comparison.

## 测试

```bash
python -m unittest discover -s tests -v
```

现有测试覆盖 tokenize、flatten、单次 fold、递归 fold、threshold fold、reachable_symbols、get_unique_symbols_in_lets、get_deduped_structural_diff 以及联合去重的符号集合差异。
