
from pathlib import Path
def s(): return Path("studio/static/lane_showcase.html").read_text()
def test_task_label(): assert 'class:"taskLabel"' in s() and "taskLabel.textContent=o.currentTask" in s()
def test_task_states():
 x=s()
 for v in ["Picking · ","Dropping · Pack","Return · Pickers Zone","Idle · Pickers Zone","Waiting · ","Travel · "]: assert v in x
def test_monitor(): assert 'id="taskMonitor"' in s() and "Resource Task Monitor" in s()
def test_selected_task(): assert "<td>Current Task</td>" in s()
