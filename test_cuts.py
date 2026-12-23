import engine as e,numpy as np
s=np.ones(120);s[30:42]=0
for t in [10,50,59]:
 ids=e.plan([s],t,4,'motion')[0]
 assert len(ids)==30*t and np.all(np.diff(ids)>0)
 if t<51:assert not np.any(s[ids//15]==0)
 assert np.array_equal(ids[-min(t*10,120):],np.arange(1800-min(t*10,120),1800))
assert np.array_equal(e.plan([s],20,4,'uniform')[0],e.plan([np.ones(120)],20,4,'uniform')[0])
blank=np.full((72,96),180,np.float32)
for typ in ['vertical','diagonal','hand']:
 mid=blank.copy()
 if typ=='vertical':mid[8:62,33:36]=50
 if typ=='diagonal':np.fill_diagonal(mid,35)
 if typ=='hand':mid[8:50,5:30]=60
 seq=[blank]*4+[mid]+[blank]*4
 assert e.gesture(seq,0,'balanced')[1]
 assert not e.gesture(seq,.3,'balanced')[1]
 assert not e.gesture([blank]*4+[mid]*5,0,'focus')[1]
