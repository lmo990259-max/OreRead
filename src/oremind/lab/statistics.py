"""Balanced main effects, pure-error tests and exact comparisons of supplied run means."""
from collections import defaultdict
from fractions import Fraction
from math import exp, lgamma, log, log1p

from .design import mean, observations, report


def _beta_direct(a,b,x):
    """Regularized incomplete beta on its fast side, DLMF 8.17.22-23."""
    if x <= 0:
        return 0.0

    def nonzero(v):
        return v if abs(v)>1e-280 else 1e-280

    c, d, h = 1.0, 0.0, 1.0
    for j in range(1,513):
        m = j//2
        if j%2:
            coefficient = -(a+m)*(a+b+m)*x/((a+2*m)*(a+2*m+1))
        else:
            coefficient = m*(b-m)*x/((a+2*m-1)*(a+2*m))
        d = 1/nonzero(1+coefficient*d)
        c = nonzero(1+coefficient/c)
        update = c*d
        h *= update
        if j%2 and j>1 and abs(update-1)<2e-15:
            scale = lgamma(a+b)-lgamma(a)-lgamma(b)+a*log(x)+b*log1p(-x)
            return exp(scale)/(a*h)
    raise ValueError("F 分布右尾计算未收敛")


def f_tail(f, df1, df2):
    """P(F >= f). Avoid subtracting a near-one CDF in the upper tail."""
    if f==0:
        return 1.0
    a, b = df2/2, df1/2
    den = df2+df1*f
    x = df2/den
    if x < (a+1)/(a+b+2):
        p = _beta_direct(a,b,x)
    else:
        p = 1-_beta_direct(b,a,df1*f/den)
    return min(1.0,p) if p>0 else None


def groups(rows,key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def by_level(data,rows):
    for factor in data.plan.factors:
        grouped = groups(rows,lambda row:row["settings"][factor.name])
        yield factor, {level:[r["values"][data.response.name] for r in grouped[level]]
                       for level in factor.levels}


def ranges(data):
    rows, notes = observations(data,[data.response])
    if not rows:
        return report("lab_range",data,{},notes,True)
    out = {}
    ranking = defaultdict(list)
    for factor,levels in by_level(data,rows):
        means = {k:mean(v) for k,v in levels.items()}
        high,low = max(means.values()),min(means.values())
        best = high if data.response.direction=="max" else low
        span = high-low
        ranking[span].append(factor.name)
        summary = [dict(level=k,n=len(v),sum=float(sum(v)),mean=float(means[k])) for k,v in levels.items()]
        out[factor.name] = dict(levels=summary,unit=factor.unit,range=float(span),
                                preferred_levels=[k for k,v in means.items() if v==best])
    notes.append("极差仅描述均值差异。不同因素偏好的水平组合可能未实际做过，需另做确认试验。")
    return report("lab_range",data,dict(factors=out,order=[ranking[k] for k in sorted(ranking,reverse=True)],
                  response=data.response.model_dump(),n_runs=len(rows)),notes)


def anova(data):
    """Use within-treatment variation only. Never pool unused columns into pure error."""
    rows, notes = observations(data,[data.response])
    if not rows:
        return report("lab_anova",data,{},notes,True)
    name = data.response.name
    values = [r["values"][name] for r in rows]
    grand = mean(values)
    total = sum((v-grand)**2 for v in values)
    treatments = groups(rows,lambda r:r["treatment"])
    pure = Fraction()
    for cell in treatments.values():
        y = [r["values"][name] for r in cell]
        center = mean(y)
        pure += sum((v-center)**2 for v in y)
    df_e = len(rows)-len(treatments)
    error = pure/df_e if df_e else None
    if not data.independent:
        notes.append("未确认独立试验单元，仅提供描述性分解。")
    if not df_e:
        notes.append("没有独立重复的误差自由度。空列和技术重复不能代替独立试验。")
    elif not error:
        notes.append("重复内变异为零，无法用它估计非零误差方差。")
    allow = bool(data.independent and error)
    factors = {}
    lack, df_lack = total-pure, len(treatments)-1
    for factor,levels in by_level(data,rows):
        effect = sum(len(v)*(mean(v)-grand)**2 for v in levels.values())
        df = len(levels)-1
        lack -= effect
        df_lack -= df
        f = float((effect/df)/error) if allow else None
        p = f_tail(f,df,df_e) if allow else None
        if allow and p is None:
            notes.append(f"{factor.name} 的右尾概率低于浮点表示范围，未报告为零。")
        factors[factor.name] = dict(ss=float(effect),df=df,ms=float(effect/df),f=f,p_raw=p)
    if df_lack:
        notes.append("剩余处理间差异单列为失拟项，不作为重复误差。")
    if data.plan.design!="one_factor":
        notes.append("仅估计主效应，可能与交互作用混杂。")
    notes.append("假定试验独立、误差近似正态且等方差。右尾概率未做多重比较校正，不自动判定显著性。")
    result = dict(n_runs=len(rows),grand_mean=float(grand),total_df=len(rows)-1,total_ss=float(total),
                  response=data.response.model_dump(),factors=factors,
                  pure_error=dict(ss=float(pure),df=df_e,ms=None if error is None else float(error)),
                  lack_of_fit=dict(ss=float(lack),df=df_lack))
    return report("lab_anova",data,result,notes,not allow)


def compare(data):
    rows, notes = observations(data,data.criteria)
    if not rows:
        return report("lab_compare",data,{},notes,True)
    output, scores = {}, {}
    for tid,group in groups(rows,lambda r:r["treatment"]).items():
        means, failed, target, outside = {}, [], [], {}
        for crit in data.criteria:
            v = mean([r["values"][crit.name] for r in group])
            means[crit.name] = float(v)
            def violates(value):
                return ((crit.minimum is not None and value<Fraction(str(crit.minimum))) or
                        (crit.maximum is not None and value>Fraction(str(crit.maximum))))
            misses = [r["id"] for r in group if violates(r["values"][crit.name])]
            if misses:
                outside[crit.name] = misses
            if (crit.scope=="mean" and violates(v)) or (crit.scope=="each_run" and misses):
                failed.append(crit.name)
            target.append(v if crit.direction=="max" else -v)
        if not failed:
            scores[tid] = target
        output[tid] = dict(settings=group[0]["settings"],means=means,eligible=not failed,
                           failed=failed,outside_runs=outside,run_ids=[r["id"] for r in group],dominated_by=[])

    def dominates(a,b):
        return all(x>=y for x,y in zip(a,b)) and any(x>y for x,y in zip(a,b))

    pareto = []
    for tid,score in scores.items():
        better = [other for other,v in scores.items() if dominates(v,score)]
        output[tid]["dominated_by"] = better
        if not better:
            pareto.append(tid)
    if not pareto:
        notes.append("未找到均值满足全部门槛的实测组合。")
    if any(row["eligible"] and row["outside_runs"] for row in output.values()):
        notes.append("有方案均值达标但部分试验单元未达标，请检查 outside_runs。")
    notes.append("按各指标的门槛口径筛选，按处理均值比较合格方案。保留非支配实测方案，不推断工艺最优值。")
    return report("lab_compare",data,dict(treatments=output,pareto=pareto,
                  criteria=[c.model_dump() for c in data.criteria]),notes)
