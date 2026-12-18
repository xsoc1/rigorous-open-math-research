# T1 · 谱隙的精确表达式

**命题.** 对任意 $n\geq3$, 无权环图 $C_n$ 的组合拉普拉斯谱隙满足
$$
\lambda_2(C_n)=4\sin^2\!\left(\frac{\pi}{n}\right).
$$

## 证明

由 [L1 的特征基](modes.md), 全部特征值为
$$
\mu_k=2-2\cos(2\pi k/n)=4\sin^2(\pi k/n),
\quad k=0,\ldots,n-1.
$$

其中只有 $\mu_0$ 为零, 且 $\mu_k=\mu_{n-k}$ 对 $1\leq k<n$ 成立. 因此只需在
$1\leq k\leq \lfloor n/2\rfloor$ 中取最小值.

由于 $\sin x$ 在 $[0,\pi/2]$ 上严格递增, 最小正值出现在 $k=1$ 及其对称位置 $k=n-1$. 这就是按重数排列的第二个特征值. $\square$

> 此处用的是组合拉普拉斯. 若换成归一化拉普拉斯, 对二正则图还应除以 2.

[继续读 C1 · 缩放极限](limit.md)
