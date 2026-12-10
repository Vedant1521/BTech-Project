"""Inference over independent paired family summaries or independent binary pairs."""
from collections import Counter, defaultdict
from itertools import combinations, product
from math import comb, sqrt
import random
from statistics import NormalDist, mean


def disagreement(left, right=None):
    """Pairwise disagreement rate within `left` (W_v) or between `left` and `right` (B_v)."""
    pairs = combinations(left, 2) if right is None else product(left, right)
    total = different = 0
    for a, b in pairs:
        total += 1
        different += a != b
    return different / total if total else None


def paired_disagreement_interval(left, right):
    """Wilson 95% interval using each valid response at most once per contrast."""
    pairs = list(zip(left, right))
    if not pairs:
        return None
    n = len(pairs)
    changes = sum(a != b for a, b in pairs)
    rate = changes / n
    z = 1.959963984540054
    scale = 1 + z * z / n
    center = (rate + z * z / (2 * n)) / scale
    radius = z * (rate * (1 - rate) / n + z * z / (4 * n * n)) ** 0.5 / scale
    return {"pairs": n, "discordant": changes, "low": max(0, center - radius), "high": min(1, center + radius)}


def net_order_effect(order_ab, order_ba):
    """Compute within-noise-corrected order sensitivity: Delta = B_v - mean(W_AB, W_BA)."""
    between = disagreement(order_ab, order_ba)
    w_a = disagreement(order_ab)
    w_b = disagreement(order_ba)
    if between is None or w_a is None or w_b is None:
        return None
    within = (w_a + w_b) / 2.0
    return {"between": between, "within_ab": w_a, "within_ba": w_b, "within": within, "net": between - within}


def exact_sign_flip_p(deltas):
    """Exact two-sided paired permutation p-value over cluster-level paired deltas."""
    if not deltas:
        return None
    obs = mean(deltas)
    null = [mean(s * d for s, d in zip(signs, deltas)) for signs in product((-1, 1), repeat=len(deltas))]
    return {"n": len(deltas), "mean_delta": obs, "p_two_sided": sum(abs(x) >= abs(obs) for x in null) / len(null)}


def paired_binary(pairs):
    """Exact McNemar and Newcombe method 10 for left minus right."""
    if not pairs:
        return None
    if any(a not in (0,1) or b not in (0,1) for a,b in pairs):
        raise ValueError("Expected paired binary outcomes")
    counts=Counter(pairs)
    a,b,c,d=(counts[k] for k in ((1,1),(1,0),(0,1),(0,0)))
    n=len(pairs)
    p,q=(a+b)/n,(a+c)/n
    disc=b+c
    pvalue=min(1.,2*sum(comb(disc,i) for i in range(min(b,c)+1))/(2**disc))
    z=NormalDist().inv_cdf(.975)
    def wilson(x):
        center=(x+z*z/(2*n))/(1+z*z/n)
        half=z*sqrt(x*(1-x)/n+z*z/(4*n*n))/(1+z*z/n)
        return center-half,center+half
    lo,hi=wilson(p)
    lq,hq=wilson(q)
    cov=a*d-b*c
    denom=sqrt((a+b)*(a+c)*(b+d)*(c+d))
    rho=(max(0,cov-n/2) if cov>0 else cov)/denom if denom else 0.
    def width(x,y):
        return sqrt(max(0,x*x+y*y-2*rho*x*y))
    return dict(n=n,discordant=disc,mcnemar_p=pvalue,difference=p-q,
                newcombe95=(p-q-width(p-lo,hq-q),p-q+width(hi-p,q-lq)))


def signed_rank(deltas):
    """Exact sign randomization with midranks and zero differences removed."""
    values=sorted((abs(x),x>0) for x in deltas if x!=0)
    ranks=[]
    i=0
    while i<len(values):
        j=i+1
        while j<len(values) and values[j][0]==values[i][0]:
            j+=1
        ranks.extend([i+1+j]*(j-i))
        i=j
    target=sum(rank for rank,(_,positive) in zip(ranks,values) if positive)
    distribution=Counter({0:1})
    for rank in ranks:
        distribution.update({k+rank:v for k,v in list(distribution.items())})
    mid=sum(ranks)/2
    return sum(v for k,v in distribution.items() if abs(k-mid)>=abs(target-mid))/(2**len(ranks))


def summarize_families(rows, seed=17, resamples=5000):
    """Each fork contributes one paired estimate; families receive equal weight."""
    forks=defaultdict(dict)
    for family,fork,left,right in rows:
        if fork in forks[family]:
            raise ValueError("Supply one paired summary per fork")
        forks[family][fork]=(left,right)
    if not forks:
        return None
    pairs=[tuple(mean(col) for col in zip(*values.values())) for values in forks.values()]
    deltas=[a-b for a,b in pairs]
    n=len(deltas)
    a12=sum((x>y)+0.5*(x==y) for x,_ in pairs for _,y in pairs)/(n*n)
    interval=None
    if n>=3 and len(set(deltas))>1:
        rng=random.Random(seed)
        samples=sorted(mean(rng.choices(deltas,k=n)) for _ in range(resamples))
        estimate=mean(deltas)
        normal=NormalDist()
        bias=(sum(x<estimate for x in samples)+0.5*samples.count(estimate))/resamples
        bias=normal.inv_cdf(min(1-.5/resamples,max(.5/resamples,bias)))
        leave=[mean(deltas[:i]+deltas[i+1:]) for i in range(n)]
        center=mean(leave)
        diffs=[center-x for x in leave]
        acc=sum(x**3 for x in diffs)/(6*sum(x*x for x in diffs)**1.5)
        def endpoint(prob):
            z=normal.inv_cdf(prob)+bias
            adjusted=normal.cdf(bias+z/(1-acc*z))
            return samples[round(adjusted*(resamples-1))]
        interval=endpoint(.025),endpoint(.975)
    return dict(families=n,forks=sum(map(len,forks.values())),mean_paired_delta=mean(deltas),
                wilcoxon_exact_p=signed_rank(deltas),a12=a12,bca95_family=interval)
