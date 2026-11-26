import heapq,itertools
from collections import deque

class Event:
    def __init__(self,env):
        self.env=env; self.triggered=False; self.value=None; self.callbacks=[]
    def succeed(self,value=None):
        self.triggered=True; self.value=value
        for cb in list(self.callbacks): self.env._schedule(self.env.now,lambda cb=cb:cb(self))
        return self
    def add_callback(self,cb):
        if self.triggered:self.env._schedule(self.env.now,lambda:cb(self))
        else:self.callbacks.append(cb)

class Timeout(Event):
    def __init__(self,env,delay): super().__init__(env); env._schedule(env.now+max(0,float(delay)),lambda:self.succeed())

class Process(Event):
    def __init__(self,env,gen): super().__init__(env); self.gen=gen; env._schedule(env.now,lambda:self.step(None))
    def step(self,event):
        try: yielded=self.gen.send(None if event is None else event.value)
        except StopIteration as x: self.succeed(getattr(x,"value",None)); return
        if not isinstance(yielded,Event): raise TypeError("Processes must yield Events")
        yielded.add_callback(self.step)

class Environment:
    def __init__(self): self.now=0.; self.q=[]; self.seq=itertools.count()
    def _schedule(self,t,cb): heapq.heappush(self.q,(float(t),next(self.seq),cb))
    def timeout(self,d): return Timeout(self,d)
    def process(self,g): return Process(self,g)
    def peek(self): return self.q[0][0] if self.q else None
    def step(self):
        if not self.q: return False
        t,_,cb=heapq.heappop(self.q); self.now=t; cb(); return True
    def run(self, until=None, max_events=None):
        count=0
        while self.q:
            if until is not None and self.q[0][0] > float(until): break
            if max_events is not None and count >= int(max_events): break
            self.step(); count += 1
        return count

class Resource:
    def __init__(self,env,capacity=1,name="resource"):
        self.env=env; self.capacity=int(capacity); self.name=name
        self.users=0; self.queue=deque(); self.busy_time=0.
    def request(self):
        e=Event(self.env)
        if self.users<self.capacity:self._grant(e)
        else:self.queue.append(e)
        return e
    def _grant(self,e):
        self.users+=1
        e._resource_start=self.env.now
        e.succeed(e)
    def release(self,e):
        if self.users:
            self.users-=1
            start=getattr(e,"_resource_start",self.env.now)
            self.busy_time += max(0.0,self.env.now-start)
        if self.queue:self._grant(self.queue.popleft())
