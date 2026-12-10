"""Conditional M18 evaluator for labeled, pre-fork examples. No collection of labels here."""
import random
from time import perf_counter_ns

FEATURES = ("enabled_actors", "queue_depth", "shared_read_keys", "shared_write_keys", "remaining_depth")


def connected_groups(rows):
    parent = {}
    def find(key):
        parent.setdefault(key,key)
        while parent[key]!=key:
            parent[key]=parent[parent[key]]
            key=parent[key]
        return key
    for row in rows:
        a,b = find(("family",row["family"])), find(("repo",row["repository"]))
        parent[a]=b
    return [str(find(("family",row["family"]))) for row in rows]


def evaluate(rows, seed=17):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import average_precision_score, brier_score_loss
    from sklearn.model_selection import GroupKFold
    import numpy as np
    if any(set(r["features"])!=set(FEATURES) or not r["before_fork"] for r in rows):
        raise ValueError("Expected only allowlisted pre-fork features")
    if any(r["execution_ms"]<0 or r["label"] not in (0,1) for r in rows):
        raise ValueError("Invalid discovery observation")
    groups=connected_groups(rows)
    n=len(set(groups))
    if n<3:
        raise ValueError("Ranking gate needs at least three independent family/repository groups")
    X=np.asarray([[r["features"][k] for k in FEATURES] for r in rows],dtype=float)
    y=np.asarray([r["label"] for r in rows])
    results=[]
    for train,test in GroupKFold(n_splits=min(5,n)).split(X,y,groups):
        if len(set(y[train]))<2:
            raise ValueError("Untrainable split: one training class")
        start=perf_counter_ns()
        model=LogisticRegression(random_state=seed).fit(X[train],y[train])
        train_ms=(perf_counter_ns()-start)/1e6
        start=perf_counter_ns()
        scores=list(model.predict_proba(X[test])[:,1])
        score_ms=(perf_counter_ns()-start)/1e6
        shuffled=scores.copy()
        random.Random(seed+int(test[0])).shuffle(shuffled)
        for method,values,overhead in (("ranker",scores,score_ms),("shuffled_score",shuffled,score_ms),
                ("conflict_count",list(X[test,3]),0.0)):
            time_ms=overhead
            detected=False
            for i in sorted(range(len(test)),key=lambda i:-values[i]):
                time_ms+=rows[test[i]]["execution_ms"]
                if y[test[i]]:
                    detected=True
                    break
            reliability=[]
            if method!="conflict_count":
                for j in range(5):
                    ix=[i for i,v in enumerate(values) if min(4,int(5*v))==j]
                    if ix:
                        reliability.append((len(ix),float(np.mean([values[i] for i in ix])),float(y[test[ix]].mean())))
            results.append(dict(method=method,groups=sorted({groups[i] for i in test}),train_ms=train_ms,
               score_ms=overhead,found=detected,discovery_or_censor_ms=time_ms,
               average_precision=float(average_precision_score(y[test],values)) if y[test].any() else None,
               brier=float(brier_score_loss(y[test],values)) if method!="conflict_count" else None,
               reliability=reliability))
    return results
