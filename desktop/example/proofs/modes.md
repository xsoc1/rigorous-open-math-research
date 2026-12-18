# L1 · 离散 Fourier 模态

下标取模 $n$, 对函数 $f$ 有
$$
(Lf)(j)=2f(j)-f(j-1)-f(j+1).
$$

设 $\zeta=e^{2\pi i/n}$. 取 $f_k(j)=\zeta^{kj}$, 其中 $k=0,\ldots,n-1$. 则
$$
Lf_k=(2-\zeta^k-\zeta^{-k})f_k.
$$
若 $k\ne \ell$, 内积为 $\sum_{j=0}^{n-1}\zeta^{(k-\ell)j}=0$, 因为公比不是 1 而其 $n$ 次方为 1. 这些非零向量两两正交, 恰有 $n$ 个, 因此构成基.

[从全部特征值选出第一个正值 →](spectrum.md)
