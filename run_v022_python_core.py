from warehouse_sim.domain.models import PickTask, PickingResource
from warehouse_sim.routing.router import DistanceRouter
from warehouse_sim.runtime.simulation import PythonWarehouseSimulation

router=DistanceRouter({"PICKERS->W074505":300,"W074505->PACK":180,"PACK->W060508":220,"W060508->PACK":160,"PACK->PICKERS":100})
resources=[PickingResource("P01","FL01"),PickingResource("P02","FL02",efficiency=.9)]
tasks=[PickTask("TO-001","D-001","W074505","W07",release_time=0),PickTask("TO-002","D-002","W060508","W06",release_time=.5)]
sim=PythonWarehouseSimulation(resources,router)
print(sim.run(tasks))
for e in sim.events.rows(): print(e)
