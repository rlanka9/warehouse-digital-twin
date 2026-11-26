from warehouse_des.designer import compile_runtime_package

def test_runtime_schema_v3_is_accepted_before_graph_validation():
    try:
        compile_runtime_package({"schema":"warehouse-simulation-runtime-v3","layout":{"travel_graph":{}}})
    except ValueError as e:
        assert "Designer travel graph is empty" in str(e)
        assert "runtime-v1" not in str(e)
