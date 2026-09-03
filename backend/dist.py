from app.api.data import generate_data
import app.api.data as D
from app.domain.solver import prepare_solver_input
from app.schemas.enums import CandidateStatus
generate_data()
si = prepare_solver_input(D._data_store)
valid=[w for c in si.windows.values() for d in c.values() for w in d
       if w.candidate_status==CandidateStatus.VALID]
cs=sorted(w.train_conflict_cost for w in valid)
n=len(cs)
import statistics as st
print("n valid:", n)
for p in [10,25,50,75,90,95,99]:
    print(f"  p{p}: {cs[min(n-1,int(n*p/100))]:.0f}")
print("mean: %.0f  stdev: %.0f" % (st.mean(cs), st.stdev(cs)))
# task reward distribution
prio=[t.priority_score for t in si.tasks]
pr=sorted(prio)
print("\ntask reward (prio*10):")
for p in [10,25,50,75,90,100]:
    print(f"  p{p}: {pr[min(len(pr)-1,int(len(pr)*p/100)-1)]*10:.0f}")
# what fraction of valid windows have cost > task_reward
big=sum(1 for c in cs if c>800)
print("\nwindows with cost > max single-task reward(888):", big, "=", round(100*big/n,1), "%")
