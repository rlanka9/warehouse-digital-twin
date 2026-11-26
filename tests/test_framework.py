from warehouse_des.scenarios.loader import merge
from warehouse_des.core import Environment,Resource
def test_merge(): assert merge({"a":{"b":1,"c":2}},{"a":{"b":9}})=={"a":{"b":9,"c":2}}
def test_resource():
 e=Environment();r=Resource(e,1);seen=[]
 def p(i):
  q=yield r.request();seen.append(i);yield e.timeout(1);r.release(q)
 e.process(p(1));e.process(p(2));e.run();assert seen==[1,2]
