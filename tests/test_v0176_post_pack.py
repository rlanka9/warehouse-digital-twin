
from pathlib import Path
def src(): return Path("studio/static/lane_showcase.html").read_text()
def test_assignment_starts_from_actual_position():
 x=src()
 assert "let job=orderQueue.shift(),start=currentPosition(o);" in x
 assert "o.path=[start,PTS.EAST,...routeFor(job.target,job.bin)]" in x
 assert "o.path=[PTS.PICKERS,PTS.EAST,...routeFor" not in x
def test_physical_return_home():
 x=src()
 assert "o.path=[start,PTS.EAST,PTS.PICKERS]" in x
 assert 'o.state="RETURNING TO PICKERS ZONE"' in x
def test_dispatch_while_returning():
 x=src()
 assert 'o.state==="RETURNING TO PICKERS ZONE"&&orderQueue.length' in x
 assert 'New queued order received while returning' in x
def test_idle_only_after_arrival():
 x=src()
 assert 'Arrived at Pickers Zone · idle' in x
def test_pack_drop_event():
 x=src()
 assert 'Dropped "+(o.order||"job")+" at Pack Zone' in x
