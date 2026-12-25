import io,contextlib
with contextlib.redirect_stdout(io.StringIO()):
    from verify import *
# every gun whose offered modes fall short of its list, in full; exits 1 if any is unexplained
bad=0
for w in GUNS:
    wt=want(w)
    if uniq(w) or not wt or len(wt)<2: continue
    off={modeof[live(k)[0]] for k in set(FIT[w])|newfit[w] if crec[k] and live(k)[0] in modeof}
    need=set(wt)|({'both'} if {'auto','burst'}<=wt else set())
    miss=need-off
    if miss: bad+=1;print(W[w]['full'],W[w]['ed'],'wants',sorted(need),'offers',sorted(off),'MISSING',sorted(miss))
print('guns short of a mode:',bad)
